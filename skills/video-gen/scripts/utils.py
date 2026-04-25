"""
Shared utilities for video-gen skill.
Handles API key loading, base64 image encoding, Atlas Cloud generation,
ffprobe queries, frame extraction, and font discovery.
"""

import base64
import json
import mimetypes
import os
import random
import subprocess
import sys
import time
import requests


# ── Atlas Cloud HTTP timeouts ──────────────────────────────────────────
# Atlas Cloud cold-starts and submit endpoints can take 60+ seconds to
# accept a request, especially for large image/video payloads. The
# defaults below are intentionally generous; override via env vars if
# you need to tune for a specific deployment.
ATLAS_CONNECT_TIMEOUT = float(os.environ.get("ATLAS_CONNECT_TIMEOUT", "10"))
ATLAS_READ_TIMEOUT = float(os.environ.get("ATLAS_READ_TIMEOUT", "300"))
ATLAS_POLL_READ_TIMEOUT = float(os.environ.get("ATLAS_POLL_READ_TIMEOUT", "60"))
ATLAS_VIDEO_BUDGET = float(os.environ.get("ATLAS_VIDEO_BUDGET", "1800"))
ATLAS_IMAGE_BUDGET = float(os.environ.get("ATLAS_IMAGE_BUDGET", "1800"))
ATLAS_DOWNLOAD_TIMEOUT = float(os.environ.get("ATLAS_DOWNLOAD_TIMEOUT", "600"))
ATLAS_RETRY_ATTEMPTS = int(os.environ.get("ATLAS_RETRY_ATTEMPTS", "3"))


def _post_with_retries(url, *, headers, json_payload,
                       connect_timeout=None, read_timeout=None,
                       attempts=None, label="atlas POST"):
    """POST to an Atlas-style endpoint with bounded retries on transient errors.

    Retries only on network errors (ConnectionError, Timeout,
    ChunkedEncodingError) — never on 4xx/5xx HTTP responses, which are
    returned to the caller as-is so it can decide whether to fall back
    to a different model.

    Backoff is exponential: 1s, 2s, 4s.

    Returns the ``requests.Response`` on success, or ``None`` after all
    attempts have been exhausted.
    """
    ct = connect_timeout if connect_timeout is not None else ATLAS_CONNECT_TIMEOUT
    rt = read_timeout if read_timeout is not None else ATLAS_READ_TIMEOUT
    n = attempts if attempts is not None else ATLAS_RETRY_ATTEMPTS
    n = max(1, n)

    last_err = None
    for i in range(n):
        try:
            return requests.post(
                url, headers=headers, json=json_payload,
                timeout=(ct, rt),
            )
        except (
            requests.exceptions.ConnectionError,
            requests.exceptions.Timeout,
            requests.exceptions.ChunkedEncodingError,
        ) as e:
            last_err = e
            if i + 1 < n:
                backoff = 2 ** i
                print(f"  {label}: transient error ({type(e).__name__}: {e}); retry {i+1}/{n-1} in {backoff}s")
                time.sleep(backoff)
            else:
                print(f"  {label}: giving up after {n} attempts ({type(e).__name__}: {e})")
    return None


def _get_with_retries(url, *, headers=None, stream=False,
                      connect_timeout=None, read_timeout=None,
                      attempts=None, label="atlas GET"):
    """GET with bounded retries on transient network errors."""
    ct = connect_timeout if connect_timeout is not None else ATLAS_CONNECT_TIMEOUT
    rt = read_timeout if read_timeout is not None else ATLAS_POLL_READ_TIMEOUT
    n = attempts if attempts is not None else ATLAS_RETRY_ATTEMPTS
    n = max(1, n)

    last_err = None
    for i in range(n):
        try:
            return requests.get(
                url, headers=headers, stream=stream,
                timeout=(ct, rt),
            )
        except (
            requests.exceptions.ConnectionError,
            requests.exceptions.Timeout,
            requests.exceptions.ChunkedEncodingError,
        ) as e:
            last_err = e
            if i + 1 < n:
                backoff = 2 ** i
                print(f"  {label}: transient error ({type(e).__name__}: {e}); retry {i+1}/{n-1} in {backoff}s")
                time.sleep(backoff)
            else:
                print(f"  {label}: giving up after {n} attempts ({type(e).__name__}: {e})")
    return None


