#!/usr/bin/env python3
"""
Stitch multiple independent video clips (meme panels) together with hard cuts
or brief fade-to-black transitions. Unlike video-gen's generate_chained.py which
uses cross-dissolve for continuity, this produces sharp jump cuts between
independent scenes — the standard for meme panel formats (Drake, expanding brain, etc.).
"""

import argparse
import json
import os
import subprocess
import sys

VIDEO_GEN_SCRIPTS = os.path.join(os.path.expanduser("~"), ".claude", "skills", "video-gen", "scripts")
sys.path.insert(0, VIDEO_GEN_SCRIPTS)
from utils import get_video_info, normalize_video_resolution


def get_total_duration(clips):
    """Sum durations of all clips."""
    total = 0
    for clip in clips:
        info = get_video_info(clip)
        total += info["duration"]
    return total


def burn_label(clip_path, label, work_dir, index):
    """Burn a text label into a clip using ffmpeg drawtext filter.

    White text with black outline, positioned at top center, shown for full duration.
    Returns path to the labeled clip.
    """
    output_path = os.path.join(work_dir, f"_labeled_{index}.mp4")

    # Escape special characters for ffmpeg drawtext
    escaped_label = label.replace("'", "'\\''").replace(":", "\\:")

    # Find a suitable font — try common bold fonts
    font_paths = [
        "/System/Library/Fonts/HelveticaNeue.ttc",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    ]
    fontfile = None
    for fp in font_paths:
        if os.path.exists(fp):
            fontfile = fp
            break

    if fontfile:
        drawtext = (
            f"drawtext=fontfile='{fontfile}':text='{escaped_label}':"
            f"fontcolor=white:fontsize=64:borderw=4:bordercolor=black:"
            f"x=(w-text_w)/2:y=h*0.06"
        )
    else:
        drawtext = (
            f"drawtext=text='{escaped_label}':"
            f"fontcolor=white:fontsize=64:borderw=4:bordercolor=black:"
            f"x=(w-text_w)/2:y=h*0.06"
        )

    cmd = [
        "ffmpeg", "-y",
        "-i", clip_path,
        "-vf", drawtext,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-c:a", "copy",
        "-movflags", "+faststart",
        output_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  WARNING: Failed to burn label '{label}': {result.stderr[-300:]}", file=sys.stderr)
        return clip_path  # fall back to unlabeled clip

    print(f"  Label burned: \"{label}\" -> {os.path.basename(output_path)}")
    return output_path


def stitch_hard_cut(clips, output_path):
    """Stitch clips with hard cuts using ffmpeg concat demuxer."""
    concat_file = output_path + ".concat.txt"
    try:
        with open(concat_file, "w") as f:
            for clip in clips:
                f.write(f"file '{os.path.abspath(clip)}'\n")

        cmd = [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", concat_file,
            "-c", "copy",
            output_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            # Concat with copy may fail if codecs differ — retry with re-encode
            print(f"  Concat copy failed, re-encoding...")
            cmd = [
                "ffmpeg", "-y",
                "-f", "concat", "-safe", "0",
                "-i", concat_file,
                "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                "-movflags", "+faststart",
                output_path
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0:
                print(f"  ERROR: Hard cut stitching failed: {result.stderr[-500:]}", file=sys.stderr)
                return False

        return True
    finally:
        if os.path.exists(concat_file):
            os.remove(concat_file)


def stitch_with_fade(clips, output_path, fade_duration=0.2):
    """Stitch clips with brief fade-to-black transitions using xfade filter."""
    if len(clips) < 2:
        print("  ERROR: Need at least 2 clips for fade stitching", file=sys.stderr)
        return False

    # Get durations for offset calculation
    durations = []
    for clip in clips:
        info = get_video_info(clip)
        durations.append(info["duration"])

    inputs = []
    for clip in clips:
        inputs.extend(["-i", clip])

    # Build xfade filter chain: fade through black between each pair
    filter_parts = []
    cumulative_duration = durations[0]

    for i in range(1, len(clips)):
        offset = cumulative_duration - fade_duration
        in_label = f"[v{i-1}{i}]" if i > 1 else "[0:v]"
        next_label = f"[{i}:v]"

        if i < len(clips) - 1:
            out_label = f"[v{i}{i+1}]"
            filter_parts.append(
                f"{in_label}{next_label}xfade=transition=fadeblack:duration={fade_duration}:offset={offset}{out_label}"
            )
        else:
            filter_parts.append(
                f"{in_label}{next_label}xfade=transition=fadeblack:duration={fade_duration}:offset={offset}[vout]"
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
        print(f"  ERROR: Fade stitching failed: {result.stderr[-500:]}", file=sys.stderr)
        print(f"  Falling back to hard cut...")
        return stitch_hard_cut(clips, output_path)

    return True


def stitch_panels(clips, output_path, transition="cut", labels=None, normalize=False):
    """Main panel stitching function.

    Args:
        clips: List of video clip paths to stitch.
        output_path: Output file path.
        transition: "cut" for hard cut, "fade" for 0.2s fade-to-black.
        labels: Optional list of text labels to burn into each panel.
        normalize: If True, normalize all clips to the first clip's resolution.

    Returns:
        Summary dict on success, None on failure.
    """
    # --- Validate inputs ---
    if len(clips) < 2:
        print("ERROR: Need at least 2 clips to stitch", file=sys.stderr)
        sys.exit(1)

    for clip in clips:
        if not os.path.exists(clip):
            print(f"ERROR: Clip not found: {clip}", file=sys.stderr)
            sys.exit(1)

    if labels and len(labels) != len(clips):
        print(f"ERROR: Got {len(labels)} labels but {len(clips)} clips — counts must match", file=sys.stderr)
        sys.exit(1)

    work_dir = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(work_dir, exist_ok=True)

    # --- Gather clip info ---
    clip_infos = []
    for clip in clips:
        info = get_video_info(clip)
        clip_infos.append(info)

    transition_desc = "hard cut" if transition == "cut" else f"fade-to-black ({0.2}s)"

    # --- Print banner ---
    print(f"{'='*60}")
    print(f"PANEL STITCHING")
    print(f"{'='*60}")
    print(f"  Clips: {len(clips)}")
    print(f"  Transition: {transition} ({transition_desc})")
    for i, (clip, info) in enumerate(zip(clips, clip_infos)):
        label_tag = f" [{labels[i]}]" if labels else ""
        print(f"  Clip {i+1}: {os.path.basename(clip)} ({info['duration']:.1f}s, {info['width']}x{info['height']}){label_tag}")

    # --- Normalize resolution ---
    temp_clips = []
    if normalize:
        target_w = clip_infos[0]["width"]
        target_h = clip_infos[0]["height"]
        print(f"  Normalizing to: {target_w}x{target_h}")

        for i, clip in enumerate(clips):
            # Work on copies to avoid modifying originals
            norm_path = os.path.join(work_dir, f"_norm_{i}.mp4")
            cmd = [
                "ffmpeg", "-y", "-i", clip,
                "-c", "copy", norm_path
            ]
            subprocess.run(cmd, capture_output=True, text=True)
            normalize_video_resolution(norm_path, target_w, target_h)
            temp_clips.append(norm_path)
        working_clips = temp_clips
    else:
        working_clips = list(clips)

    # --- Burn labels ---
    labeled_temps = []
    if labels:
        print(f"  Burning panel labels...")
        label_clips = []
        for i, (clip, label) in enumerate(zip(working_clips, labels)):
            labeled = burn_label(clip, label, work_dir, i)
            label_clips.append(labeled)
            if labeled != clip:
                labeled_temps.append(labeled)
        working_clips = label_clips

    # --- Stitch ---
    print(f"  ...stitching...")

    if transition == "fade":
        success = stitch_with_fade(working_clips, output_path, fade_duration=0.2)
    else:
        success = stitch_hard_cut(working_clips, output_path)

    # --- Clean up temp files ---
    for tmp in temp_clips + labeled_temps:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass

    if not success:
        print(f"ERROR: Stitching failed!", file=sys.stderr)
        sys.exit(1)

    # --- Output info ---
    out_info = get_video_info(output_path)
    size_mb = os.path.getsize(output_path) / 1024 / 1024

    print(f"  Output: {os.path.basename(output_path)} ({out_info['duration']:.1f}s, {out_info['width']}x{out_info['height']}, {size_mb:.1f} MB)")
    print(f"{'='*60}")

    summary = {
        "output": os.path.abspath(output_path),
        "duration": round(out_info["duration"], 1),
        "clips": len(clips),
        "transition": transition,
        "size_mb": round(size_mb, 1),
    }
    print(json.dumps(summary))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Stitch meme panel clips with hard cuts or fade-to-black")
    parser.add_argument("--clips", required=True, nargs="+", help="List of video clip paths to stitch")
    parser.add_argument("--output", required=True, help="Output file path")
    parser.add_argument("--transition", default="cut", choices=["cut", "fade"],
                        help="Transition type: 'cut' (hard cut) or 'fade' (0.2s fade-to-black). Default: cut")
    parser.add_argument("--labels", nargs="+", default=None,
                        help="Panel labels to burn in (e.g., 'REJECT' 'APPROVE')")
    parser.add_argument("--normalize", action="store_true",
                        help="Normalize all clips to the first clip's resolution before stitching")
    args = parser.parse_args()

    stitch_panels(args.clips, args.output, transition=args.transition,
                  labels=args.labels, normalize=args.normalize)
