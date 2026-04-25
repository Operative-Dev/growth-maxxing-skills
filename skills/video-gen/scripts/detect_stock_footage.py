#!/usr/bin/env python3
"""
Detect stock/b-roll footage in a reference video using Kimi K2.5 video analysis.

Sends the video to Kimi K2.5 which semantically identifies where creator content
ends and stock footage / b-roll begins. Much more accurate than FFmpeg scene
detection because it understands content meaning, not just pixel changes.

Outputs:
  - stock_clip_01.mp4, stock_clip_02.mp4, ... — extracted stock clips
  - stock_frame_01.jpg, stock_frame_02.jpg, ... — representative frames
  - stock_manifest.json — metadata for downstream pipeline
"""

import argparse
import base64
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import detect_scene_changes, extract_clip, extract_frame, get_video_info


KIMI_STOCK_PROMPT = """Analyze this video carefully for two purposes:

PURPOSE 1: STOCK FOOTAGE DETECTION
Identify the exact second where the original creator/person content ends and any stock footage, b-roll, cinematic cutaway, or non-creator footage begins.

Rules:
- "Creator content" = footage of a real person performing actions (sitting, typing, talking, walking, gesturing, etc.)
- "Stock footage" = cinematic/professional footage that was NOT filmed by the creator (sci-fi scenes, nature shots, abstract visuals, product shots, screen recordings, futuristic scenes, etc.)
- If the entire video is one continuous scene with the same person, there is NO stock footage
- Be precise to the nearest 0.5 seconds

PURPOSE 2: GENERATION PLAN
Based on the creator content duration, recommend a generation strategy:
- If creator content is <= 15 seconds with NO major camera angle changes or outfit changes, recommend "single" mode (one continuous generation, better identity consistency)
- If creator content has distinct scenes/angles/outfit changes, OR is > 15 seconds, recommend "chained" mode with segment_count and a brief description of what each segment should show
- For chained mode, each segment should be 5 seconds. Calculate segment_count = ceil(creator_duration / 5), max 3 segments

Return ONLY valid JSON, no other text:
{"creator_end_timestamp": <seconds>, "total_duration": <seconds>, "has_stock_footage": <bool>, "stock_segments": [{"start": <s>, "end": <s>, "description": "<what it shows>"}], "generation_plan": {"mode": "<single|chained>", "duration": <seconds for single mode, 5 for chained>, "segment_count": <number>, "segments": [{"description": "<what this segment shows>"}]}, "reasoning": "<1 sentence>"}"""


def _load_alibaba_config():
    """Load Alibaba Coding API credentials from env or .env.local."""
    api_key = os.environ.get("ALIBABA_CODING_API_KEY")
    base_url = os.environ.get("ALIBABA_CODING_BASE_URL")

    if not api_key or not base_url:
        search_dir = os.getcwd()
        for _ in range(5):
            env_file = os.path.join(search_dir, ".env.local")
            if os.path.exists(env_file):
                with open(env_file) as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("ALIBABA_CODING_API_KEY=") and not api_key:
                            api_key = line.split("=", 1)[1].strip().strip('"').strip("'")
                        elif line.startswith("ALIBABA_CODING_BASE_URL=") and not base_url:
                            base_url = line.split("=", 1)[1].strip().strip('"').strip("'")
            parent = os.path.dirname(search_dir)
            if parent == search_dir:
                break
            search_dir = parent

    if not api_key:
        return None, None

    if not base_url:
        base_url = "https://coding-intl.dashscope.aliyuncs.com/apps/anthropic"

    return api_key, base_url


def _derive_openai_url(anthropic_url):
    """Derive OpenAI-compatible URL from Anthropic-compatible URL."""
    if "/apps/anthropic" in anthropic_url:
        return anthropic_url.replace("/apps/anthropic", "/v1")
    return anthropic_url


def _upload_to_catbox(file_path, timeout=60):
    """Upload a file to catbox.moe CDN and return the URL.
    Returns None if upload fails (caller should fall back to base64)."""
    import requests as _req
    try:
        fname = os.path.basename(file_path)
        print(f"  Uploading {fname} to CDN (catbox)...")
        with open(file_path, "rb") as f:
            resp = _req.post(
                "https://litterbox.catbox.moe/resources/internals/api.php",
                files={"fileToUpload": (fname, f)},
                data={"reqtype": "fileupload", "time": "24h"},
                timeout=timeout,
            )
        if resp.status_code == 200 and resp.text.startswith("http"):
            return resp.text.strip()
        return None
    except Exception as e:
        print(f"  CDN upload failed: {e}")
        return None