def _find_env_local():
    """Search for .env.local in current directory and parents."""
    search_dir = os.getcwd()
    for _ in range(5):
        env_file = os.path.join(search_dir, ".env.local")
        if os.path.exists(env_file):
            return env_file
        parent = os.path.dirname(search_dir)
        if parent == search_dir:
            break
        search_dir = parent
    return None


def _parse_env_file(env_file):
    """Parse key=value pairs from an env file."""
    keys = {}
    with open(env_file) as f:
        for line in f:
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                keys[k.strip()] = v.strip().strip('"').strip("'")
    return keys


def load_keys():
    """Load ATLAS_API_KEY and other credentials from env vars or .env.local."""
    keys = {}
    env_file = _find_env_local()
    if env_file:
        keys = _parse_env_file(env_file)

    # Env vars override file
    for k in ["ATLAS_API_KEY", "ALIBABA_CODING_API_KEY",
              "SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_ANON_KEY"]:
        env_val = os.environ.get(k)
        if env_val:
            keys[k] = env_val

    if "ATLAS_API_KEY" not in keys:
        print("ERROR: ATLAS_API_KEY not found. Set env var or add to .env.local", file=sys.stderr)
        sys.exit(1)

    return keys


def get_video_info(path):
    """Get video duration, resolution, and fps via ffprobe."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-show_entries", "stream=width,height,r_frame_rate,codec_type",
        "-of", "json", path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"ERROR: ffprobe failed on {path}: {result.stderr}", file=sys.stderr)
        sys.exit(1)

    data = json.loads(result.stdout)
    duration = float(data.get("format", {}).get("duration", 0))

    width = height = fps = 0
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video":
            width = int(stream.get("width", 0))
            height = int(stream.get("height", 0))
            fps_str = stream.get("r_frame_rate", "0/1")
            if "/" in fps_str:
                num, den = fps_str.split("/")
                fps = float(num) / float(den) if float(den) > 0 else 0
            else:
                fps = float(fps_str)
            break

    return {
        "duration": duration,
        "width": width,
        "height": height,
        "fps": round(fps, 2),
    }


def extract_frame(video_path, timestamp, output_path):
    """Extract a single frame at the given timestamp (seconds)."""
    cmd = [
        "ffmpeg", "-y",
        "-ss", str(timestamp),
        "-i", video_path,
        "-frames:v", "1",
        "-q:v", "2",
        output_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0 or not os.path.exists(output_path):
        print(f"ERROR: Failed to extract frame at {timestamp}s: {result.stderr}", file=sys.stderr)
        return False
    return True


def extract_last_frame(video_path, output_path):
    """Extract the last frame of a video using -sseof for reliability.

    Uses -sseof (seek from end) which is more reliable than -ss with
    duration math, especially for WAN 2.7 videos where input-seeking
    to duration-0.05s can overshoot past the last decodable frame.
    """
    # Primary: -sseof seeks from the end of the file
    cmd = [
        "ffmpeg", "-y",
        "-sseof", "-0.1",
        "-i", video_path,
        "-frames:v", "1",
        "-q:v", "2",
        output_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode == 0 and os.path.exists(output_path) and os.path.getsize(output_path) > 0:
        return True

    # Fallback: output-seeking with a safer offset (slower but frame-accurate)
    info = get_video_info(video_path)
    timestamp = max(0, info["duration"] - 0.5)
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-ss", str(timestamp),
        "-frames:v", "1",
        "-q:v", "2",
        output_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode == 0 and os.path.exists(output_path) and os.path.getsize(output_path) > 0:
        return True

    print(f"ERROR: Failed to extract last frame: {result.stderr}", file=sys.stderr)
    return False


def image_to_base64(image_path):
    """Convert a local image file to a base64 data URI for Atlas Cloud API.

    Atlas Cloud image generation (Seedream) accepts base64 data URIs.
    For video generation, use upload_image() instead (needs a real URL).

    Returns the data URI string on success, None on failure.
    """
    if not os.path.exists(image_path):
        print(f"  ERROR: Image not found: {image_path}", file=sys.stderr)
        return None

    mime_type, _ = mimetypes.guess_type(image_path)
    if not mime_type:
        mime_type = "image/jpeg"  # default for .jpg

    with open(image_path, "rb") as f:
        encoded = base64.b64encode(f.read()).decode("utf-8")

    data_uri = f"data:{mime_type};base64,{encoded}"
    size_kb = os.path.getsize(image_path) / 1024
    print(f"  Encoded: {os.path.basename(image_path)} ({size_kb:.0f} KB -> {len(data_uri) // 1024} KB base64)")
    return data_uri


def upload_image(image_path, retries=2):
    """Upload an image to get a public HTTP URL for Atlas Cloud video generation.

    Atlas Cloud video endpoints require a real downloadable URL (not base64).
    Uses catbox.moe (free, no auth) or litterbox.catbox.moe as hosting.

    Returns the public URL string on success, None on failure.
    """
    if not os.path.exists(image_path):
        print(f"  ERROR: Image not found: {image_path}", file=sys.stderr)
        return None

    size_kb = os.path.getsize(image_path) / 1024
    filename = os.path.basename(image_path)

    # Connect/read split: (connect, read). Upload itself can take a while
    # when Atlas jobs are queued + the VPS has heavy outbound traffic.
    _catbox_timeout = (10, 120)

    for attempt in range(retries + 1):
        # Primary: litterbox.catbox.moe (24h temp hosting, accessible by Atlas Cloud)
        try:
            with open(image_path, "rb") as f:
                files = {"fileToUpload": (filename, f, "image/jpeg")}
                data = {"reqtype": "fileupload", "time": "24h"}
                resp = requests.post(
                    "https://litterbox.catbox.moe/resources/internals/api.php",
                    data=data, files=files, timeout=_catbox_timeout
                )
            if resp.status_code == 200 and resp.text.startswith("https://"):
                url = resp.text.strip()
                print(f"  Uploaded: {filename} ({size_kb:.0f} KB) -> {url}")
                return url
            else:
                print(f"  Upload attempt {attempt+1} failed: {resp.status_code} {resp.text[:100]}")
        except Exception as e:
            print(f"  Upload attempt {attempt+1} error: {e}")

        # Fallback: catbox.moe (permanent hosting)
        try:
            with open(image_path, "rb") as f:
                files = {"fileToUpload": (filename, f, "image/jpeg")}
                data = {"reqtype": "fileupload"}
                resp = requests.post(
                    "https://catbox.moe/user/api.php",
                    data=data, files=files, timeout=_catbox_timeout
                )
            if resp.status_code == 200 and resp.text.startswith("https://"):
                url = resp.text.strip()
                print(f"  Uploaded (catbox): {filename} ({size_kb:.0f} KB) -> {url}")
                return url
        except Exception as e:
            print(f"  Fallback upload error: {e}")

    print(f"  ERROR: All upload attempts failed for {image_path}", file=sys.stderr)
    return None


def _load_supabase_config():
    """Load Supabase credentials from env vars or .env.local.
    Returns (url, key) or (None, None) if not configured."""
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")

    if not url or not key:
        env_file = _find_env_local()
        if env_file:
            env_keys = _parse_env_file(env_file)
            url = url or env_keys.get("SUPABASE_URL")
            key = key or env_keys.get("SUPABASE_SERVICE_ROLE_KEY")

    return url, key


def _ensure_supabase_bucket(supabase_url, service_key, bucket="media"):
    """Create the Supabase storage bucket if it doesn't exist. Returns True on success."""
    headers = {
        "Authorization": f"Bearer {service_key}",
        "apikey": service_key,
        "Content-Type": "application/json",
    }
    # Check if bucket exists
    resp = requests.get(f"{supabase_url}/storage/v1/bucket/{bucket}", headers=headers, timeout=10)
    if resp.status_code == 200:
        return True
    # Create public bucket
    resp = requests.post(
        f"{supabase_url}/storage/v1/bucket",
        headers=headers,
        json={"id": bucket, "name": bucket, "public": True},
        timeout=10,
    )
    if resp.status_code in (200, 201):
        print(f"  Created Supabase bucket: {bucket}")
        return True
    # 409 = already exists (race condition), that's fine
    if resp.status_code == 409:
        return True
    print(f"  Failed to create Supabase bucket: {resp.status_code} {resp.text[:200]}")
    return False


