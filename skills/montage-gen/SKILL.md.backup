---
name: meal-montage-gen
description: Recreate a "What I Eat in a Day" montage video segment-by-segment using AI video generation (WAN 2.6 Flash)
argument-hint: <reference-video> [--client-context client.json] [--user-notes "notes"] [--overlay "text"] [--seed N]
allowed-tools: Bash, Read, Write, Edit, Glob, Grep
---

# /meal-montage-gen — Montage Recreation from Reference Video

Recreate an existing "What I Eat in a Day" TikTok/Reels montage by deconstructing it into individual food segments, analyzing each one, removing text/watermarks, generating new AI video for each segment using WAN 2.6 Flash, and stitching them back into a new montage with overlays. Unlike `/meal-video-gen` (generates from scratch with images), this **recreates a reference video** segment-by-segment with AI video that has actual motion (steam, glistening, subtle movement). Incorporates client brand context and user customization.

## MANDATORY PIPELINE CHECKLIST

**EVERY step must be followed in order. DO NOT skip any step.**

| # | Step | Tool/Script | Output | Required? |
|---|------|------------|--------|-----------|
| 1 | Kimi video analysis | `analyze_video_kimi.py` | `kimi_analysis.md` + `.json` | YES |
| 2 | Segment reference video | `segment_reference.py` | `segment_manifest.json` + first frames | YES |
| 3 | Clean frames | `remove_text.py` (N times) | Cleaned first frames per segment | YES |
| 4 | Claude reviews frames + Kimi | Read all data | Combined understanding | YES |
| 5 | Build prompt templates | `build_segment_prompts.py` | `prompts_template.json` | YES |
| 6 | Claude fills prompts | Manual prompt writing | `prompts.json` (completed) | YES |
| 7 | User review | Show prompts + cleaned frames | User approval | YES |
| 8 | Generate segment videos | `generate_single.py` (N times) | Per-segment MP4s | YES |
| 9 | Stitch montage | `stitch_video_montage.py` | `raw_montage.mp4` | YES |
| 10 | Add overlays | `add_overlays.py` | `final_montage.mp4` | YES |

## Quick Start

Parse the user's arguments:
- `<reference-video>` — required, path to the montage reference video
- `--client-context <path>` — optional, JSON file with brand context
- `--user-notes "text"` — optional, customization notes (e.g., "Replace turkey bacon with tempeh")
- `--overlay "text"` — optional, text overlay for final video
- `--seed N` — optional, random seed (default: 42)

### Validation Checklist

1. **Video exists:** Verify the reference video file exists
2. **ffmpeg available:** Run `which ffmpeg && which ffprobe`
3. **ATLAS_API_KEY set:** Check env var or `.env.local`
4. **ALIBABA_CODING_API_KEY set:** For Kimi K2.5 analysis
5. **Python deps:** `python3 -c "from PIL import Image; import requests"`

If any check fails, tell the user what's missing and how to fix it.

## Step 1: Kimi K2.5 Video Analysis

Send the full reference video to Kimi K2.5 for analysis. This provides the scene-level understanding needed to write accurate prompts.

```bash
WORK_DIR="./montage-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$WORK_DIR/reference"
python3 ~/.claude/skills/video-gen/scripts/analyze_video_kimi.py \
  "<reference-video>" "$WORK_DIR/reference"
```

Outputs:
- `$WORK_DIR/reference/kimi_analysis.md` — Full analysis text
- `$WORK_DIR/reference/kimi_analysis.json` — Analysis with metadata

**This takes 1-3 minutes.** Monitor for progress.

## Step 2: Segment Reference Video

Deconstruct the reference video into individual segments using scene detection.

```bash
python3 ~/.claude/skills/meal-montage-gen/scripts/segment_reference.py \
  --video "<reference-video>" \
  --output-dir "$WORK_DIR/segments" \
  --threshold 25.0 \
  --min-duration 0.3
```

