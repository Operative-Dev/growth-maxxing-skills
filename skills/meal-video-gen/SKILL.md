---
name: meal-video-gen
description: Generate "What I Eat in a Day" style rapid-cut healthy meal montage videos using Nano Banana Pro
argument-hint: [--meals N] [--mode plated|ingredients-to-plate|mixed] [--theme <diet/cuisine>] [--duration N] [--text "overlay text"] [--seed N]
allowed-tools: Bash, Read, Write, Edit, Glob, Grep
---

# /meal-video-gen — Healthy Meal Montage Video Generator

Generate TikTok-style "What I Eat in a Day" rapid-cut montage videos featuring casual iPhone-style healthy meal photos. Uses Nano Banana Pro for food photography with an authentic UGC feel and ffmpeg for rapid-cut stitching. Inspired by the wellness food montage format: overhead shots of beautiful plates, ~0.75s per shot, hard cuts, warm natural lighting.

## Shared Utilities

Reuses scripts from `/video-gen` by path:
- `~/.claude/skills/video-gen/scripts/utils.py` — `load_keys()`, `generate_image_atlas()`, `upload_image()`, `find_system_font()`, `get_video_info()`
- `~/.claude/skills/video-gen/scripts/add_overlays.py` — Text overlay compositing with ffmpeg

New scripts specific to meal-video-gen (in `~/.claude/skills/meal-video-gen/scripts/`):
- `generate_meal_images.py` — Generate casual iPhone-style meal images via Nano Banana Pro (batch mode)
- `stitch_montage.py` — Stitch images into rapid-cut montage video with configurable timing
- `build_overlay_config.py` — Auto-generate per-meal timed overlay configs with optional LLM-powered creative text (via Qwen/Bailian endpoint)

## MANDATORY PIPELINE CHECKLIST

**EVERY step must be followed in order. DO NOT skip any step.**

| # | Step | Tool/Script | Output | Required? |
|---|------|------------|--------|-----------|
| 1 | Plan meals | Claude (original creative generation) | Meal list with descriptions | YES |
| 2 | Build image configs | Claude | `meal_configs.json` | YES |
| 3 | Generate images | `generate_meal_images.py` | Meal images in work dir | YES |
| 4 | Review images | Show user the generated images | User approval | YES |
| 5 | Stitch montage | `stitch_montage.py` | `raw_video.mp4` | YES |
| 6 | Add text overlays | `add_overlays.py` (from video-gen) | `final_video.mp4` | YES |
| 7 | Output summary | Show preview + details | — | YES |

## Quick Start

Parse the user's arguments:
- `--meals N` — Number of unique meals to generate (default: 12, recommended 8-15 for a 6-11s video)
- `--mode` — Visual format:
  - `plated` (default): One overhead shot per meal (final plated dish)
  - `ingredients-to-plate`: Two shots per meal (raw ingredients → finished plate). Shows the transformation.
  - `mixed`: Randomly alternate between plated and i2p for variety
- `--theme <diet/cuisine>` — Optional dietary theme:
  - General wellness (default), keto, paleo, Mediterranean, vegan, high-protein, Asian fusion, meal prep, breakfast-only, etc.
- `--duration N` — Target video duration in seconds (default: ~9s). Adjusts shots-per-second.
- `--duration-per-image N` — Seconds per image (default: 0.75). Lower = faster cuts, higher = slower reveals.
- `--text "overlay text"` — Main text overlay (default: auto-generated based on theme)
- `--seed N` — Random seed (default: 42)
- `--aspect-ratio 9:16|16:9|1:1` — default 9:16

### Validation Checklist

1. **ffmpeg available:** Run `which ffmpeg && which ffprobe` — both must be on PATH
2. **ATLAS_API_KEY set:** Check `echo $ATLAS_API_KEY` or verify `.env.local` has `ATLAS_API_KEY`
3. **Python deps:** Verify `Pillow` and `requests` installed: `python3 -c "from PIL import Image; import requests"`

If any check fails, tell the user what is missing and how to fix it.

## Step 1: Plan Meals (Claude's Creative Role — CRITICAL)

**DO NOT just copy from the reference file.** Use your own knowledge of nutrition, world cuisines, food trends, seasonal ingredients, and dietary science to CREATE ORIGINAL, UNIQUE MEALS for every video. Each video should feel fresh and different from the last.

### How to think about meal creation:

1. **Consider the theme/audience** — If the user says "keto", think about what actually works on keto. If "Mediterranean", draw on real Mediterranean cuisine (not just "chicken with feta"). If no theme, create a balanced wellness spread that feels modern and aspirational.
2. **Think like a food influencer** — What meals are trending on TikTok wellness right now? What looks photogenic from overhead? What has good color contrast? What feels achievable but impressive?
3. **Be a nutritionist** — Every plate should be genuinely balanced (protein + vegetable + complex carb). Think about macro balance, micronutrient density, and gut health trends (fermented foods, probiotics).
4. **Draw from global cuisines** — Don't just do American wellness food. Mix in Korean, Japanese, Mexican, Mediterranean, Middle Eastern, Thai, Indian-inspired dishes. This creates visual variety AND broadens appeal.
5. **Think about the VISUAL composition** — A plate of all-brown food photographs terribly. Each meal needs 3+ distinct colors. Think about what pops from overhead: bright greens, vibrant oranges, deep purples, rich reds against neutral plates.
6. **Vary cooking methods** — Raw (poke, salads), roasted (sheet pan), sautéed (stir fry), baked (stuffed peppers), assembled (bowls), no-cook (overnight oats). This creates textural variety across shots.

### Variety rules within a single video:

1. **No repeated proteins** — Don't show chicken twice, salmon twice, etc.
2. **No repeated base carbs** — Don't show rice twice, sweet potato twice, etc.
3. **Mix meal types** — Include breakfast, lunch, dinner, and 1-2 snacks/desserts
4. **Color diversity** — Each meal should have 3+ distinct colors. Across the video, ensure a range of greens, oranges, reds, purples, whites, browns.
5. **Surface variety** — Rotate through different countertops/surfaces (marble, granite, wood, linen, slate) so shots feel like different days/locations
6. **Plate variety** — Mix plate shapes and colors (white ceramic, speckled stoneware, dark bowl, etc.)
7. **Include 1-2 "prep shots"** — A baking tray of sweet potatoes, or a cutting board with chopped vegetables, for visual variety
8. **Include 1 "treat"** — Chocolate dates, energy bites, or a smoothie bowl to show balance
9. **No two videos should have the same meal lineup** — Even with the same theme, generate completely different meals each time. Use different seeds, different cuisines, different seasonal focuses.

### Variety across multiple videos:

When generating multiple videos in a session, make each one feel COMPLETELY different:
- Different cuisine focuses (Video 1: pan-Asian wellness, Video 2: Mediterranean harvest)
- Different seasonal vibes (spring salads vs. winter comfort bowls)
- Different color palettes (earth tones vs. tropical brights)
- Different plating aesthetics (minimalist vs. abundant)

You may glance at `~/.claude/skills/meal-video-gen/references/meal-ideas.md` for inspiration on DESCRIPTION WRITING STYLE (how detailed and specific to be), but generate your own original meal concepts.

Output a structured meal plan:
```json
[
  {
    "meal_name": "scrambled_eggs_avocado",
    "meal_type": "breakfast",
    "meal_description": "Fluffy golden scrambled eggs, half a sliced avocado with red pepper flakes and everything bagel seasoning, three strips of crispy turkey bacon, small pile of magenta pickled beets",
    "ingredients_description": "Three raw brown eggs, one whole avocado, package of turkey bacon, bunch of fresh beets, jar of red pepper flakes, bottle of everything bagel seasoning",
    "mode": "plated",
    "surface": "white marble countertop",
    "plate": "clean white ceramic plate",
    "seed": 42
  }
]
```

### Meal Description Writing Rules

- **Be extremely specific about food items** — "fluffy golden scrambled eggs" not just "eggs"
- **Specify colors** — "magenta pickled beets", "bright green snap peas", "golden-brown roasted sweet potato"
- **Specify quantities/arrangement** — "three strips", "half a sliced avocado", "small pile of"
- **Specify garnishes and seasonings** — "drizzle of olive oil", "sprinkle of sesame seeds", "fresh cilantro leaves"
- **Describe textures** — "crispy", "fluffy", "roasted", "sautéed", "fresh"
- **Include natural imperfections** — "sauce dripped on the plate rim", "slightly charred edges", "a few crumbs on the table", "uneven avocado mash"
- **Think casual, not styled** — describe food like it just arrived at the table, not like it was arranged for a magazine

### Image Style: Casual iPhone UGC

All meal images use a casual iPhone/smartphone photography style. The images should look like they were taken by a real person for TikTok or Instagram — NOT professional food photography. Key principles:

- **Shot on iPhone feel** — slightly imperfect framing, not perfectly centered
- **Real imperfections** — messy sauce drips, uneven cuts, crumbs, grease shine, slight motion blur
- **Natural lighting only** — indoor warm lighting, window light, outdoor sun. NO studio setups
- **Real-life context** — table clutter, napkins, drinks, utensils visible in background
- **NOT overly styled** — food looks like it just arrived, not arranged for a photoshoot
- **Authentic textures** — crispy, oily, juicy, flaky, melted. Must feel edible and real
- **Final test:** "Would someone scroll past this on TikTok and assume it's real?"

## Step 2: Build Image Configs

Convert the meal plan to a batch config JSON file:

```bash
WORK_DIR="./meal-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$WORK_DIR"
```