def upload_to_supabase(file_path, bucket="media", retries=1):
    """Upload a file to Supabase Storage and return the public URL.

    Supabase is the preferred CDN for video uploads because:
    - 24ms latency from Hetzner VPS (vs 155ms catbox, 292ms Alibaba)
    - Globally distributed CDN with reliable uptime
    - Alibaba Singapore can reliably fetch from Supabase (unlike Catbox)

    Returns the public URL string on success, None on failure.
    """
    supabase_url, service_key = _load_supabase_config()
    if not supabase_url or not service_key:
        print("  Supabase not configured (missing SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY)")
        return None

    if not os.path.exists(file_path):
        print(f"  ERROR: File not found: {file_path}", file=sys.stderr)
        return None

    size_mb = os.path.getsize(file_path) / 1024 / 1024
    filename = os.path.basename(file_path)
    # Add timestamp to avoid collisions
    import hashlib
    file_hash = hashlib.md5(f"{filename}{time.time()}".encode()).hexdigest()[:8]
    storage_path = f"uploads/{file_hash}_{filename}"

    # Guess content type
    mime_type, _ = mimetypes.guess_type(file_path)
    if not mime_type:
        ext = os.path.splitext(file_path)[1].lower()
        mime_type = {
            ".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime",
            ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
        }.get(ext, "application/octet-stream")

    for attempt in range(retries + 1):
        try:
            # Ensure bucket exists
            if not _ensure_supabase_bucket(supabase_url, service_key, bucket):
                continue

            headers = {
                "Authorization": f"Bearer {service_key}",
                "apikey": service_key,
                "Content-Type": mime_type,
                "x-upsert": "true",
            }

            print(f"  Uploading {filename} ({size_mb:.1f} MB) to Supabase...")
            start = time.time()

            with open(file_path, "rb") as f:
                resp = requests.post(
                    f"{supabase_url}/storage/v1/object/{bucket}/{storage_path}",
                    headers=headers,
                    data=f,
                    timeout=120,
                )

            elapsed = time.time() - start

            if resp.status_code in (200, 201):
                public_url = f"{supabase_url}/storage/v1/object/public/{bucket}/{storage_path}"
                print(f"  Uploaded to Supabase in {elapsed:.1f}s: {public_url}")
                return public_url
            else:
                print(f"  Supabase upload attempt {attempt+1} failed: {resp.status_code} {resp.text[:200]}")
        except Exception as e:
            print(f"  Supabase upload attempt {attempt+1} error: {e}")

    return None