Key parameters:
- `--threshold`: Scene detection sensitivity (0-100, lower = more sensitive). Start with 25, lower to 15-20 if missing cuts.
- `--min-duration`: Minimum segment duration. Merges very short cuts. Default 0.3s.

Outputs:
- `$WORK_DIR/segments/segment_manifest.json` — Segment timing and frame paths
- `$WORK_DIR/segments/seg_01/reference_frame.jpg` — First frame per segment
- `$WORK_DIR/segments/seg_02/reference_frame.jpg` — etc.

**Verify:** Read the manifest and compare segment count to a manual visual count. Adjust threshold if needed.

## Step 3: Clean Frames (Text/Watermark Removal)

Remove text overlays and watermarks from each segment's reference frame. Run for each segment:

```bash
python3 ~/.claude/skills/video-gen/scripts/remove_text.py \
  "$WORK_DIR/segments/seg_01/reference_frame.jpg" \
  "$WORK_DIR/segments/seg_01/cleaned_frame.jpg"
```

Repeat for all segments. Or pass `--clean-frames` to `segment_reference.py` in Step 2 to do this automatically:

```bash
python3 ~/.claude/skills/meal-montage-gen/scripts/segment_reference.py \
  --video "<reference-video>" \
  --output-dir "$WORK_DIR/segments" \
  --threshold 25.0 \
  --min-duration 0.3 \
  --clean-frames
```

Takes ~15s per frame, ~$0.03/frame.

## Step 4: Claude Reviews Frames + Kimi Analysis

Read all the data to build a combined understanding:

1. **Read Kimi analysis:** `$WORK_DIR/reference/kimi_analysis.md`
2. **Read segment manifest:** `$WORK_DIR/segments/segment_manifest.json`
3. **Read each cleaned frame** (or reference frame if uncleaned) using the Read tool
4. **Read client context** if provided

For each segment, note:
- **Food items visible** — what's on the plate/bowl/surface
- **Plating style** — overhead, angled, close-up
- **Surface/background** — marble counter, wooden table, etc.
- **Lighting** — warm, natural, overhead, etc.
- **Unique elements** — steam, garnish, liquid, utensils
- **How this maps to Kimi's frame-by-frame breakdown**

## Step 5: Build Prompt Templates

Generate structured templates with all context:

```bash
python3 ~/.claude/skills/meal-montage-gen/scripts/build_segment_prompts.py \
  --manifest "$WORK_DIR/segments/segment_manifest.json" \
  --kimi-analysis "$WORK_DIR/reference/kimi_analysis.json" \
  --client-context "<client-context.json>" \
  --user-notes "<user notes>" \
  --output "$WORK_DIR/prompts_template.json" \
  --generate-duration 5
```

Outputs `prompts_template.json` with pre-filled context and empty `prompt` fields.

## Step 6: Claude Fills Prompts

Using the templates from Step 5, the frame analysis from Step 4, and the Kimi analysis, write a prompt for each segment following the WAN 2.6 food prompt style:

### Food Segment Prompt Template

```
Static overhead shot, [angle] degrees, locked camera, no zoom or pan.
[Food description + user customization] on [plate/surface].
[Lighting from Kimi]. Subtle steam rising, slight glistening on fresh
ingredients. Shallow depth of field, iPhone photography aesthetic.
No hands, no people, no text, no watermarks.
```

### Prompt Rules (MUST FOLLOW ALL)

1. **Always static camera** — overhead at 70-90 degrees, locked position
2. **Food-specific motion only** — steam rising, liquid settling, glistening surfaces, condensation forming
3. **iPhone UGC aesthetic** — shallow DOF, slightly warm, natural imperfections
4. **No people/hands in frame** — food only
5. **Describe visible food specifically** — "seared salmon fillet with crispy skin, caramelized edges, topped with microgreens and a drizzle of lemon-butter sauce" not "a piece of fish"
6. **Include the surface** — "on a white ceramic plate on a light marble countertop"
7. **Incorporate client context** if provided — brand tone, visual style, products to feature
8. **Apply user notes** — food substitutions, color adjustments, etc.
9. **80-120 words, max 800 characters**

