---
name: meme-gen
description: Generate original meme videos from text prompts using AI image generation and WAN 2.6 Flash
argument-hint: <topic/niche> [--template drake|panik|expanding-brain|single|compilation] [--panels N] [--duration N] [--aspect-ratio 9:16|16:9|1:1] [--overlay "text"]
allowed-tools: Bash, Read, Write, Edit, Glob, Grep
---

# /meme-gen — Original Meme Video Generation from Text Prompts

Generate original meme videos from scratch — no reference video needed. Uses Seedream v5.0 Lite for text-to-image base image generation, WAN 2.6 Flash for image-to-video on Atlas Cloud, and ffmpeg for stitching and text overlays. Supports single-scene, two-panel (Drake), three-panel (Panik/Kalm), four-panel (Expanding Brain), and compilation formats.

## Shared Utilities

This skill reuses scripts from `/video-gen` by path (NOT copied):
- `~/.claude/skills/video-gen/scripts/utils.py` — `load_keys()`, `generate_atlas()`, `generate_image_atlas()`, `upload_image()`, `find_system_font()`, `get_video_info()`, `normalize_video_resolution()`
- `~/.claude/skills/video-gen/scripts/generate_single.py` — Single video clip generation (image-to-video via Atlas Cloud)
- `~/.claude/skills/video-gen/scripts/add_overlays.py` — Text overlay compositing with ffmpeg

New scripts specific to meme-gen (in `~/.claude/skills/meme-gen/scripts/`):
- `generate_base_image.py` — Generate base meme images from text prompts using Seedream v5.0 Lite T2I
- `stitch_panels.py` — Stitch multiple independent video clips with hard cuts (NOT cross-dissolve, since meme panels are independent scenes)

## MANDATORY PIPELINE CHECKLIST

**EVERY step must be followed in order. DO NOT skip any step.**

| # | Step | Tool/Script | Output | Required? |
|---|------|------------|--------|-----------|
| 1 | Define meme concept | User input + Claude | Meme script (topic, text, panels) | YES |
| 2 | Select template | Claude picks from templates | Template config | YES |
| 3 | Write image prompts | Claude (using meme-templates.md) | Seedream T2I prompts per panel | YES |
| 4 | Generate base images | `generate_base_image.py` | Base image(s) in work dir | YES |
| 5 | Write video prompts | Claude (WAN 2.6 rules) | WAN prompt per panel | YES |
| 6 | Generate video clips | `generate_single.py` (from video-gen) | Video clip(s) | YES |
| 7 | Stitch panels | `stitch_panels.py` | Combined video (if multi-panel) | If multi-panel |
| 8 | Add text overlays | `add_overlays.py` (from video-gen) | Final video with text | YES |
| 9 | Output summary | Show preview + details | — | YES |

## Quick Start

Parse the user's arguments:
- `<topic/niche>` — required, the subject area (hunting, tech, gaming, fitness, etc.)
- `--template` — meme format (default: auto-select based on concept)
  - `single` — one scene, one clip
  - `drake` — two-panel reject/approve
  - `panik` — three-panel Panik/Kalm/Panik
  - `expanding-brain` — four-panel escalation
  - `compilation` — 3-6 panel series
- `--panels N` — override panel count (ignored if template implies a fixed count)
- `--duration N` — seconds per panel (default: 5)
- `--aspect-ratio 9:16|16:9|1:1` — default 9:16 (TikTok/Reels)
- `--overlay "text"` — custom overlay text (otherwise generated from meme concept)
- `--seed N` — random seed (default: 42)

### Validation Checklist

1. **ffmpeg available:** Run `which ffmpeg && which ffprobe` — both must be on PATH
2. **ATLAS_API_KEY set:** Check `echo $ATLAS_API_KEY` or verify `.env.local` has `ATLAS_API_KEY`
3. **Python deps:** Verify `Pillow` and `requests` are installed: `python3 -c "from PIL import Image; import requests"`

If any check fails, tell the user what is missing and how to fix it.

## Template Types

