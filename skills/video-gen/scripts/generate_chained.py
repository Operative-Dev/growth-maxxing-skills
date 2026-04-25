#!/usr/bin/env python3
"""
Generate a chained N-segment video using WAN 2.6 Flash on Atlas Cloud.
Each segment uses the last frame of the previous segment as its conditioning image.
Segments are stitched with cross-dissolve transitions via ffmpeg.
"""

import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import (load_keys, upload_image, image_to_base64, extract_last_frame, get_video_info,
                   generate_atlas, normalize_video_resolution)


def _append_stock_footage(main_video, stock_clips, output_path):
    """Append stock footage clips after the main generated video using concat demuxer (hard cut)."""
    if not stock_clips:
        return main_video

    print(f"\n  Appending {len(stock_clips)} stock clip(s)...")
    work_dir = os.path.dirname(os.path.abspath(output_path))

    # Normalize stock clips to match main video resolution
    main_info = get_video_info(main_video)
    target_w, target_h = main_info["width"], main_info["height"]

    all_parts = [os.path.abspath(main_video)]
    for clip_path in stock_clips:
        if os.path.exists(clip_path):
            normalize_video_resolution(clip_path, target_w, target_h)
            all_parts.append(os.path.abspath(clip_path))
        else:
            print(f"  WARNING: Stock clip not found, skipping: {clip_path}")

    if len(all_parts) == 1:
        return main_video  # no valid stock clips

    # Write to a temp file first to avoid reading+writing the same file
    temp_output = os.path.join(work_dir, "_stock_appended_tmp.mp4")

    concat_file = os.path.join(work_dir, "concat_stock.txt")
    with open(concat_file, "w") as f:
        for path in all_parts:
            f.write(f"file '{path}'\n")

    cmd = [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_file,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-movflags", "+faststart", temp_output
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode == 0:
        # Move temp to final output
        import shutil
        shutil.move(temp_output, output_path)
        info = get_video_info(output_path)
        size_mb = os.path.getsize(output_path) / 1024 / 1024
        print(f"  Stock appended: {os.path.basename(output_path)} ({size_mb:.1f} MB, {info['duration']:.1f}s)")
        return output_path
    else:
        print(f"  ERROR: Stock footage append failed: {result.stderr[-300:]}", file=sys.stderr)
        # Clean up temp file if it exists
        if os.path.exists(temp_output):
            os.remove(temp_output)
        return main_video


def stitch_with_crossfade(segment_paths, output_path, fade_duration=0.4, stock_clips=None):
    """Stitch N segments with cross-dissolve transitions, then append stock clips."""
    print(f"\n{'='*60}")
    print(f"STITCHING {len(segment_paths)} segments with {fade_duration}s cross-dissolve")
    if stock_clips:
        print(f"  + {len(stock_clips)} stock clip(s) to append")
    print(f"{'='*60}")

    # Normalize all generated segments to consistent resolution
    for path in segment_paths:
        normalize_video_resolution(path)

    durations = []
    for path in segment_paths:
        info = get_video_info(path)
        durations.append(info["duration"])
        print(f"  {os.path.basename(path)}: {info['duration']:.2f}s")

    if len(segment_paths) >= 2:
        inputs = []
        for path in segment_paths:
            inputs.extend(["-i", path])

        filter_parts = []
        cumulative_duration = durations[0]

        for i in range(1, len(segment_paths)):
            offset = cumulative_duration - fade_duration
            in_label = f"[v{i-1}{i}]" if i > 1 else "[0:v]"
            next_label = f"[{i}:v]"

            if i < len(segment_paths) - 1:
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
        expected_duration = sum(durations) - (len(segment_paths) - 1) * fade_duration
        print(f"  Expected output: ~{expected_duration:.1f}s")

        cmd = [
            "ffmpeg", "-y", *inputs,
            "-filter_complex", filter_complex,
            "-map", "[vout]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-movflags", "+faststart", output_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            info = get_video_info(output_path)
            size_mb = os.path.getsize(output_path) / 1024 / 1024
            print(f"  Output: {os.path.basename(output_path)} ({size_mb:.1f} MB, {info['duration']:.1f}s)")
            if stock_clips:
                _append_stock_footage(output_path, stock_clips, output_path)
            return True
        else:
            print(f"  xfade failed, falling back to concat...")
            print(f"  Error: {result.stderr[-300:]}")

    # Fallback: simple concat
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
        size_mb = os.path.getsize(output_path) / 1024 / 1024
        print(f"  Concat output: {os.path.basename(output_path)} ({size_mb:.1f} MB)")
        if stock_clips:
            _append_stock_footage(output_path, stock_clips, output_path)
        return True
    else:
        print(f"  ERROR: Stitching failed! {result.stderr[-500:]}", file=sys.stderr)
        return False


def generate_chained(image_path, prompts, negative_prompt, seed, output_path,
                     fade_duration=0.4, segment_duration=5, shot_type="single",
                     stock_clips=None, resolution="1080p",
                     enable_prompt_expansion=True, generate_audio=False, audio=None):
    """Generate chained N-segment video via Atlas Cloud with cross-dissolve stitching.

    Args:
        stock_clips: Optional list of stock footage file paths to append after generated segments.
        resolution: '720p' or '1080p' (default '1080p')
        enable_prompt_expansion: Enable Atlas prompt optimizer (default True)
        generate_audio: Auto-generate audio for each segment (default False)
        audio: Optional audio URL to guide generation
    """
    keys = load_keys()
    atlas_key = keys["ATLAS_API_KEY"]

    n = len(prompts)
    print(f"{'='*60}")
    print(f"CHAINED {n}x{segment_duration}s PIPELINE (Atlas Cloud WAN 2.6 Flash)")
    print(f"  Seed: {seed} (same for all segments)")
    print(f"  Fade: {fade_duration}s cross-dissolve")
    print(f"  Shot type: {shot_type} | Resolution: {resolution}")
    print(f"  Prompt expansion: {enable_prompt_expansion} | Audio: {generate_audio}")
    expected = n * segment_duration - (n - 1) * fade_duration
    print(f"  Expected output: ~{expected:.1f}s")
    print(f"{'='*60}")

    work_dir = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(work_dir, exist_ok=True)

    current_image = image_path
    segment_videos = []

    for i, prompt in enumerate(prompts):
        print(f"\n--- Segment {i+1}/{n} ---")
        seg_path = os.path.join(work_dir, f"segment_{i+1}.mp4")

        # Upload conditioning image to get a public URL for Atlas Cloud
        image_url = upload_image(current_image)
        if not image_url:
            print(f"\nFATAL: Failed to upload image!", file=sys.stderr)
            sys.exit(1)

        # Generate via Atlas Cloud
        print(f"  Prompt ({len(prompt)} chars): {prompt[:100]}...")
        video_path = generate_atlas(
            atlas_key, image_url, prompt, negative_prompt, seg_path,
            duration=segment_duration, seed=seed, shot_type=shot_type,
            resolution=resolution, enable_prompt_expansion=enable_prompt_expansion,
            generate_audio=generate_audio, audio=audio
        )
        if video_path is None:
            print(f"\nFATAL: Segment {i+1} failed!", file=sys.stderr)
            sys.exit(1)

        segment_videos.append(video_path)

        # Extract last frame for next segment's conditioning
        if i < n - 1:
            next_frame = os.path.join(work_dir, f"frame_end_seg{i+1}.jpg")
            if not extract_last_frame(video_path, next_frame):
                print(f"\nFATAL: Last frame extraction failed!", file=sys.stderr)
                sys.exit(1)
            print(f"  Last frame: {os.path.basename(next_frame)}")
            current_image = next_frame

    # Stitch all segments (and append stock footage if provided)
    if not stitch_with_crossfade(segment_videos, output_path, fade_duration,
                                  stock_clips=stock_clips):
        sys.exit(1)

    info = get_video_info(output_path)
    size_mb = os.path.getsize(output_path) / 1024 / 1024

    summary = {
        "output": os.path.abspath(output_path),
        "duration_s": info["duration"],
        "resolution": f"{info['width']}x{info['height']}",
        "fps": info["fps"],
        "size_mb": round(size_mb, 1),
        "seed": seed,
        "segment_count": len(segment_videos),
        "segment_duration": segment_duration,
        "segments": [os.path.abspath(s) for s in segment_videos],
        "fade_duration": fade_duration,
    }

    print(f"\n{'='*60}")
    print(f"CHAINED {n}x{segment_duration}s PIPELINE COMPLETE!")
    for v in segment_videos:
        print(f"  {os.path.basename(v)}")
    print(f"  Final: {os.path.basename(output_path)} ({size_mb:.1f} MB, {info['duration']:.1f}s)")
    print(f"{'='*60}")

    print(json.dumps(summary))
    return summary


if __name__ == "__main__":
    NEGATIVE_PROMPT = (
        "camera movement, zoom, camera pan, close-up, camera shift, "
        "extra objects in hands, phantom objects, objects appearing, morphing, "
        "extra fingers, deformed hands, mangled hands, duplicate limbs, "
        "identity drift, face morphing, object warping, "
        "sudden jerky movement, frozen pose, motion blur, "
        "extra people, text, watermarks, low quality, worst quality, blurry, defects"
    )

    parser = argparse.ArgumentParser(description="Generate chained video via Atlas Cloud WAN 2.6 Flash")
    parser.add_argument("--image", required=True, help="Path to initial conditioning image")
    parser.add_argument("--prompts-json", required=True,
                        help="JSON file containing list of prompts (2 or more)")
    parser.add_argument("--negative", default=NEGATIVE_PROMPT, help="Negative prompt")
    parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42)")
    parser.add_argument("--output", required=True, help="Output video path")
    parser.add_argument("--fade", type=float, default=0.4, help="Cross-dissolve duration (default: 0.4)")
    parser.add_argument("--segment-duration", type=int, default=5, choices=[5, 15],
                        help="Duration of each segment: 5 or 15 seconds (default: 5)")
    parser.add_argument("--shot-type", default="single", choices=["single", "multi"],
                        help="Shot type: single or multi (default: single)")
    parser.add_argument("--resolution", default="1080p", choices=["720p", "1080p"],
                        help="Video resolution (default: 1080p)")
    parser.add_argument("--no-prompt-expansion", action="store_true",
                        help="Disable Atlas prompt optimizer (default: on)")
    parser.add_argument("--generate-audio", action="store_true",
                        help="Auto-generate audio for each segment (default: off)")
    parser.add_argument("--audio", default=None,
                        help="Audio URL to guide generation (optional)")
    parser.add_argument("--stock-footage", nargs="*", default=None,
                        help="Paths to stock footage clips to append after generated segments")
    args = parser.parse_args()

    if not os.path.exists(args.image):
        print(f"ERROR: Image not found: {args.image}", file=sys.stderr)
        sys.exit(1)

    if os.path.exists(args.prompts_json):
        with open(args.prompts_json) as f:
            prompts = json.load(f)
    else:
        prompts = json.loads(args.prompts_json)

    if not isinstance(prompts, list) or len(prompts) < 2:
        print("ERROR: prompts-json must be a JSON array of 2 or more prompt strings", file=sys.stderr)
        sys.exit(1)

    generate_chained(args.image, prompts, args.negative, args.seed, args.output,
                     args.fade, segment_duration=args.segment_duration,
                     shot_type=args.shot_type, stock_clips=args.stock_footage,
                     resolution=args.resolution,
                     enable_prompt_expansion=not args.no_prompt_expansion,
                     generate_audio=args.generate_audio, audio=args.audio)
