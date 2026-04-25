#!/usr/bin/env python3
"""
Replace a person in a scene image with an influencer from a reference photo.

Primary: Nano Banana Pro Edit Ultra (google/nano-banana-pro/edit-ultra) — better at
preserving pose, camera angle, and scene composition. Uses image URLs.

Fallback: Seedream v5.0 Lite Edit Sequential — uses base64 images.
"""

import argparse
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import (load_keys, image_to_base64, upload_image, generate_image_atlas,
                   find_roster, pick_random_influencer)

MODEL_NANOBANANA = "google/nano-banana-pro/edit-ultra"
MODEL_SEEDREAM = "bytedance/seedream-v5.0-lite/edit-sequential"

NANOBANANA_PROMPT = (
    "Replace the person in the second image with the person from the first image. "
    "Match the exact same pose, body position, and proportions. Adapt the clothing to fit "
    "the new person naturally — if the original wears a crop top and the new person is male, "
    "use a fitted black tank top instead. Keep the exact same background, lighting, camera "
    "angle, and scene composition. Preserve all background objects, furniture, and room details "
    "exactly. Natural skin, subtle grain, candid photo feel, not retouched."
)

SEEDREAM_PROMPT = (
    "Replace the person in the second image with the person from the first image. "
    "Match the exact same pose, body position, and proportions. Adapt the clothing to fit "
    "the new person naturally — if the original wears a crop top and the new person is male, "
    "use a fitted black tank top instead. Keep the exact same background, lighting, camera "
    "angle, and scene composition. Preserve all background objects, furniture, and room details "
    "exactly. Natural skin, subtle grain, candid photo feel, not retouched."
)


def _detect_aspect_ratio(image_path):
    """Detect the closest supported aspect ratio for an image.

    Supported ratios: 1:1, 3:2, 2:3, 3:4, 4:3, 4:5, 5:4, 9:16, 16:9, 21:9
    """
    from PIL import Image
    img = Image.open(image_path)
    w, h = img.size

    ratios = {
        "1:1": 1.0, "3:2": 1.5, "2:3": 2/3, "3:4": 0.75, "4:3": 4/3,
        "4:5": 0.8, "5:4": 1.25, "9:16": 9/16, "16:9": 16/9, "21:9": 21/9,
    }
    actual = w / h
    best = min(ratios.items(), key=lambda x: abs(x[1] - actual))
    return best[0]


def replace_person_nanobanana(reference_path, scene_path, output_path, atlas_key, prompt=None):
    """Replace person using Nano Banana Pro Edit Ultra (full person replacement).

    Image order: reference first (person source), scene second (image to edit).
    Nano Banana requires uploaded image URLs (not base64).
    Automatically detects scene aspect ratio to preserve it in output.

    Returns output_path on success, None on failure.
    """
    if not prompt:
        prompt = NANOBANANA_PROMPT

    aspect = _detect_aspect_ratio(scene_path)
    print(f"  Method: Nano Banana Pro Edit Ultra (full person replacement)")
    print(f"  Scene aspect ratio: {aspect}")

    ref_url = upload_image(reference_path)
    scene_url = upload_image(scene_path)

    if not ref_url or not scene_url:
        print(f"  ERROR: Failed to upload images for Nano Banana")
        return None

    result = generate_image_atlas(
        atlas_key=atlas_key,
        model=MODEL_NANOBANANA,
        prompt=prompt,
        output_path=output_path,
        images=[ref_url, scene_url],
        extra_params={"resolution": "4k", "output_format": "jpeg", "aspect_ratio": aspect},
    )

    return result


def replace_person_seedream(reference_path, scene_path, output_path, atlas_key, prompt=None):
    """Replace person using Seedream v5.0 Lite Edit Sequential (full person replacement).

    Image order: reference first (person source), scene second (image to edit).
    Seedream accepts base64 images directly.

    Returns output_path on success, None on failure.
    """
    if not prompt:
        prompt = SEEDREAM_PROMPT

    print(f"  Method: Seedream edit-sequential (fallback)")

    ref_url = image_to_base64(reference_path)
    scene_url = image_to_base64(scene_path)

    result = generate_image_atlas(
        atlas_key=atlas_key,
        model=MODEL_SEEDREAM,
        prompt=prompt,
        output_path=output_path,
        images=[ref_url, scene_url],  # reference first, scene second
    )

    return result


