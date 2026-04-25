#!/usr/bin/env python3
"""
Generate a diverse roster of AI influencer portraits using Seedream v5.0 Lite on Atlas Cloud.
Saves portraits + metadata JSON to an influencers/ directory.
"""

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import load_keys, generate_image_atlas

MODEL = "bytedance/seedream-v5.0-lite"

# Diverse influencer personas — each is distinct and memorable.
# Prompts use photorealistic techniques: specific camera/lens, skin imperfections,
# natural lighting, candid expressions, film grain. Avoids generic "Photorealistic,
# 4k quality" language which ironically triggers AI artifacts.
PERSONAS = [
    {
        "id": "marcus",
        "name": "Marcus Chen",
        "gender": "male",
        "prompt": (
            "Candid headshot of a 26 year old East Asian man, short styled black hair with slight "
            "fade on sides, clean shaven. Mid-conversation expression, mouth slightly open. Visible "
            "pores on nose and forehead, faint under-eye circles, a couple small marks on jawline. "
            "Slightly wrinkled heather gray crew neck t-shirt. White background. Shot on Canon EOS R5, "
            "85mm f/1.4, soft window light from left casting gentle shadow under jaw. Subtle film "
            "grain, natural skin tones, not retouched."
        ),
    },
    {
        "id": "aisha",
        "name": "Aisha Thompson",
        "gender": "female",
        "prompt": (
            "Candid headshot of a 24 year old Black woman, natural curly dark brown hair pulled back "
            "loosely, small gold hoop earrings. Caught mid-laugh, teeth showing, eyes slightly "
            "squinted. Visible skin texture on cheeks, tiny beauty mark near left eyebrow, slightly "
            "uneven skin tone on forehead. Fitted black turtleneck top. White background. Shot on "
            "Canon EOS R5, 85mm f/1.4, soft window light from right with gentle shadows under "
            "cheekbones. Subtle film grain, natural color grading, not retouched."
        ),
    },
    {
        "id": "jake",
        "name": "Jake Rivera",
        "gender": "male",
        "prompt": (
            "Candid headshot of a 28 year old Latino man, medium length wavy dark brown hair, neatly "
            "trimmed beard with a few lighter patches. Relaxed half-smile, looking slightly off-camera. "
            "Visible pores on nose, faint laugh lines, a small scar on chin. Plain navy blue crew "
            "neck t-shirt with slight collar stretch. White background. Shot on Sony A7IV, 85mm "
            "f/1.8, soft diffused light from upper left, gentle shadow on neck. Subtle film grain, "
            "warm natural tones, not retouched."
        ),
    },
    {
        "id": "priya",
        "name": "Priya Sharma",
        "gender": "female",
        "prompt": (
            "Candid headshot of a 25 year old South Asian woman, long straight dark brown hair past "
            "shoulders with a few flyaway strands. Confident closed-mouth smile, head tilted slightly. "
            "Visible pores on nose, faint dark circles, subtle unevenness in skin tone around temples. "
            "Olive green crew neck t-shirt. White background. Shot on Canon EOS R5, 85mm f/1.4, "
            "soft window light from left, delicate shadow under jawline. Subtle film grain, natural "
            "skin tones, not retouched."
        ),
    },
    {
        "id": "tyler",
        "name": "Tyler Brooks",
        "gender": "male",
        "prompt": (
            "Candid headshot of a 27 year old white man, dirty blonde short textured hair, light "
            "stubble unevenly grown, blue eyes. Mid-sentence expression, slightly raised eyebrows. "
            "Visible pores on cheeks and nose, faint freckles across bridge of nose, slightly chapped "
            "lips. White crew neck t-shirt. White background. Shot on Nikon Z8, 85mm f/1.4, soft "
            "natural light from upper right, gentle shadow under chin. Subtle film grain, cool "
            "natural tones, not retouched."
        ),
    },
    {
        "id": "maya",
        "name": "Maya Okafor",
        "gender": "female",
        "prompt": (
            "Candid headshot of a 23 year old Black woman, short natural TWA hairstyle, small nose "
            "stud on left side. Wide genuine smile showing teeth, eyes bright and engaged. Visible "
            "skin texture on forehead, tiny mark on right cheek, slightly uneven lip color. Rust "
            "orange crew neck t-shirt. White background. Shot on Canon EOS R5, 85mm f/1.4, soft "
            "window light from left casting warm highlight on cheekbone. Subtle film grain, rich "
            "natural skin tones, not retouched."
        ),
    },
    {
        "id": "kai",
        "name": "Kai Nakamura",
        "gender": "male",
        "prompt": (
            "Candid headshot of a 25 year old Japanese man, longer black hair swept to one side with "
            "a few strands out of place, clean shaven, defined jawline. Thoughtful expression, slight "
            "smirk, looking just past camera. Visible pores on nose, faint under-eye shadows, small "
            "mole near left ear. Charcoal gray henley shirt, top button undone. White background. "
            "Shot on Sony A7IV, 85mm f/1.8, soft diffused light from right, subtle shadow along jaw. "
            "Subtle film grain, natural tones, not retouched."
        ),
    },
    {
        "id": "sofia",
        "name": "Sofia Perez",
        "gender": "female",
        "prompt": (
            "Candid headshot of a 26 year old Latina woman, shoulder-length dark wavy hair slightly "
            "tousled, brown eyes. Warm inviting expression caught between words, lips slightly parted. "
            "Visible pores on cheeks, faint smile lines, a tiny freckle on upper lip. White fitted "
            "v-neck t-shirt. White background. Shot on Canon EOS R5, 85mm f/1.4, soft window light "
            "from upper left, gentle shadow under jaw and collarbone. Subtle film grain, warm "
            "natural color grading, not retouched."
        ),
    },
    {
        "id": "devin",
        "name": "Devin Washington",
        "gender": "male",
        "prompt": (
            "Candid headshot of a 29 year old Black man, short cropped hair with sharp lineup, "
            "well-groomed full beard with a few gray hairs at chin. Confident easy smile, one eyebrow "
            "slightly raised. Visible skin texture on forehead, faint razor bump on neck, natural "
            "shine on nose. Black bomber jacket over white t-shirt. White background. Shot on Nikon "
            "Z8, 85mm f/1.4, soft window light from right casting shadow along left jaw. Subtle "
            "film grain, rich natural tones, not retouched."
        ),
    },
    {
        "id": "emma",
        "name": "Emma Larsson",
        "gender": "female",
        "prompt": (
            "Candid headshot of a 27 year old Scandinavian woman, straight platinum blonde bob "
            "haircut with a few strands tucked behind ear, green eyes. Cool confident expression, "
            "slight closed-mouth smile, head turned slightly. Visible pores on nose, faint redness "
            "on cheeks, light under-eye circles. Light blue chambray button-up shirt, top button "
            "undone. White background. Shot on Canon EOS R5, 85mm f/1.4, soft diffused light from "
            "left, delicate shadow under cheekbone. Subtle film grain, cool natural tones, not "
            "retouched."
        ),
    },
]