Write the configs to `$WORK_DIR/meal_configs.json`. The script handles prompt construction internally — you provide meal descriptions, surfaces, plates, and lighting preferences.

## Step 3: Generate Images

```bash
python3 ~/.claude/skills/meal-video-gen/scripts/generate_meal_images.py \
  --batch-json "$WORK_DIR/meal_configs.json" \
  --output-dir "$WORK_DIR/images"
```

This generates all meal images via Nano Banana Pro on Atlas Cloud.
- **Plated mode:** ~10-15 seconds per image, ~$0.03/image
- **Ingredients-to-plate mode:** ~20-30 seconds per meal (2 images), ~$0.06/meal

For 12 meals in plated mode: ~2-3 minutes, ~$0.36 total.

## Step 4: Review Images

Read and show the user all generated images for review. If any look off, regenerate individual images with adjusted prompts.

## Step 5: Stitch Montage

Build the rapid-cut montage video from the generated images:

```bash
python3 ~/.claude/skills/meal-video-gen/scripts/stitch_montage.py \
  --manifest "$WORK_DIR/images/meal_manifest.json" \
  --output "$WORK_DIR/raw_video.mp4" \
  --duration 0.75 \
  --fps 30
```

### Duration Control

| Meals | Mode | Images | Duration/Image | Total Duration |
|-------|------|--------|---------------|----------------|
| 8 | plated | 8 | 0.75s | ~6s |
| 12 | plated | 12 | 0.75s | ~9s |
| 15 | plated | 15 | 0.75s | ~11.25s |
| 8 | i2p | 16 | 0.75s | ~12s |
| 6 | mixed | ~9 | 0.75s | ~6.75s |
| 12 | plated | 12 | 1.0s | ~12s |
| 12 | plated | 12 | 0.5s | ~6s |

Adjust `--duration` (seconds per image) to hit the target video length:
- **Fast TikTok style (reference video):** 0.75s per image
- **Slower reveal:** 1.0-1.5s per image
- **Ultra-fast dopamine hit:** 0.5s per image

## Step 6: Add Text Overlays

Use `build_overlay_config.py` to generate per-meal timed overlays via the Qwen LLM, then apply them with `add_overlays.py`.

### Step 6a: Generate Overlay Config (LLM is ON by default)

```bash
python3 ~/.claude/skills/meal-video-gen/scripts/build_overlay_config.py \
  --meal-plan "$WORK_DIR/meal_plan.json" \
  --output "$WORK_DIR/overlay_config.json" \
  --duration-per-image 0.75
```

With a theme hint:
```bash
python3 ~/.claude/skills/meal-video-gen/scripts/build_overlay_config.py \
  --meal-plan "$WORK_DIR/meal_plan.json" \
  --output "$WORK_DIR/overlay_config.json" \
  --duration-per-image 0.75 \
  --theme "high protein gains"
```

The LLM generates:
- **Hook text** at `center_top` — a unique, clever, scroll-stopping caption (NEVER "what I eat in a day" — the LLM is instructed to avoid generic phrases and generate creative hooks like "fueling my villain arc" or "my fridge is unhinged")
- **Per-meal labels** at `center_bottom` — short appetizing descriptions timed to each image (e.g., "crispy miso glazed salmon" for 0.75s)

**Positioning**: Text stays at the TOP and BOTTOM edges only. The food in the center of the frame is never covered by text.

**Required env var:** `ALIBABA_CODING_API_KEY` must be set (in environment or `.env.local`).

#### Config Options

| Flag | Default | Description |
|------|---------|-------------|
| `--theme "text"` | none | Theme/vibe hint for the LLM (e.g., "keto", "vegan", "meal prep") |
| `--model NAME` | qwen3.5-plus | LLM model to use |
| `--hook "text"` | LLM-generated | Override the LLM hook with your own text |
| `--duration-per-image N` | 0.75 | Must match the value used in stitch_montage.py |
| `--hook-font-size N` | 48 | Hook text font size |
| `--meal-font-size N` | 34 | Per-meal label font size |
| `--no-llm` | false | Disable LLM, use plain `meal_type \| meal_name` labels |
| `--no-meal-type` | false | Omit "breakfast \|" prefix (basic mode only) |

#### Example Output (12 plated meals @ 0.75s)

```json
{
  "overlays": [
    {"text": "my fridge is unhinged", "font_size": 48, "position": "center_top", "start": 0, "end": 9.0},
    {"text": "crispy miso glazed salmon", "font_size": 34, "position": "center_bottom", "start": 0, "end": 0.75},
    {"text": "berry parfait heaven", "font_size": 34, "position": "center_bottom", "start": 0.75, "end": 1.5},
    {"text": "mediterranean crunch bowl", "font_size": 34, "position": "center_bottom", "start": 1.5, "end": 2.25},
    {"text": "spicy korean beef wraps", "font_size": 34, "position": "center_bottom", "start": 2.25, "end": 3.0}
  ]
}
```