# Keep upload_to_fal as alias for backward compatibility
def upload_to_fal(image_path, retries=2):
    """DEPRECATED: Use upload_image() instead. This is a compatibility shim."""
    return upload_image(image_path, retries=retries)


def _find_video_url(data):
    """Recursively find a video URL in Atlas API response data."""
    if isinstance(data, str) and data.startswith("http"):
        return data
    if isinstance(data, dict):
        for k in ["video_url", "url", "video", "output_url"]:
            v = data.get(k)
            if isinstance(v, str) and v.startswith("http"):
                return v
        for k in ["outputs", "output", "results", "data"]:
            v = data.get(k)
            if v:
                r = _find_video_url(v)
                if r:
                    return r
        for v in data.values():
            if isinstance(v, str) and v.startswith("http") and (".mp4" in v or "video" in v.lower()):
                return v
    if isinstance(data, list):
        for item in data:
            r = _find_video_url(item)
            if r:
                return r
    return None


_FLASH_MODEL = "alibaba/wan-2.6/image-to-video-flash"
_FALLBACK_MODELS = [
    "alibaba/wan-2.6/image-to-video",
    "atlascloud/van-2.6/image-to-video",
]


def _generate_atlas_single(atlas_key, model, image_url, prompt, negative_prompt,
                           output_path, duration, seed, shot_type, resolution,
                           enable_prompt_expansion, generate_audio, audio):
    """Internal: submit one Atlas Cloud video generation task and poll to completion.

    Returns output_path on success, None on failure.
    Returns the string "SERVER_ERROR" if the model returned a 500 server error
    (signals caller to try fallback model).
    """
    endpoint = "https://api.atlascloud.ai/api/v1/model/generateVideo"
    headers = {
        "Authorization": f"Bearer {atlas_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "image": image_url,
        "prompt": prompt,
        "duration": duration,
        "resolution": resolution,
        "seed": seed,
        "shot_type": shot_type,
        "enable_prompt_expansion": enable_prompt_expansion,
        "generate_audio": generate_audio,
    }
    if negative_prompt:
        payload["negative_prompt"] = negative_prompt
    if audio:
        payload["audio"] = audio

    exp_label = "ON" if enable_prompt_expansion else "OFF"
    audio_label = "ON" if generate_audio else "OFF"
    model_short = model.split("/")[-1]
    print(f"  Atlas {model_short} ({duration}s, {resolution}, {shot_type}, expansion {exp_label}, audio {audio_label})...")
    start = time.time()

    resp = _post_with_retries(
        endpoint, headers=headers, json_payload=payload,
        label=f"atlas video submit ({model_short})",
    )
    if resp is None:
        return None
    if resp.status_code != 200:
        print(f"  ERROR: {resp.status_code} - {resp.text[:300]}")
        return None

    data = resp.json().get("data", {})
    poll_url = data.get("urls", {}).get("get") if isinstance(data, dict) else None
    task_id = data.get("id", "?") if isinstance(data, dict) else "?"
    print(f"  Task: {task_id}")

    if not poll_url:
        print(f"  ERROR: No polling URL")
        return None

    last_status = ""
    while time.time() - start < ATLAS_VIDEO_BUDGET:
        try:
            pr = _get_with_retries(
                poll_url, headers=headers,
                label=f"atlas video poll ({task_id})",
            )
            if pr is None:
                # Network failure even after retries — treat as transient
                # poll error and try again at the next tick.
                time.sleep(5)
                continue
            try:
                pd = pr.json().get("data", pr.json())
            except Exception:
                pd = {}
            status = pd.get("status", "").lower() if isinstance(pd, dict) else ""
            if status != last_status:
                print(f"  [{time.time()-start:.0f}s] {status}")
                last_status = status
            if status in ("succeeded", "completed", "success", "done"):
                video_url = _find_video_url(pd)
                if video_url:
                    vid = _get_with_retries(
                        video_url, read_timeout=ATLAS_DOWNLOAD_TIMEOUT,
                        label=f"atlas video download ({task_id})",
                    )
                    if vid is not None and vid.status_code == 200:
                        with open(output_path, "wb") as f:
                            f.write(vid.content)
                        size_mb = len(vid.content) / 1024 / 1024
                        elapsed = time.time() - start
                        print(f"  Saved: {os.path.basename(output_path)} ({size_mb:.1f} MB, {elapsed:.0f}s)")
                        return output_path
                print(f"  Completed but no video URL")
                return None
            elif status in ("failed", "error", "cancelled"):
                err = pd.get("error", "") if isinstance(pd, dict) else ""
                print(f"  FAILED: {err}")
                # Detect server-side model errors (500) for fallback
                if "500" in str(err) or "server internal error" in str(err).lower():
                    return "SERVER_ERROR"
                return None
            # Also catch HTTP-level failures
            if pr.status_code >= 500:
                err = pd.get("error", "") if isinstance(pd, dict) else f"HTTP {pr.status_code}"
                print(f"  SERVER ERROR: {err}")
                return "SERVER_ERROR"
        except Exception as e:
            print(f"  Poll err: {e}")
        time.sleep(5)

    print(f"  TIMEOUT after {ATLAS_VIDEO_BUDGET:.0f}s")
    return None