def _detect_with_kimi(video_path, info):
    """Send video to Kimi K2.5 for semantic stock footage detection.

    Returns parsed JSON response from Kimi, or None on failure.
    """
    import requests

    api_key, base_url = _load_alibaba_config()
    if not api_key:
        print("  WARNING: ALIBABA_CODING_API_KEY not found, cannot use Kimi", file=sys.stderr)
        return None

    openai_url = _derive_openai_url(base_url)

    file_size_mb = os.path.getsize(video_path) / 1024 / 1024
    print(f"  Sending to Kimi K2.5 for stock detection ({file_size_mb:.1f} MB)...")

    ext = os.path.splitext(video_path)[1].lstrip(".")
    if ext == "":
        ext = "mp4"

    # Upload to catbox CDN first to avoid slow base64 upload to Alibaba
    video_url = _upload_to_catbox(video_path)
    if video_url:
        print(f"  Using CDN URL: {video_url}")
        video_content = {"type": "video_url", "video_url": {"url": video_url}}
    else:
        # Fallback to base64 inline
        print(f"  CDN upload failed, falling back to base64...")
        with open(video_path, "rb") as f:
            video_data = f.read()
        video_b64 = base64.b64encode(video_data).decode("utf-8")
        print(f"  Encoded: {len(video_b64) // 1024} KB base64")
        video_content = {"type": "video_url", "video_url": {"url": f"data:video/{ext};base64,{video_b64}"}}

    endpoint = f"{openai_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": "claude-code",
    }

    payload = {
        "model": "kimi-k2.5",
        "messages": [
            {
                "role": "user",
                "content": [
                    video_content,
                    {
                        "type": "text",
                        "text": KIMI_STOCK_PROMPT
                    }
                ]
            }
        ],
        "max_tokens": 1024,
        "temperature": 0.1,
    }

    start = time.time()
    try:
        response = requests.post(endpoint, headers=headers, json=payload, timeout=180)
    except requests.exceptions.Timeout:
        print("  WARNING: Kimi request timed out after 3 minutes", file=sys.stderr)
        return None
    except requests.exceptions.ConnectionError as e:
        print(f"  WARNING: Kimi connection failed: {e}", file=sys.stderr)
        return None

    elapsed = time.time() - start
    print(f"  Kimi responded in {elapsed:.0f}s (status: {response.status_code})")

    if response.status_code != 200:
        print(f"  WARNING: Kimi API returned {response.status_code}: {response.text[:300]}",
              file=sys.stderr)
        return None

    result = response.json()
    content = result.get("choices", [{}])[0].get("message", {}).get("content", "")

    if not content:
        print(f"  WARNING: Empty response from Kimi", file=sys.stderr)
        return None

    # Parse JSON from response (Kimi may wrap it in markdown code fences)
    json_str = content.strip()
    # Strip markdown code fences if present
    if json_str.startswith("```"):
        json_str = re.sub(r'^```(?:json)?\s*', '', json_str)
        json_str = re.sub(r'\s*```$', '', json_str)

    try:
        kimi_data = json.loads(json_str)
    except json.JSONDecodeError:
        # Try to extract JSON from the response
        match = re.search(r'\{[^{}]*"creator_end_timestamp"[^{}]*\}', content, re.DOTALL)
        if match:
            try:
                kimi_data = json.loads(match.group())
            except json.JSONDecodeError:
                print(f"  WARNING: Could not parse Kimi response as JSON: {content[:300]}",
                      file=sys.stderr)
                return None
        else:
            print(f"  WARNING: No JSON found in Kimi response: {content[:300]}",
                  file=sys.stderr)
            return None

    print(f"  Kimi analysis: creator_end={kimi_data.get('creator_end_timestamp')}s, "
          f"has_stock={kimi_data.get('has_stock_footage')}")
    if kimi_data.get("reasoning"):
        print(f"  Reasoning: {kimi_data['reasoning']}")

    return kimi_data