def replace_person(reference_path, scene_path, output_path, prompt=None):
    """Replace the person in scene_path with the person from reference_path.

    Uses Nano Banana Pro Edit Ultra (primary) for better pose/angle preservation,
    falls back to Seedream edit-sequential on failure.

    Args:
        reference_path: Path to influencer reference image (full portrait)
        scene_path: Path to scene image (first frame from video)
        output_path: Where to save the result
        prompt: Custom edit prompt (optional)

    Returns:
        dict with output path and metadata, or None on failure
    """
    keys = load_keys()
    atlas_key = keys["ATLAS_API_KEY"]

    print(f"{'='*60}")
    print(f"INFLUENCER REPLACEMENT")
    print(f"{'='*60}")
    print(f"  Reference: {reference_path}")
    print(f"  Scene:     {scene_path}")
    print(f"  Output:    {output_path}")

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

    # Primary: Nano Banana Pro Edit Ultra
    model_used = MODEL_NANOBANANA
    result = replace_person_nanobanana(reference_path, scene_path, output_path, atlas_key, prompt)

    # Fallback: Seedream
    if result is None:
        print(f"\n  Nano Banana failed, falling back to Seedream...")
        model_used = MODEL_SEEDREAM
        result = replace_person_seedream(reference_path, scene_path, output_path, atlas_key, prompt)

    if result is None:
        print("ERROR: All person replacement methods failed!", file=sys.stderr)
        return None

    # Downscale output to match scene image resolution to preserve lo-fi quality.
    # Nano Banana at 4k and Seedream both upscale, making the conditioning image
    # look overly clean/polished compared to the original phone footage.
    from PIL import Image
    scene_img = Image.open(scene_path)
    out_img = Image.open(output_path)
    scene_w, scene_h = scene_img.size
    out_w, out_h = out_img.size
    if out_w > scene_w * 1.2 or out_h > scene_h * 1.2:
        print(f"  Downscaling: {out_w}x{out_h} -> {scene_w}x{scene_h} (match source quality)")
        out_img = out_img.resize((scene_w, scene_h), Image.LANCZOS)
        out_img.save(output_path, quality=92)

    size_kb = os.path.getsize(output_path) / 1024
    summary = {
        "output": os.path.abspath(output_path),
        "size_kb": round(size_kb, 1),
        "model": model_used,
        "reference": os.path.abspath(reference_path),
        "scene": os.path.abspath(scene_path),
    }

    print(f"\n{'='*60}")
    print(f"REPLACEMENT COMPLETE!")
    print(f"  Output: {output_path} ({size_kb:.0f} KB)")
    print(f"  Model: {model_used}")
    print(f"{'='*60}")
    print(json.dumps(summary))
    return summary


def batch_replace(reference_path, scene_dir, output_dir, prompt=None):
    """Replace person in all first_frame.jpg files found in scene_dir subdirectories.

    Looks for analysis_*/original_first_frame.jpg pattern.
    Uses Nano Banana Pro (primary), falls back to Seedream.
    """
    keys = load_keys()
    atlas_key = keys["ATLAS_API_KEY"]

    print(f"{'='*60}")
    print(f"BATCH INFLUENCER REPLACEMENT")
    print(f"  Reference: {reference_path}")
    print(f"  Scene dir: {scene_dir}")
    print(f"  Output dir: {output_dir}")
    print(f"{'='*60}")

    # Upload reference once for Nano Banana (needs URL)
    ref_url = upload_image(reference_path)
    # Also encode for Seedream fallback (needs base64)
    ref_b64 = image_to_base64(reference_path)

    os.makedirs(output_dir, exist_ok=True)
    results = []

    # Find all analysis directories
    import glob
    pattern = os.path.join(scene_dir, "analysis_*/original_first_frame.jpg")
    scenes = sorted(glob.glob(pattern))

    if not scenes:
        pattern = os.path.join(scene_dir, "analysis_*/first_frame.jpg")
        scenes = sorted(glob.glob(pattern))

    print(f"  Found {len(scenes)} scenes to process\n")

    for i, scene_path in enumerate(scenes):
        analysis_name = os.path.basename(os.path.dirname(scene_path))
        out_path = os.path.join(output_dir, f"{analysis_name}_influencer.jpg")

        print(f"\n--- Scene {i+1}/{len(scenes)}: {analysis_name} ---")

        edit_prompt = prompt if prompt else NANOBANANA_PROMPT

        # Primary: Nano Banana Pro
        model_used = MODEL_NANOBANANA
        aspect = _detect_aspect_ratio(scene_path)
        scene_url = upload_image(scene_path)
        result = None
        if ref_url and scene_url:
            result = generate_image_atlas(
                atlas_key=atlas_key,
                model=MODEL_NANOBANANA,
                prompt=edit_prompt,
                output_path=out_path,
                images=[ref_url, scene_url],
                extra_params={"resolution": "4k", "output_format": "jpeg", "aspect_ratio": aspect},
            )

        # Fallback: Seedream
        if result is None:
            print(f"  Falling back to Seedream...")
            model_used = MODEL_SEEDREAM
            scene_b64 = image_to_base64(scene_path)
            fallback_prompt = prompt if prompt else SEEDREAM_PROMPT
            result = generate_image_atlas(
                atlas_key=atlas_key,
                model=MODEL_SEEDREAM,
                prompt=fallback_prompt,
                output_path=out_path,
                images=[ref_b64, scene_b64],
            )

        if result:
            results.append({
                "analysis": analysis_name,
                "output": os.path.abspath(out_path),
                "size_kb": round(os.path.getsize(out_path) / 1024, 1),
                "model": model_used,
            })
        else:
            results.append({
                "analysis": analysis_name,
                "error": "generation failed",
            })

    print(f"\n{'='*60}")
    print(f"BATCH COMPLETE: {len([r for r in results if 'output' in r])}/{len(scenes)} succeeded")
    print(f"{'='*60}")
    print(json.dumps(results, indent=2))
    return results