def generate_atlas(atlas_key, image_url, prompt, negative_prompt, output_path,
                   duration=5, seed=42, shot_type="single", resolution="1080p",
                   enable_prompt_expansion=True, generate_audio=False, audio=None):
    """Generate video via Atlas Cloud WAN 2.6. Returns output_path on success, None on failure.

    Tries the flash model first, then falls back to non-flash models if the
    flash model returns a server error (500).

    Args:
        atlas_key: Atlas API key
        image_url: Public HTTP URL of the conditioning image
        prompt: Generation prompt (required)
        negative_prompt: Negative prompt (optional)
        output_path: Where to save the generated video
        duration: Video duration in seconds (5-15, default 5)
        seed: Random seed (-1 for random, default 42)
        shot_type: 'single' or 'multi' camera angles (default 'single')
        resolution: '720p' or '1080p' (default '1080p')
        enable_prompt_expansion: Enable prompt optimizer (default True)
        generate_audio: Auto-generate audio for the video (default False)
        audio: Optional audio URL to guide generation
    """
    models_to_try = [_FLASH_MODEL] + _FALLBACK_MODELS

    for model in models_to_try:
        result = _generate_atlas_single(
            atlas_key, model, image_url, prompt, negative_prompt,
            output_path, duration, seed, shot_type, resolution,
            enable_prompt_expansion, generate_audio, audio
        )
        if result == "SERVER_ERROR":
            print(f"  Model {model.split('/')[-1]} unavailable, trying fallback...")
            continue
        return result  # success (path) or failure (None)

    print(f"  ERROR: All models failed")
    return None