### 1. Single Scene (simplest)
- 1 base image -> 1 video clip (5s) -> text overlay
- Good for: POV reactions, "when you..." memes, relatable situations
- Cost: ~$0.12 ($0.03 image + $0.09 video)

### 2. Two-Panel (Drake format, Before/After, Expectation/Reality)
- 2 base images -> 2 video clips -> hard cut stitch -> text overlays
- Good for: Comparison memes, reject/approve, then/now
- Cost: ~$0.24

### 3. Three-Panel (Panik/Kalm/Panik, Distracted Boyfriend)
- 3 base images -> 3 video clips -> hard cut stitch -> text overlays
- Cost: ~$0.36

### 4. Four-Panel (Expanding Brain, 4-panel comic)
- 4 base images -> 4 video clips -> hard cut stitch -> text overlays
- Cost: ~$0.48

### 5. Compilation (Camp Types, Stereotype series)
- 3-6 base images -> 3-6 video clips -> hard cut stitch -> text overlays
- Cost: ~$0.36-$0.72

## Step 1: Define Meme Concept

Work with the user to define:
- The meme concept/joke
- Text for each panel (what caption appears on screen)
- What the base image should show per panel (the visual scene)
- What subtle motion should happen in each clip (WAN prompt direction)

Output a meme script structured as:
```json
{
  "topic": "hunting",
  "template": "drake",
  "panels": [
    {
      "label": "Panel 1 (reject)",
      "overlay_text": "Using a $3000 rangefinder",
      "scene_description": "Hunter squinting through expensive electronic rangefinder, frustrated expression",
      "motion_description": "Subtle head shake, slight frown deepening"
    },
    {
      "label": "Panel 2 (approve)",
      "overlay_text": "Just walking closer",
      "scene_description": "Same hunter grinning confidently, walking forward through tall grass",
      "motion_description": "Confident stride, slight smirk, gentle grass swaying"
    }
  ],
  "aspect_ratio": "9:16",
  "duration_per_panel": 5,
  "seed": 42
}
```

## Step 2: Select Template

Based on the concept, pick from the 5 template types above. Reference `~/.claude/skills/meme-gen/references/meme-templates.md` for examples and format-specific guidance.

Match the joke structure to the format:
- **Comparison/contrast** -> Two-Panel (Drake)
- **Escalation/levels** -> Four-Panel (Expanding Brain)
- **Tension-relief-tension** -> Three-Panel (Panik/Kalm/Panik)
- **Simple reaction** -> Single Scene
- **Category showcase** -> Compilation

## Step 3: Write Image Prompts

For EACH panel, write a Seedream v5.0 Lite text-to-image prompt following the image prompt rules below.

### Image Prompt Rules (Seedream T2I)

1. **Candid iPhone photo style** — use specific camera/lens references (e.g., "Canon EOS R5, 35mm lens, f/2.8") or "shot on iPhone"
2. **Aspect ratio sizes:** use `1024x1792` for 9:16, `1792x1024` for 16:9, `1024x1024` for 1:1
3. **Simple backgrounds** — solid colors or simple environments work best
4. **Single person per panel** — WAN works best with 1 person
5. **Describe pose, expression, clothing, and setting explicitly** — leave nothing ambiguous
6. **Avoid complex hand-object interactions** — high artifact risk with intricate grips
7. **NO text in the image prompt** — text is added as overlay in Step 8
8. **Consistent character across panels** — use identical clothing, hair, and build descriptions for all panels of the same meme

Example prompt (single panel):
```
Candid photograph of a young man in his late 20s wearing a camo hunting jacket and orange beanie, standing in a pine forest clearing at golden hour. He squints through a large electronic rangefinder held in both hands at eye level, frustrated expression, slight furrowed brow. Shot on Canon EOS R5, 85mm lens, f/2.0, shallow depth of field. Natural warm backlighting through trees. Film grain, slight lens flare. One person only.
```

## Step 4: Generate Base Images

Create a timestamped work directory and generate base images:

```bash
WORK_DIR="./meme-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$WORK_DIR"
```

