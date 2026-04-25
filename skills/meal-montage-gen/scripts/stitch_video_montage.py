#!/usr/bin/env python3
"""
Stitch N video clips into a rapid-cut montage with per-clip trimming.

Unlike generate_chained.py's stitch_with_crossfade (sequential conditioning),
this handles independent video clips that were generated separately. Each clip
is trimmed to a target duration before stitching, matching the reference video's
rapid-cut timing.

Supports three transition styles: hard-cut (default for montage), xfade, dip-to-black.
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
from utils import get_video_info, normalize_video_resolution


def _trim_clip(input_path, output_path, trim_duration):
    """Trim a video clip to the specified duration from the start.

    Returns output_path on success, None on failure.
    """
    info = get_video_info(input_path)
    if info["duration"] <= trim_duration:
        # Clip is already shorter than target, use as-is
        if input_path != output_path:
            subprocess.run(
                ["ffmpeg", "-y", "-i", input_path, "-c", "copy", output_path],
                capture_output=True, text=True
            )
        return output_path

    cmd = [
        "ffmpeg", "-y",
        "-i", input_path,
        "-t", str(trim_duration),
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-an",
        "-movflags", "+faststart",
        output_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  ERROR: Trim failed for {input_path}: {result.stderr[-200:]}", file=sys.stderr)
        return None
    return output_path


def _stitch_hard_cut(clip_paths, output_path):
    """Stitch clips with hard cuts using ffmpeg concat demuxer."""
    work_dir = os.path.dirname(os.path.abspath(output_path))
    concat_file = os.path.join(work_dir, "_concat_list.txt")

    with open(concat_file, "w") as f:
        for path in clip_paths:
            f.write(f"file '{os.path.abspath(path)}'\n")

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", concat_file,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-movflags", "+faststart",
        output_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)

    # Clean up concat list
    if os.path.exists(concat_file):
        os.remove(concat_file)

    if result.returncode != 0:
        print(f"  ERROR: Hard-cut stitch failed: {result.stderr[-300:]}", file=sys.stderr)
        return False
    return True


def _stitch_xfade(clip_paths, output_path, fade_duration=0.3):
    """Stitch clips with cross-dissolve transitions using ffmpeg xfade filter."""
    if len(clip_paths) < 2:
        return _stitch_hard_cut(clip_paths, output_path)

    durations = []
    for path in clip_paths:
        info = get_video_info(path)
        durations.append(info["duration"])

    inputs = []
    for path in clip_paths:
        inputs.extend(["-i", path])

    filter_parts = []
    cumulative_duration = durations[0]

    for i in range(1, len(clip_paths)):
        offset = max(0, cumulative_duration - fade_duration)
        in_label = f"[v{i-1}{i}]" if i > 1 else "[0:v]"
        next_label = f"[{i}:v]"

        if i < len(clip_paths) - 1:
            out_label = f"[v{i}{i+1}]"
            filter_parts.append(
                f"{in_label}{next_label}xfade=transition=fade:duration={fade_duration}:offset={offset}{out_label}"
            )
        else:
            filter_parts.append(
                f"{in_label}{next_label}xfade=transition=fade:duration={fade_duration}:offset={offset}[vout]"
            )
        cumulative_duration += durations[i] - fade_duration

    filter_complex = ";".join(filter_parts)

    cmd = [
        "ffmpeg", "-y", *inputs,
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-movflags", "+faststart",
        output_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  xfade failed, falling back to hard-cut: {result.stderr[-200:]}")
        return _stitch_hard_cut(clip_paths, output_path)
    return True


def _stitch_dip_to_black(clip_paths, output_path, fade_duration=0.2):
    """Stitch clips with dip-to-black transitions.

    Each clip fades out to black at the end, then the next fades in from black.
    """
    if len(clip_paths) < 2:
        return _stitch_hard_cut(clip_paths, output_path)

    # Apply fade in/out to each clip individually, then concat
    work_dir = os.path.dirname(os.path.abspath(output_path))
    faded_clips = []

    for i, path in enumerate(clip_paths):
        info = get_video_info(path)
        dur = info["duration"]
        faded_path = os.path.join(work_dir, f"_dip_{i:02d}.mp4")

        filters = []
        if i > 0:
            filters.append(f"fade=t=in:st=0:d={fade_duration}")
        if i < len(clip_paths) - 1:
            fade_start = max(0, dur - fade_duration)
            filters.append(f"fade=t=out:st={fade_start}:d={fade_duration}")

        if filters:
            filter_str = ",".join(filters)
            cmd = [
                "ffmpeg", "-y", "-i", path,
                "-vf", filter_str,
                "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                "-movflags", "+faststart",
                faded_path
            ]
        else:
            cmd = ["ffmpeg", "-y", "-i", path, "-c", "copy", faded_path]

        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"  WARNING: Fade failed for clip {i}, using original")
            faded_clips.append(path)
        else:
            faded_clips.append(faded_path)

    # Concat faded clips
    success = _stitch_hard_cut(faded_clips, output_path)

    # Clean up temp faded clips
    for path in faded_clips:
        if path.startswith(os.path.join(work_dir, "_dip_")) and os.path.exists(path):
            os.remove(path)

    return success


def stitch_video_montage(clip_paths, output_path, trim_duration=None,
                         trim_durations=None, transition="hard-cut",
                         resolution="1080x1920", fade_duration=0.3):
    """Stitch N video clips into a rapid-cut montage.

    Args:
        clip_paths: List of video file paths to stitch
        output_path: Where to save the final montage
        trim_duration: Uniform trim duration for all clips (seconds)
        trim_durations: Per-clip trim durations (list of floats, overrides trim_duration)
        transition: Transition type: 'hard-cut', 'xfade', 'dip-to-black'
        resolution: Target resolution as 'WxH' (default: '1080x1920')
        fade_duration: Duration of fade transitions in seconds (for xfade/dip-to-black)

    Returns:
        Dict with output info on success, None on failure
    """
    n = len(clip_paths)
    target_w, target_h = [int(x) for x in resolution.split("x")]

    print(f"{'='*60}")
    print(f"STITCH VIDEO MONTAGE ({n} clips)")
    print(f"{'='*60}")
    print(f"  Transition: {transition}")
    print(f"  Resolution: {target_w}x{target_h}")
    if trim_durations:
        print(f"  Trim durations: {trim_durations}")
    elif trim_duration:
        print(f"  Trim duration: {trim_duration}s (uniform)")
    else:
        print(f"  Trim: none (use full clips)")

    # Validate all clips exist
    for path in clip_paths:
        if not os.path.exists(path):
            print(f"  ERROR: Clip not found: {path}", file=sys.stderr)
            return None

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    work_dir = os.path.dirname(os.path.abspath(output_path))

    # Step 1: Determine trim duration for each clip
    if trim_durations:
        if len(trim_durations) != n:
            print(f"  ERROR: trim_durations length ({len(trim_durations)}) != clip count ({n})",
                  file=sys.stderr)
            return None
        per_clip_trim = trim_durations
    elif trim_duration:
        per_clip_trim = [trim_duration] * n
    else:
        per_clip_trim = [None] * n  # No trimming

    # Step 2: Trim and normalize each clip
    processed_clips = []
    for i, (path, trim) in enumerate(zip(clip_paths, per_clip_trim)):
        info = get_video_info(path)
        print(f"  Clip {i+1}/{n}: {os.path.basename(path)} ({info['duration']:.2f}s, "
              f"{info['width']}x{info['height']})")

        processed_path = os.path.join(work_dir, f"_proc_{i:02d}.mp4")

        if trim is not None and trim > 0:
            result = _trim_clip(path, processed_path, trim)
            if result is None:
                print(f"  ERROR: Failed to trim clip {i+1}", file=sys.stderr)
                return None
            trim_info = get_video_info(processed_path)
            print(f"    Trimmed: {info['duration']:.2f}s -> {trim_info['duration']:.2f}s")
        else:
            # Copy without trimming
            subprocess.run(
                ["ffmpeg", "-y", "-i", path, "-c:v", "libx264", "-preset", "medium",
                 "-crf", "18", "-an", "-movflags", "+faststart", processed_path],
                capture_output=True, text=True
            )

        # Normalize resolution
        normalize_video_resolution(processed_path, target_w, target_h)
        processed_clips.append(processed_path)

    # Step 3: Stitch with chosen transition
    print(f"\n  Stitching {len(processed_clips)} clips ({transition})...")

    if transition == "hard-cut":
        success = _stitch_hard_cut(processed_clips, output_path)
    elif transition == "xfade":
        success = _stitch_xfade(processed_clips, output_path, fade_duration)
    elif transition == "dip-to-black":
        success = _stitch_dip_to_black(processed_clips, output_path, fade_duration)
    else:
        print(f"  ERROR: Unknown transition: {transition}", file=sys.stderr)
        success = False

    # Clean up processed clips
    for path in processed_clips:
        if os.path.exists(path):
            os.remove(path)

    if not success:
        return None

    # Step 4: Output info
    final_info = get_video_info(output_path)
    size_mb = os.path.getsize(output_path) / 1024 / 1024

    summary = {
        "output": os.path.abspath(output_path),
        "clip_count": n,
        "transition": transition,
        "duration_s": final_info["duration"],
        "resolution": f"{final_info['width']}x{final_info['height']}",
        "fps": final_info["fps"],
        "size_mb": round(size_mb, 1),
    }

    print(f"\n{'='*60}")
    print(f"MONTAGE COMPLETE")
    print(f"  Output: {output_path}")
    print(f"  Duration: {final_info['duration']:.2f}s")
    print(f"  Size: {size_mb:.1f} MB")
    print(f"  Resolution: {final_info['width']}x{final_info['height']}")
    print(f"{'='*60}")

    print(json.dumps(summary))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Stitch video clips into a rapid-cut montage"
    )
    parser.add_argument("--clips", nargs="+", required=True,
                        help="Paths to video clips in order")
    parser.add_argument("--output", required=True,
                        help="Output video path")
    parser.add_argument("--trim-duration", type=float, default=None,
                        help="Uniform trim duration for all clips (seconds)")
    parser.add_argument("--trim-durations", type=float, nargs="+", default=None,
                        help="Per-clip trim durations (list of floats)")
    parser.add_argument("--transition", default="hard-cut",
                        choices=["hard-cut", "xfade", "dip-to-black"],
                        help="Transition style (default: hard-cut)")
    parser.add_argument("--resolution", default="1080x1920",
                        help="Target resolution WxH (default: 1080x1920)")
    parser.add_argument("--fade-duration", type=float, default=0.3,
                        help="Fade transition duration in seconds (default: 0.3)")
    args = parser.parse_args()

    # Validate clips exist
    for clip in args.clips:
        if not os.path.exists(clip):
            print(f"ERROR: Clip not found: {clip}", file=sys.stderr)
            sys.exit(1)

    result = stitch_video_montage(
        args.clips, args.output,
        trim_duration=args.trim_duration,
        trim_durations=args.trim_durations,
        transition=args.transition,
        resolution=args.resolution,
        fade_duration=args.fade_duration,
    )
    if result is None:
        sys.exit(1)
