#!/usr/bin/env python3
"""
Composite a green screen clip over a background image using ffmpeg's colorkey filter.
Background can be a user-provided photo or an AI-generated image via Nano Banana Pro.
Supports Ken Burns (zoom) animation on the background, configurable clip scale/position,
and colorkey tuning parameters.
"""

import argparse
import json
import math
import os
import subprocess
import sys
import time

# Resolve skill paths: prefer openclaw workspace, fall back to ~/.claude/skills/
_OPENCLAW_SKILLS = os.path.join(os.path.expanduser("~"), ".openclaw", "workspace", "skills")
_CLAUDE_SKILLS = os.path.join(os.path.expanduser("~"), ".claude", "skills")
_SKILLS_BASE = _OPENCLAW_SKILLS if os.path.isdir(_OPENCLAW_SKILLS) else _CLAUDE_SKILLS

# Import shared utilities from video-gen
VIDEO_GEN_SCRIPTS = os.path.join(_SKILLS_BASE, "video-gen", "scripts")
sys.path.insert(0, VIDEO_GEN_SCRIPTS)
from utils import get_video_info

# Import image generation from meme-gen
MEME_GEN_SCRIPTS = os.path.join(_SKILLS_BASE, "meme-gen", "scripts")
sys.path.insert(0, MEME_GEN_SCRIPTS)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_SIMILARITY = 0.80
DEFAULT_BLEND = 0.30
DEFAULT_COLOR = "0x00FF00"
DEFAULT_CLIP_SCALE = 0.5
DEFAULT_POSITION = "bottom_quarter"
DEFAULT_RESOLUTION = "1080x1920"
DEFAULT_FPS = 30
KEN_BURNS_ZOOM = 1.10  # 10% zoom over duration
KEN_BURNS_OVERSCAN = 1.1  # Generate background 10% larger for crop room

# Minimum clip pixel dimensions (landscape meme clips must be at least this wide)
MIN_CLIP_WIDTH = 983
MIN_CLIP_HEIGHT = 410

# Aggressive colorkey preset for clips with very bright/uneven green
AGGRESSIVE_SIMILARITY = 0.90
AGGRESSIVE_BLEND = 0.40

# Conservative colorkey preset for clips with green elements to preserve
CONSERVATIVE_SIMILARITY = 0.40
CONSERVATIVE_BLEND = 0.15


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------


def parse_resolution(res_str):
    """Parse 'WxH' string into (width, height)."""
    parts = res_str.lower().split("x")
    if len(parts) != 2:
        print(f"ERROR: Invalid resolution '{res_str}'. Use WxH format (e.g., 1080x1920)", file=sys.stderr)
        sys.exit(1)
    return int(parts[0]), int(parts[1])


def calculate_clip_dimensions(clip_w, clip_h, out_w, out_h, clip_scale=0.5):
    """Scale clip to fill clip_scale fraction of output frame, preserving aspect ratio.

    Enforces minimum dimensions (MIN_CLIP_WIDTH x MIN_CLIP_HEIGHT) to prevent
    tiny meme clips. Returns (scaled_w, scaled_h) both forced to even numbers.
    """
    target_w = out_w * clip_scale
    target_h = out_h * clip_scale
    scale = min(target_w / clip_w, target_h / clip_h)
    scaled_w = int(clip_w * scale)
    scaled_h = int(clip_h * scale)

    # Enforce minimum pixel dimensions — meme clips must be large enough to read
    if scaled_w < MIN_CLIP_WIDTH or scaled_h < MIN_CLIP_HEIGHT:
        # Scale up to meet minimums while preserving aspect ratio
        scale_up_w = MIN_CLIP_WIDTH / scaled_w if scaled_w < MIN_CLIP_WIDTH else 1.0
        scale_up_h = MIN_CLIP_HEIGHT / scaled_h if scaled_h < MIN_CLIP_HEIGHT else 1.0
        scale_up = max(scale_up_w, scale_up_h)
        scaled_w = int(scaled_w * scale_up)
        scaled_h = int(scaled_h * scale_up)
        # But don't exceed the output frame
        if scaled_w > out_w:
            ratio = out_w / scaled_w
            scaled_w = out_w
            scaled_h = int(scaled_h * ratio)
        if scaled_h > out_h:
            ratio = out_h / scaled_h
            scaled_h = out_h
            scaled_w = int(scaled_w * ratio)

    # Force even dimensions for ffmpeg
    scaled_w += scaled_w % 2
    scaled_h += scaled_h % 2
    return scaled_w, scaled_h


