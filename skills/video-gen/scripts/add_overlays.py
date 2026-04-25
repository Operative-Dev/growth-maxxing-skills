#!/usr/bin/env python3
"""
Add text overlays to a video using PIL for rendering and ffmpeg for compositing.
Accepts a JSON config specifying overlay text, timing, position, and font size.
"""

import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import find_system_font, get_video_info


MAX_CHARS_PER_LINE = 50  # Hard rule: wrap text at 50 chars per line


def auto_wrap_text(text, max_chars=MAX_CHARS_PER_LINE):
    """Auto-wrap text at max_chars per line, respecting existing \\n breaks."""
    # First split on explicit breaks
    raw_lines = text.split("\\n") if "\\n" in text else [text]

    wrapped = []
    for raw_line in raw_lines:
        if len(raw_line) <= max_chars:
            wrapped.append(raw_line)
            continue
        # Word-wrap long lines
        words = raw_line.split()
        current = ""
        for word in words:
            test = f"{current} {word}".strip()
            if len(test) <= max_chars:
                current = test
            else:
                if current:
                    wrapped.append(current)
                current = word
        if current:
            wrapped.append(current)
    return wrapped


def draw_outlined_text(draw, x, y, text, font, fill=(255, 255, 255, 255),
                       outline=(0, 0, 0, 200), outline_width=4):
    """Draw text with a black outline for readability over video."""
    for dx in range(-outline_width, outline_width + 1):
        for dy in range(-outline_width, outline_width + 1):
            if dx * dx + dy * dy <= outline_width * outline_width:
                draw.text((x + dx, y + dy), text, font=font, fill=outline)
    draw.text((x, y), text, font=font, fill=fill)


def create_overlay_image(overlay_config, width, height, work_dir):
    """Create a transparent PNG overlay image from config.

    Supports optional 'background_box' field for semi-transparent background behind text.
    background_box format: {"color": [R,G,B], "alpha": 0-255, "padding": px, "radius": px}
    Defaults to frosted white (255,255,255, alpha=200, padding=30, radius=20).

    Auto-wraps text at MAX_CHARS_PER_LINE characters.
    """
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    text = overlay_config["text"]
    font_size = overlay_config.get("font_size", 48)
    position = overlay_config.get("position", "center_top")
    font = find_system_font(font_size)
    bg_box = overlay_config.get("background_box", None)
    text_color = tuple(overlay_config.get("text_color", [0, 0, 0, 255])) if bg_box else (255, 255, 255, 255)

    # Auto-wrap text at MAX_CHARS_PER_LINE
    lines = auto_wrap_text(text)

    line_spacing = 8
    line_dims = []
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        w = bbox[2] - bbox[0]
        h = bbox[3] - bbox[1]
        line_dims.append((w, h))

    total_text_height = sum(h for _, h in line_dims) + line_spacing * (len(lines) - 1)
    max_text_width = max(w for w, _ in line_dims)

    # Resolve position to (start_x_method, start_y)
    if position == "center_top":
        start_y = int(height * 0.09)
        x_method = "center"
    elif position == "center":
        start_y = (height - total_text_height) // 2
        x_method = "center"
    elif position == "center_bottom":
        start_y = height - total_text_height - int(height * 0.09)
        x_method = "center"
    elif position == "bottom_left":
        start_y = height - total_text_height - 80
        x_method = "left"
    elif position == "bottom_right":
        start_y = height - total_text_height - 80
        x_method = "right"
    elif position == "top_left":
        start_y = 80
        x_method = "left"
    elif position == "top_right":
        start_y = 80
        x_method = "right"
    else:
        # Assume (x, y) tuple
        if isinstance(position, list) and len(position) == 2:
            start_y = position[1]
            x_method = position[0]
        else:
            start_y = int(height * 0.09)
            x_method = "center"

    # Draw background box if requested
    if bg_box:
        box_color = tuple(bg_box.get("color", [255, 255, 255]))
        box_alpha = bg_box.get("alpha", 200)
        box_padding = bg_box.get("padding", 30)
        box_radius = bg_box.get("radius", 20)

        # Calculate box bounds
        if x_method == "center":
            box_x1 = (width - max_text_width) // 2 - box_padding
        elif x_method == "left":
            box_x1 = 80 - box_padding
        elif x_method == "right":
            box_x1 = width - max_text_width - 80 - box_padding
        else:
            box_x1 = (width - max_text_width) // 2 - box_padding

        box_y1 = start_y - box_padding
        box_x2 = box_x1 + max_text_width + box_padding * 2
        box_y2 = box_y1 + total_text_height + box_padding * 2

        # Clamp to frame
        box_x1 = max(0, box_x1)
        box_y1 = max(0, box_y1)
        box_x2 = min(width, box_x2)
        box_y2 = min(height, box_y2)

        # Draw rounded rectangle background
        box_fill = (*box_color, box_alpha)
        draw.rounded_rectangle(
            [(box_x1, box_y1), (box_x2, box_y2)],
            radius=box_radius,
            fill=box_fill,
        )

    current_y = start_y
    for i, line in enumerate(lines):
        w, h = line_dims[i]
        if x_method == "center":
            x = (width - w) // 2
        elif x_method == "left":
            x = 80
        elif x_method == "right":
            x = width - w - 80
        elif isinstance(x_method, int):
            x = x_method
        else:
            x = (width - w) // 2

        if bg_box:
            # Dark text on light background box — no outline needed
            draw.text((x, current_y), line, font=font, fill=text_color)
        else:
            # White text with black outline for readability over video
            draw_outlined_text(draw, x, current_y, line, font)
        current_y += h + line_spacing

    # Save overlay
    idx = overlay_config.get("_index", 0)
    filename = f"overlay_{idx}.png"
    filepath = os.path.join(work_dir, filename)
    img.save(filepath)
    print(f"  Created overlay: {filename} ({text[:40]}...)")
    return filepath