def _detect_with_ffmpeg(video_path, info, threshold=30.0):
    """Fallback: detect stock footage using FFmpeg scene detection.

    Returns a dict in the same format as Kimi's response.
    """
    print(f"  Using FFmpeg scene detection (threshold={threshold})...")
    scenes = detect_scene_changes(video_path, threshold)
    print(f"  Found {len(scenes)} scene change(s)")

    for i, sc in enumerate(scenes):
        print(f"    [{i+1}] t={sc['timestamp']:.3f}s  score={sc['score']:.3f}")

    total_duration = info["duration"]

    if not scenes:
        return {
            "creator_end_timestamp": total_duration,
            "total_duration": total_duration,
            "has_stock_footage": False,
            "stock_segments": [],
            "reasoning": "No scene changes detected — entire video is creator content",
        }

    creator_end = scenes[0]["timestamp"]
    stock_segments = []
    boundaries = [sc["timestamp"] for sc in scenes]
    boundaries.append(total_duration)

    for i in range(len(boundaries) - 1):
        start = boundaries[i]
        end = boundaries[i + 1]
        if end - start >= 0.3:
            stock_segments.append({
                "start": round(start, 3),
                "end": round(end, 3),
                "description": f"Scene change segment {i+1}",
            })

    return {
        "creator_end_timestamp": creator_end,
        "total_duration": total_duration,
        "has_stock_footage": len(stock_segments) > 0,
        "stock_segments": stock_segments,
        "reasoning": f"FFmpeg scene detection found first cut at {creator_end:.2f}s",
    }