### Negative Prompt (Battle-Tested for Food)

```
camera movement, zoom, camera pan, close-up, camera shift,
morphing, object warping, sudden jerky movement, frozen pose, motion blur,
hands, people, fingers, face, text, watermarks, captions,
low quality, worst quality, blurry, defects, overexposed, underexposed
```

### Save Completed Prompts

Write the filled prompts to `$WORK_DIR/prompts.json`:

```json
{
  "segments": [
    {
      "index": 0,
      "segment_id": "seg_01",
      "prompt": "Static overhead shot, 80 degrees, locked camera...",
      "conditioning_frame": "segments/seg_01/cleaned_frame.jpg",
      "trim_duration": 0.75,
      "generate_duration": 5
    }
  ],
  "negative_prompt": "camera movement, zoom, ...",
  "seed": 42
}
```

## Step 7: User Review

Present to the user:
- Each segment's cleaned frame (read and display with Read tool)
- Each segment's prompt with the matching frame
- Client context summary (if provided)
- User notes applied
- Total segment count and expected final duration
- Estimated cost and generation time

Ask: "Ready to generate? You can edit any prompt before proceeding."

Wait for user approval.

## Step 8: Generate Segment Videos

Generate each segment using WAN 2.6 Flash via `generate_single.py`. Each segment uses its cleaned frame as the conditioning image:

```bash
python3 ~/.claude/skills/video-gen/scripts/generate_single.py \
  --image "$WORK_DIR/segments/seg_01/cleaned_frame.jpg" \
  --prompt "<segment prompt>" \
  --negative "<negative prompt>" \
  --seed 42 \
  --output "$WORK_DIR/segments/seg_01/generated.mp4" \
  --duration 5 \
  --resolution 1080p \
  --shot-type single \
  --no-prompt-expansion
```

**Run for each segment.** Each 5s generation takes ~2-3 minutes.

Key settings for food segments:
- `--duration 5` — minimum WAN duration (we trim later)
- `--shot-type single` — static overhead
- `--no-prompt-expansion` — food prompts are precise, don't expand them
- `--resolution 1080p` — vertical format

## Step 9: Stitch Montage

Stitch all generated clips into the final montage. Each clip is trimmed to match the reference video's segment durations:

```bash
python3 ~/.claude/skills/meal-montage-gen/scripts/stitch_video_montage.py \
  --clips seg_01/generated.mp4 seg_02/generated.mp4 ... \
  --output "$WORK_DIR/raw_montage.mp4" \
  --trim-durations 0.75 1.2 0.5 ... \
  --transition hard-cut \
  --resolution 1080x1920
```

Or with uniform trimming:
```bash
python3 ~/.claude/skills/meal-montage-gen/scripts/stitch_video_montage.py \
  --clips seg_01/generated.mp4 seg_02/generated.mp4 ... \
  --output "$WORK_DIR/raw_montage.mp4" \
  --trim-duration 0.75 \
  --transition hard-cut \
  --resolution 1080x1920
```

Transition options:
- `hard-cut` (default) — matches montage style, instant cuts
- `xfade` — cross-dissolve between clips
- `dip-to-black` — fade out/in through black

### Variable Duration Strategy

Reference montages have 0.5-1.5s cuts. WAN 2.6 minimum is 5s. Strategy:
- Generate 5s clips for each segment (minimum WAN)
- Trim each to target duration before stitching
- Most motion develops after 1st second, so the first 0.75s of a 5s clip looks like a still photo with subtle life (steam, glistening)
- User can override with uniform duration (`--trim-duration 1.5` for slower cuts)

Use the `trim_duration` values from `segment_manifest.json` for per-clip variable durations.

## Step 10: Add Overlays

Add text overlays to the montage:

```bash
python3 ~/.claude/skills/video-gen/scripts/add_overlays.py \
  --input "$WORK_DIR/raw_montage.mp4" \
  --output "$WORK_DIR/final_montage.mp4" \
  --config "$WORK_DIR/overlay_config.json"
```

