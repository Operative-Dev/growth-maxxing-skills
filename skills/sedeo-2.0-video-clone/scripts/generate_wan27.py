#!/usr/bin/env python3
"""
Generate video using WAN 2.7 reference-to-video on Atlas Cloud.

WAN 2.7 reference-to-video is a character-driven model that preserves
character identity from reference images/videos. Unlike Sedeo 2.0 it has
NO "real person" content filter, making it the ideal fallback when Sedeo
rejects inputs containing recognizable people.

Key differences from Sedeo 2.0:
  - Endpoint: POST /api/v1/model/generateVideo (not /model/sedeo/tasks)
  - Poll: GET /api/v1/model/prediction/{id} (not /model/sedeo/tasks/{id})
  - Auth: Bearer {key} (NO apikey- prefix)
  - Flat JSON with images/videos arrays (not content array)
  - Resolution: '720P' / '1080P' (uppercase P)
  - Duration: 2-10s per segment (not 4-15s)
  - Supports negative_prompt
  - No web_search tool, no audio generation, no first/last frame roles
  - Output: data.outputs[0] = video URL (no last_frame URL)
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
from utils import (load_keys, upload_image, upload_to_supabase,
                   extract_last_frame, get_video_info,
                   _post_with_retries, _get_with_retries,
                   ATLAS_DOWNLOAD_TIMEOUT, ATLAS_POLL_READ_TIMEOUT)


MODEL = "alibaba/wan-2.7/reference-to-video"
SUBMIT_URL = "https://api.atlascloud.ai/api/v1/model/generateVideo"
POLL_BASE = "https://api.atlascloud.ai/api/v1/model/prediction"

# Wall budget for polling a single generation task (seconds).
WAN27_POLL_BUDGET = float(os.environ.get("WAN27_POLL_BUDGET", "1800"))

DURATION_MIN = 2
DURATION_MAX = 10


def _auth_header(atlas_key: str) -> dict:
    """Build auth header — WAN 2.7 uses the key as-is (with apikey- prefix)."""
    return {"Authorization": f"Bearer {atlas_key}", "Content-Type": "application/json"}


def _poll_prediction(prediction_id: str, headers: dict,
                     timeout: float | None = None) -> dict | None:
    """Poll WAN 2.7 prediction until completion.

    Returns the data dict on success, None on failure/timeout.
    """
    if timeout is None:
        timeout = WAN27_POLL_BUDGET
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
                label="wan27 poll",
            )
            if resp is None:
                consecutive_500s += 1
                if consecutive_500s >= MAX_CONSECUTIVE_500S:
                    print(f"  CIRCUIT BREAKER: {consecutive_500s} consecutive failures, aborting")
                    return None
                time.sleep(5)
                continue
            if resp.status_code == 200:
                consecutive_500s = 0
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
                    print(f"  FAILED: {err}")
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
                          f"{time.time()-start:.0f}s, aborting")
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

    print(f"  TIMEOUT after {timeout:.0f}s")
    return None


def _download_output(outputs: list, output_path: str) -> str | None:
    """Download video from outputs array. Returns video_path or None."""
    if not outputs:
        print("  ERROR: No outputs in response")
        return None

    video_url = outputs[0]
    print(f"  Downloading video...")
    resp = _get_with_retries(
        video_url, read_timeout=ATLAS_DOWNLOAD_TIMEOUT,
        label="wan27 video download",
    )
    if resp is None or resp.status_code != 200:
        sc = "network error" if resp is None else resp.status_code
        print(f"  ERROR: Download failed: {sc}")
        return None

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "wb") as f:
        f.write(resp.content)

    size_mb = len(resp.content) / 1024 / 1024
    print(f"  Saved: {os.path.basename(output_path)} ({size_mb:.1f} MB)")
    return output_path


def _upload_atlas_media(file_path: str, atlas_key: str) -> str | None:
    """Upload a file via Atlas Cloud's uploadMedia endpoint.

    Returns the download URL on success, None on failure.
    Falls back to catbox/supabase upload if Atlas upload fails.
    """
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

    # Fallback: use catbox/supabase
    print(f"  Falling back to standard upload...")
    return upload_to_supabase(file_path) or upload_image(file_path)


def generate_wan27(prompt: str, output_path: str,
                   first_frame: str | None = None,
                   reference_video: str | None = None,
                   duration: int = 5,
                   resolution: str = "720P",
                   ratio: str = "16:9",
                   negative_prompt: str | None = None,
                   seed: int = -1) -> dict | None:
    """Generate video via WAN 2.7 reference-to-video on Atlas Cloud.

    Args:
        prompt: Text prompt for generation (required).
        output_path: Where to save the generated video.
        first_frame: Path to conditioning/reference image (local file).
        reference_video: Path to reference video (local file, max 30s/100MB).
        duration: Duration in seconds (2-10, default 5).
        resolution: '720P' or '1080P'.
        ratio: '16:9', '9:16', '1:1', '4:3', '3:4'.
        negative_prompt: Text describing elements to exclude.
        seed: Random seed (-1 for random).

    Returns:
        dict with output path, duration, resolution, etc. None on failure.
    """
    keys = load_keys()
    atlas_key = keys["ATLAS_API_KEY"]
    headers = _auth_header(atlas_key)

    # Clamp duration
    duration = max(DURATION_MIN, min(DURATION_MAX, duration))

    # Normalize resolution to uppercase P
    resolution = resolution.upper()
    if resolution == "720P":
        pass
    elif resolution in ("1080P", "1080p"):
        resolution = "1080P"
    else:
        resolution = "720P"

    print(f"{'='*60}")
    print(f"WAN 2.7 REFERENCE-TO-VIDEO")
    print(f"{'='*60}")
    print(f"  Duration: {duration}s | Resolution: {resolution} | Ratio: {ratio}")

    # Upload reference image
    images = []
    if first_frame:
        print(f"  Reference image: {first_frame}")
        img_url = _upload_atlas_media(first_frame, atlas_key)
        if not img_url:
            img_url = upload_image(first_frame)
        if not img_url:
            print("  ERROR: Failed to upload reference image", file=sys.stderr)
            return None
        images.append(img_url)

    # Upload reference video
    videos = []
    if reference_video:
        print(f"  Reference video: {reference_video}")
        vid_url = _upload_atlas_media(reference_video, atlas_key)
        if not vid_url:
            vid_url = upload_to_supabase(reference_video) or upload_image(reference_video)
        if not vid_url:
            print("  ERROR: Failed to upload reference video", file=sys.stderr)
            return None
        videos.append(vid_url)

    mode = "TEXT_TO_VIDEO"
    if images and videos:
        mode = "IMAGE+VIDEO_REFERENCE"
    elif images:
        mode = "IMAGE_REFERENCE"
    elif videos:
        mode = "VIDEO_REFERENCE"
    print(f"  Mode: {mode}")
    print(f"  Prompt ({len(prompt)} chars): {prompt[:120]}...")

    # Build payload
    payload = {
        "model": MODEL,
        "prompt": prompt,
        "duration": duration,
        "resolution": resolution,
        "ratio": ratio,
        "seed": seed,
        "prompt_extend": False,
    }
    if images:
        payload["images"] = images
    if videos:
        payload["videos"] = videos
    if negative_prompt:
        payload["negative_prompt"] = negative_prompt

    # Submit
    start = time.time()
    resp = _post_with_retries(
        SUBMIT_URL, headers=headers, json_payload=payload,
        label="wan27 submit",
    )
    if resp is None:
        print(f"  ERROR: Submit failed (network error after retries)")
        return None
    if resp.status_code != 200:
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

    # Download output
    outputs = result.get("outputs", [])
    video_path = _download_output(outputs, output_path)
    if video_path is None:
        return None

    elapsed = time.time() - start
    info = get_video_info(output_path)
    size_mb = os.path.getsize(output_path) / 1024 / 1024

    summary = {
        "output": os.path.abspath(output_path),
        "duration_s": info["duration"],
        "resolution": f"{info['width']}x{info['height']}",
        "fps": info["fps"],
        "size_mb": round(size_mb, 1),
        "mode": mode,
        "model": MODEL,
        "generation_time_s": round(elapsed, 1),
        "seed": result.get("seed"),
    }

    print(f"\n  Done in {elapsed:.0f}s")
    print(f"  Output: {info['width']}x{info['height']} {info['duration']:.1f}s ({size_mb:.1f} MB)")
    print(f"{'='*60}")

    return summary


def generate_chained_wan27(first_frame: str, prompts: list[str],
                           output_path: str,
                           reference_video: str | None = None,
                           duration_per_segment: int = 5,
                           resolution: str = "720P",
                           ratio: str = "16:9",
                           negative_prompt: str | None = None,
                           fade_duration: float = 0.4) -> dict | None:
    """Generate chained multi-segment video using WAN 2.7.

    Extracts last frame from each segment to use as the reference image
    for the next segment (WAN 2.7 doesn't provide a last_frame URL like
    Sedeo, so we always extract via ffmpeg).

    Args:
        first_frame: Path to initial conditioning/reference image.
        prompts: List of prompt strings (one per segment).
        output_path: Final stitched output path.
        reference_video: Optional reference video (first segment only).
        duration_per_segment: Duration per segment (2-10s).
        resolution: '720P' or '1080P'.
        ratio: Aspect ratio.
        negative_prompt: Optional negative prompt (applied to all segments).
        fade_duration: Cross-dissolve duration for stitching.
    """
    n = len(prompts)
    duration_per_segment = max(DURATION_MIN, min(DURATION_MAX, duration_per_segment))

    print(f"{'='*60}")
    print(f"WAN 2.7 CHAINED {n}x{duration_per_segment}s")
    print(f"{'='*60}")
    print(f"  Resolution: {resolution} | Ratio: {ratio}")
    expected = n * duration_per_segment - (n - 1) * fade_duration
    print(f"  Expected output: ~{expected:.1f}s")

    work_dir = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(work_dir, exist_ok=True)

    current_frame = first_frame
    segment_videos = []

    for i, prompt in enumerate(prompts):
        print(f"\n--- Segment {i+1}/{n} ---")
        seg_path = os.path.join(work_dir, f"wan27_segment_{i+1}.mp4")

        ref_vid = reference_video if i == 0 else None

        result = generate_wan27(
            prompt=prompt,
            output_path=seg_path,
            first_frame=current_frame,
            reference_video=ref_vid,
            duration=duration_per_segment,
            resolution=resolution,
            ratio=ratio,
            negative_prompt=negative_prompt,
        )

        if result is None:
            print(f"\nERROR: Segment {i+1} failed!", file=sys.stderr)
            return None

        segment_videos.append(seg_path)

        # Extract last frame for next segment
        if i < n - 1:
            next_frame = os.path.join(work_dir, f"wan27_frame_end_seg{i+1}.jpg")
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
        "model": MODEL,
        "segment_count": n,
        "segment_duration": duration_per_segment,
        "segments": [os.path.abspath(s) for s in segment_videos],
        "fade_duration": fade_duration,
    }

    print(f"\n{'='*60}")
    print(f"WAN 2.7 CHAINED {n}x{duration_per_segment}s COMPLETE")
    print(f"  Final: {os.path.basename(output_path)} ({size_mb:.1f} MB, {info['duration']:.1f}s)")
    print(f"{'='*60}")

    print(json.dumps(summary))
    return summary


def _stitch_segments(segment_paths: list[str], output_path: str,
                     fade_duration: float = 0.4) -> bool:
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
    concat_file = os.path.join(work_dir, "wan27_concat_list.txt")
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
        description="Generate video with WAN 2.7 reference-to-video on Atlas Cloud"
    )
    parser.add_argument("--prompt", default=None, help="Generation prompt")
    parser.add_argument("--output", required=True, help="Output video path")
    parser.add_argument("--first-frame", default=None,
                        help="Path to reference/conditioning image")
    parser.add_argument("--reference-video", default=None,
                        help="Reference video path (max 30s, 100MB)")
    parser.add_argument("--duration", type=int, default=5,
                        help="Duration in seconds (2-10, default 5)")
    parser.add_argument("--resolution", default="720P",
                        choices=["720P", "1080P", "720p", "1080p"],
                        help="Video resolution (default: 720P)")
    parser.add_argument("--ratio", default="16:9",
                        choices=["16:9", "9:16", "1:1", "4:3", "3:4"],
                        help="Aspect ratio (default: 16:9)")
    parser.add_argument("--negative-prompt", default=None,
                        help="Negative prompt")
    parser.add_argument("--seed", type=int, default=-1,
                        help="Random seed (-1 for random)")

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

        result = generate_chained_wan27(
            first_frame=args.first_frame,
            prompts=prompts,
            output_path=args.output,
            reference_video=args.reference_video,
            duration_per_segment=args.segment_duration,
            resolution=args.resolution,
            ratio=args.ratio,
            negative_prompt=args.negative_prompt,
            fade_duration=args.fade,
        )
        if not result:
            sys.exit(1)
    else:
        result = generate_wan27(
            prompt=args.prompt,
            output_path=args.output,
            first_frame=args.first_frame,
            reference_video=args.reference_video,
            duration=args.duration,
            resolution=args.resolution,
            ratio=args.ratio,
            negative_prompt=args.negative_prompt,
            seed=args.seed,
        )
        if result:
            print(json.dumps(result, indent=2))
        else:
            sys.exit(1)