def detect_stock_footage(video_path, output_dir, threshold=30.0, min_duration=0.3,
                         skip_kimi=False):
    """Analyze video for stock footage segments after creator content ends.

    Uses Kimi K2.5 for semantic detection (primary), falls back to FFmpeg scene
    detection if Kimi is unavailable or --skip-kimi is set.

    Args:
        video_path: Path to reference video
        output_dir: Directory to write stock clips and manifest
        threshold: FFmpeg scene change sensitivity (0-100, for fallback only)
        min_duration: Minimum clip duration in seconds to keep
        skip_kimi: If True, skip Kimi and use FFmpeg scene detection

    Returns:
        dict: The stock manifest
    """
    os.makedirs(output_dir, exist_ok=True)

    info = get_video_info(video_path)
    total_duration = info["duration"]

    print(f"{'='*60}")
    print(f"STOCK FOOTAGE DETECTION")
    print(f"{'='*60}")
    print(f"  Video: {video_path}")
    print(f"  Duration: {total_duration:.2f}s")
    print(f"  Resolution: {info['width']}x{info['height']}")
    print(f"  Method: {'FFmpeg (--skip-kimi)' if skip_kimi else 'Kimi K2.5 (semantic)'}")
    print(f"  Min clip duration: {min_duration}s")

    # Primary: Kimi K2.5 semantic detection
    kimi_data = None
    detection_method = "ffmpeg"

    if not skip_kimi:
        kimi_data = _detect_with_kimi(video_path, info)
        if kimi_data:
            detection_method = "kimi-k2.5"

    # Fallback: FFmpeg scene detection
    if kimi_data is None:
        if not skip_kimi:
            print(f"\n  Falling back to FFmpeg scene detection...")
        kimi_data = _detect_with_ffmpeg(video_path, info, threshold)
        detection_method = "ffmpeg"

    # Build manifest from detection results
    creator_end = float(kimi_data.get("creator_end_timestamp", total_duration))
    has_stock = kimi_data.get("has_stock_footage", False)
    stock_segments = kimi_data.get("stock_segments", [])

    # Clamp creator_end to valid range
    creator_end = max(0, min(creator_end, total_duration))

    # Extract or compute generation plan
    gen_plan = kimi_data.get("generation_plan", None)
    if gen_plan is None:
        # Compute a default plan based on creator duration
        import math
        if creator_end <= 15:
            gen_plan = {
                "mode": "single",
                "duration": min(int(math.ceil(creator_end / 5.0) * 5), 15),
                "segment_count": 1,
                "segments": [{"description": "Full creator content in a single generation"}],
            }
        else:
            seg_count = min(int(math.ceil(creator_end / 5.0)), 3)
            gen_plan = {
                "mode": "chained",
                "duration": 5,
                "segment_count": seg_count,
                "segments": [{"description": f"Segment {i+1}"} for i in range(seg_count)],
            }

    manifest = {
        "video_path": os.path.abspath(video_path),
        "duration": total_duration,
        "resolution": f"{info['width']}x{info['height']}",
        "detection_method": detection_method,
        "creator_end": creator_end,
        "has_stock_footage": has_stock,
        "kimi_reasoning": kimi_data.get("reasoning", ""),
        "generation_plan": gen_plan,
        "stock_clips": [],
    }

    if not has_stock or not stock_segments:
        print(f"\n  No stock footage detected — entire video is creator content.")
        _write_manifest(manifest, output_dir)
        return manifest

    print(f"\n  Creator content: 0.00s - {creator_end:.2f}s")

    # Extract stock clips based on Kimi's segment boundaries
    stock_clips = []
    for i, seg in enumerate(stock_segments):
        start = float(seg.get("start", 0))
        end = float(seg.get("end", total_duration))
        clip_duration = end - start

        if clip_duration < min_duration:
            print(f"  Skipping short clip {start:.2f}-{end:.2f}s ({clip_duration:.2f}s < {min_duration}s)")
            continue

        idx = len(stock_clips) + 1
        clip_path = os.path.join(output_dir, f"stock_clip_{idx:02d}.mp4")
        frame_path = os.path.join(output_dir, f"stock_frame_{idx:02d}.jpg")

        desc = seg.get("description", f"stock segment {idx}")
        print(f"\n  Extracting stock clip {idx}: {start:.2f}s - {end:.2f}s ({clip_duration:.2f}s)")
        print(f"    Description: {desc}")

        clip_ok = extract_clip(video_path, start, end, clip_path)
        mid_time = start + clip_duration / 2
        frame_ok = extract_frame(video_path, mid_time, frame_path)

        clip_entry = {
            "index": idx,
            "start": round(start, 3),
            "end": round(end, 3),
            "duration": round(clip_duration, 3),
            "description": desc,
        }
        if clip_ok:
            clip_entry["clip_path"] = os.path.abspath(clip_path)
            size_kb = os.path.getsize(clip_path) / 1024
            print(f"    Clip: {os.path.basename(clip_path)} ({size_kb:.0f} KB)")
        else:
            clip_entry["clip_path"] = None
            print(f"    WARNING: Clip extraction failed")

        if frame_ok:
            clip_entry["frame_path"] = os.path.abspath(frame_path)
        else:
            clip_entry["frame_path"] = None

        stock_clips.append(clip_entry)

    manifest["stock_clips"] = stock_clips
    manifest["has_stock_footage"] = len(stock_clips) > 0

    _write_manifest(manifest, output_dir)

    # Summary
    print(f"\n{'='*60}")
    print(f"STOCK FOOTAGE DETECTION COMPLETE ({detection_method})")
    print(f"  Creator content: 0.00s - {creator_end:.2f}s ({creator_end:.1f}s)")
    if stock_clips:
        stock_total = sum(c["duration"] for c in stock_clips)
        print(f"  Stock clips: {len(stock_clips)} ({stock_total:.1f}s total)")
        for c in stock_clips:
            print(f"    clip {c['index']:02d}: {c['start']:.2f}s - {c['end']:.2f}s ({c['duration']:.1f}s) — {c.get('description', '')}")
    else:
        print(f"  Stock clips: none")
    print(f"  Generation plan: {gen_plan['mode']} ({gen_plan['segment_count']} segment(s), {gen_plan['duration']}s each)")
    if gen_plan.get("segments"):
        for i, seg in enumerate(gen_plan["segments"]):
            print(f"    seg {i+1}: {seg.get('description', '')}")
    print(f"{'='*60}")

    return manifest


def _write_manifest(manifest, output_dir):
    """Write stock_manifest.json to output_dir."""
    manifest_path = os.path.join(output_dir, "stock_manifest.json")
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)
    print(f"  Manifest: {manifest_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Detect and extract stock footage from a reference video using Kimi K2.5"
    )
    parser.add_argument("video_path", help="Path to the reference video")
    parser.add_argument("output_dir", help="Directory to save stock clips and manifest")
    parser.add_argument("--threshold", type=float, default=30.0,
                        help="FFmpeg scene change threshold 0-100 (fallback only, default: 30.0)")
    parser.add_argument("--min-duration", type=float, default=0.3,
                        help="Minimum stock clip duration in seconds (default: 0.3)")
    parser.add_argument("--skip-kimi", action="store_true",
                        help="Skip Kimi K2.5 and use FFmpeg scene detection instead")
    args = parser.parse_args()

    if not os.path.exists(args.video_path):
        print(f"ERROR: Video not found: {args.video_path}", file=sys.stderr)
        sys.exit(1)

    manifest = detect_stock_footage(args.video_path, args.output_dir,
                                     args.threshold, args.min_duration,
                                     skip_kimi=args.skip_kimi)
    print(json.dumps(manifest, indent=2))