### Overlay Config for Meal Montages

Typical overlay config:
```json
{
  "overlays": [
    {
      "text": "What I eat in a day",
      "font_size": 52,
      "position": "center_top",
      "start": 0,
      "end": -1
    },
    {
      "text": "@brandhandle",
      "font_size": 38,
      "position": "bottom_left",
      "start": 0,
      "end": -1
    }
  ]
}
```

Set `"end": -1` to use the full video duration (calculated from `get_video_info()`). Replace -1 with actual duration before running.

If client context is provided, use brand name and suggested handle in overlays.

## Client Context

Pass as JSON via `--client-context`, used in prompt generation and overlay text:

```json
{
  "brand_name": "Hoot Fitness",
  "tone": "warm, energetic, casual",
  "audience": "health-conscious 25-40",
  "product_names": ["Morning Greens", "Recovery Shake"],
  "visual_style": "iPhone UGC aesthetic",
  "avoid": ["processed food", "diet culture language"]
}
```

**How client context affects the pipeline:**
- **Prompts:** Visual style influences lighting/composition. Product names can be subtly referenced.
- **Food descriptions:** Avoid items on the "avoid" list. Adapt tone to match audience.
- **Overlays:** Brand name appears in text overlays. Tone guides copy style.

## Output Structure

```
montage-YYYYMMDD-HHMMSS/
  reference/
    kimi_analysis.md
    kimi_analysis.json
  segments/
    segment_manifest.json
    seg_01/
      reference_frame.jpg
      cleaned_frame.jpg
      generated.mp4
    seg_02/
      reference_frame.jpg
      cleaned_frame.jpg
      generated.mp4
    ...
  prompts_template.json
  prompts.json
  client_context.json
  raw_montage.mp4
  overlay_config.json
  final_montage.mp4
```

## Cost Estimate (12-segment typical montage)

| Step | Cost | Time |
|------|------|------|
| Kimi K2.5 analysis | ~$0.02 | ~60-180s |
| Text removal (12x) | ~$0.36 | ~180s |
| WAN 2.6 generation (12x5s) | ~$0.60-1.20 | ~24-36 min |
| ffmpeg ops | $0.00 | ~60s |
| **Total** | **~$1.00-1.60** | **~30-40 min** |

## Script Paths

New scripts (this skill):
- `~/.claude/skills/meal-montage-gen/scripts/segment_reference.py`
- `~/.claude/skills/meal-montage-gen/scripts/build_segment_prompts.py`
- `~/.claude/skills/meal-montage-gen/scripts/stitch_video_montage.py`

Reused from video-gen (by path, NOT copied):
- `~/.claude/skills/video-gen/scripts/utils.py`
- `~/.claude/skills/video-gen/scripts/analyze_video_kimi.py`
- `~/.claude/skills/video-gen/scripts/remove_text.py`
- `~/.claude/skills/video-gen/scripts/generate_single.py`
- `~/.claude/skills/video-gen/scripts/add_overlays.py`

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Too few segments detected | Lower `--threshold` (try 15-20). Montage cuts are rapid. |
| Too many segments detected | Raise `--threshold` (try 30-35) or increase `--min-duration`. |
| Text removal fails | Verify ATLAS_API_KEY. Check image isn't corrupt. |
| Generated food looks wrong | Review the prompt — be more specific about food items, plating, colors. |
| Trimmed clips look static | Expected. First 0.75s of a 5s WAN clip has subtle motion (steam, glistening) not dramatic movement. |
| Resolution mismatch in stitch | Auto-handled by `normalize_video_resolution()`. Specify `--resolution` if needed. |
| Kimi timeout | Video may be too large. Compress first: `ffmpeg -i input.mp4 -vf scale=1080:-2 -crf 23 compressed.mp4` |
| Client context not reflected | Verify JSON format. Check `prompts_template.json` for client fields. |
