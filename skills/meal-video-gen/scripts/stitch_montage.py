#!/usr/bin/env python3
"""
Stitch a rapid-cut montage video from a sequence of still images.
Creates the "What I Eat in a Day" TikTok format: fast overhead food shots
with hard cuts, ~0.75s per image, 9:16 aspect ratio.

Supports:
- Center-crop fill mode (no black bars) — default
- Ken Burns slow-zoom animation per image
- Legacy pad mode (black bars) for backward compatibility
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile

VIDEO_GEN_SCRIPTS = os.path.join(os.path.expanduser("~"), ".claude", "skills", "video-gen", "scripts")
sys.path.insert(0, VIDEO_GEN_SCRIPTS)
from utils import get_video_info


def images_to_montage(images, output_path, duration_per_image=0.75,
                      fps=30, resolution="1080x1920", fade_ms=50,
                      ken_burns=False, fill=True):
    """Create a rapid-cut montage video from a list of images.

    Args:
        images: List of image file paths (in order).
        output_path: Output MP4 path.
        duration_per_image: Seconds each image is shown (default 0.75).
        fps: Output frame rate (default 30).
        resolution: Output resolution WxH (default 1080x1920 for 9:16).
        fade_ms: Milliseconds of cross-fade between images (default 50).
        ken_burns: If True, apply slow center-zoom per image.
        fill: If True, center-crop to fill frame (no black bars).
              If False, pad with black bars (legacy mode).

    Returns:
        output_path on success, None on failure.
    """
    if not images:
        print("ERROR: No images provided", file=sys.stderr)
        return None

    for img in images:
        if not os.path.exists(img):
            print(f"ERROR: Image not found: {img}", file=sys.stderr)
            return None

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

    w, h = resolution.split("x")
    w_int, h_int = int(w), int(h)

    if ken_burns:
        return _montage_ken_burns(images, output_path, duration_per_image,
                                  fps, w_int, h_int)
    elif fill:
        return _montage_fill(images, output_path, duration_per_image,
                             fps, w_int, h_int)
    else:
        return _montage_pad(images, output_path, duration_per_image,
                            fps, w_int, h_int)


def _montage_fill(images, output_path, duration_per_image, fps, w, h):
    """Montage with center-crop fill (no black bars)."""
    concat_file = output_path + ".concat.txt"
    try:
        with open(concat_file, "w") as f:
            for img in images:
                f.write(f"file '{os.path.abspath(img)}'\n")
                f.write(f"duration {duration_per_image}\n")
            f.write(f"file '{os.path.abspath(images[-1])}'\n")

        # Center-crop: scale UP to fill, then crop to exact size
        filter_str = (
            f"scale={w}:{h}:force_original_aspect_ratio=increase,"
            f"crop={w}:{h},setsar=1,format=yuv420p"
        )

        cmd = [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", concat_file,
            "-vf", filter_str,
            "-r", str(fps),
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            output_path
        ]

        print(f"  Stitching {len(images)} images @ {duration_per_image}s each (center-crop fill)...")
        result = subprocess.run(cmd, capture_output=True, text=True)

        if result.returncode != 0:
            print(f"  ERROR: ffmpeg failed: {result.stderr[-500:]}", file=sys.stderr)
            return None

        return _verify_output(output_path, len(images), duration_per_image)

    finally:
        if os.path.exists(concat_file):
            os.remove(concat_file)


def _montage_pad(images, output_path, duration_per_image, fps, w, h):
    """Montage with black bar padding (legacy mode)."""
    concat_file = output_path + ".concat.txt"
    try:
        with open(concat_file, "w") as f:
            for img in images:
                f.write(f"file '{os.path.abspath(img)}'\n")
                f.write(f"duration {duration_per_image}\n")
            f.write(f"file '{os.path.abspath(images[-1])}'\n")

        filter_str = (
            f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,"
            f"setsar=1,format=yuv420p"
        )

        cmd = [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", concat_file,
            "-vf", filter_str,
            "-r", str(fps),
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            output_path
        ]

        print(f"  Stitching {len(images)} images @ {duration_per_image}s each (padded)...")
        result = subprocess.run(cmd, capture_output=True, text=True)

        if result.returncode != 0:
            print(f"  ERROR: ffmpeg failed: {result.stderr[-500:]}", file=sys.stderr)
            return None

        return _verify_output(output_path, len(images), duration_per_image)

    finally:
        if os.path.exists(concat_file):
            os.remove(concat_file)


def _montage_ken_burns(images, output_path, duration_per_image, fps, w, h):
    """Montage with per-image Ken Burns center-zoom effect.

    Each image gets a slow zoom-in centered on the middle of the image.
    No black bars — images fill the full frame via zoompan.
    """
    frames_per_image = int(duration_per_image * fps)
    # Zoom rate: ~5% zoom over the duration of each image
    zoom_increment = 0.05 / frames_per_image

    clips = []
    tmp_dir = tempfile.mkdtemp(prefix="kb_montage_")

    try:
        print(f"  Stitching {len(images)} images @ {duration_per_image}s each (Ken Burns center-zoom)...")

        for i, img in enumerate(images):
            clip_path = os.path.join(tmp_dir, f"clip_{i:04d}.mp4")

            # zoompan: slow zoom in from 1.0x to ~1.05x, centered
            # z: zoom factor increases linearly
            # x/y: always centered (iw/2 - iw/zoom/2)
            # d: number of frames
            # s: output size
            zoom_expr = f"min(zoom+{zoom_increment:.6f},1.5)"
            filter_str = (
                f"zoompan=z='{zoom_expr}':"
                f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"d={frames_per_image}:s={w}x{h}:fps={fps},"
                f"setsar=1,format=yuv420p"
            )

            cmd = [
                "ffmpeg", "-y",
                "-loop", "1", "-i", os.path.abspath(img),
                "-vf", filter_str,
                "-t", str(duration_per_image),
                "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                "-pix_fmt", "yuv420p",
                clip_path
            ]

            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0:
                print(f"  ERROR: Ken Burns failed for image {i}: {result.stderr[-300:]}",
                      file=sys.stderr)
                return None
            clips.append(clip_path)

            if (i + 1) % 10 == 0 or i == len(images) - 1:
                print(f"    Processed {i + 1}/{len(images)} images...")

        # Concat all clips
        concat_file = os.path.join(tmp_dir, "concat.txt")
        with open(concat_file, "w") as f:
            for clip in clips:
                f.write(f"file '{clip}'\n")

        cmd = [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", concat_file,
            "-c", "copy",
            "-movflags", "+faststart",
            output_path
        ]

        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"  ERROR: Concat failed: {result.stderr[-500:]}", file=sys.stderr)
            return None

        return _verify_output(output_path, len(images), duration_per_image)

    finally:
        # Cleanup temp clips
        for clip in clips:
            if os.path.exists(clip):
                os.remove(clip)
        concat_file = os.path.join(tmp_dir, "concat.txt")
        if os.path.exists(concat_file):
            os.remove(concat_file)
        try:
            os.rmdir(tmp_dir)
        except OSError:
            pass


def _verify_output(output_path, num_images, duration_per_image):
    """Verify and print output info."""
    info = get_video_info(output_path)
    size_mb = os.path.getsize(output_path) / 1024 / 1024
    expected_duration = num_images * duration_per_image

    print(f"  Output: {os.path.basename(output_path)}")
    print(f"  Duration: {info['duration']:.1f}s (expected ~{expected_duration:.1f}s)")
    print(f"  Resolution: {info['width']}x{info['height']}")
    print(f"  Size: {size_mb:.1f} MB")

    return output_path


def build_montage_from_manifest(manifest_path, output_path,
                                duration_per_image=0.75, fps=30):
    """Build a montage from a meal_manifest.json file.

    For 'plated' mode meals: uses the plated image.
    For 'ingredients-to-plate' mode meals: uses ingredients then plated (2 shots per meal).
    """
    with open(manifest_path) as f:
        manifest = json.load(f)

    images = []
    for meal in manifest.get("meals", []):
        if not meal.get("success"):
            continue

        mode = meal.get("mode", "plated")
        if mode == "ingredients-to-plate":
            ing = meal.get("ingredients_image")
            plated = meal.get("plated_image")
            if ing and os.path.exists(ing):
                images.append(ing)
            if plated and os.path.exists(plated):
                images.append(plated)
        else:
            plated = meal.get("plated_image")
            if plated and os.path.exists(plated):
                images.append(plated)

    if not images:
        print("ERROR: No valid images found in manifest", file=sys.stderr)
        return None

    print(f"\n{'='*60}")
    print(f"MEAL MONTAGE")
    print(f"{'='*60}")
    print(f"  Images: {len(images)}")
    print(f"  Duration/image: {duration_per_image}s")
    print(f"  Expected total: {len(images) * duration_per_image:.1f}s")
    print(f"{'='*60}")

    return images_to_montage(images, output_path,
                             duration_per_image=duration_per_image, fps=fps)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Stitch images into a rapid-cut montage video"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--images", nargs="+", help="List of image paths in order")
    group.add_argument("--manifest", help="Path to meal_manifest.json from generate_meal_images.py")

    parser.add_argument("--output", required=True, help="Output video path")
    parser.add_argument("--duration", type=float, default=0.75,
                        help="Seconds per image (default: 0.75)")
    parser.add_argument("--fps", type=int, default=30,
                        help="Output frame rate (default: 30)")
    parser.add_argument("--resolution", default="1080x1920",
                        help="Output resolution WxH (default: 1080x1920)")
    parser.add_argument("--ken-burns", action="store_true",
                        help="Apply Ken Burns slow center-zoom per image")
    parser.add_argument("--pad", action="store_true",
                        help="Use black bar padding instead of center-crop fill")
    args = parser.parse_args()

    if args.manifest:
        if not os.path.exists(args.manifest):
            print(f"ERROR: Manifest not found: {args.manifest}", file=sys.stderr)
            sys.exit(1)
        result = build_montage_from_manifest(
            args.manifest, args.output,
            duration_per_image=args.duration, fps=args.fps
        )
    else:
        result = images_to_montage(
            args.images, args.output,
            duration_per_image=args.duration, fps=args.fps,
            resolution=args.resolution,
            ken_burns=args.ken_burns,
            fill=not args.pad,
        )

    if not result:
        sys.exit(1)

    mode = "ken_burns" if args.ken_burns else ("pad" if args.pad else "fill")
    summary = {
        "output": os.path.abspath(args.output),
        "images": len(args.images) if args.images else "from_manifest",
        "duration_per_image": args.duration,
        "mode": mode,
    }
    print(json.dumps(summary))
