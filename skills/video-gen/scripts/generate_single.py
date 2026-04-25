#!/usr/bin/env python3
"""
Generate a single video using WAN 2.6 Flash on Atlas Cloud.
Uses the flowing narrative approach (no prompt expansion).
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import load_keys, upload_image, image_to_base64, extract_frame, get_video_info, generate_atlas


def generate_single(image_path, prompt, negative_prompt, seed, output_path,
                    duration=15, shot_type="single", resolution="1080p",
                    enable_prompt_expansion=True, generate_audio=False, audio=None):
    """Generate a single video via Atlas Cloud WAN 2.6 Flash.

    Args:
        image_path: Path to conditioning image
        prompt: Generation prompt
        negative_prompt: Negative prompt
        seed: Random seed (-1 for random)
        output_path: Where to save the video
        duration: Duration in seconds (5-15)
        shot_type: 'multi' or 'single'
        resolution: '720p' or '1080p'
        enable_prompt_expansion: Enable Atlas prompt optimizer
        generate_audio: Auto-generate audio
        audio: Optional audio URL to guide generation
    """
    keys = load_keys()
    atlas_key = keys["ATLAS_API_KEY"]

    print(f"{'='*60}")
    print(f"GENERATING: Single {duration}s video (Atlas Cloud WAN 2.6 Flash)")
    print(f"{'='*60}")
    print(f"  Image: {image_path}")
    print(f"  Prompt ({len(prompt)} chars): {prompt[:120]}...")
    print(f"  Negative ({len(negative_prompt)} chars)")
    print(f"  Seed: {seed} | Shot type: {shot_type} | Resolution: {resolution}")
    print(f"  Prompt expansion: {enable_prompt_expansion} | Audio: {generate_audio}")

    image_url = upload_image(image_path)
    if not image_url:
        print("ERROR: Failed to upload conditioning image!", file=sys.stderr)
        sys.exit(1)

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    result = generate_atlas(
        atlas_key, image_url, prompt, negative_prompt, output_path,
        duration=duration, seed=seed, shot_type=shot_type,
        resolution=resolution, enable_prompt_expansion=enable_prompt_expansion,
        generate_audio=generate_audio, audio=audio
    )

    if result is None:
        print("ERROR: Generation failed!", file=sys.stderr)
        sys.exit(1)

    info = get_video_info(output_path)
    size_mb = os.path.getsize(output_path) / 1024 / 1024

    # Extract preview frames
    preview_dir = os.path.join(os.path.dirname(output_path), "previews")
    os.makedirs(preview_dir, exist_ok=True)
    previews = []
    for t in [2, 7, 12]:
        if t < info["duration"]:
            preview_path = os.path.join(preview_dir, f"preview_{t}s.jpg")
            if extract_frame(output_path, t, preview_path):
                previews.append(preview_path)

    summary = {
        "output": os.path.abspath(output_path),
        "duration_s": info["duration"],
        "resolution": f"{info['width']}x{info['height']}",
        "fps": info["fps"],
        "size_mb": round(size_mb, 1),
        "seed": seed,
        "previews": [os.path.abspath(p) for p in previews],
    }

    print(json.dumps(summary))
    return summary


if __name__ == "__main__":
    NEGATIVE_PROMPT = (
        "camera movement, zoom, camera pan, close-up, camera shift, "
        "extra objects in hands, phantom objects, objects appearing, morphing, "
        "extra fingers, deformed hands, mangled hands, duplicate limbs, "
        "identity drift, face morphing, object warping, "
        "sudden jerky movement, frozen pose, motion blur, "
        "text, words, letters, logos, watermarks, subtitles, captions, phantom text, random characters, "
        "unrealistic physics, floating objects, sprouting foam, exploding liquids, unnatural liquid motion, "
        "low quality, worst quality, blurry, defects"
    )

    parser = argparse.ArgumentParser(description="Generate a single video with WAN 2.6 Flash on Atlas Cloud")
    parser.add_argument("--image", required=True, help="Path to conditioning image")
    parser.add_argument("--prompt", required=True, help="Generation prompt")
    parser.add_argument("--negative", default=NEGATIVE_PROMPT, help="Negative prompt (has battle-tested default)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42)")
    parser.add_argument("--output", required=True, help="Output video path")
    parser.add_argument("--duration", type=int, default=15, help="Duration in seconds, 5-15 (default: 15)")
    parser.add_argument("--shot-type", default="single", choices=["single", "multi"],
                        help="Shot type: single or multi (default: single)")
    parser.add_argument("--resolution", default="1080p", choices=["720p", "1080p"],
                        help="Video resolution (default: 1080p)")
    parser.add_argument("--no-prompt-expansion", action="store_true",
                        help="Disable Atlas prompt optimizer (default: on)")
    parser.add_argument("--generate-audio", action="store_true",
                        help="Auto-generate audio for the video (default: off)")
    parser.add_argument("--audio", default=None,
                        help="Audio URL to guide generation (optional)")
    args = parser.parse_args()

    if not os.path.exists(args.image):
        print(f"ERROR: Image not found: {args.image}", file=sys.stderr)
        sys.exit(1)

    generate_single(args.image, args.prompt, args.negative, args.seed, args.output,
                    duration=args.duration, shot_type=args.shot_type,
                    resolution=args.resolution,
                    enable_prompt_expansion=not args.no_prompt_expansion,
                    generate_audio=args.generate_audio, audio=args.audio)
