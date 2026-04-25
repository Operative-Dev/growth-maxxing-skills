---
name: montage-gen
description: Recreate ANY montage video segment-by-segment using AI video generation (WAN 2.6 Flash) - lifestyle, fitness, travel, products, etc.
argument-hint: <reference-video> [--client-context client.json] [--user-notes "notes"] [--overlay "text"] [--seed N]
allowed-tools: Bash, Read, Write, Edit, Glob, Grep
---

# /montage-gen — Generic Montage Video Recreation

Recreate ANY existing montage video (lifestyle, fitness, travel, products, food, etc.) by deconstructing it into individual segments, analyzing each one, removing text/watermarks, generating new AI video for each segment using WAN 2.6 Flash, and stitching them back into a new montage with overlays. Unlike `/video-gen` (single continuous generation), this **recreates montages segment-by-segment** with actual motion per scene. Incorporates client brand context and user customization.

## When to Use This Skill

Use `/montage-gen` when:
- ✅ Reference video is a **montage** with multiple distinct scenes/shots
- ✅ You need **actual motion** in each segment (not static images)
- ✅ Video has rapid cuts (0.3-1.5 seconds per shot)
- ✅ Examples: "What I Eat in a Day", morning routines, travel recaps, product showcases, fitness routines, lifestyle montages

Use `/video-gen` when:
- ✅ Reference video is a **single continuous shot** or scene
- ✅ You want to recreate the overall vibe/motion in one generation
- ✅ Video doesn't have hard cuts between distinct scenes

## Shared Utilities

Reuses scripts from `/video-gen` by path:
- `/root/.openclaw/workspace/skills/video-gen/scripts/utils.py` — `load_keys()`, `generate_image_atlas()`, `upload_image()`, `find_system_font()`, `get_video_info()`
- `/root/.openclaw/workspace/skills/video-gen/scripts/analyze_video_kimi.py` — Kimi K2.5 video analysis
- `/root/.openclaw/workspace/skills/video-gen/scripts/remove_text.py` — Text/watermark removal with inpainting
- `/root/.openclaw/workspace/skills/video-gen/scripts/generate_single.py` — WAN 2.6 Flash single-video generation
- `/root/.openclaw/workspace/skills/video-gen/scripts/add_overlays.py` — Text overlay compositing

Montage-specific scripts (in `/root/.openclaw/workspace/skills/montage-gen/scripts/`):
- `segment_reference.py` — Auto-detect scene changes and split video into segments
- `build_segment_prompts.py` — Create prompt template structure from Kimi analysis
- `stitch_video_montage.py` — Stitch generated segments with proper timing

**EVERY step must be followed in order. DO NOT skip any step.**

| # | Step | Tool/Script | Output | Required? |
|---|------|------------|--------|-----------|
| 1 | Kimi video analysis | `analyze_video_kimi.py` (from video-gen) | `kimi_analysis.md` + `.json` | YES |
| 2 | Segment reference video | `segment_reference.py` | `segment_manifest.json` + first frames | YES |
| 3 | Clean frames | `remove_text.py` (N times) | Cleaned first frames per segment | YES |
| 4 | Claude reviews frames + Kimi | Read all data | Combined understanding | YES |
| 5 | Build prompt templates | `build_segment_prompts.py` | `prompts_template.json` | YES |
| 6 | Claude fills prompts | Manual prompt writing | `prompts.json` (completed) | YES |
| 7 | User review | Show prompts + cleaned frames | User approval | YES |
| 8 | Generate segment videos | `generate_single.py` (N times) | Per-segment MP4s | YES |
| 9 | Stitch montage | `stitch_video_montage.py` | `raw_montage.mp4` | YES |
| 10 | Add overlays | `add_overlays.py` (from video-gen) | `final_montage.mp4` | YES |

## Quick Start

Parse the user's arguments:
- `<reference-video>` — required, path to the montage reference video
- `--client-context <path>` — optional, JSON file with brand context
- `--user-notes "text"` — optional, customization notes (e.g., "Replace X with Y", "Make it more energetic")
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

Send the full reference video to Kimi K2.5 for detailed scene-by-scene analysis. This provides understanding of:
- Camera angles and movements
- Subject actions and gestures
- Lighting and environment
- Scene transitions and pacing
- Text overlay strategy
- Viral traits and aesthetic patterns

```bash
python3 ~/.openclaw/workspace/skills/video-gen/scripts/analyze_video_kimi.py "<reference-video>" "<work-dir>"
```

Output: `kimi_analysis.md` and `kimi_analysis.json`

## Step 2: Segment Reference Video

Automatically detect scene changes and split the video into individual segments:

```bash
python3 ~/.openclaw/workspace/skills/montage-gen/scripts/segment_reference.py \
  --video "<reference-video>" \
  --output-dir "<work-dir>"
```

Output:
- `segment_manifest.json` — list of segments with timestamps
- `seg_XX/reference_frame.jpg` — first frame of each segment

## Step 3: Remove Text/Watermarks from Each Segment

For each segment, remove any text overlays, watermarks, or logos from the reference frame:

```bash
for i in $(seq -w 1 N); do
  python3 ~/.openclaw/workspace/skills/video-gen/scripts/remove_text.py \
    "seg_$i/reference_frame.jpg" \
    "seg_$i/cleaned_frame.jpg"
done
```

Each cleaned frame will be used as conditioning for AI video generation.

## Step 4: Claude Reviews Kimi Analysis + Cleaned Frames

Read the Kimi analysis and examine all cleaned frames to understand:
- What's happening in each segment
- How segments relate to each other
- What needs to change for the client/brand
- Consistent visual themes

This step ensures accurate prompt writing in Step 6.

## Step 5: Build Prompt Templates

Generate a template JSON structure with placeholders for each segment:

```bash
python3 ~/.openclaw/workspace/skills/montage-gen/scripts/build_segment_prompts.py \
  --manifest "./segment_manifest.json" \
  --kimi "./kimi_analysis.json" \
  --output "./prompts_template.json"
```

Output: `prompts_template.json` with structure:
```json
{
  "segments": [
    {
      "index": 0,
      "duration": 0.57,
      "prompt": "[TO BE FILLED]",
      "reference_frame": "seg_01/cleaned_frame.jpg"
    }
  ]
}
```

## Step 6: Claude Writes Prompts for Each Segment

Manually fill in the prompts based on:
- Kimi analysis descriptions
- Visual inspection of cleaned frames
- Client brand context (if provided)
- User notes/customization requests

**Prompt writing guidelines:**
- Be specific about subject, action, camera angle, lighting
- Include client brand elements (colors, products, settings)
- Maintain consistency across segments (lighting style, color palette)
- Keep prompts concise but descriptive (150-300 words ideal)
- Include negative prompts to avoid unwanted elements

## Step 7: User Review

Before generating, show the user:
- All prompts written for each segment
- Sample cleaned frames (especially first/last segments)
- Expected total duration and segment count

Get explicit approval before proceeding to generation.

## Step 8: Generate AI Video for Each Segment

Run WAN 2.6 Flash image-to-video generation for each segment:

```bash
for i in $(seq -w 1 N); do
  python3 ~/.openclaw/workspace/skills/video-gen/scripts/generate_single.py \
    --image "seg_$i/cleaned_frame.jpg" \
    --prompt "[PROMPT FROM prompts.json]" \
    --output "seg_$i/generated.mp4" \
    --duration 6 \
    --resolution 1080p
done
```

Each segment generates a 6-second video (will be trimmed to original duration during stitching).

**Time estimate:** ~1 minute per segment

## Step 9: Stitch Segments into Montage

Combine all generated segments with proper timing and transitions:

```bash
python3 ~/.openclaw/workspace/skills/montage-gen/scripts/stitch_video_montage.py \
  --clips ./seg_*/generated.mp4 \
  --output "./raw_montage.mp4" \
  --trim-durations [DURATION1] [DURATION2] ... \
  --transition hard-cut \
  --resolution 1080x1920
```

The script trims each 6-second generation to match the original segment duration.

## Step 10: Add Text Overlays

Add final text overlays, captions, or branding:

```bash
cat > overlay_config.json << 'EOF'
{
  "overlays": [
    {
      "text": "your text here",
      "font_size": 48,
      "position": "center_bottom",
      "start": 0,
      "end": 999
    }
  ]
}
EOF

python3 ~/.openclaw/workspace/skills/video-gen/scripts/add_overlays.py \
  --input "./raw_montage.mp4" \
  --output "./final_montage.mp4" \
  --config overlay_config.json
```

## Output Summary

Final deliverables:
- `final_montage.mp4` — Complete recreated montage video
- `kimi_analysis.md` — Detailed scene analysis
- `segment_manifest.json` — Segment breakdown with timings
- `prompts.json` — All prompts used for generation
- Preview images in `seg_XX/previews/`

## Example Usage

### Basic recreation:
```
/montage-gen ./reference_video.mp4
```

### With client context and custom overlay:
```
/montage-gen ./reference_video.mp4 --client-context ./hootfitness_brand.json --overlay "pov you eat healthy" --user-notes "Make it more vibrant and energetic"
```

### With custom seed for reproducibility:
```
/montage-gen ./reference_video.mp4 --seed 12345
```

## Common Use Cases

1. **"What I Eat in a Day"** — Food montage recreation (replaces meal-montage-gen)
2. **Morning routine** — Lifestyle montage with skincare, coffee, outfit
3. **Travel recap** — Quick cuts of destinations, activities, food
4. **Product showcase** — Multiple angles/features of a product
5. **Fitness routine** — Exercise montage with different movements
6. **Before/after transformation** — Progress montage
7. **Day in the life** — Vlog-style rapid-cut montage

## Differences from meal-montage-gen

- ✅ **Generic** — Works for ANY montage type, not just food
- ✅ **Client-agnostic** — No food-specific assumptions
- ✅ **Flexible prompts** — Adapts to any subject matter
- ✅ **Same pipeline** — Uses proven segment-by-segment approach

---

*Created: 2026-04-02*
*Based on: meal-montage-gen skill*
*Purpose: Generic montage video recreation for any content type*