For each panel:
```bash
python3 ~/.claude/skills/meme-gen/scripts/generate_base_image.py \
  --prompt "<seedream-prompt>" \
  --output "$WORK_DIR/panel_1.jpg" \
  --aspect-ratio 9:16 \
  --seed 42
```

For multi-panel memes, run once per panel. These can be parallelized (independent generations).

Takes ~10-15 seconds per image at ~$0.032/image.

## Step 5: Write Video Prompts

For EACH panel, write a WAN 2.6 Flash-compliant prompt based on the generated image. Follow WAN prompt rules strictly.

### Video Prompt Rules (WAN 2.6 Flash)

1. **Camera description FIRST:** Start with camera setup.
   - `"Static [wide/medium] shot, locked camera, no zoom or pan."`
   - Meme videos are typically static camera — use this unless the concept demands movement.

2. **State-based language:** Describe what IS happening, not what will happen.
   - YES: "He shakes his head slowly, lips pressed together in disapproval"
   - NO: "He starts to shake his head and then frowns"

3. **Both hands ALWAYS described:** Every prompt must describe both the right hand and left hand explicitly. No ambiguity.

4. **Length:** 80-120 words, maximum 800 characters total.

5. **Single activity per clip:** One continuous state or action per panel.

6. **End with constraints:** Always end with `"One person only."`

7. **Minimal motion is FINE:** Meme videos are often mostly-still with subtle movement (typing, gestures, expressions, blinking). Do not force excessive action.

### Negative Prompt (universal — use for ALL generations)

```
camera movement, zoom, camera pan, close-up, camera shift, extra objects in hands, phantom objects, objects appearing, morphing, extra fingers, deformed hands, mangled hands, duplicate limbs, identity drift, face morphing, object warping, sudden jerky movement, frozen pose, motion blur, extra people, text, watermarks, low quality, worst quality, blurry, defects
```

## Step 6: Generate Video Clips

For EACH panel, generate a video clip using `generate_single.py` from video-gen:

```bash
python3 ~/.claude/skills/video-gen/scripts/generate_single.py \
  --image "$WORK_DIR/panel_1.jpg" \
  --prompt "<wan-prompt>" \
  --negative "<negative-prompt>" \
  --seed 42 \
  --output "$WORK_DIR/clip_1.mp4" \
  --resolution 1080p \
  --shot-type single \
  --duration 5
```

Repeat for each panel (`panel_2.jpg` -> `clip_2.mp4`, etc.). Clips can be generated in parallel.

Takes ~2-3 minutes per 5s clip at ~$0.09/clip.

## Step 7: Stitch Panels (Multi-Panel Only)

For memes with 2+ panels, stitch clips together with hard cuts (NOT cross-dissolve — meme panels are independent scenes):

```bash
python3 ~/.claude/skills/meme-gen/scripts/stitch_panels.py \
  --clips "$WORK_DIR/clip_1.mp4" "$WORK_DIR/clip_2.mp4" \
  --output "$WORK_DIR/raw_video.mp4" \
  --transition cut
```

For more clips, list all of them:
```bash
python3 ~/.claude/skills/meme-gen/scripts/stitch_panels.py \
  --clips "$WORK_DIR/clip_1.mp4" "$WORK_DIR/clip_2.mp4" "$WORK_DIR/clip_3.mp4" "$WORK_DIR/clip_4.mp4" \
  --output "$WORK_DIR/raw_video.mp4" \
  --transition cut
```

**Skip this step for single-scene memes** — just rename or copy `clip_1.mp4` to `raw_video.mp4`.

## Step 8: Add Text Overlays

Build an overlay config JSON and apply text overlays using `add_overlays.py` from video-gen.

### Overlay Config Format

Calculate timing based on panel count and duration:
- For a 2-panel meme at 5s each: Panel 1 text runs 0-5s, Panel 2 text runs 5-10s
- For a single-scene meme at 5s: Text runs 0-5s

