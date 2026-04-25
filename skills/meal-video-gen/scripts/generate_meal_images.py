#!/usr/bin/env python3
"""
Generate casual iPhone-style meal images using Nano Banana Pro on Atlas Cloud.
Supports batch generation with varied surfaces, lighting, and plating styles.

Two modes:
  - plated: Overhead shot of a finished, plated healthy meal
  - ingredients-to-plate: Two images per meal — ingredients spread on counter, then final plate
"""

import argparse
import json
import os
import sys
import time
import random

# Resolve skill paths: prefer openclaw workspace, fall back to ~/.claude/skills/
_OPENCLAW_SKILLS = os.path.join(os.path.expanduser("~"), ".openclaw", "workspace", "skills")
_CLAUDE_SKILLS = os.path.join(os.path.expanduser("~"), ".claude", "skills")
_SKILLS_BASE = _OPENCLAW_SKILLS if os.path.isdir(_OPENCLAW_SKILLS) else _CLAUDE_SKILLS
VIDEO_GEN_SCRIPTS = os.path.join(_SKILLS_BASE, "video-gen", "scripts")
sys.path.insert(0, VIDEO_GEN_SCRIPTS)
from utils import load_keys, generate_image_atlas

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MODEL = "google/nano-banana-pro/text-to-image"

# Surfaces — casual, real-life settings (not studio)
SURFACES = [
    "slightly cluttered restaurant table with a napkin and drink in background",
    "kitchen counter at home with cutting board and crumbs visible",
    "worn wooden restaurant table with condensation ring from a glass",
    "outdoor patio table with natural sunlight and slight breeze blur",
    "takeout container on a car dashboard",
    "cafe table with a coffee cup and phone visible in background",
    "messy kitchen island with a dish towel and salt shaker nearby",
    "simple white plate on a slightly stained wooden table",
    "paper-lined food tray on a casual dining table",
    "granite countertop with a few crumbs and a glass of water nearby",
]

# Plates — mix of real-life vessels, not all pristine
PLATE_STYLES = [
    "slightly chipped ceramic plate",
    "plain white plate with sauce smeared on the rim",
    "takeout container with lid open",
    "paper plate",
    "well-used ceramic bowl",
    "restaurant plate with a drip of sauce on the edge",
    "meal prep container with the lid to the side",
    "rustic earthenware plate",
    "diner-style oval plate",
    "simple round plate with a small chip on the edge",
]

# Lighting — real indoor/outdoor, never studio
LIGHTING_STYLES = [
    "warm indoor restaurant lighting with slight yellow cast, natural shadows",
    "natural window light from the side, slightly overexposed highlights",
    "soft overhead kitchen lighting, warm tone, mild shadows under food",
    "outdoor natural daylight, slightly blown highlights, real sun",
    "dim moody restaurant lighting, warm amber tones, soft focus background",
    "bright cafe window light, harsh but natural, slight lens flare",
    "late afternoon golden light from a window, long shadows on table",
]

# Camera — handheld iPhone angles, slightly imperfect
CAMERA_ANGLES = [
    "handheld slightly tilted overhead angle, not perfectly level, shot on iPhone",
    "casual 45-degree angle leaning over the table, slight motion blur, smartphone photo",
    "close-up overhead shot, slightly off-center framing, phone camera perspective",
    "mid-range angle from across the table, shallow phone camera depth of field",
    "slightly tilted handheld shot looking down at the plate, casual framing",
]

# Imperfections to randomly add for realism
IMPERFECTIONS = [
    "a few crumbs scattered on the table",
    "slight sauce drip on the plate rim",
    "a used napkin crumpled nearby",
    "fingerprint smudge visible on a glass in background",
    "slightly uneven plating, food shifted from carrying the plate",
    "a fork resting casually on the plate edge",
    "condensation drops on a nearby drink glass",
    "slight grease shine on the food surface",
]

# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------


def build_plated_prompt(meal_description, surface=None, plate=None,
                        lighting=None, camera=None, seed=None):
    """Build a T2I prompt for a casual iPhone-style meal photo."""
    rng = random.Random(seed)
    s = surface or rng.choice(SURFACES)
    p = plate or rng.choice(PLATE_STYLES)
    l = lighting or rng.choice(LIGHTING_STYLES)
    c = camera or rng.choice(CAMERA_ANGLES)
    imp = rng.choice(IMPERFECTIONS)

    prompt = (
        f"Casual food photo shot on iPhone, {c}. "
        f"{meal_description}, on a {p}, {s}. "
        f"{imp}. {l}. "
        f"Looks like a real TikTok or Instagram food post someone just snapped, "
        f"slightly imperfect framing, not overly styled or perfectly plated, "
        f"food looks like it just arrived at the table. "
        f"Shallow phone camera depth of field, warm tones, casual in-the-moment feel. "
        f"No studio lighting, no perfect symmetry, no text, no watermarks."
    )
    return prompt


def build_ingredients_prompt(ingredients_description, surface=None,
                             lighting=None, seed=None):
    """Build a T2I prompt for ingredients spread on a counter, casual iPhone style."""
    rng = random.Random(seed)
    s = surface or rng.choice(SURFACES)
    l = lighting or rng.choice(LIGHTING_STYLES)
    imp = rng.choice(IMPERFECTIONS)

    prompt = (
        f"Casual food photo shot on iPhone, slightly tilted overhead angle. "
        f"Fresh raw ingredients casually spread on {s}: {ingredients_description}. "
        f"Ingredients loosely arranged, not perfectly organized, some overlapping slightly. "
        f"{imp}. {l}. "
        f"Looks like someone snapped this before starting to cook, not a styled photoshoot. "
        f"Natural colors, warm tones, shallow phone camera depth of field. "
        f"No studio lighting, no perfect symmetry, no text, no watermarks."
    )
    return prompt


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------