def _find_image_url(data):
    """Recursively find an image URL in Atlas API response data."""
    if isinstance(data, str) and data.startswith("http"):
        return data
    if isinstance(data, dict):
        for k in ["image_url", "url", "image", "output_url"]:
            v = data.get(k)
            if isinstance(v, str) and v.startswith("http"):
                return v
        # Check outputs array (Seedream returns outputs: [url, ...])
        outputs = data.get("outputs")
        if isinstance(outputs, list) and outputs:
            for item in outputs:
                if isinstance(item, str) and item.startswith("http"):
                    return item
        for k in ["output", "results", "data"]:
            v = data.get(k)
            if v:
                r = _find_image_url(v)
                if r:
                    return r
    if isinstance(data, list):
        for item in data:
            r = _find_image_url(item)
            if r:
                return r
    return None


def generate_image_atlas(atlas_key, model, prompt, output_path,
                         images=None, negative_prompt=None, size=None,
                         max_images=1, extra_params=None):
    """Generate image via Atlas Cloud. Returns output_path on success, None on failure.

    Args:
        atlas_key: Atlas API key
        model: Model ID (e.g. 'bytedance/seedream-v5.0-lite/edit-sequential')
        prompt: Generation/edit prompt
        output_path: Where to save the result
        images: List of image URLs for edit/reference models
        negative_prompt: Optional negative prompt
        size: Optional size string (e.g. '1024x1024')
        max_images: Number of images to generate (default 1)
        extra_params: Optional dict of additional model parameters
    """
    endpoint = "https://api.atlascloud.ai/api/v1/model/generateImage"
    headers = {
        "Authorization": f"Bearer {atlas_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "prompt": prompt,
        "max_images": max_images,
    }
    if images:
        payload["images"] = images
    if negative_prompt:
        payload["negative_prompt"] = negative_prompt
    if size:
        payload["size"] = size
    if extra_params:
        payload.update(extra_params)

    model_short = model.split("/")[-1]
    print(f"  Atlas {model_short} (images: {len(images) if images else 0})...")
    start = time.time()

    resp = _post_with_retries(
        endpoint, headers=headers, json_payload=payload,
        label=f"atlas image submit ({model_short})",
    )
    if resp is None:
        return None
    if resp.status_code != 200:
        print(f"  ERROR: {resp.status_code} - {resp.text[:300]}")
        return None

    data = resp.json().get("data", {})
    poll_url = data.get("urls", {}).get("get") if isinstance(data, dict) else None
    task_id = data.get("id", "?") if isinstance(data, dict) else "?"
    print(f"  Task: {task_id}")

    if not poll_url:
        print(f"  ERROR: No polling URL")
        return None

    last_status = ""
    while time.time() - start < ATLAS_IMAGE_BUDGET:
        try:
            pr = _get_with_retries(
                poll_url, headers=headers,
                label=f"atlas image poll ({task_id})",
            )
            if pr is None:
                time.sleep(3)
                continue
            if pr.status_code == 200:
                pd = pr.json().get("data", pr.json())
                status = pd.get("status", "").lower() if isinstance(pd, dict) else ""
                if status != last_status:
                    print(f"  [{time.time()-start:.0f}s] {status}")
                    last_status = status
                if status in ("succeeded", "completed", "success", "done"):
                    image_url = _find_image_url(pd)
                    if image_url:
                        img = _get_with_retries(
                            image_url, read_timeout=ATLAS_DOWNLOAD_TIMEOUT,
                            label=f"atlas image download ({task_id})",
                        )
                        if img is not None and img.status_code == 200:
                            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
                            with open(output_path, "wb") as f:
                                f.write(img.content)
                            size_kb = len(img.content) / 1024
                            elapsed = time.time() - start
                            print(f"  Saved: {os.path.basename(output_path)} ({size_kb:.0f} KB, {elapsed:.0f}s)")
                            return output_path
                    print(f"  Completed but no image URL found in response")
                    print(f"  Response: {json.dumps(pd)[:500]}")
                    return None
                elif status in ("failed", "error", "cancelled"):
                    print(f"  FAILED: {pd.get('error', '')}")
                    return None
        except Exception as e:
            print(f"  Poll err: {e}")
        time.sleep(3)

    print(f"  TIMEOUT after {time.time()-start:.0f}s")
    return None