The hook is always unique — the script randomly selects a creative angle (lifestyle, flex, transformation, challenge, POV, aesthetic, rebellious, abundance) and the LLM generates accordingly.

#### From Manifest (alternative input)

```bash
python3 ~/.claude/skills/meal-video-gen/scripts/build_overlay_config.py \
  --manifest "$WORK_DIR/images/meal_manifest.json" \
  --output "$WORK_DIR/overlay_config.json" \
  --duration-per-image 0.75
```

### Step 6b: Apply Overlays

```bash
python3 ~/.claude/skills/video-gen/scripts/add_overlays.py \
  --input "$WORK_DIR/raw_video.mp4" \
  --output "$WORK_DIR/final_video.mp4" \
  --config "$WORK_DIR/overlay_config.json"
```
```

## Step 7: Output Summary

Present:
1. **Final video path:** Absolute path to `final_video.mp4`
2. **Duration:** Total video length
3. **Resolution:** Output resolution
4. **Meals shown:** List of meals in order
5. **Cost:** Estimated total cost
6. **All generated images:** List for user reference

```
Output directory: ./meal-YYYYMMDD-HHMMSS/
  images/                    -- Generated meal images (Nano Banana Pro)
    meal_manifest.json       -- Image generation manifest
    scrambled_eggs_avocado.jpg
    salmon_asparagus.jpg
    ...
  meal_configs.json          -- Batch config used
  raw_video.mp4              -- Montage before overlays
  overlay_config.json        -- Text overlay config
  final_video.mp4            -- Final video with text
  meal_summary.json          -- Full pipeline metadata
```

## Cost Reference

| Meals | Mode | Images | Est. Cost |
|-------|------|--------|-----------|
| 8 | plated | 8 | ~$0.24 |
| 12 | plated | 12 | ~$0.36 |
| 15 | plated | 15 | ~$0.45 |
| 8 | i2p | 16 | ~$0.48 |
| 12 | mixed | ~18 | ~$0.54 |

Costs assume Atlas Cloud Nano Banana Pro pricing (~$0.03/image). Factor 1.5x for regeneration budget.

**Note:** This skill generates STILL IMAGES stitched into a montage (not AI video from WAN 2.6). This is intentional — the reference format uses entirely static overhead shots with hard cuts. No motion generation is needed, which makes it much faster and cheaper than video-gen.

## Advanced: Hybrid with WAN 2.6 Video

For a premium version where each meal shot has subtle motion (steam rising, slight focus shift), you can optionally generate a 5s video clip per meal using `generate_single.py` from video-gen, then trim each clip to 0.75s. This is ~$1.08 for 12 meals vs ~$0.36 for stills, and takes ~30 minutes vs ~3 minutes. Only recommended for hero content.

```bash
# Per-meal video generation (optional premium mode)
python3 ~/.claude/skills/video-gen/scripts/generate_single.py \
  --image "$WORK_DIR/images/meal_name.jpg" \
  --prompt "Static overhead shot, subtle steam rising from warm food, very slight natural light flicker, food glistening" \
  --negative "camera movement, zoom, pan, hands, people, text, motion blur" \
  --seed 42 \
  --output "$WORK_DIR/clips/meal_name.mp4" \
  --resolution 1080p \
  --shot-type single \
  --duration 5
```

Then trim to 0.75s and stitch:
```bash
ffmpeg -y -i clip.mp4 -t 0.75 -c copy trimmed_clip.mp4
```

## Reference Documents

- `~/.claude/skills/meal-video-gen/references/meal-ideas.md` — Description style guide with examples (for writing quality, NOT for copying meals)
- `~/.claude/skills/video-gen/references/wan26-guide.md` — WAN 2.6 guide (for optional premium video mode)

## Troubleshooting

| Issue | Solution |
|-------|----------|
| `ffmpeg not found` | Install with `brew install ffmpeg` (macOS) |
| Images look too AI/synthetic | Nano Banana Pro is the most realistic model available. Add specific texture descriptions ("visible steam", "slight crumbs", "uneven portions") |
| All images look same surface | Ensure meal configs use different `surface` values — the script auto-rotates if not specified |
| Video too short | Increase `--meals` count or increase `--duration-per-image` |
| Video too long | Decrease meals or decrease duration per image (try 0.5s for ultra-fast cuts) |
| Meals look repetitive | Ensure variety: different proteins, different carbs, different colors, different surfaces per the rules in Step 1 |
| Colors look washed out | Add "vibrant", "appetizing", "rich colors" to meal descriptions (but keep it natural, not hyper-edited) |
| Food looks fake | Describe imperfections: "slightly charred edges", "sauce dripped on plate rim", "uneven avocado mash" |
