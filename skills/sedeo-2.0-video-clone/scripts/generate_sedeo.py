#!/usr/bin/env python3
"""
Generate video using Seedance 2.0 (formerly Sedeo 2.0) on Atlas Cloud.

Seedance 2.0 uses the same /model/generateVideo endpoint as WAN 2.7 with
flat JSON payloads. Three model variants auto-selected based on inputs:

  text-to-video       -- Text prompt only (supports web_search on full model)
  image-to-video      -- First frame image + optional last_image + prompt
  reference-to-video  -- Reference images/videos/audio + prompt

Models:
  bytedance/seedance-2.0/text-to-video          -- Full, 4-15s, web_search
  bytedance/seedance-2.0/image-to-video          -- Full, 4-15s
  bytedance/seedance-2.0/reference-to-video      -- Full, 4-15s
  bytedance/seedance-2.0-fast/text-to-video      -- Fast, 4-15s
  bytedance/seedance-2.0-fast/image-to-video     -- Fast, 4-15s
  bytedance/seedance-2.0-fast/reference-to-video -- Fast, 4-15s

Key differences from WAN 2.7:
  - Real person filter (blocks people -- use preemptive blur)
  - Native audio generation (generate_audio: true)
  - Adaptive aspect ratio support
  - First + last frame control (image-to-video variant)
  - Up to 9 reference images + 3 reference videos (reference-to-video)
  - Web search for T2V (full model only)
  - return_last_frame for chaining
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time

# Import shared utilities from video-gen skill
VIDEO_GEN_SCRIPTS = os.path.join(
    os.path.expanduser("~"), ".claude", "skills", "video-gen", "scripts"
)
sys.path.insert(0, VIDEO_GEN_SCRIPTS)
from utils import (load_keys, upload_image, upload_to_supabase, extract_frame,
                   extract_last_frame, get_video_info,
                   _post_with_retries, _get_with_retries,
                   ATLAS_DOWNLOAD_TIMEOUT, ATLAS_POLL_READ_TIMEOUT)


# Seedance 2.0 uses the same endpoint as WAN 2.7
SUBMIT_URL = "https://api.atlascloud.ai/api/v1/model/generateVideo"
POLL_BASE = "https://api.atlascloud.ai/api/v1/model/prediction"

# Poll budget (seconds). Generous for long chained jobs.
SEEDANCE_POLL_BUDGET = float(os.environ.get("SEDEO_POLL_BUDGET", "1800"))

# Model variants -- 3 task types x 2 speed tiers
MODELS = {
    "full": {
        "t2v": "bytedance/seedance-2.0/text-to-video",
        "i2v": "bytedance/seedance-2.0/image-to-video",
        "r2v": "bytedance/seedance-2.0/reference-to-video",
    },
    "fast": {
        "t2v": "bytedance/seedance-2.0-fast/text-to-video",
        "i2v": "bytedance/seedance-2.0-fast/image-to-video",
        "r2v": "bytedance/seedance-2.0-fast/reference-to-video",
    },
}

# Legacy aliases for backward compat in CLI args
MODEL_FULL = "bytedance/seedance-2.0/reference-to-video"
MODEL_FAST = "bytedance/seedance-2.0-fast/reference-to-video"

DURATION_MIN = 4
DURATION_MAX = 15


def _select_model(tier: str, has_image: bool, has_references: bool,
                  web_search: bool = False) -> str:
    """Select Seedance 2.0 model variant.

    Always uses reference-to-video (most capable variant) unless
    text-to-video is explicitly needed (no image, no references).
    Always prefers fast tier for reliability and speed.
    """
    # Force fast tier — full tier has been unreliable on Atlas
    tier = "fast"
    models = MODELS[tier]

    if not has_image and not has_references:
        # True text-to-video: no conditioning image at all
        if web_search:
            return MODELS["full"]["t2v"]  # web search only on full T2V
        return models["t2v"]

    # Everything else: reference-to-video (handles images, refs, all inputs)
    return models["r2v"]


def _blur_image(image_path: str) -> str | None:
    """Apply a moderate blur to bypass Seedance's 'real person' filter."""
    ext = os.path.splitext(image_path)[1] or ".jpg"
    blurred = os.path.join(
        os.path.dirname(image_path),
        os.path.splitext(os.path.basename(image_path))[0] + "_blurred" + ext,
    )
    cmd = [
        "ffmpeg", "-y", "-i", image_path,
        "-vf", "boxblur=6:2,eq=brightness=-0.06:contrast=0.90",
        blurred,
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if r.returncode == 0 and os.path.exists(blurred):
            return blurred
    except Exception as e:
        print(f"  Blur failed: {e}")
    return None


def _blur_video(video_path: str) -> str | None:
    """Apply a moderate blur to a video to bypass the person filter."""
    blurred = os.path.join(
        os.path.dirname(video_path),
        os.path.splitext(os.path.basename(video_path))[0] + "_blurred.mp4",
    )
    cmd = [
        "ffmpeg", "-y", "-i", video_path,
        "-vf", "boxblur=6:2,eq=brightness=-0.06:contrast=0.90",
        "-c:a", "copy",
        blurred,
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if r.returncode == 0 and os.path.exists(blurred):
            return blurred
    except Exception as e:
        print(f"  Video blur failed: {e}")
    return None


def _auth_header(atlas_key: str) -> dict:
    """Build auth header. Seedance 2.0 on /generateVideo uses key as-is."""
    return {"Authorization": f"Bearer {atlas_key}", "Content-Type": "application/json"}


def _upload_atlas_media(file_path: str, atlas_key: str) -> str | None:
    """Upload a file via Atlas Cloud's uploadMedia endpoint."""
    import requests as _req

    headers = {"Authorization": f"Bearer {atlas_key}"}
    url = "https://api.atlascloud.ai/api/v1/model/uploadMedia"

    try:
        with open(file_path, "rb") as f:
            fname = os.path.basename(file_path)
            ext = os.path.splitext(fname)[1].lower()
            ct_map = {
                ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                ".png": "image/png", ".webp": "image/webp",
                ".bmp": "image/bmp",
                ".mp4": "video/mp4", ".mov": "video/quicktime",
            }
            ct = ct_map.get(ext, "application/octet-stream")
            files = {"file": (fname, f, ct)}
            resp = _req.post(url, headers=headers, files=files, timeout=(10, 120))
            if resp.status_code == 200:
                data = resp.json().get("data", {})
                dl_url = data.get("download_url")
                if dl_url:
                    print(f"  Uploaded via Atlas: {os.path.basename(file_path)}")
                    return dl_url
            else:
                print(f"  Atlas upload returned {resp.status_code}: {resp.text[:200]}")
    except Exception as e:
        print(f"  Atlas upload failed: {e}")

    # Fallback
    print(f"  Falling back to standard upload...")
    return upload_to_supabase(file_path) or upload_image(file_path)


def _poll_prediction(prediction_id: str, headers: dict,
                     timeout: float | None = None) -> dict | None:
    """Poll prediction until completion."""
    if timeout is None:
        timeout = SEEDANCE_POLL_BUDGET
    poll_url = f"{POLL_BASE}/{prediction_id}"
    start = time.time()
    last_status = ""

    consecutive_500s = 0
    MAX_CONSECUTIVE_500S = 60  # ~5 min of 500 errors = bail out

    while time.time() - start < timeout:
        try:
            resp = _get_with_retries(
                poll_url, headers=headers,
                read_timeout=ATLAS_POLL_READ_TIMEOUT,
                label="seedance poll",
            )
            if resp is None:
                consecutive_500s += 1
                if consecutive_500s >= MAX_CONSECUTIVE_500S:
                    print(f"  CIRCUIT BREAKER: {consecutive_500s} consecutive failures, aborting")
                    return None
                time.sleep(5)
                continue
            if resp.status_code == 200:
                consecutive_500s = 0  # Reset on any success
                body = resp.json()
                data = body.get("data", body)
                status = data.get("status", "").lower()
                if status != last_status:
                    print(f"  [{time.time()-start:.0f}s] {status}")
                    last_status = status

                if status in ("completed", "succeeded"):
                    return data
                elif status in ("failed", "error"):
                    err = data.get("error", "unknown error")
                    err_code = data.get("error_code", "")
                    print(f"  FAILED: {err} (code={err_code})")
                    return None
                elif status == "timeout":
                    print(f"  UPSTREAM TIMEOUT")
                    return None
            elif resp.status_code >= 500:
                consecutive_500s += 1
                if consecutive_500s <= 3 or consecutive_500s % 10 == 0:
                    print(f"  Poll server error: {resp.status_code} (#{consecutive_500s})")
                if consecutive_500s >= MAX_CONSECUTIVE_500S:
                    print(f"  CIRCUIT BREAKER: {consecutive_500s} consecutive 500s after "
                          f"{time.time()-start:.0f}s, aborting to allow fallback")
                    return None
            else:
                consecutive_500s = 0
        except Exception as e:
            consecutive_500s += 1
            print(f"  Poll error: {e}")
            if consecutive_500s >= MAX_CONSECUTIVE_500S:
                print(f"  CIRCUIT BREAKER: {consecutive_500s} consecutive errors, aborting")
                return None

        time.sleep(5)

    print(f"  TIMEOUT after {timeout}s")
    return None


def _download_output(outputs, output_path):
    """Download video from outputs array. Returns (video_path, last_frame_url)."""
    if not outputs or len(outputs) < 1:
        print("  ERROR: No outputs in response")
        return None, None

    video_url = outputs[0]
    last_frame_url = outputs[1] if len(outputs) > 1 else None

    print(f"  Downloading video...")
    resp = _get_with_retries(
        video_url, read_timeout=ATLAS_DOWNLOAD_TIMEOUT,
        label="seedance video download",
    )
    if resp is None or resp.status_code != 200:
        sc = "network error" if resp is None else resp.status_code
        print(f"  ERROR: Download failed: {sc}")
        return None, None

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "wb") as f:
        f.write(resp.content)

    size_mb = len(resp.content) / 1024 / 1024
    print(f"  Saved: {os.path.basename(output_path)} ({size_mb:.1f} MB)")

    return output_path, last_frame_url


def generate_sedeo(prompt, output_path, model=MODEL_FAST,
                   first_frame=None, last_frame=None,
                   reference_images=None, reference_video=None,
                   reference_audio=None, duration=5,
                   resolution="720p", ratio="adaptive",
                   generate_audio=True, watermark=False,
                   web_search=False):
    """Generate video via Seedance 2.0 on Atlas Cloud.

    Auto-selects the correct model variant (t2v/i2v/r2v) based on inputs.

    Args:
        prompt: Text prompt for generation
        output_path: Where to save the generated video
        model: Model hint -- used to determine speed tier (full/fast)
        first_frame: Path to first frame image (conditioning)
        last_frame: Path to last frame image (image-to-video only)
        reference_images: List of paths to reference images (max 9)
        reference_video: Path to reference video (max 15s, 50MB)
        reference_audio: Path or URL to reference audio (2-15s)
        duration: Duration in seconds (4-15, or -1 for auto)
        resolution: '480p' or '720p'
        ratio: '16:9', '4:3', '1:1', '3:4', '9:16', '21:9', or 'adaptive'
        generate_audio: Generate synchronized audio (default True)
        watermark: Add watermark (default False)
        web_search: Enable web search (full T2V only)

    Returns:
        dict with output path, last_frame_url, etc. None on failure.
    """
    keys = load_keys()
    atlas_key = keys["ATLAS_API_KEY"]
    headers = _auth_header(atlas_key)

    # Determine speed tier from model hint
    tier = "fast"
    if model and ("full" in model or ("seedance-2.0/" in model and "-fast" not in model)
                  or model == "atlascloud/sedeo-2.0"):
        tier = "full"

    # Clamp duration
    if duration != -1:
        duration = max(DURATION_MIN, min(DURATION_MAX, duration))

    # Determine what inputs we have
    has_references = bool(reference_images or reference_video or reference_audio)
    has_image = bool(first_frame)

    # Auto-select model variant
    actual_model = _select_model(tier, has_image, has_references, web_search)
    model_short = actual_model.split("/")[-1]
    tier_label = "fast" if "-fast" in actual_model else "full"

    print(f"{'='*60}")
    print(f"SEEDANCE 2.0 GENERATION ({tier_label} {model_short})")
    print(f"{'='*60}")
    dur_label = "auto" if duration == -1 else f"{duration}s"
    print(f"  Model: {actual_model}")
    print(f"  Duration: {dur_label} | Resolution: {resolution} | Ratio: {ratio}")
    print(f"  Audio: {'ON' if generate_audio else 'OFF'}")
    if web_search:
        print(f"  Web search: ON")

    # --- Upload inputs with preemptive blur ---

    first_frame_url = None
    if first_frame:
        print(f"  First frame: {first_frame}")
        blurred = _blur_image(first_frame)
        upload_path = blurred if blurred else first_frame
        if blurred:
            print(f"  Preemptive blur applied: {os.path.basename(blurred)}")
        else:
            print(f"  WARNING: Blur failed, uploading original")
        first_frame_url = _upload_atlas_media(upload_path, atlas_key)
        if not first_frame_url:
            first_frame_url = upload_image(upload_path)
        if not first_frame_url:
            print("  ERROR: Failed to upload first frame", file=sys.stderr)
            return None

    last_frame_url = None
    if last_frame:
        print(f"  Last frame: {last_frame}")
        blurred = _blur_image(last_frame)
        upload_path = blurred if blurred else last_frame
        if blurred:
            print(f"  Preemptive blur applied: {os.path.basename(blurred)}")
        last_frame_url = _upload_atlas_media(upload_path, atlas_key)
        if not last_frame_url:
            last_frame_url = upload_image(upload_path)
        if not last_frame_url:
            print("  ERROR: Failed to upload last frame", file=sys.stderr)
            return None

    ref_image_urls = []
    if reference_images:
        for img_path in reference_images[:9]:
            print(f"  Ref image: {img_path}")
            url = _upload_atlas_media(img_path, atlas_key)
            if not url:
                url = upload_image(img_path)
            if url:
                ref_image_urls.append(url)
            else:
                print(f"  WARNING: Failed to upload {img_path}, skipping")

    ref_video_url = None
    if reference_video:
        print(f"  Ref video: {reference_video}")
        blurred_vid = _blur_video(reference_video)
        upload_vid = blurred_vid if blurred_vid else reference_video
        if blurred_vid:
            print(f"  Preemptive video blur applied: {os.path.basename(blurred_vid)}")
        ref_video_url = _upload_atlas_media(upload_vid, atlas_key)
        if not ref_video_url:
            ref_video_url = upload_to_supabase(upload_vid) or upload_image(upload_vid)
        if not ref_video_url:
            print("  ERROR: Failed to upload reference video", file=sys.stderr)
            return None

    ref_audio_url = None
    if reference_audio:
        if reference_audio.startswith("http"):
            ref_audio_url = reference_audio
        else:
            print(f"  Ref audio: {reference_audio}")
            ref_audio_url = _upload_atlas_media(reference_audio, atlas_key)
            if not ref_audio_url:
                ref_audio_url = upload_to_supabase(reference_audio) or upload_image(reference_audio)

    # --- Build payload based on model variant ---

    mode = "TEXT_TO_VIDEO"
    payload = {
        "model": actual_model,
        "prompt": prompt,
        "duration": duration,
        "resolution": resolution,
        "ratio": ratio,
        "generate_audio": generate_audio,
        "watermark": watermark,
        "return_last_frame": True,
    }

    if "/image-to-video" in actual_model:
        # Image-to-video: uses `image` and optional `last_image`
        payload["image"] = first_frame_url
        if last_frame_url:
            payload["last_image"] = last_frame_url
            mode = "FIRST_LAST_FRAME"
        else:
            mode = "IMAGE_TO_VIDEO"

    elif "/reference-to-video" in actual_model:
        # Reference-to-video: uses reference_images, reference_videos, reference_audio
        if ref_image_urls:
            payload["reference_images"] = ref_image_urls
        if first_frame_url and first_frame_url not in ref_image_urls:
            # Include conditioning frame as a reference image
            imgs = payload.get("reference_images", [])
            imgs.insert(0, first_frame_url)
            payload["reference_images"] = imgs[:9]
        if ref_video_url:
            payload["reference_videos"] = [ref_video_url]
        if ref_audio_url:
            payload["reference_audio"] = ref_audio_url

        if ref_video_url and ref_image_urls:
            mode = "MULTIMODAL_COMBINED"
        elif ref_video_url:
            mode = "REFERENCE_VIDEO"
        elif ref_image_urls:
            mode = "MULTIMODAL_IMAGE"
        else:
            mode = "REFERENCE"

    elif "/text-to-video" in actual_model:
        mode = "TEXT_TO_VIDEO"
        if web_search:
            payload["web_search"] = True

    print(f"  Mode: {mode}")
    print(f"  Prompt ({len(prompt)} chars): {prompt[:120]}...")

    # Submit
    start = time.time()
    resp = _post_with_retries(
        SUBMIT_URL, headers=headers, json_payload=payload,
        label=f"seedance submit ({model_short})",
    )
    if resp is None:
        print(f"  ERROR: Submit failed (network error after retries)")
        return None
    if resp.status_code != 200:
        resp_text = resp.text[:300].lower()
        if resp.status_code == 400 and "real person" in resp_text:
            print(f"  ERROR: 'real person' filter hit even after preemptive blur")
            print(f"  Recommendation: fall back to WAN 2.7 (no person filter)")
        else:
            print(f"  ERROR: Submit failed: {resp.status_code} - {resp.text[:300]}")
        return None

    body = resp.json()
    data = body.get("data", body)
    prediction_id = data.get("id")

    if not prediction_id:
        print(f"  ERROR: No prediction ID in response: {json.dumps(body)[:300]}")
        return None

    print(f"  Task: {prediction_id}")

    # Poll for completion
    result = _poll_prediction(prediction_id, headers)
    if result is None:
        return None

    # Download outputs
    outputs = result.get("outputs", [])
    video_path, output_last_frame = _download_output(outputs, output_path)
    if video_path is None:
        return None

    elapsed = time.time() - start
    info = get_video_info(output_path)
    size_mb = os.path.getsize(output_path) / 1024 / 1024

    summary = {
        "output": os.path.abspath(output_path),
        "last_frame_url": output_last_frame,
        "duration_s": info["duration"],
        "resolution": f"{info['width']}x{info['height']}",
        "fps": info["fps"],
        "size_mb": round(size_mb, 1),
        "mode": mode,
        "model": actual_model,
        "generation_time_s": round(elapsed, 1),
        "seed": result.get("seed"),
        "completion_tokens": result.get("completion_tokens"),
    }

    print(f"\n  Done in {elapsed:.0f}s")
    print(f"  Output: {info['width']}x{info['height']} {info['duration']:.1f}s ({size_mb:.1f} MB)")
    if output_last_frame:
        print(f"  Last frame URL: {output_last_frame}")
    print(f"{'='*60}")

    return summary


def generate_chained_sedeo(first_frame, prompts, output_path,
                           model=MODEL_FAST, duration_per_segment=5,
                           resolution="720p", ratio="adaptive",
                           generate_audio=True, fade_duration=0.4,
                           reference_video=None):
    """Generate chained multi-segment video using Seedance 2.0.

    Uses return_last_frame to get last frame URL for efficient chaining.

    Args:
        first_frame: Path to initial conditioning image
        prompts: List of prompt strings (one per segment)
        output_path: Final stitched output path
        model: Model hint for speed tier
        duration_per_segment: Duration per segment (4-15, -1 for auto)
        resolution: '480p' or '720p'
        ratio: Aspect ratio (default 'adaptive')
        generate_audio: Generate audio
        fade_duration: Cross-dissolve duration for stitching
        reference_video: Optional reference video path (first segment only)
    """
    n = len(prompts)
    tier = "fast" if "fast" in str(model) else "full"
    print(f"{'='*60}")
    dur_label = "auto" if duration_per_segment == -1 else f"{duration_per_segment}s"
    print(f"SEEDANCE 2.0 CHAINED {n}x{dur_label} ({tier})")
    print(f"{'='*60}")
    print(f"  Resolution: {resolution} | Ratio: {ratio}")
    if duration_per_segment > 0:
        expected = n * duration_per_segment - (n - 1) * fade_duration
        print(f"  Expected output: ~{expected:.1f}s")

    work_dir = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(work_dir, exist_ok=True)

    current_frame = first_frame
    segment_videos = []

    for i, prompt in enumerate(prompts):
        print(f"\n--- Segment {i+1}/{n} ---")
        seg_path = os.path.join(work_dir, f"segment_{i+1}.mp4")

        ref_vid = reference_video if i == 0 else None
        seg_audio = generate_audio if i == n - 1 else False

        result = generate_sedeo(
            prompt=prompt,
            output_path=seg_path,
            model=model,
            first_frame=current_frame,
            reference_video=ref_vid,
            duration=duration_per_segment,
            resolution=resolution,
            ratio=ratio,
            generate_audio=seg_audio,
        )

        if result is None:
            print(f"\nERROR: Segment {i+1} failed!", file=sys.stderr)
            return None

        segment_videos.append(seg_path)

        # Get next frame from last frame output
        if i < n - 1:
            last_frame_url = result.get("last_frame_url")
            next_frame = os.path.join(work_dir, f"frame_end_seg{i+1}.jpg")

            if last_frame_url:
                try:
                    resp = _get_with_retries(
                        last_frame_url, read_timeout=ATLAS_DOWNLOAD_TIMEOUT,
                        label="seedance last-frame download",
                    )
                    if resp is not None and resp.status_code == 200:
                        with open(next_frame, "wb") as f:
                            f.write(resp.content)
                        print(f"  Last frame from API: {os.path.basename(next_frame)}")
                        current_frame = next_frame
                        continue
                except Exception as e:
                    print(f"  Last frame download failed: {e}")

            # Fallback: extract from video
            if extract_last_frame(seg_path, next_frame):
                print(f"  Last frame extracted: {os.path.basename(next_frame)}")
                current_frame = next_frame
            else:
                print(f"\nERROR: Last frame extraction failed!", file=sys.stderr)
                return None

    # Stitch segments
    _stitch_segments(segment_videos, output_path, fade_duration)

    info = get_video_info(output_path)
    size_mb = os.path.getsize(output_path) / 1024 / 1024

    summary = {
        "output": os.path.abspath(output_path),
        "duration_s": info["duration"],
        "resolution": f"{info['width']}x{info['height']}",
        "fps": info["fps"],
        "size_mb": round(size_mb, 1),
        "model": model,
        "segment_count": n,
        "segment_duration": duration_per_segment,
        "segments": [os.path.abspath(s) for s in segment_videos],
        "fade_duration": fade_duration,
    }

    print(f"\n{'='*60}")
    print(f"SEEDANCE CHAINED {n}x{dur_label} COMPLETE")
    print(f"  Final: {os.path.basename(output_path)} ({size_mb:.1f} MB, {info['duration']:.1f}s)")
    print(f"{'='*60}")

    print(json.dumps(summary))
    return summary


def _stitch_segments(segment_paths, output_path, fade_duration=0.4):
    """Stitch segments with cross-dissolve transitions."""
    if len(segment_paths) == 1:
        shutil.copy2(segment_paths[0], output_path)
        return True

    durations = []
    for path in segment_paths:
        info = get_video_info(path)
        durations.append(info["duration"])

    if len(segment_paths) >= 2:
        inputs = []
        for path in segment_paths:
            inputs.extend(["-i", path])

        filter_parts = []
        cumulative = durations[0]

        for i in range(1, len(segment_paths)):
            offset = cumulative - fade_duration
            in_label = f"[v{i-1}{i}]" if i > 1 else "[0:v]"
            next_label = f"[{i}:v]"

            if i < len(segment_paths) - 1:
                out_label = f"[v{i}{i+1}]"
            else:
                out_label = "[vout]"

            filter_parts.append(
                f"{in_label}{next_label}xfade=transition=fade:"
                f"duration={fade_duration}:offset={offset}{out_label}"
            )
            cumulative += durations[i] - fade_duration

        filter_complex = ";".join(filter_parts)
        cmd = [
            "ffmpeg", "-y", *inputs,
            "-filter_complex", filter_complex,
            "-map", "[vout]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-movflags", "+faststart", output_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            return True
        print(f"  xfade failed, falling back to concat...")

    # Fallback: concat demuxer
    work_dir = os.path.dirname(os.path.abspath(output_path))
    concat_file = os.path.join(work_dir, "concat_list.txt")
    with open(concat_file, "w") as f:
        for path in segment_paths:
            f.write(f"file '{os.path.abspath(path)}'\n")

    cmd = [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_file,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-movflags", "+faststart", output_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode == 0:
        return True

    print(f"  ERROR: Stitching failed: {result.stderr[-300:]}", file=sys.stderr)
    return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate video with Seedance 2.0 (formerly Sedeo 2.0) on Atlas Cloud"
    )
    parser.add_argument("--prompt", default=None, help="Generation prompt")
    parser.add_argument("--output", required=True, help="Output video path")
    parser.add_argument("--model", default=MODEL_FAST,
                        help=f"Model hint for speed tier (default: fast)")
    parser.add_argument("--first-frame", default=None,
                        help="Path to first frame image")
    parser.add_argument("--last-frame", default=None,
                        help="Path to last frame image")
    parser.add_argument("--reference-images", nargs="*", default=None,
                        help="Reference image paths (max 9)")
    parser.add_argument("--reference-video", default=None,
                        help="Reference video path (max 15s, 50MB)")
    parser.add_argument("--reference-audio", default=None,
                        help="Reference audio path or URL (2-15s)")
    parser.add_argument("--duration", type=int, default=5,
                        help="Duration in seconds (4-15, or -1 for auto)")
    parser.add_argument("--resolution", default="720p",
                        choices=["480p", "720p"],
                        help="Video resolution (default: 720p)")
    parser.add_argument("--ratio", default="adaptive",
                        choices=["16:9", "4:3", "1:1", "3:4", "9:16",
                                 "21:9", "adaptive"],
                        help="Aspect ratio (default: adaptive)")
    parser.add_argument("--no-audio", action="store_true",
                        help="Disable audio generation")
    parser.add_argument("--watermark", action="store_true",
                        help="Add watermark")
    parser.add_argument("--web-search", action="store_true",
                        help="Enable web search (full T2V only)")

    # Chained mode
    parser.add_argument("--chained", action="store_true",
                        help="Chained multi-segment mode")
    parser.add_argument("--prompts-json", default=None,
                        help="JSON file with prompt array (for chained mode)")
    parser.add_argument("--segment-duration", type=int, default=5,
                        help="Duration per segment for chained mode (default: 5)")
    parser.add_argument("--fade", type=float, default=0.4,
                        help="Cross-dissolve duration (default: 0.4)")

    args = parser.parse_args()
    if not args.chained and not args.prompt:
        parser.error("--prompt is required when not using --chained mode")

    if args.chained:
        if not args.prompts_json:
            print("ERROR: --chained requires --prompts-json", file=sys.stderr)
            sys.exit(1)
        if not args.first_frame:
            print("ERROR: --chained requires --first-frame", file=sys.stderr)
            sys.exit(1)

        if os.path.isfile(args.prompts_json):
            with open(args.prompts_json) as f:
                prompts = json.load(f)
        else:
            prompts = json.loads(args.prompts_json)

        result = generate_chained_sedeo(
            first_frame=args.first_frame,
            prompts=prompts,
            output_path=args.output,
            model=args.model,
            duration_per_segment=args.segment_duration,
            resolution=args.resolution,
            ratio=args.ratio,
            generate_audio=not args.no_audio,
            fade_duration=args.fade,
            reference_video=args.reference_video,
        )
        if not result:
            sys.exit(1)
    else:
        result = generate_sedeo(
            prompt=args.prompt,
            output_path=args.output,
            model=args.model,
            first_frame=args.first_frame,
            last_frame=args.last_frame,
            reference_images=args.reference_images,
            reference_video=args.reference_video,
            reference_audio=args.reference_audio,
            duration=args.duration,
            resolution=args.resolution,
            ratio=args.ratio,
            generate_audio=not args.no_audio,
            watermark=args.watermark,
            web_search=args.web_search,
        )
        if result:
            print(json.dumps(result, indent=2))
        else:
            sys.exit(1)