def find_system_font(size):
    """Find a suitable bold system font. macOS + Linux fallback chain."""
    from PIL import ImageFont

    font_paths = [
        # macOS
        "/System/Library/Fonts/HelveticaNeue.ttc",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial Bold.ttf",
        "/System/Library/Fonts/SFNSDisplay.ttf",
        # Linux
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    ]
    for path in font_paths:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size, index=1)
            except Exception:
                try:
                    return ImageFont.truetype(path, size, index=0)
                except Exception:
                    continue
    return ImageFont.load_default()


def detect_scene_changes(video_path, threshold=30.0):
    """Detect scene changes in a video using ffmpeg's scene detection filter.

    Returns list of dicts: [{"timestamp": float, "score": float}, ...]
    """
    cmd = [
        "ffmpeg", "-i", video_path,
        "-filter:v", f"select='gt(scene,{threshold / 100.0})',showinfo",
        "-f", "null", "-"
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    # Scene detection output goes to stderr
    output = result.stderr

    scenes = []
    for line in output.split("\n"):
        if "showinfo" in line and "pts_time:" in line:
            try:
                pts_part = line.split("pts_time:")[1]
                timestamp = float(pts_part.strip().split()[0])
                # Extract scene score if available
                score = threshold  # default
                if "scene_score=" in line:
                    score = float(line.split("scene_score=")[1].split()[0])
                scenes.append({"timestamp": round(timestamp, 3), "score": round(score, 3)})
            except (IndexError, ValueError):
                continue

    return scenes


def extract_clip(video_path, start, end, output_path):
    """Extract a clip from video_path between start and end timestamps (seconds).

    Returns True on success, False on failure.
    """
    duration = end - start
    if duration <= 0:
        print(f"  ERROR: Invalid clip range {start}-{end}", file=sys.stderr)
        return False

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start),
        "-i", video_path,
        "-t", str(duration),
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-an",  # no audio for stock clips
        "-movflags", "+faststart",
        output_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0 or not os.path.exists(output_path):
        print(f"  ERROR: Failed to extract clip {start:.2f}-{end:.2f}s: {result.stderr[-200:]}",
              file=sys.stderr)
        return False
    return True


