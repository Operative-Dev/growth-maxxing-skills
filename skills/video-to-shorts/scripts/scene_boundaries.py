#!/usr/bin/env python3
"""Detect scene boundaries on a video and emit scenes.json.

Prefers PySceneDetect (ContentDetector, adaptive threshold); falls back to
ffmpeg's `scdet` / `select='gt(scene,THRESH)'` filter if PySceneDetect isn't
installed.

Output format:
  {
    "video": "<path>",
    "duration": 92.5,
    "method": "pyscenedetect" | "ffmpeg",
    "boundaries": [0.0, 3.21, 7.88, ...]   # seconds, always starts at 0 and ends at duration
  }
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def _ffprobe_duration(video: Path) -> float:
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(video),
            ],
            stderr=subprocess.STDOUT,
        )
        return float(out.decode().strip())
    except Exception:
        return 0.0


def detect_with_pyscenedetect(video: Path, threshold: float) -> list[float] | None:
    """Return scene boundary timestamps in seconds, or None if unavailable."""
    try:
        from scenedetect import SceneManager, open_video  # type: ignore
        from scenedetect.detectors import ContentDetector  # type: ignore
    except ImportError:
        return None

    try:
        video_obj = open_video(str(video))
        sm = SceneManager()
        sm.add_detector(ContentDetector(threshold=threshold))
        sm.detect_scenes(video=video_obj, show_progress=False)
        scenes = sm.get_scene_list()
    except Exception as e:
        print(f"[scene_boundaries] pyscenedetect failed: {e}", file=sys.stderr)
        return None

    if not scenes:
        return []
    boundaries: list[float] = []
    for start, end in scenes:
        boundaries.append(float(start.get_seconds()))
    # Append final end so downstream code can pair boundaries.
    boundaries.append(float(scenes[-1][1].get_seconds()))
    return boundaries


def detect_with_ffmpeg(video: Path, threshold: float) -> list[float]:
    """Fallback: use ffmpeg scdet filter to emit scene change timestamps."""
    # Threshold from PySceneDetect scale (0-100) to ffmpeg scdet scale (0-100).
    scdet_threshold = max(5.0, min(100.0, threshold / 2.0))
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats",
        "-i", str(video),
        "-vf", f"scdet=threshold={scdet_threshold}",
        "-f", "null", "-",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except FileNotFoundError:
        print("[scene_boundaries] ffmpeg not on PATH", file=sys.stderr)
        return []

    boundaries: list[float] = [0.0]
    for line in proc.stderr.splitlines():
        # scdet emits lines like: "[scdet @ 0xfoo] lavfi.scd.time: 3.234"
        if "lavfi.scd.time" in line:
            try:
                ts = float(line.split("lavfi.scd.time:")[1].strip().split()[0])
                if ts > boundaries[-1] + 0.25:
                    boundaries.append(ts)
            except (ValueError, IndexError):
                pass
    return boundaries


def main() -> int:
    ap = argparse.ArgumentParser(description="Detect scene boundaries.")
    ap.add_argument("--video", required=True)
    ap.add_argument("--output", required=True, help="Path to scenes.json")
    ap.add_argument(
        "--threshold",
        type=float,
        default=27.0,
        help="PySceneDetect content threshold (default: 27.0, lower = more sensitive)",
    )
    args = ap.parse_args()

    video = Path(args.video)
    if not video.exists():
        print(f"[scene_boundaries] video not found: {video}", file=sys.stderr)
        return 1

    duration = _ffprobe_duration(video)
    method = "pyscenedetect"
    boundaries = detect_with_pyscenedetect(video, args.threshold)
    if boundaries is None:
        print("[scene_boundaries] pyscenedetect unavailable, falling back to ffmpeg scdet")
        method = "ffmpeg"
        boundaries = detect_with_ffmpeg(video, args.threshold)

    if not boundaries:
        boundaries = [0.0]
    if boundaries[0] > 0.1:
        boundaries.insert(0, 0.0)
    if duration > 0 and (not boundaries or abs(boundaries[-1] - duration) > 0.5):
        boundaries.append(duration)

    # Deduplicate while preserving order
    seen: set[float] = set()
    clean: list[float] = []
    for b in boundaries:
        key = round(b, 3)
        if key not in seen:
            seen.add(key)
            clean.append(round(b, 3))

    out = {
        "video": str(video),
        "duration": round(duration, 3),
        "method": method,
        "threshold": args.threshold,
        "boundaries": clean,
        "count": max(0, len(clean) - 1),
    }
    Path(args.output).write_text(json.dumps(out, indent=2))
    print(f"[scene_boundaries] method={method} scenes={out['count']} boundaries={len(clean)}")
    print(f"[scene_boundaries] wrote {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