def generate_influencers(output_dir, personas=None, seed=None):
    """Generate influencer portrait images.

    Args:
        output_dir: Directory to save portraits and metadata
        personas: List of persona dicts to generate (default: all PERSONAS)
        seed: Optional seed for reproducibility
    """
    keys = load_keys()
    atlas_key = keys["ATLAS_API_KEY"]

    if personas is None:
        personas = PERSONAS

    os.makedirs(output_dir, exist_ok=True)

    print(f"{'='*60}")
    print(f"GENERATING {len(personas)} INFLUENCER PORTRAITS")
    print(f"  Model: {MODEL}")
    print(f"  Output: {output_dir}")
    print(f"{'='*60}")

    results = []
    for i, persona in enumerate(personas):
        pid = persona["id"]
        out_path = os.path.join(output_dir, f"{pid}.jpg")

        # Skip if already generated
        if os.path.exists(out_path):
            print(f"\n--- {i+1}/{len(personas)}: {persona['name']} (already exists, skipping) ---")
            results.append({**persona, "image": os.path.abspath(out_path)})
            continue

        print(f"\n--- {i+1}/{len(personas)}: {persona['name']} ---")

        extra = {}
        if seed is not None:
            extra["seed"] = seed + i  # Different seed per persona but reproducible

        result = generate_image_atlas(
            atlas_key=atlas_key,
            model=MODEL,
            prompt=persona["prompt"],
            output_path=out_path,
            extra_params=extra if extra else None,
        )

        if result:
            results.append({**persona, "image": os.path.abspath(out_path)})
        else:
            print(f"  FAILED: {persona['name']}")
            results.append({**persona, "error": "generation failed"})

    # Save roster metadata
    roster_path = os.path.join(output_dir, "roster.json")
    roster = {
        "model": MODEL,
        "count": len([r for r in results if "image" in r]),
        "influencers": results,
    }
    with open(roster_path, "w") as f:
        json.dump(roster, f, indent=2)

    succeeded = len([r for r in results if "image" in r])
    print(f"\n{'='*60}")
    print(f"ROSTER COMPLETE: {succeeded}/{len(personas)} generated")
    print(f"  Roster: {roster_path}")
    print(f"{'='*60}")
    print(json.dumps(roster))
    return roster


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate AI influencer portraits")
    parser.add_argument("--output", required=True, help="Output directory for portraits")
    parser.add_argument("--count", type=int, default=None,
                        help="Number of influencers to generate (default: all 10)")
    parser.add_argument("--seed", type=int, default=None, help="Random seed for reproducibility")
    parser.add_argument("--list", action="store_true", help="List available personas and exit")
    args = parser.parse_args()

    if args.list:
        for p in PERSONAS:
            print(f"  {p['id']:12s} {p['name']:20s} ({p['gender']})")
        sys.exit(0)

    personas = PERSONAS[:args.count] if args.count else PERSONAS
    generate_influencers(args.output, personas, seed=args.seed)