def normalize_video_resolution(video_path, target_w=1080, target_h=1920):
    """Scale and pad video to exact target resolution. Overwrites in-place.

    Returns True on success, False on failure.
    """
    info = get_video_info(video_path)
    if info["width"] == target_w and info["height"] == target_h:
        return True  # already correct

    tmp_path = video_path + ".norm.mp4"
    # scale to fit within target, then pad to exact target
    filter_str = (
        f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,"
        f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:black,"
        f"setsar=1"
    )
    cmd = [
        "ffmpeg", "-y", "-i", video_path,
        "-vf", filter_str,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-movflags", "+faststart",
        tmp_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  ERROR: Resolution normalization failed: {result.stderr[-200:]}", file=sys.stderr)
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        return False

    os.replace(tmp_path, video_path)
    new_info = get_video_info(video_path)
    print(f"  Normalized: {info['width']}x{info['height']} -> {new_info['width']}x{new_info['height']}")
    return True


def find_roster(search_paths=None):
    """Search common locations for roster.json.

    Search order: provided paths, then CWD/influencers, parent/influencers,
    project inspiration/influencers.

    Returns the path to roster.json if found, None otherwise.
    """
    candidates = []
    if search_paths:
        candidates.extend(search_paths)

    cwd = os.getcwd()
    candidates.extend([
        os.path.join(cwd, "influencers", "roster.json"),
        os.path.join(cwd, "roster.json"),
        os.path.join(os.path.dirname(cwd), "influencers", "roster.json"),
        os.path.join(cwd, "inspiration", "influencers", "roster.json"),
    ])

    for path in candidates:
        if os.path.exists(path):
            return path

    return None


def pick_random_influencer(roster_path, seed=None):
    """Load roster.json, pick one influencer randomly, verify image exists.

    Returns influencer dict with keys: id, name, image, etc. or None on failure.
    """
    with open(roster_path) as f:
        roster = json.load(f)

    influencers = [inf for inf in roster.get("influencers", []) if "image" in inf]
    if not influencers:
        print("  ERROR: No valid influencers in roster (missing image paths)", file=sys.stderr)
        return None

    rng = random.Random(seed)
    chosen = rng.choice(influencers)

    # Verify image exists (resolve relative to roster directory)
    image_path = chosen["image"]
    if not os.path.isabs(image_path):
        image_path = os.path.join(os.path.dirname(roster_path), os.path.basename(image_path))
        chosen["image"] = image_path

    if not os.path.exists(chosen["image"]):
        print(f"  ERROR: Influencer image not found: {chosen['image']}", file=sys.stderr)
        return None

    print(f"  Auto-selected influencer: {chosen['name']} ({chosen['id']})")
    return chosen
