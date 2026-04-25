#!/usr/bin/env python3
"""
Deconstruct a reference video into individual segments using scene detection.

For "What I Eat in a Day" montage-style videos, this detects rapid cuts between
food segments, extracts the first frame of each, and optionally cleans text/watermarks.
Outputs a segment_manifest.json describing each segment's timing and frame paths.

Reuses utilities from video-gen skill (detect_scene_changes, extract_frame, get_video_info).
"""

import argparse
import json
import os
import subprocess
import sys

# Import shared utilities from video-gen skill
VIDEO_GEN_SCRIPTS = os.path.join(
    os.path.expanduser("~"), ".claude", "skills", "video-gen", "scripts"
)
sys.path.insert(0, VIDEO_GEN_SCRIPTS)
from utils import detect_scene_changes, extract_frame, get_video_info


def segment_reference(video_path, output_dir, threshold=25.0, min_duration=0.3,
                      clean_frames=False):
    """Deconstruct a reference video into segments based on scene changes.

    Args:
        video_path: Path to reference video
        output_dir: Directory to write segments/ folder and manifest
        threshold: Scene detection threshold (0-100, lower = more sensitive)
        min_duration: Minimum segment duration in seconds (merges shorter cuts)
        clean_frames: If True, run text removal on each extracted frame

    Returns:
        Dict with manifest data on success, None on failure
    """
    info = get_video_info(video_path)
    duration = info["duration"]

    print(f"{'='*60}")
    print(f"SEGMENT REFERENCE VIDEO")
    print(f"{'='*60}")
    print(f"  Video: {video_path}")
    print(f"  Duration: {duration:.2f}s | {info['width']}x{info['height']} | {info['fps']}fps")
    print(f"  Threshold: {threshold} | Min duration: {min_duration}s")
    print(f"  Clean frames: {clean_frames}")

    os.makedirs(output_dir, exist_ok=True)

    # Step 1: Detect scene changes
    print(f"\n  Detecting scene changes...")
    scenes = detect_scene_changes(video_path, threshold=threshold)
    print(f"  Raw scene changes detected: {len(scenes)}")

    # Step 2: Build cut points (including start and end of video)
    cut_points = [0.0]
    for scene in scenes:
        cut_points.append(scene["timestamp"])
    cut_points.append(duration)

    # Remove duplicates and sort
    cut_points = sorted(set(cut_points))

    # Step 3: Build segments from cut points
    raw_segments = []
    for i in range(len(cut_points) - 1):
        start = cut_points[i]
        end = cut_points[i + 1]
        seg_duration = end - start
        raw_segments.append({
            "start": round(start, 3),
            "end": round(end, 3),
            "duration": round(seg_duration, 3),
        })

    print(f"  Raw segments: {len(raw_segments)}")

    # Step 4: Merge segments shorter than min_duration with their neighbor
    segments = []
    i = 0
    while i < len(raw_segments):
        seg = raw_segments[i].copy()

        # Merge forward while segment is too short and there's a next segment
        while seg["duration"] < min_duration and i + 1 < len(raw_segments):
            i += 1
            next_seg = raw_segments[i]
            seg["end"] = next_seg["end"]
            seg["duration"] = round(seg["end"] - seg["start"], 3)

        segments.append(seg)
        i += 1

    print(f"  After merging (min {min_duration}s): {len(segments)} segments")

    # Step 5: Extract first frame for each segment
    for idx, seg in enumerate(segments):
        seg_dir = os.path.join(output_dir, f"seg_{idx+1:02d}")
        os.makedirs(seg_dir, exist_ok=True)

        # Extract reference frame at segment start (offset slightly to avoid transition)
        frame_ts = seg["start"] + 0.05 if seg["start"] > 0 else 0.0
        frame_ts = min(frame_ts, seg["end"] - 0.01)  # don't go past segment end

        ref_frame = os.path.join(seg_dir, "reference_frame.jpg")
        success = extract_frame(video_path, frame_ts, ref_frame)
        if success:
            seg["reference_frame"] = os.path.relpath(ref_frame, output_dir)
            print(f"  seg_{idx+1:02d}: {seg['start']:.2f}-{seg['end']:.2f}s "
                  f"({seg['duration']:.2f}s) -> {os.path.basename(ref_frame)}")
        else:
            seg["reference_frame"] = None
            print(f"  seg_{idx+1:02d}: {seg['start']:.2f}-{seg['end']:.2f}s "
                  f"({seg['duration']:.2f}s) -> FRAME EXTRACTION FAILED")

        seg["index"] = idx
        seg["cleaned_frame"] = None

    # Step 6: Clean frames if requested (remove text/watermarks)
    if clean_frames:
        print(f"\n  Cleaning frames (removing text/watermarks)...")
        # Import remove_text from video-gen
        from remove_text import remove_text

        for seg in segments:
            if seg["reference_frame"] is None:
                continue

            ref_path = os.path.join(output_dir, seg["reference_frame"])
            seg_dir = os.path.dirname(ref_path)
            cleaned_path = os.path.join(seg_dir, "cleaned_frame.jpg")

            result = remove_text(ref_path, cleaned_path)
            if result:
                seg["cleaned_frame"] = os.path.relpath(cleaned_path, output_dir)
            else:
                print(f"  WARNING: Text removal failed for segment {seg['index']+1}, "
                      f"using reference frame as fallback")
                seg["cleaned_frame"] = seg["reference_frame"]

    # Step 7: Write manifest
    manifest = {
        "source_video": os.path.abspath(video_path),
        "duration": round(duration, 3),
        "resolution": f"{info['width']}x{info['height']}",
        "fps": info["fps"],
        "segment_count": len(segments),
        "threshold": threshold,
        "min_duration": min_duration,
        "segments": segments,
    }

    manifest_path = os.path.join(output_dir, "segment_manifest.json")
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)

    print(f"\n{'='*60}")
    print(f"SEGMENTATION COMPLETE")
    print(f"  Segments: {len(segments)}")
    print(f"  Total duration: {duration:.2f}s")
    print(f"  Avg segment: {duration/len(segments):.2f}s")
    print(f"  Shortest: {min(s['duration'] for s in segments):.2f}s")
    print(f"  Longest: {max(s['duration'] for s in segments):.2f}s")
    print(f"  Manifest: {manifest_path}")
    print(f"{'='*60}")

    print(json.dumps(manifest))
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Deconstruct a reference video into segments for montage recreation"
    )
    parser.add_argument("--video", required=True, help="Path to reference video")
    parser.add_argument("--output-dir", required=True, help="Output directory for segments")
    parser.add_argument("--threshold", type=float, default=25.0,
                        help="Scene detection threshold (0-100, lower=more sensitive, default: 25)")
    parser.add_argument("--min-duration", type=float, default=0.3,
                        help="Minimum segment duration in seconds (default: 0.3)")
    parser.add_argument("--clean-frames", action="store_true",
                        help="Run text/watermark removal on each extracted frame")
    args = parser.parse_args()

    if not os.path.exists(args.video):
        print(f"ERROR: Video not found: {args.video}", file=sys.stderr)
        sys.exit(1)

    result = segment_reference(
        args.video, args.output_dir,
        threshold=args.threshold,
        min_duration=args.min_duration,
        clean_frames=args.clean_frames,
    )
    if result is None:
        sys.exit(1)