def calculate_position(position, clip_w, clip_h, out_w, out_h):
    """Return (x, y) for the overlay filter.

    Supported positions: center, bottom, top, or 'x,y' custom coordinates.
    """
    if position == "center":
        x = (out_w - clip_w) // 2
        y = (out_h - clip_h) // 2
    elif position == "bottom":
        x = (out_w - clip_w) // 2
        y = out_h - clip_h
    elif position == "top":
        x = (out_w - clip_w) // 2
        y = 0
    elif position == "bottom_quarter":
        # Middle of the bottom 25% of the frame (75%-100% range)
        x = (out_w - clip_w) // 2
        y = int(out_h * 0.75) + (int(out_h * 0.25) - clip_h) // 2
    elif position == "top_quarter":
        # Middle of the top 25% of the frame (0%-25% range)
        x = (out_w - clip_w) // 2
        y = (int(out_h * 0.25) - clip_h) // 2
    elif position == "center_bottom":
        # Centered horizontally, in the lower third
        x = (out_w - clip_w) // 2
        y = int(out_h * 0.67) - clip_h // 2
    elif position == "center_top":
        # Centered horizontally, in the upper third
        x = (out_w - clip_w) // 2
        y = int(out_h * 0.33) - clip_h // 2
    elif position == "bottom_left":
        x = 0
        y = out_h - clip_h
    elif position == "bottom_right":
        x = out_w - clip_w
        y = out_h - clip_h
    elif position == "top_left":
        x = 0
        y = 0
    elif position == "top_right":
        x = out_w - clip_w
        y = 0
    else:
        # Try parsing as x,y
        try:
            parts = position.split(",")
            x = int(parts[0])
            y = int(parts[1])
        except (ValueError, IndexError):
            print(f"WARNING: Unknown position '{position}', defaulting to center", file=sys.stderr)
            x = (out_w - clip_w) // 2
            y = (out_h - clip_h) // 2
    # Clamp to valid range — ensure clip stays fully on screen
    x = max(0, min(x, out_w - clip_w))
    y = max(0, min(y, out_h - clip_h))

    # HARD RULE: On portrait (1080x1920) output, meme clip must be in y: 700-1200 range
    # This keeps it in the TikTok-visible safe zone (not buried at bottom, not too high)
    if out_h >= 1920 and position not in ("top", "top_quarter", "center_top", "top_left", "top_right"):
        if y > 1200:
            y = min(1200, out_h - clip_h)
        if y < 700 and position not in ("center",):
            y = max(700, 0)

    return x, y


# ---------------------------------------------------------------------------
# Filter chain builder
# ---------------------------------------------------------------------------


