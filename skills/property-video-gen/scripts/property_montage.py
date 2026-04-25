#!/usr/bin/env python3
"""
Property montage with Ken Burns effect and crossfade transitions.

Creates cinematic property showcase videos by:
1. Generating Ken Burns segments (zoom/pan) per photo — fills frame, no black bars
2. Concatenating segments with crossfade dissolve transitions
3. Output: smooth, professional-looking property video

Usage:
  python3 property_montage.py \
    --images photo1.jpg photo2.jpg ... \
    --output montage.mp4 \
    --duration-per-image 3.0 \
    --fade-duration 0.5 \
    --resolution 1080x1920
"""

import argparse
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile

VIDEO_GEN_SCRIPTS = os.path.join(os.path.expanduser("~"), ".claude", "skills", "video-gen", "scripts")
sys.path.insert(0, VIDEO_GEN_SCRIPTS)
from utils import get_video_info


def get_image_dimensions(image_path):
    """Get image width and height via ffprobe."""
    cmd = [
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "json", image_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return None, None
    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    if streams:
        return int(streams[0]["width"]), int(streams[0]["height"])
    return None, None


def ken_burns_segment(image_path, output_path, duration=3.0, fps=30,
                      target_w=1080, target_h=1920, effect="random", seed=None):
    """Create a single Ken Burns video segment from a still image.

    The image is scaled to FILL the target frame (no black bars), then
    a slow zoom or pan is applied over the duration.

    Effects:
      zoom_in:   slow zoom from 100% to 112%
      zoom_out:  slow zoom from 112% to 100%
      pan_left:  horizontal pan right-to-left
      pan_right: horizontal pan left-to-right
      random:    pick one randomly

    Returns output_path on success, None on failure.
    """
    rng = random.Random(seed)
    effects = ["zoom_in", "zoom_out", "pan_left", "pan_right"]
    if effect == "random":
        effect = rng.choice(effects)

    total_frames = int(duration * fps)

    # Get source image dimensions
    src_w, src_h = get_image_dimensions(image_path)
    if not src_w or not src_h:
        print(f"  ERROR: Cannot read image dimensions: {image_path}", file=sys.stderr)
        return None

    # Strategy: scale image to COVER the target frame with overscan margin,
    # then center-crop to exact target aspect ratio. This ensures zoompan
    # works on a correctly-proportioned input — no stretching/squishing.
    #
    # The overscan gives zoompan room for zoom/pan movement within the crop.
    overscan = 1.20  # 20% extra for movement room

    # Overscan dimensions (zoompan input size — same AR as target)
    os_w = int(target_w * overscan)
    os_h = int(target_h * overscan)
    # Ensure even dimensions for h264
    os_w = os_w + (os_w % 2)
    os_h = os_h + (os_h % 2)

    # Scale to cover overscan dimensions, then center-crop to exact overscan size.
    # force_original_aspect_ratio=increase ensures the image FILLS (covers) the frame.
    # Then crop trims excess, preserving center and correct aspect ratio.
    scale_crop = (
        f"scale={os_w}:{os_h}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={os_w}:{os_h}"
    )

    # Build zoompan expression based on effect.
    # Because the input to zoompan is now exactly os_w x os_h (same AR as target),
    # zoom=1.0 maps the full input to the output without distortion.
    # Zoom > 1.0 crops further in, zoom < 1.0 would show black (not used).
    if effect == "zoom_in":
        # Slow zoom from 1.0 to 1.15 — starts full overscan view, ends tighter
        z_expr = f"min(1.0+0.15*on/{total_frames},1.15)"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"
    elif effect == "zoom_out":
        # Slow zoom from 1.15 to 1.0 — starts tight, pulls back to full view
        z_expr = f"max(1.15-0.15*on/{total_frames},1.0)"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"
    elif effect == "pan_left":
        # Horizontal pan right-to-left at slight zoom (1.08) to ensure coverage
        z_expr = "1.08"
        x_expr = f"(iw/zoom-{target_w})*(1-on/{total_frames})"
        y_expr = f"(ih/zoom-{target_h})/2"
    elif effect == "pan_right":
        # Horizontal pan left-to-right at slight zoom (1.08)
        z_expr = "1.08"
        x_expr = f"(iw/zoom-{target_w})*on/{total_frames}"
        y_expr = f"(ih/zoom-{target_h})/2"
    else:
        z_expr = "1.0"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"

    vf = (
        f"{scale_crop},"
        f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}'"
        f":d={total_frames}:s={target_w}x{target_h}:fps={fps},"
        f"format=yuv420p"
    )

    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-i", image_path,
        "-t", str(duration),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        output_path
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  ERROR: Ken Burns failed for {os.path.basename(image_path)}: {result.stderr[-300:]}", file=sys.stderr)
        return None

    return output_path


