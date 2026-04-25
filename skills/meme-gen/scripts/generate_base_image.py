#!/usr/bin/env python3
"""
Generate base meme images using Seedream v5.0 Lite (or Nano Banana Pro)
text-to-image on Atlas Cloud.

Supports single image generation and batch mode via JSON config file.
"""

import argparse
import json
import os
import sys
import time

# Add video-gen scripts to path for shared utils
VIDEO_GEN_SCRIPTS = os.path.join(os.path.expanduser("~"), ".claude", "skills", "video-gen", "scripts")
sys.path.insert(0, VIDEO_GEN_SCRIPTS)
from utils import load_keys, generate_image_atlas

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MODEL_SEEDREAM = "bytedance/seedream-v5.0-lite"
MODEL_NANOBANANA = "google/nano-banana-pro/text-to-image"

MODEL_MAP = {
    "seedream": MODEL_SEEDREAM,
    "nanobanana": MODEL_NANOBANANA,
}

ASPECT_SIZES = {
    "1:1": "1920x1920",
    "9:16": "1440x2560",   # TikTok/Reels/Shorts (portrait)
    "16:9": "2560x1440",   # YouTube/landscape
    "4:3": "2560x1920",
    "3:4": "1920x2560",
    "3:2": "2560x1707",
    "2:3": "1707x2560",
}

DEFAULT_NEGATIVE = (
    "blurry, deformed hands, extra fingers, merged fingers, "
    "text, watermark, logo, cartoon, anime, illustration, painting, drawing, "
    "artificial, deformed, ugly, bad anatomy, disfigured, poorly drawn face, "
    "mutation, mutated, extra limbs, bad proportions"
)

# ---------------------------------------------------------------------------
# Core generation
# ---------------------------------------------------------------------------


def generate_base_image(prompt, output_path, aspect_ratio="9:16", seed=42,
                        model="seedream", negative_prompt=None):
    """Generate a single base meme image via Atlas Cloud.

    Args:
        prompt: Seedream T2I prompt for the image.
        output_path: Where to save the generated image.
        aspect_ratio: One of ASPECT_SIZES keys (default "9:16").
        seed: Random seed for reproducibility (default 42).
        model: Model shorthand -- "seedream" or "nanobanana" (default "seedream").
        negative_prompt: Optional negative prompt (falls back to DEFAULT_NEGATIVE).

    Returns:
        output_path on success, None on failure.
    """
    # --- Resolve model ID ---
    model_id = MODEL_MAP.get(model)
    if model_id is None:
        print(f"ERROR: Unknown model '{model}'. Choose from: {', '.join(MODEL_MAP.keys())}",
              file=sys.stderr)
        return None

    # --- Resolve aspect ratio ---
    size = ASPECT_SIZES.get(aspect_ratio)
    if size is None:
        print(f"ERROR: Unknown aspect ratio '{aspect_ratio}'. Choose from: {', '.join(ASPECT_SIZES.keys())}",
              file=sys.stderr)
        return None

    # --- Resolve negative prompt ---
    neg = negative_prompt if negative_prompt is not None else DEFAULT_NEGATIVE

    # --- Load keys ---
    keys = load_keys()
    atlas_key = keys["ATLAS_API_KEY"]

    # --- Print banner ---
    model_short = model_id.split("/")[-1]
    prompt_display = prompt[:100] + ("..." if len(prompt) > 100 else "")
    abs_output = os.path.abspath(output_path)

    print(f"{'=' * 60}")
    print(f"BASE IMAGE GENERATION ({model_short})")
    print(f"{'=' * 60}")
    print(f"  Prompt: {prompt_display}")
    print(f"  Output: {os.path.basename(output_path)}")
    print(f"  Aspect: {aspect_ratio} ({size})")
    print(f"  Seed:   {seed}")
    print(f"  Model:  {model_id}")
    if neg:
        neg_display = neg[:80] + ("..." if len(neg) > 80 else "")
        print(f"  Neg:    {neg_display}")
    print(f"{'=' * 60}")

    start = time.time()

    # --- Build extra params (model-specific) ---
    extra = {"seed": seed}

    # Nano Banana Pro uses aspect_ratio param instead of size
    gen_size = None
    if model_id == MODEL_NANOBANANA:
        extra["aspect_ratio"] = aspect_ratio
        gen_size = None  # NBP doesn't use size param
        neg = None       # NBP doesn't accept negative_prompt
    else:
        gen_size = size

    # --- Generate ---
    result = generate_image_atlas(
        atlas_key=atlas_key,
        model=model_id,
        prompt=prompt,
        output_path=output_path,
        negative_prompt=neg,
        size=gen_size,
        extra_params=extra,
    )

    elapsed = time.time() - start

    if result:
        size_kb = os.path.getsize(abs_output) / 1024
        print(f"{'=' * 60}")
        print(f"  Saved: {os.path.basename(output_path)} ({size_kb:.0f} KB, {elapsed:.0f}s)")
        print(f"{'=' * 60}")

        # Machine-readable JSON summary
        summary = {
            "output": abs_output,
            "size_kb": round(size_kb, 1),
            "model": model_id,
            "aspect_ratio": aspect_ratio,
            "seed": seed,
        }
        print(json.dumps(summary))
        return abs_output
    else:
        print(f"{'=' * 60}")
        print(f"  FAILED after {elapsed:.0f}s")
        print(f"{'=' * 60}")
        return None