def build_filter_chain(clip_info, out_w, out_h, clip_scale, position, similarity,
                       blend, color, ken_burns, fps):
    """Build the complete ffmpeg filter_complex string.

    Input 0 = background image, Input 1 = green screen clip.

    Returns the filter_complex string.
    """
    clip_w = clip_info["width"]
    clip_h = clip_info["height"]
    duration = clip_info["duration"]
    total_frames = int(math.ceil(duration * fps))

    # Calculate scaled clip dimensions
    scaled_w, scaled_h = calculate_clip_dimensions(clip_w, clip_h, out_w, out_h, clip_scale)

    # Calculate overlay position based on scaled dimensions
    ov_x, ov_y = calculate_position(position, scaled_w, scaled_h, out_w, out_h)

    # Foreground: colorkey to remove green, then scale
    fg_filter = (
        f"[1:v]colorkey={color}:{similarity}:{blend},"
        f"scale={scaled_w}:{scaled_h}:flags=lanczos[fg]"
    )

    if ken_burns:
        # Ken Burns: scale background larger, then use zoompan for slow zoom
        overscan_w = int(out_w * KEN_BURNS_OVERSCAN)
        overscan_h = int(out_h * KEN_BURNS_OVERSCAN)
        # Force even
        overscan_w += overscan_w % 2
        overscan_h += overscan_h % 2

        # zoompan rate: how much zoom per frame to reach KEN_BURNS_ZOOM over total_frames
        zoom_rate = (KEN_BURNS_ZOOM - 1.0) / max(total_frames, 1)

        bg_filter = (
            f"[0:v]scale={overscan_w}:{overscan_h}:force_original_aspect_ratio=increase,"
            f"crop={overscan_w}:{overscan_h},setsar=1,"
            f"zoompan=z='min({KEN_BURNS_ZOOM},1.0+{zoom_rate:.8f}*on)'"
            f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d={total_frames}:s={out_w}x{out_h}:fps={fps}[bg]"
        )
    else:
        # Static background: scale to fill, crop to exact size
        bg_filter = (
            f"[0:v]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
            f"crop={out_w}:{out_h},setsar=1,fps={fps}[bg]"
        )

    # Overlay composite
    overlay_filter = f"[bg][fg]overlay={ov_x}:{ov_y}:shortest=1[out]"

    filter_complex = f"{bg_filter};{fg_filter};{overlay_filter}"
    return filter_complex


# ---------------------------------------------------------------------------
# AI Background generation
# ---------------------------------------------------------------------------


def generate_ai_background(prompt, output_path, model="nanobanana", aspect_ratio="9:16", seed=42):
    """Generate background image using Nano Banana Pro via meme-gen's generate_base_image."""
    from generate_base_image import generate_base_image

    print(f"{'=' * 60}")
    print(f"AI BACKGROUND GENERATION")
    print(f"{'=' * 60}")
    print(f"  Prompt: {prompt[:100]}{'...' if len(prompt) > 100 else ''}")
    print(f"  Model:  {model}")
    print(f"  Aspect: {aspect_ratio}")
    print(f"  Seed:   {seed}")
    print(f"{'=' * 60}")

    result = generate_base_image(
        prompt=prompt,
        output_path=output_path,
        aspect_ratio=aspect_ratio,
        seed=seed,
        model=model,
    )

    if not result:
        print("ERROR: AI background generation failed!", file=sys.stderr)
        sys.exit(1)

    return result


# ---------------------------------------------------------------------------
# Main composite function
# ---------------------------------------------------------------------------