def roster_batch_replace(roster_path, scene_dir, prompt=None, seed=None):
    """Replace person in each scene with a randomly assigned influencer from the roster.

    Each scene gets a different influencer (no repeats until roster is exhausted).
    Results are saved as influencer_frame.jpg inside each analysis_*/ directory.
    An assignments.json is saved tracking which influencer was used for each scene.
    Uses Nano Banana Pro (primary), falls back to Seedream.
    """
    import glob

    with open(roster_path) as f:
        roster = json.load(f)

    influencers = [inf for inf in roster["influencers"] if "image" in inf]
    if not influencers:
        print("ERROR: No valid influencers in roster", file=sys.stderr)
        sys.exit(1)

    # Find scenes — prefer text_removed_frame.jpg, fall back to original_first_frame.jpg
    scenes = []
    for d in sorted(glob.glob(os.path.join(scene_dir, "analysis_*"))):
        if not os.path.isdir(d):
            continue
        text_removed = os.path.join(d, "text_removed_frame.jpg")
        original = os.path.join(d, "original_first_frame.jpg")
        first = os.path.join(d, "first_frame.jpg")
        scene_img = text_removed if os.path.exists(text_removed) else (
            original if os.path.exists(original) else (
                first if os.path.exists(first) else None
            )
        )
        if scene_img:
            scenes.append({"dir": d, "name": os.path.basename(d), "scene": scene_img})

    if not scenes:
        print("ERROR: No scenes found", file=sys.stderr)
        sys.exit(1)

    # Random assignment — shuffle influencers, cycle if more scenes than influencers
    rng = random.Random(seed)
    shuffled = list(influencers)
    rng.shuffle(shuffled)
    assignments = []
    for i, scene in enumerate(scenes):
        inf = shuffled[i % len(shuffled)]
        assignments.append({**scene, "influencer": inf})

    keys = load_keys()
    atlas_key = keys["ATLAS_API_KEY"]

    print(f"{'='*60}")
    print(f"ROSTER BATCH REPLACEMENT (Nano Banana Pro + Seedream fallback)")
    print(f"  Roster: {roster_path} ({len(influencers)} influencers)")
    print(f"  Scenes: {len(scenes)}")
    print(f"  Seed: {seed}")
    print(f"{'='*60}")
    print(f"\n  Assignments:")
    for a in assignments:
        print(f"    {a['name']} -> {a['influencer']['name']} ({a['influencer']['id']})")

    results = []
    # Cache uploaded influencer URLs for Nano Banana
    inf_url_cache = {}  # id -> url
    # Cache base64 for Seedream fallback
    inf_b64_cache = {}  # id -> base64

    for i, assign in enumerate(assignments):
        inf = assign["influencer"]
        scene_path = assign["scene"]
        out_path = os.path.join(assign["dir"], "influencer_frame.jpg")

        print(f"\n--- {i+1}/{len(assignments)}: {assign['name']} <- {inf['name']} ---")

        edit_prompt = prompt if prompt else NANOBANANA_PROMPT

        # Cache influencer URL
        if inf["id"] not in inf_url_cache:
            inf_url_cache[inf["id"]] = upload_image(inf["image"])

        # Primary: Nano Banana Pro
        model_used = MODEL_NANOBANANA
        aspect = _detect_aspect_ratio(scene_path)
        ref_url = inf_url_cache[inf["id"]]
        scene_url = upload_image(scene_path)
        result = None
        if ref_url and scene_url:
            result = generate_image_atlas(
                atlas_key=atlas_key,
                model=MODEL_NANOBANANA,
                prompt=edit_prompt,
                output_path=out_path,
                images=[ref_url, scene_url],
                extra_params={"resolution": "4k", "output_format": "jpeg", "aspect_ratio": aspect},
            )

        # Fallback: Seedream
        if result is None:
            print(f"  Falling back to Seedream...")
            model_used = MODEL_SEEDREAM
            if inf["id"] not in inf_b64_cache:
                inf_b64_cache[inf["id"]] = image_to_base64(inf["image"])
            ref_b64 = inf_b64_cache[inf["id"]]
            scene_b64 = image_to_base64(scene_path)
            fallback_prompt = prompt if prompt else SEEDREAM_PROMPT
            result = generate_image_atlas(
                atlas_key=atlas_key,
                model=MODEL_SEEDREAM,
                prompt=fallback_prompt,
                output_path=out_path,
                images=[ref_b64, scene_b64],
            )

        entry = {
            "analysis": assign["name"],
            "influencer_id": inf["id"],
            "influencer_name": inf["name"],
            "model": model_used,
        }
        if result:
            entry["output"] = os.path.abspath(out_path)
            entry["size_kb"] = round(os.path.getsize(out_path) / 1024, 1)
        else:
            entry["error"] = "generation failed"
        results.append(entry)

    # Save assignments
    assign_path = os.path.join(scene_dir, "influencer_assignments.json")
    with open(assign_path, "w") as f:
        json.dump(results, f, indent=2)

    succeeded = len([r for r in results if "output" in r])
    print(f"\n{'='*60}")
    print(f"ROSTER BATCH COMPLETE: {succeeded}/{len(scenes)} succeeded")
    print(f"  Assignments saved: {assign_path}")
    print(f"{'='*60}")
    print(json.dumps(results, indent=2))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Replace person in scene with influencer (Seedream edit-sequential)"
    )
    parser.add_argument("--reference", default=None,
                        help="Path to influencer reference image (single mode)")
    parser.add_argument("--roster", default=None,
                        help="Path to roster.json for random assignment (roster mode)")
    parser.add_argument("--scene", required=True,
                        help="Path to scene image (single) or parent directory (batch/roster)")
    parser.add_argument("--output", default=None,
                        help="Output path (single: file, batch: directory). Not needed for roster mode.")
    parser.add_argument("--prompt", default=None,
                        help="Custom edit prompt (has smart default)")
    parser.add_argument("--batch", action="store_true",
                        help="Batch mode with single reference: process all analysis_*/ in --scene dir")
    parser.add_argument("--seed", type=int, default=None,
                        help="Random seed for roster assignment (default: random)")
    args = parser.parse_args()

    if args.roster:
        # Roster mode: random influencer per scene
        if not os.path.exists(args.roster):
            print(f"ERROR: Roster not found: {args.roster}", file=sys.stderr)
            sys.exit(1)
        if not os.path.isdir(args.scene):
            print(f"ERROR: --scene must be a directory in roster mode", file=sys.stderr)
            sys.exit(1)
        roster_batch_replace(args.roster, args.scene, args.prompt, args.seed)
    elif args.batch:
        # Batch mode: same reference for all
        if not args.reference:
            print("ERROR: --reference required for batch mode", file=sys.stderr)
            sys.exit(1)
        if not os.path.exists(args.reference):
            print(f"ERROR: Reference image not found: {args.reference}", file=sys.stderr)
            sys.exit(1)
        if not args.output:
            print("ERROR: --output required for batch mode", file=sys.stderr)
            sys.exit(1)
        if not os.path.isdir(args.scene):
            print(f"ERROR: --scene must be a directory in batch mode", file=sys.stderr)
            sys.exit(1)
        batch_replace(args.reference, args.scene, args.output, args.prompt)
    else:
        # Single mode
        reference = args.reference
        if not reference:
            # Auto-roster fallback: find roster and pick random influencer
            roster_path = find_roster()
            if not roster_path:
                print("ERROR: No --reference provided and no roster.json found.", file=sys.stderr)
                print("  Provide --reference <image> or generate a roster first:", file=sys.stderr)
                print("  python3 ~/.claude/skills/video-gen/scripts/generate_influencers.py "
                      "--output ./influencers --seed 42", file=sys.stderr)
                sys.exit(1)
            influencer = pick_random_influencer(roster_path, seed=args.seed)
            if not influencer:
                print("ERROR: Failed to pick influencer from roster.", file=sys.stderr)
                sys.exit(1)
            reference = influencer["image"]
            print(f"  Auto-selected: {influencer['name']} ({influencer['id']})")
            print(f"  Image: {reference}")
        if not os.path.exists(reference):
            print(f"ERROR: Reference image not found: {reference}", file=sys.stderr)
            sys.exit(1)
        if not args.output:
            print("ERROR: --output required for single mode", file=sys.stderr)
            sys.exit(1)
        if not os.path.exists(args.scene):
            print(f"ERROR: Scene image not found: {args.scene}", file=sys.stderr)
            sys.exit(1)
        replace_person(reference, args.scene, args.output, args.prompt)