# ---------------------------------------------------------------------------
# Batch generation
# ---------------------------------------------------------------------------


def generate_batch(configs, model="seedream"):
    """Generate multiple base images from a list of config dicts.

    Each config dict should have:
        - prompt (required): T2I prompt
        - output (required): output file path
        - aspect_ratio (optional, default "9:16")
        - seed (optional, default 42)
        - negative (optional)

    Args:
        configs: List of config dicts.
        model: Default model shorthand for configs that don't specify one.

    Returns:
        List of result dicts with keys: output, success, size_kb.
    """
    total = len(configs)
    results = []
    succeeded = 0
    failed = 0

    print(f"\n{'=' * 60}")
    print(f"BATCH GENERATION: {total} images")
    print(f"{'=' * 60}\n")

    for i, cfg in enumerate(configs):
        prompt = cfg.get("prompt")
        output = cfg.get("output")

        if not prompt or not output:
            print(f"  [{i + 1}/{total}] SKIPPED: missing prompt or output in config")
            results.append({"output": output, "success": False, "error": "missing prompt or output"})
            failed += 1
            continue

        print(f"\n--- [{i + 1}/{total}] ---")

        result = generate_base_image(
            prompt=prompt,
            output_path=output,
            aspect_ratio=cfg.get("aspect_ratio", "9:16"),
            seed=cfg.get("seed", 42),
            model=cfg.get("model", model),
            negative_prompt=cfg.get("negative"),
        )

        if result:
            size_kb = os.path.getsize(result) / 1024
            results.append({"output": result, "success": True, "size_kb": round(size_kb, 1)})
            succeeded += 1
        else:
            results.append({"output": os.path.abspath(output), "success": False, "error": "generation failed"})
            failed += 1

    # --- Batch summary ---
    print(f"\n{'=' * 60}")
    print(f"BATCH COMPLETE: {succeeded}/{total} succeeded, {failed}/{total} failed")
    print(f"{'=' * 60}")
    print(json.dumps({"batch_results": results, "succeeded": succeeded, "failed": failed, "total": total}))

    return results


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser(
        description="Generate base meme images using Seedream v5.0 Lite on Atlas Cloud"
    )
    parser.add_argument("--prompt", type=str, default=None,
                        help="Seedream T2I prompt for the image (required for single mode)")
    parser.add_argument("--output", type=str, default=None,
                        help="Output file path (required for single mode)")
    parser.add_argument("--aspect-ratio", type=str, default="9:16",
                        choices=list(ASPECT_SIZES.keys()),
                        help="Aspect ratio (default: 9:16)")
    parser.add_argument("--seed", type=int, default=42,
                        help="Random seed (default: 42)")
    parser.add_argument("--model", type=str, default="seedream",
                        choices=list(MODEL_MAP.keys()),
                        help="Model choice (default: seedream)")
    parser.add_argument("--negative", type=str, default=None,
                        help="Negative prompt (optional, uses default if omitted)")
    parser.add_argument("--batch-json", type=str, default=None,
                        help="Path to JSON file with array of image configs for batch generation")

    args = parser.parse_args()

    # --- Batch mode ---
    if args.batch_json:
        if not os.path.exists(args.batch_json):
            print(f"ERROR: Batch JSON file not found: {args.batch_json}", file=sys.stderr)
            sys.exit(1)
        with open(args.batch_json) as f:
            try:
                configs = json.load(f)
            except json.JSONDecodeError as e:
                print(f"ERROR: Invalid JSON in {args.batch_json}: {e}", file=sys.stderr)
                sys.exit(1)
        if not isinstance(configs, list):
            print(f"ERROR: Batch JSON must be an array of config objects", file=sys.stderr)
            sys.exit(1)
        results = generate_batch(configs, model=args.model)
        failed = sum(1 for r in results if not r.get("success"))
        sys.exit(1 if failed == len(results) else 0)

    # --- Single mode ---
    if not args.prompt:
        print("ERROR: --prompt is required (or use --batch-json for batch mode)", file=sys.stderr)
        sys.exit(1)
    if not args.output:
        print("ERROR: --output is required (or use --batch-json for batch mode)", file=sys.stderr)
        sys.exit(1)

    result = generate_base_image(
        prompt=args.prompt,
        output_path=args.output,
        aspect_ratio=args.aspect_ratio,
        seed=args.seed,
        model=args.model,
        negative_prompt=args.negative,
    )

    if not result:
        sys.exit(1)


if __name__ == "__main__":
    main()