def composite_greenscreen(clip_path, background_path, output_path, resolution="1080x1920",
                          position="center", clip_scale=0.8, similarity=0.30, blend=0.10,
                          color="0x00FF00", ken_burns=False, fps=30):
    """Composite a green screen clip over a background image.

    Args:
        clip_path: Path to the green screen video clip.
        background_path: Path to the background image.
        output_path: Path for the output video.
        resolution: Output resolution as 'WxH' (default: 1080x1920).
        position: Clip position - center, bottom, top, or 'x,y'.
        clip_scale: Fraction of output frame the clip fills (0.1-1.0).
        similarity: Colorkey green similarity threshold (0.01-1.0).
        blend: Colorkey edge blend/softness (0.0-1.0).
        color: Colorkey target color (default: 0x00FF00).
        ken_burns: Enable slow zoom animation on background.
        fps: Output frame rate (default: 30).

    Returns:
        output_path on success, None on failure.
    """
    out_w, out_h = parse_resolution(resolution)

    # Get clip metadata
    clip_info = get_video_info(clip_path)

    # Detect audio in clip
    try:
        audio_probe = subprocess.run(
            ["ffprobe", "-v", "quiet", "-select_streams", "a",
             "-show_entries", "stream=codec_name", "-of", "csv=p=0", clip_path],
            capture_output=True, text=True, timeout=10
        )
        clip_info["has_audio"] = bool(audio_probe.stdout.strip())
    except Exception:
        clip_info["has_audio"] = False

    print(f"{'=' * 60}")
    print(f"GREEN SCREEN COMPOSITE")
    print(f"{'=' * 60}")
    print(f"  Clip:       {os.path.basename(clip_path)}")
    print(f"  Clip size:  {clip_info['width']}x{clip_info['height']} ({clip_info['duration']:.1f}s, {clip_info['fps']}fps)")
    print(f"  Background: {os.path.basename(background_path)}")
    print(f"  Output:     {resolution} @ {fps}fps")
    print(f"  Position:   {position}")
    print(f"  Clip scale: {clip_scale}")
    print(f"  Colorkey:   color={color} sim={similarity} blend={blend}")
    print(f"  Ken Burns:  {'YES' if ken_burns else 'NO'}")
    print(f"{'=' * 60}")

    start_time = time.time()

    # Build filter chain
    filter_complex = build_filter_chain(
        clip_info=clip_info,
        out_w=out_w, out_h=out_h,
        clip_scale=clip_scale,
        position=position,
        similarity=similarity,
        blend=blend,
        color=color,
        ken_burns=ken_burns,
        fps=fps,
    )

    # Ensure output directory exists
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

    # Build ffmpeg command
    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-i", background_path,      # Input 0: background image (looped)
        "-i", clip_path,                            # Input 1: green screen clip
        "-filter_complex", filter_complex,
        "-map", "[out]",
        "-map", "1:a?",                             # Map audio from clip if present (? = optional)
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        "-shortest",
        output_path
    ]

    print(f"\n  Running ffmpeg composite...")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)

    elapsed = time.time() - start_time

    if result.returncode != 0:
        print(f"  ERROR: ffmpeg failed ({result.returncode})", file=sys.stderr)
        # Show last 500 chars of stderr for debugging
        stderr_tail = result.stderr[-500:] if result.stderr else "no stderr"
        print(f"  {stderr_tail}", file=sys.stderr)
        return None

    if not os.path.exists(output_path):
        print(f"  ERROR: Output file not created", file=sys.stderr)
        return None

    # Output summary
    output_info = get_video_info(output_path)
    size_mb = os.path.getsize(output_path) / 1024 / 1024

    print(f"{'=' * 60}")
    print(f"  Output:     {os.path.abspath(output_path)}")
    print(f"  Duration:   {output_info['duration']:.1f}s")
    print(f"  Resolution: {output_info['width']}x{output_info['height']}")
    print(f"  Size:       {size_mb:.1f} MB")
    print(f"  Time:       {elapsed:.1f}s")
    print(f"{'=' * 60}")

    # Calculate scaled clip dims for summary
    scaled_w, scaled_h = calculate_clip_dimensions(
        clip_info["width"], clip_info["height"], out_w, out_h, clip_scale
    )

    summary = {
        "output": os.path.abspath(output_path),
        "clip": os.path.basename(clip_path),
        "background": os.path.basename(background_path),
        "duration_s": round(output_info["duration"], 2),
        "resolution": f"{output_info['width']}x{output_info['height']}",
        "size_mb": round(size_mb, 2),
        "clip_scaled": f"{scaled_w}x{scaled_h}",
        "clip_original": f"{clip_info['width']}x{clip_info['height']}",
        "has_audio": clip_info.get("has_audio", False),
        "ken_burns": ken_burns,
        "elapsed_s": round(elapsed, 1),
    }
    print(json.dumps(summary))
    return output_path


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser(
        description="Composite a green screen clip over a background image"
    )
    parser.add_argument("--clip", required=True,
                        help="Path to the green screen video clip")
    parser.add_argument("--background", default=None,
                        help="Path to background image (mutually exclusive with --prompt)")
    parser.add_argument("--prompt", default=None,
                        help="AI prompt to generate background (mutually exclusive with --background)")
    parser.add_argument("--output", required=True,
                        help="Output video path")
    parser.add_argument("--resolution", default=DEFAULT_RESOLUTION,
                        help=f"Output resolution WxH (default: {DEFAULT_RESOLUTION})")
    parser.add_argument("--position", default=DEFAULT_POSITION,
                        help=f"Clip position: center, bottom, top, or x,y (default: {DEFAULT_POSITION})")
    parser.add_argument("--clip-scale", type=float, default=DEFAULT_CLIP_SCALE,
                        help=f"How much of frame clip fills, 0.1-1.0 (default: {DEFAULT_CLIP_SCALE})")
    parser.add_argument("--similarity", type=float, default=DEFAULT_SIMILARITY,
                        help=f"Colorkey green threshold, 0.01-1.0 (default: {DEFAULT_SIMILARITY})")
    parser.add_argument("--blend", type=float, default=DEFAULT_BLEND,
                        help=f"Colorkey edge softness, 0.0-1.0 (default: {DEFAULT_BLEND})")
    parser.add_argument("--color", default=DEFAULT_COLOR,
                        help=f"Colorkey target color (default: {DEFAULT_COLOR})")
    parser.add_argument("--ken-burns", action="store_true",
                        help="Enable subtle background zoom animation")
    parser.add_argument("--model", default="nanobanana",
                        choices=["nanobanana", "seedream"],
                        help="Model for AI background generation (default: nanobanana)")
    parser.add_argument("--seed", type=int, default=42,
                        help="Random seed for AI background (default: 42)")
    parser.add_argument("--fps", type=int, default=DEFAULT_FPS,
                        help=f"Output frame rate (default: {DEFAULT_FPS})")
    parser.add_argument("--aggressive-key", action="store_true",
                        help=f"Use aggressive colorkey settings (sim={AGGRESSIVE_SIMILARITY}, "
                             f"blend={AGGRESSIVE_BLEND}) for clips with very bright/uneven green")
    parser.add_argument("--conservative-key", action="store_true",
                        help=f"Use conservative colorkey settings (sim={CONSERVATIVE_SIMILARITY}, "
                             f"blend={CONSERVATIVE_BLEND}) for clips with green elements to preserve")

    args = parser.parse_args()

    # Apply presets (override --similarity and --blend)
    if args.aggressive_key:
        args.similarity = AGGRESSIVE_SIMILARITY
        args.blend = AGGRESSIVE_BLEND
        print(f"  Using aggressive colorkey: similarity={args.similarity}, blend={args.blend}")
    elif args.conservative_key:
        args.similarity = CONSERVATIVE_SIMILARITY
        args.blend = CONSERVATIVE_BLEND
        print(f"  Using conservative colorkey: similarity={args.similarity}, blend={args.blend}")

    # Validate inputs
    if not os.path.exists(args.clip):
        print(f"ERROR: Clip not found: {args.clip}", file=sys.stderr)
        sys.exit(1)

    if not args.background and not args.prompt:
        print("ERROR: Provide either --background (image path) or --prompt (AI generation)", file=sys.stderr)
        sys.exit(1)

    if args.background and args.prompt:
        print("ERROR: --background and --prompt are mutually exclusive", file=sys.stderr)
        sys.exit(1)

    if args.clip_scale < 0.1 or args.clip_scale > 1.0:
        print("ERROR: --clip-scale must be between 0.1 and 1.0", file=sys.stderr)
        sys.exit(1)

    # Determine background
    background_path = args.background

    if args.prompt:
        # Generate AI background
        work_dir = os.path.dirname(os.path.abspath(args.output))
        os.makedirs(work_dir, exist_ok=True)
        background_path = os.path.join(work_dir, "ai_background.jpg")

        # Determine aspect ratio from resolution
        out_w, out_h = parse_resolution(args.resolution)
        if out_w > out_h:
            aspect = "16:9"
        elif out_h > out_w:
            aspect = "9:16"
        else:
            aspect = "1:1"

        generate_ai_background(
            prompt=args.prompt,
            output_path=background_path,
            model=args.model,
            aspect_ratio=aspect,
            seed=args.seed,
        )

    if not os.path.exists(background_path):
        print(f"ERROR: Background image not found: {background_path}", file=sys.stderr)
        sys.exit(1)

    # Run composite
    result = composite_greenscreen(
        clip_path=args.clip,
        background_path=background_path,
        output_path=args.output,
        resolution=args.resolution,
        position=args.position,
        clip_scale=args.clip_scale,
        similarity=args.similarity,
        blend=args.blend,
        color=args.color,
        ken_burns=args.ken_burns,
        fps=args.fps,
    )

    if not result:
        sys.exit(1)


if __name__ == "__main__":
    main()