def generate_meal_image(prompt, output_path, seed=42):
    """Generate a single meal image via Nano Banana Pro on Atlas Cloud."""
    keys = load_keys()
    atlas_key = keys["ATLAS_API_KEY"]

    prompt_display = prompt[:120] + ("..." if len(prompt) > 120 else "")
    print(f"  Generating: {os.path.basename(output_path)}")
    print(f"  Prompt: {prompt_display}")

    start = time.time()

    result = generate_image_atlas(
        atlas_key=atlas_key,
        model=MODEL,
        prompt=prompt,
        output_path=output_path,
        extra_params={
            "seed": seed,
            "aspect_ratio": "9:16",
        },
    )

    elapsed = time.time() - start

    if result:
        size_kb = os.path.getsize(output_path) / 1024
        print(f"  OK: {os.path.basename(output_path)} ({size_kb:.0f} KB, {elapsed:.0f}s)")
        return output_path
    else:
        print(f"  FAILED: {os.path.basename(output_path)} after {elapsed:.0f}s")
        return None


def generate_batch(configs, output_dir):
    """Generate multiple meal images from a config list.

    Each config dict:
      - meal_name (str): short name for the meal
      - meal_description (str): what the plated meal looks like
      - ingredients_description (str, optional): raw ingredients for i2p mode
      - mode (str): "plated" or "ingredients-to-plate"
      - seed (int): random seed
      - surface (str, optional): override surface
      - plate (str, optional): override plate style
      - lighting (str, optional): override lighting
      - camera (str, optional): override camera angle
    """
    os.makedirs(output_dir, exist_ok=True)
    total = len(configs)
    results = []
    succeeded = 0

    print(f"\n{'='*60}")
    print(f"MEAL IMAGE BATCH: {total} meals")
    print(f"{'='*60}\n")

    for i, cfg in enumerate(configs):
        meal_name = cfg.get("meal_name", f"meal_{i+1}")
        mode = cfg.get("mode", "plated")
        seed = cfg.get("seed", 42 + i)

        print(f"\n--- [{i+1}/{total}] {meal_name} ({mode}) ---")

        if mode == "ingredients-to-plate":
            # Generate ingredients shot
            ing_prompt = build_ingredients_prompt(
                cfg.get("ingredients_description", ""),
                surface=cfg.get("surface"),
                lighting=cfg.get("lighting"),
                seed=seed,
            )
            ing_path = os.path.join(output_dir, f"{meal_name}_ingredients.jpg")
            ing_result = generate_meal_image(ing_prompt, ing_path, seed=seed)

            # Generate plated shot
            plate_prompt = build_plated_prompt(
                cfg["meal_description"],
                surface=cfg.get("surface"),
                plate=cfg.get("plate"),
                lighting=cfg.get("lighting"),
                camera=cfg.get("camera"),
                seed=seed + 1000,
            )
            plate_path = os.path.join(output_dir, f"{meal_name}_plated.jpg")
            plate_result = generate_meal_image(plate_prompt, plate_path, seed=seed + 1000)

            entry = {
                "meal_name": meal_name,
                "mode": mode,
                "ingredients_image": os.path.abspath(ing_path) if ing_result else None,
                "ingredients_prompt": ing_prompt,
                "plated_image": os.path.abspath(plate_path) if plate_result else None,
                "plated_prompt": plate_prompt,
                "success": bool(ing_result and plate_result),
            }
            if ing_result and plate_result:
                succeeded += 1

        else:  # plated mode
            plate_prompt = build_plated_prompt(
                cfg["meal_description"],
                surface=cfg.get("surface"),
                plate=cfg.get("plate"),
                lighting=cfg.get("lighting"),
                camera=cfg.get("camera"),
                seed=seed,
            )
            plate_path = os.path.join(output_dir, f"{meal_name}.jpg")
            plate_result = generate_meal_image(plate_prompt, plate_path, seed=seed)

            entry = {
                "meal_name": meal_name,
                "mode": mode,
                "plated_image": os.path.abspath(plate_path) if plate_result else None,
                "plated_prompt": plate_prompt,
                "success": bool(plate_result),
            }
            if plate_result:
                succeeded += 1

        results.append(entry)

    print(f"\n{'='*60}")
    print(f"BATCH COMPLETE: {succeeded}/{total} succeeded")
    print(f"{'='*60}")

    # Save manifest
    manifest_path = os.path.join(output_dir, "meal_manifest.json")
    with open(manifest_path, "w") as f:
        json.dump({"meals": results, "total": total, "succeeded": succeeded}, f, indent=2)
    print(f"  Manifest: {manifest_path}")
    print(json.dumps({"manifest": manifest_path, "succeeded": succeeded, "total": total}))

    return results


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate casual iPhone-style meal images via Nano Banana Pro"
    )
    parser.add_argument("--batch-json", required=True,
                        help="Path to JSON file with array of meal configs")
    parser.add_argument("--output-dir", required=True,
                        help="Directory to save generated images")
    args = parser.parse_args()

    if not os.path.exists(args.batch_json):
        print(f"ERROR: Batch JSON not found: {args.batch_json}", file=sys.stderr)
        sys.exit(1)

    with open(args.batch_json) as f:
        configs = json.load(f)

    if not isinstance(configs, list):
        print("ERROR: Batch JSON must be an array of meal config objects", file=sys.stderr)
        sys.exit(1)

    generate_batch(configs, args.output_dir)