```json
{
  "overlays": [
    {"text": "Using a $3000 rangefinder", "font_size": 52, "position": "center_top", "start": 0, "end": 5},
    {"text": "Just walking closer", "font_size": 52, "position": "center_top", "start": 5, "end": 10}
  ]
}
```

Save the config and run:
```bash
python3 ~/.claude/skills/video-gen/scripts/add_overlays.py \
  --input "$WORK_DIR/raw_video.mp4" \
  --output "$WORK_DIR/final_video.mp4" \
  --config "$WORK_DIR/overlay_config.json"
```

### Text Overlay Best Practices

- **Position:** `center_top` is standard for most meme formats
- **Font size:** 52 for main captions, 38 for secondary text or handles
- **Readability:** Text gets a black outline automatically — but position away from busy image areas
- **Multi-line:** Use `\n` for line breaks in long captions
- **Consistent placement:** Use the same position for all panels of the same meme for visual continuity

## Step 9: Output Summary

After generation completes, present:

1. **Final video path:** Absolute path to `final_video.mp4`
2. **Duration:** Total video length
3. **Resolution:** Output resolution
4. **Cost:** Estimated total cost (images + video clips)
5. **Panel images:** List all base images generated
6. **Prompts used:** All image and video prompts

```
Output directory: ./meme-YYYYMMDD-HHMMSS/
  panel_1.jpg, panel_2.jpg, ...  -- Base images (Seedream T2I)
  clip_1.mp4, clip_2.mp4, ...    -- Individual video clips (WAN 2.6 Flash)
  raw_video.mp4                  -- Stitched video (before overlays)
  final_video.mp4                -- Final video with text overlays
  overlay_config.json            -- Overlay timing and text config
  prompts.json                   -- All image and video prompts used
  previews/                      -- Preview frames
  meme_summary.json              -- Full pipeline metadata
```

## Cost Reference

| Template | Images | Clips | Total Cost |
|----------|--------|-------|------------|
| Single | 1 | 1x5s | ~$0.12 |
| Two-Panel | 2 | 2x5s | ~$0.24 |
| Three-Panel | 3 | 3x5s | ~$0.36 |
| Four-Panel | 4 | 4x5s | ~$0.48 |
| Compilation (5) | 5 | 5x5s | ~$0.61 |

Costs assume Atlas Cloud pricing: $0.032/image (Seedream T2I), $0.018/sec (WAN Flash).
Factor 2x for regeneration budget.

## Reference Documents

For detailed prompt engineering guidance, read:
- `~/.claude/skills/meme-gen/references/meme-templates.md` — Meme format examples and template-specific guidance
- `~/.claude/skills/video-gen/references/wan26-guide.md` — Comprehensive WAN 2.6 prompt guide
- `~/.claude/skills/video-gen/references/prompt-templates.md` — Copy-paste templates by scene type

## Troubleshooting

| Issue | Solution |
|-------|----------|
| `ffmpeg not found` | Install with `brew install ffmpeg` (macOS) or `apt install ffmpeg` (Linux) |
| `Pillow not found` | Install with `pip install Pillow` |
| `requests not found` | Install with `pip install requests` |
| Base image too AI-looking | Add specific camera/lens, skin imperfections, film grain to prompt |
| Hand artifacts in video | Simplify hand description, avoid object interaction |
| Multi-person scene fails | Keep to 1 person per panel |
| Video too static | Add subtle motion cues: "gentle breathing, slight head turn, blinking" |
| Video too much motion | Add "minimal motion, nearly still, subtle micro-movements only" |
| Text overlays unreadable | Use larger font, add black outline, position away from busy areas |
| Wrong aspect ratio | Check `--aspect-ratio` matches target platform (9:16 for TikTok, 16:9 for YouTube, 1:1 for Instagram) |
| Panels don't match style | Use same camera/lighting/clothing description across all panel prompts |
| Generation timeout | Atlas Cloud may be under load — retry after a few minutes |
| Stitched video has resolution mismatch | Ensure all panels use the same `--aspect-ratio`; `stitch_panels.py` normalizes automatically |