def concat_with_xfade(segments, output_path, fade_duration=0.5):
    """Concatenate video segments with crossfade transitions.

    Uses ffmpeg's xfade filter to create smooth dissolves between segments.
    Returns output_path on success, None on failure.
    """
    if not segments:
        print("ERROR: No segments to concatenate", file=sys.stderr)
        return None

    if len(segments) == 1:
        shutil.copy(segments[0], output_path)
        return output_path

    # Get durations of all segments
    durations = []
    for seg in segments:
        info = get_video_info(seg)
        durations.append(info["duration"])

    # Build xfade filter chain
    inputs = []
    for seg in segments:
        inputs.extend(["-i", seg])

    filter_parts = []
    prev_label = "0:v"
    cumulative_offset = 0

    for i in range(1, len(segments)):
        offset = cumulative_offset + durations[i - 1] - fade_duration
        out_label = f"v{i}"

        if i == len(segments) - 1:
            # Last xfade — no output label needed
            filter_parts.append(
                f"[{prev_label}][{i}:v]xfade=transition=fade:duration={fade_duration}:offset={offset:.3f}"
            )
        else:
            filter_parts.append(
                f"[{prev_label}][{i}:v]xfade=transition=fade:duration={fade_duration}:offset={offset:.3f}[{out_label}]"
            )
            prev_label = out_label

        cumulative_offset = offset

    filter_complex = ";".join(filter_parts)

    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", filter_complex,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        output_path
    ]

    result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if result.returncode != 0:
        print(f"ERROR: xfade concat failed: {result.stderr[-500:]}", file=sys.stderr)
        return None

    return output_path


def build_property_montage(images, output_path, duration_per_image=3.0,
                           fade_duration=0.5, fps=30, resolution="1080x1920",
                           effects=None):
    """Build a full property montage with Ken Burns + crossfade transitions.

    Args:
        images: List of image file paths in order.
        output_path: Output MP4 path.
        duration_per_image: Seconds each image is shown (default 3.0).
        fade_duration: Crossfade duration in seconds (default 0.5).
        fps: Output frame rate (default 30).
        resolution: Output resolution WxH (default 1080x1920).
        effects: Optional list of effect names per image. If None, random.

    Returns output_path on success, None on failure.
    """
    if not images:
        print("ERROR: No images provided", file=sys.stderr)
        return None

    for img in images:
        if not os.path.exists(img):
            print(f"ERROR: Image not found: {img}", file=sys.stderr)
            return None

    w, h = resolution.split("x")
    target_w, target_h = int(w), int(h)

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

    # Create temp directory for segments
    tmp_dir = tempfile.mkdtemp(prefix="kb_montage_")

    print(f"\n{'='*60}")
    print(f"PROPERTY MONTAGE (Ken Burns + Crossfade)")
    print(f"{'='*60}")
    print(f"  Images: {len(images)}")
    print(f"  Duration/image: {duration_per_image}s")
    print(f"  Crossfade: {fade_duration}s")
    print(f"  Resolution: {target_w}x{target_h}")
    expected = len(images) * duration_per_image - (len(images) - 1) * fade_duration
    print(f"  Expected total: ~{expected:.1f}s")
    print(f"{'='*60}")

    try:
        # Step 1: Generate Ken Burns segments
        segments = []
        for i, img in enumerate(images):
            effect = effects[i] if effects and i < len(effects) else "random"
            seg_path = os.path.join(tmp_dir, f"seg_{i:03d}.mp4")

            print(f"  [{i+1}/{len(images)}] {os.path.basename(img)} ({effect})...", end=" ", flush=True)
            result = ken_burns_segment(
                img, seg_path,
                duration=duration_per_image,
                fps=fps,
                target_w=target_w,
                target_h=target_h,
                effect=effect,
                seed=i * 42
            )
            if result:
                segments.append(result)
                print("OK")
            else:
                print("FAILED")

        if not segments:
            print("ERROR: No segments generated", file=sys.stderr)
            return None

        print(f"\n  Generated {len(segments)}/{len(images)} segments")

        # Step 2: Concatenate with crossfade
        print(f"  Concatenating with {fade_duration}s crossfade transitions...")
        result = concat_with_xfade(segments, output_path, fade_duration=fade_duration)

        if result:
            info = get_video_info(output_path)
            size_mb = os.path.getsize(output_path) / 1024 / 1024
            print(f"\n  Output: {os.path.basename(output_path)}")
            print(f"  Duration: {info['duration']:.1f}s")
            print(f"  Resolution: {info['width']}x{info['height']}")
            print(f"  Size: {size_mb:.1f} MB")
            return output_path
        else:
            return None

    finally:
        # Clean up temp segments
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Property montage with Ken Burns effect and crossfade transitions"
    )
    parser.add_argument("--images", nargs="+", required=True,
                        help="List of image paths in order")
    parser.add_argument("--output", required=True, help="Output video path")
    parser.add_argument("--duration", type=float, default=3.0,
                        help="Seconds per image (default: 3.0)")
    parser.add_argument("--fade", type=float, default=0.5,
                        help="Crossfade duration in seconds (default: 0.5)")
    parser.add_argument("--fps", type=int, default=30,
                        help="Output frame rate (default: 30)")
    parser.add_argument("--resolution", default="1080x1920",
                        help="Output resolution WxH (default: 1080x1920)")
    parser.add_argument("--effects", nargs="+", default=None,
                        help="Effect per image: zoom_in, zoom_out, pan_left, pan_right, random")

    args = parser.parse_args()

    result = build_property_montage(
        args.images, args.output,
        duration_per_image=args.duration,
        fade_duration=args.fade,
        fps=args.fps,
        resolution=args.resolution,
        effects=args.effects
    )

    if not result:
        sys.exit(1)

    summary = {
        "output": os.path.abspath(args.output),
        "images": len(args.images),
        "duration_per_image": args.duration,
        "fade_duration": args.fade,
    }
    print(json.dumps(summary))