def composite_overlays(input_video, overlay_configs, overlay_images, output_path, duration):
    """Composite overlay images onto video using ffmpeg with time-based enable expressions."""
    inputs = ["-i", input_video]
    for img in overlay_images:
        inputs.extend(["-i", img])

    # Build filter chain
    filter_parts = []
    prev_label = "0"
    for i, (config, _) in enumerate(zip(overlay_configs, overlay_images)):
        start = config.get("start", 0)
        end = config.get("end", duration + 0.2)
        out_label = f"v{i+1}"

        if i == len(overlay_configs) - 1:
            # Last overlay - no output label needed for final
            filter_parts.append(
                f"[{prev_label}][{i+1}]overlay=0:0:enable='between(t,{start},{end})'"
            )
        else:
            filter_parts.append(
                f"[{prev_label}][{i+1}]overlay=0:0:enable='between(t,{start},{end})'[{out_label}]"
            )
            prev_label = out_label

    filter_complex = ";".join(filter_parts)

    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", filter_complex,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-c:a", "copy",
        "-movflags", "+faststart",
        output_path
    ]

    print(f"\n  Compositing {len(overlay_images)} overlays...")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)

    if result.returncode == 0:
        size_mb = os.path.getsize(output_path) / 1024 / 1024
        info = get_video_info(output_path)
        print(f"  Output: {output_path} ({size_mb:.1f} MB, {info['duration']:.1f}s)")
        return True
    else:
        print(f"  ERROR: ffmpeg failed: {result.stderr[-500:]}", file=sys.stderr)
        return False


def add_overlays(input_video, output_path, config):
    """
    Add text overlays to a video.

    config format:
    {
        "overlays": [
            {
                "text": "POV: Doing stuff",
                "font_size": 52,
                "position": "center_top",
                "start": 0,
                "end": 15
            },
            {
                "text": "@handle",
                "font_size": 38,
                "position": "bottom_left",
                "start": 0,
                "end": 5
            }
        ]
    }
    """
    info = get_video_info(input_video)
    width = info["width"]
    height = info["height"]
    duration = info["duration"]

    print(f"{'='*60}")
    print(f"ADDING TEXT OVERLAYS")
    print(f"  Input: {input_video} ({width}x{height}, {duration:.1f}s)")
    print(f"  Overlays: {len(config['overlays'])}")
    print(f"{'='*60}")

    work_dir = os.path.dirname(os.path.abspath(output_path))
    overlay_images = []

    for i, ov in enumerate(config["overlays"]):
        ov["_index"] = i
        img_path = create_overlay_image(ov, width, height, work_dir)
        overlay_images.append(img_path)

    if not composite_overlays(input_video, config["overlays"], overlay_images, output_path, duration):
        sys.exit(1)

    summary = {
        "output": os.path.abspath(output_path),
        "overlays_applied": len(config["overlays"]),
        "duration_s": duration,
    }
    print(json.dumps(summary))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Add text overlays to a video")
    parser.add_argument("--input", required=True, help="Input video path")
    parser.add_argument("--output", required=True, help="Output video path")
    parser.add_argument("--config", required=True, help="JSON file or string with overlay config")
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"ERROR: Input video not found: {args.input}", file=sys.stderr)
        sys.exit(1)

    # Load config from file or inline JSON
    if os.path.exists(args.config):
        with open(args.config) as f:
            config = json.load(f)
    else:
        config = json.loads(args.config)

    add_overlays(args.input, args.output, config)
