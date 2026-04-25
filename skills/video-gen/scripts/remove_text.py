#!/usr/bin/env python3
"""
Remove text overlays from a video frame using Nano Banana Pro Edit Ultra.

This cleans the conditioning image before person replacement and video generation,
preventing baked-in text from the original video that would cause double-up
when custom overlays are added in post-processing.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import load_keys, image_to_base64, generate_image_atlas

MODEL = "bytedance/seedream-v5.0-lite/edit-sequential"

REMOVE_TEXT_PROMPT = (
    "Remove ALL text, captions, subtitles, and watermarks from this image. "
    "Fill in the areas where text was with the natural background or scene behind it. "
    "Keep the person, pose, clothing, background, lighting, and everything else exactly "
    "the same. Only remove the text overlays."
)


def remove_text(image_path, output_path, prompt=None):
    """Remove text overlays from an image using Seedream edit-sequential.

    Args:
        image_path: Path to image with text overlays
        output_path: Where to save the cleaned image
        prompt: Custom removal prompt (optional)

    Returns:
        output_path on success, None on failure
    """
    keys = load_keys()
    atlas_key = keys["ATLAS_API_KEY"]

    if not prompt:
        prompt = REMOVE_TEXT_PROMPT

    print(f"{'='*60}")
    print(f"TEXT REMOVAL (Seedream edit-sequential)")
    print(f"{'='*60}")
    print(f"  Input:  {image_path}")
    print(f"  Output: {output_path}")

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

    img_b64 = image_to_base64(image_path)

    result = generate_image_atlas(
        atlas_key=atlas_key,
        model=MODEL,
        prompt=prompt,
        output_path=output_path,
        images=[img_b64],
    )

    if result:
        # Downscale output to match source resolution (Seedream upscales)
        from PIL import Image
        src_img = Image.open(image_path)
        out_img = Image.open(output_path)
        src_w, src_h = src_img.size
        out_w, out_h = out_img.size
        if out_w > src_w * 1.2 or out_h > src_h * 1.2:
            print(f"  Downscaling: {out_w}x{out_h} -> {src_w}x{src_h} (match source)")
            out_img = out_img.resize((src_w, src_h), Image.LANCZOS)
            out_img.save(output_path, quality=92)

        size_kb = os.path.getsize(output_path) / 1024
        print(f"\n{'='*60}")
        print(f"TEXT REMOVAL COMPLETE!")
        print(f"  Output: {output_path} ({size_kb:.0f} KB)")
        print(f"{'='*60}")
    else:
        print("  ERROR: Text removal failed", file=sys.stderr)

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Remove text overlays from a video frame")
    parser.add_argument("image_path", help="Path to image with text overlays")
    parser.add_argument("output_path", help="Where to save the cleaned image")
    parser.add_argument("--prompt", default=None, help="Custom removal prompt")
    args = parser.parse_args()

    if not os.path.exists(args.image_path):
        print(f"ERROR: Image not found: {args.image_path}", file=sys.stderr)
        sys.exit(1)

    result = remove_text(args.image_path, args.output_path, args.prompt)
    if result is None:
        sys.exit(1)
