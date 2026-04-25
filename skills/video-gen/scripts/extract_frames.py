#!/usr/bin/env python3
"""
Extract key frames from a reference video for analysis.
Outputs frames at 0%, 15%, 30%, 50%, 70%, 85%, 100% of duration,
plus a high-quality first frame for use as the conditioning image.
"""

import argparse
import json
import os
import sys

# Add parent scripts dir to path for utils import
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import get_video_info, extract_frame


PERCENTAGES = [0.0, 0.15, 0.30, 0.50, 0.70, 0.85, 1.0]


def extract_frames(video_path, output_dir, count=7):
    """Extract key frames from video at evenly distributed points."""
    os.makedirs(output_dir, exist_ok=True)

    info = get_video_info(video_path)
    duration = info["duration"]

    if duration <= 0:
        print(f"ERROR: Could not determine video duration for {video_path}", file=sys.stderr)
        sys.exit(1)

    print(f"Video: {video_path}")
    print(f"  Duration: {duration:.2f}s | {info['width']}x{info['height']} | {info['fps']}fps")

    # Calculate timestamps based on percentages
    if count == 7:
        percentages = PERCENTAGES
    else:
        percentages = [i / (count - 1) for i in range(count)]

    manifest = {
        "source_video": os.path.abspath(video_path),
        "duration": duration,
        "resolution": f"{info['width']}x{info['height']}",
        "fps": info["fps"],
        "frames": [],
    }

    # Extract analysis frames
    for i, pct in enumerate(percentages):
        timestamp = min(pct * duration, duration - 0.05) if pct == 1.0 else pct * duration
        frame_path = os.path.join(output_dir, f"frame_{i:02d}_{pct:.0%}.jpg".replace("%", "pct"))

        if extract_frame(video_path, timestamp, frame_path):
            size_kb = os.path.getsize(frame_path) // 1024
            print(f"  Frame {i}: {pct:.0%} ({timestamp:.2f}s) -> {os.path.basename(frame_path)} ({size_kb} KB)")
            manifest["frames"].append({
                "index": i,
                "percentage": pct,
                "timestamp": round(timestamp, 3),
                "path": os.path.abspath(frame_path),
                "filename": os.path.basename(frame_path),
            })
        else:
            print(f"  WARNING: Failed to extract frame at {pct:.0%}")

    # Extract first frame at highest quality for conditioning
    first_frame_path = os.path.join(output_dir, "first_frame.jpg")
    extract_frame(video_path, 0.0, first_frame_path)
    manifest["first_frame"] = os.path.abspath(first_frame_path)
    size_kb = os.path.getsize(first_frame_path) // 1024
    print(f"  First frame (conditioning): {first_frame_path} ({size_kb} KB)")

    # Write manifest
    manifest_path = os.path.join(output_dir, "frame_manifest.json")
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)
    print(f"\n  Manifest: {manifest_path}")
    print(f"  Total frames: {len(manifest['frames'])} analysis + 1 conditioning")

    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Extract key frames from a reference video")
    parser.add_argument("video_path", help="Path to the input video")
    parser.add_argument("output_dir", help="Directory to save extracted frames")
    parser.add_argument("--count", type=int, default=7, help="Number of frames to extract (default: 7)")
    args = parser.parse_args()

    if not os.path.exists(args.video_path):
        print(f"ERROR: Video not found: {args.video_path}", file=sys.stderr)
        sys.exit(1)

    manifest = extract_frames(args.video_path, args.output_dir, args.count)
    # Output manifest JSON to stdout for script consumers
    print(json.dumps(manifest))
