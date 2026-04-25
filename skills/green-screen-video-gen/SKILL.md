---
name: green-screen-video-gen
description: Composite green screen meme clips over custom backgrounds (user photo or AI-generated) with optional text overlays
argument-hint: <clip-name-or-search> [--client "client name or context"] [--background <image>] [--prompt "AI background description"] [--overlay "caption text"] [--position bottom_quarter|center|bottom|top] [--clip-scale 0.5] [--conservative-key] [--ken-burns] [--resolution 1080x1920]
allowed-tools: Bash, Read, Write, Edit, Glob, Grep
---

# /green-screen-video-gen — Green Screen Meme Video Compositing

Composite pre-downloaded green screen meme clips (304 templates from CreatorSet) over custom backgrounds. The green background is removed via ffmpeg's `colorkey` filter. Backgrounds can be a user-provided photo or an AI-generated image from Nano Banana Pro. Supports text overlays, Ken Burns zoom animation, and configurable clip positioning.

## Shared Utilities

This skill reuses scripts from other skills by path (NOT copied):
- `~/.claude/skills/meme-gen/scripts/generate_base_image.py` — Nano Banana Pro / Seedream T2I for AI backgrounds
- `~/.claude/skills/video-gen/scripts/add_overlays.py` — Text overlay compositing with ffmpeg
- `~/.claude/skills/video-gen/scripts/utils.py` — `get_video_info()`, `find_system_font()`, `load_keys()`

New scripts specific to green-screen-video-gen (in `~/.claude/skills/green-screen-video-gen/scripts/`):
- `catalog_search.py` — Search, browse, and get info on 304 green screen clips
- `composite_greenscreen.py` — Core chromakey compositing engine

## Data Paths

- **Catalog CSV:** `/Users/martinbowling/Projects/video-test/greenscreen_catalog.csv`
- **Clips directory:** `/Users/martinbowling/Projects/video-test/greenscreen_clips/` (304 MP4 files)

## MANDATORY PIPELINE CHECKLIST

**EVERY step must be followed in order. DO NOT skip any step.**

| # | Step | Tool/Script | Output | Required? |
|---|------|------------|--------|-----------|
| 0 | Extract client context | Claude parses user message | Client name, industry, audience, tone | **YES if client mentioned** |
| 1 | Select green screen clip | `catalog_search.py` | Clip filename + path | YES — client-aware search when client set |
| 2 | Prepare background | User photo OR `generate_base_image.py` OR web search | Background image | YES — themed to client when client set |
| 3 | Composite video | `composite_greenscreen.py` | `raw_video.mp4` | YES |
| 4 | Add text overlays | `add_overlays.py` (from video-gen) | `final_video.mp4` | **YES if client set** / Optional otherwise |
| 5 | Output summary | Show details | — | YES |

## HARD RULES — NEVER VIOLATE THESE

These rules are institutional. They override any defaults you might remember. Follow them on EVERY video.

### Green Screen Colorkey
- **DEFAULT:** similarity=0.80, blend=0.30 (removes green completely on nearly all clips)
- **Aggressive (--aggressive-key):** similarity=0.90, blend=0.40 (for very stubborn green)
- **Conservative (--conservative-key):** similarity=0.40, blend=0.15 (ONLY if clip has green elements to preserve)
- **NEVER use the old sim=0.40/blend=0.15 as default** — it leaves visible green rectangles

### Meme Clip Scale & Position
- **Minimum clip size:** 983px wide x 410px tall (enforced in code)
- **Default clip-scale:** 0.5 (fills bottom half of frame comfortably)
- **Default position:** bottom_quarter (y: 700-1100 on 1080x1920)
- **NEVER place meme below y=1200** on portrait — gets cut off by TikTok UI
- **NEVER place meme above y=700** unless using "center" or "top" positions

### Text Overlays
- **Position:** center_top for meme captions (POV:, When you..., etc.)
- **Use background_box** for TikTok meme style: `"background_box": {"color": [255,255,255], "alpha": 200, "padding": 30, "radius": 20}`
- **Text color on background box:** dark text `"text_color": [0,0,0,255]` (NOT white)
- **Max 50 characters per line** — auto-wrapped by the overlay system
- **Use \n for explicit line breaks** when auto-wrap isn't ideal
- **Font size:** 48-52 for main captions

### Pre-Flight Checklist (Run Before EVERY Upload)
1. Is the green fully removed? (No green rectangles visible)
2. Is the meme clip large enough? (At least 983px wide)
3. Is the meme positioned correctly? (y: 700-1100 range)
4. Is the text at center_top with background box?
5. Is the text readable? (Dark on light box, or white outline on video)
6. Is each text line under 50 characters?

## Client-Aware Mode

When the user mentions a **client, brand, or company name** (e.g., "make a LandTrust meme", "do one for Nike", "create a hunting brand meme"), extract the client context and use it to drive ALL creative decisions:

### How to Extract Client Context

From the user's message, identify:
- **Client name** — The brand or company (e.g., "LandTrust", "Nike", "Yeti")
- **Industry/niche** — Infer from the client name or ask (e.g., hunting, fitness, tech, food)
- **Target audience** — Who the client's customers are (e.g., hunters, athletes, developers)
- **Tone** — Infer from context: irreverent, professional, edgy, wholesome, absurd
- **Topic hint** — Any specific subject the user mentioned (e.g., "turkey", "hunting season", "new product")

### Where Client Context Gets Used

| Step | Without Client | With Client |
|------|---------------|-------------|
| **1. Clip selection** | User picks or random | Search for memes matching client's audience/humor style |
| **2. Background** | Generic or user-specified | Generate/find image relevant to client's industry |
| **3. Compositing** | Default settings | Same (no change) |
| **4. Caption** | User writes or skipped | Auto-generate caption in client's brand voice |

### Client-Aware Clip Selection (Step 1)

Think about what memes resonate with the client's audience:
- **Hunting brand (LandTrust, Sitka, ONYX)** → search for: animals, nature, dramatic reactions, "surprised", "scared", "running"
- **Tech brand** → search for: confused reactions, mind-blown, galaxy brain, typing, computers
- **Fitness brand** → search for: flexing, dancing, energy, competition, workout
- **Food/restaurant** → search for: cooking, eating, chef, Gordon Ramsay, dramatic food reactions
- **Generic/humor** → any popular meme clip works

Run **multiple searches** with different keywords relevant to the client, then pick the best match. Example for a hunting brand:
```bash
python3 ~/.claude/skills/green-screen-video-gen/scripts/catalog_search.py search "animal" --limit 5
python3 ~/.claude/skills/green-screen-video-gen/scripts/catalog_search.py search "scared" --limit 5
python3 ~/.claude/skills/green-screen-video-gen/scripts/catalog_search.py search "running" --limit 5
```

### Client-Aware Background (Step 2)

Generate or find a background that fits the client's world:
- **Hunting brand** → forest scenes, wildlife, hunting gear, camouflage patterns, autumn woods
- **Tech brand** → server rooms, code on screens, office settings, futuristic scenes
- **Fitness brand** → gym interiors, outdoor trails, competition stages
- **Food brand** → kitchen scenes, plated food, restaurant interiors
- **Real estate** → house exteriors, neighborhoods, open houses

For **web-sourced backgrounds**, use AgentCash to search for relevant real photos when photorealism matters more than AI generation can deliver.

### Client-Aware Caption Generation (Step 4)

**This is the most important client-aware step.** The caption must:
1. **Reference the client's world** — Use industry jargon, inside jokes, or situations the audience lives
2. **Match the meme's energy** — Read the meme clip's vibe and write a caption that pairs with it
3. **Use viral copy patterns** — POV:, When you..., Me after..., Nobody: / Me:, That moment when...
4. **Stay on-brand** — Don't write anything that would embarrass the client

**Caption Formula:** `[Viral hook format] + [Client-specific situation] + [Meme clip's emotional punchline]`

**Examples by industry:**

| Client | Clip | Caption |
|--------|------|---------|
| LandTrust (hunting) | Shrek laughing | "POV: You told the turkey you just want to talk" |
| LandTrust (hunting) | Scared reaction | "When you finally get exclusive access and hear a 12-point buck" |
| Nike (fitness) | Dancing meme | "When the pre-workout hits different" |
| Chipotle (food) | Mind blown | "When they don't charge extra for guac" |
| Shopify (tech) | Confused cat | "POV: Your first Shopify sale at 3am" |

## Quick Start

Parse the user's arguments:
- `--client "name or context"` — client/brand name to drive clip selection, background, and captions (triggers client-aware mode)
- `<clip-name-or-search>` — required (unless client-aware mode auto-selects), either a filename, search keywords, or "random"
- `--background <image>` — path to a user-provided background image (mutually exclusive with --prompt)
- `--prompt "description"` — AI prompt to generate a background image (mutually exclusive with --background)
- `--overlay "text"` — caption text to overlay on the video (default position: center_top)
- `--position bottom_quarter|center|bottom|top|x,y` — where to place the green screen clip (default: bottom_quarter)
- `--clip-scale 0.1-1.0` — how much of the frame the clip fills (default: 0.5, min enforced: 983x410px)
- `--similarity 0.01-1.0` — colorkey green matching threshold (default: 0.80)
- `--blend 0.0-1.0` — colorkey edge softness (default: 0.30)
- `--aggressive-key` — use aggressive colorkey settings (sim=0.90, blend=0.40) for very stubborn green
- `--conservative-key` — use conservative colorkey settings (sim=0.40, blend=0.15) for clips with green elements to preserve
- `--ken-burns` — enable subtle zoom animation on the background
- `--resolution WxH` — output resolution (default: 1080x1920 for portrait)
- `--seed N` — random seed for AI background (default: 42)
- `--model nanobanana|seedream` — AI model for background generation (default: nanobanana)

### Validation Checklist

1. **ffmpeg available:** Run `which ffmpeg && which ffprobe` — both must be on PATH
2. **Clips exist:** Verify `/Users/martinbowling/Projects/video-test/greenscreen_clips/` has MP4 files
3. **Catalog exists:** Verify `/Users/martinbowling/Projects/video-test/greenscreen_catalog.csv` is present
4. **ATLAS_API_KEY set (if using --prompt):** Check `echo $ATLAS_API_KEY` or verify `.env.local` has `ATLAS_API_KEY`
5. **Python deps:** Verify `Pillow` and `requests` are installed: `python3 -c "from PIL import Image; import requests"`

If any check fails, tell the user what is missing and how to fix it.

## Step 1: Select Green Screen Clip

Use `catalog_search.py` to find the right clip from the 304-clip library.

### Client-Aware Selection (when --client is set)

If a client was specified, **do NOT just pick randomly**. Run multiple targeted searches based on the client's industry and audience:

1. Think about what emotions/reactions fit the client's meme angle
2. Run 2-3 searches with relevant keywords
3. Pick the clip that best matches the client's tone and the intended joke
4. If the user also specified a clip or search term, honor that — client context just informs the choice

### Search by keyword
```bash
python3 ~/.claude/skills/green-screen-video-gen/scripts/catalog_search.py search "dancing cat" --limit 10
```

### Random selection
```bash
python3 ~/.claude/skills/green-screen-video-gen/scripts/catalog_search.py random --count 3
```

### Detailed info with ffprobe metadata
```bash
python3 ~/.claude/skills/green-screen-video-gen/scripts/catalog_search.py info "Cat_Eyes_Getting_Big_meme_Green_Screen.mp4" --probe
```

### Paginated listing
```bash
python3 ~/.claude/skills/green-screen-video-gen/scripts/catalog_search.py list --page 1 --per-page 20
```

All commands output JSON. Present the results to the user and confirm clip selection before proceeding.

**Confirm the clip exists** by checking the `exists` field in the search results, or run:
```bash
ls -la "/Users/martinbowling/Projects/video-test/greenscreen_clips/<selected_clip>.mp4"
```

## Step 2: Prepare Background

### Option A: AI-generated background (RECOMMENDED)

Generate a custom background image with AI. This is the primary workflow — create a meme-worthy or themed background, then composite the green screen clip on top.

```bash
WORK_DIR="./greenscreen-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$WORK_DIR"
python3 ~/.claude/skills/meme-gen/scripts/generate_base_image.py \
  --prompt "<background-description>" \
  --output "$WORK_DIR/background.jpg" \
  --aspect-ratio 9:16 \
  --seed 42 \
  --model nanobanana
```

Takes ~10-15s at ~$0.03/image.

**Background Prompt Tips:**
- Be specific about the scene/setting: "A wild turkey standing in a sunny autumn forest clearing, fallen leaves, golden hour light"
- Match the meme tone: dramatic for dramatic memes, absurd for absurd memes
- Include lighting and mood: "warm natural light", "moody dark", "bright and vibrant", "golden hour glow"
- AVOID "cinematic lighting", "4k", "ultra-realistic", "professional" — these trigger AI-looking artifacts
- For brand memes: incorporate brand colors/themes into the scene description
- Avoid text in the AI image — text gets added as an overlay in Step 4

**Note:** `composite_greenscreen.py` also supports `--prompt` directly, which handles this step automatically. But for more control over the background, generate it separately.

### Option B: User-provided photo
If the user provides a `--background` image path, verify it exists and proceed directly to Step 3. Good for product placements, real photos, or screenshots.

### Option C: Web-sourced image
Use AgentCash Firecrawl or Exa to find a specific image (e.g., a stock photo of a turkey), download it, and use as background. Useful for realistic/photographic backgrounds that AI might not nail.

## Step 3: Composite Video

Run the core compositing:

```bash
python3 ~/.claude/skills/green-screen-video-gen/scripts/composite_greenscreen.py \
  --clip "/Users/martinbowling/Projects/video-test/greenscreen_clips/<clip>.mp4" \
  --background "$WORK_DIR/background.jpg" \
  --output "$WORK_DIR/raw_video.mp4" \
  --resolution 1080x1920 \
  --position bottom_quarter \
  --clip-scale 0.5
```

**NOTE:** Default colorkey (sim=0.80, blend=0.30) removes green completely. No `--aggressive-key` needed for most clips.

### With aggressive green removal (very stubborn green):
```bash
python3 ~/.claude/skills/green-screen-video-gen/scripts/composite_greenscreen.py \
  --clip "/Users/martinbowling/Projects/video-test/greenscreen_clips/<clip>.mp4" \
  --background "$WORK_DIR/background.jpg" \
  --output "$WORK_DIR/raw_video.mp4" \
  --resolution 1080x1920 \
  --position bottom_quarter \
  --clip-scale 0.5 \
  --aggressive-key
```

### With conservative keying (clip has green elements to preserve):
```bash
python3 ~/.claude/skills/green-screen-video-gen/scripts/composite_greenscreen.py \
  --clip "/Users/martinbowling/Projects/video-test/greenscreen_clips/<clip>.mp4" \
  --background "$WORK_DIR/background.jpg" \
  --output "$WORK_DIR/raw_video.mp4" \
  --resolution 1080x1920 \
  --position bottom_quarter \
  --clip-scale 0.5 \
  --conservative-key
```

### With AI background (combined):
```bash
python3 ~/.claude/skills/green-screen-video-gen/scripts/composite_greenscreen.py \
  --clip "/Users/martinbowling/Projects/video-test/greenscreen_clips/<clip>.mp4" \
  --prompt "scenic mountain sunset with purple sky" \
  --output "$WORK_DIR/raw_video.mp4" \
  --resolution 1080x1920 \
  --position center \
  --clip-scale 0.8 \
  --model nanobanana \
  --seed 42
```

### With Ken Burns animation:
```bash
python3 ~/.claude/skills/green-screen-video-gen/scripts/composite_greenscreen.py \
  --clip "/Users/martinbowling/Projects/video-test/greenscreen_clips/<clip>.mp4" \
  --background "$WORK_DIR/background.jpg" \
  --output "$WORK_DIR/raw_video.mp4" \
  --resolution 1080x1920 \
  --ken-burns
```

### Key Parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| `--clip-scale` | **0.5** | How much of the frame the green screen clip occupies (0.1 = tiny, 1.0 = full frame). Min enforced: 983x410px |
| `--position` | **bottom_quarter** | Where to place the clip. HARD RULE: y must be 700-1200 on portrait output |
| `--similarity` | **0.80** | Colorkey green matching tolerance. High by default to eliminate ALL green |
| `--blend` | **0.30** | Edge softness. High by default for clean edges |
| `--aggressive-key` | off | Sets similarity=0.90 + blend=0.40 for very stubborn green |
| `--conservative-key` | off | Sets similarity=0.40 + blend=0.15 for clips with green elements to preserve |
| `--ken-burns` | off | Adds subtle 10% zoom over the duration for visual interest |

### Position Presets

| Position | Description |
|----------|-------------|
| `center` | Centered both axes (default) |
| `bottom` | Centered horizontally, flush to bottom edge |
| `top` | Centered horizontally, flush to top edge |
| `bottom_quarter` | Centered in the bottom 25% of the frame — great for meme overlays |
| `top_quarter` | Centered in the top 25% of the frame |
| `center_bottom` | Centered horizontally, in the lower third |
| `center_top` | Centered horizontally, in the upper third |
| `x,y` | Custom pixel coordinates (e.g., `270,1500`) |

### Mixed Resolution Handling

Green screen clips vary in resolution and orientation:
- **Portrait clips** (e.g., 606x1080): Fill most of the frame height on portrait output
- **Landscape clips** (e.g., 1920x1080): Fill frame width, leaves vertical space (good for text overlays)
- `--clip-scale` controls the sizing (default 0.8 = 80% of frame)

The script automatically handles aspect ratio preservation when scaling clips.

## Step 4: Text Overlays (MANDATORY when client is set, Optional otherwise)

Green screen memes typically use a top caption (POV-style text).

### Client-Aware Caption Generation

When a client is specified and no `--overlay` text was provided, **you MUST auto-generate a caption**. Do NOT skip this step.

**Caption generation process:**
1. Consider the **client's industry** and **target audience**
2. Consider the **meme clip's vibe** — what emotion does it convey? (laughing, shocked, confused, dancing, scared)
3. Match a **viral hook format** to the clip's energy:
   - Laughing/celebrating → "POV:", "When you...", "That feeling when..."
   - Shocked/scared → "When you realize...", "POV:", "Me when..."
   - Confused → "Nobody: / Me:", "When they tell you..."
   - Dancing/happy → "Me after...", "When the..."
4. Write the punchline using **client-specific language** the audience will relate to
5. Keep it **short** (1-2 lines max, under 60 characters per line)

**Rules:**
- Use the client's actual product/service context — don't be generic
- Inside jokes and industry jargon make memes more shareable
- Avoid anything that could embarrass the brand
- If the user DID provide `--overlay` text, use that instead (don't override)

Build an overlay config and apply it. **ALWAYS use background_box for green screen memes** (TikTok style):

```bash
python3 ~/.claude/skills/video-gen/scripts/add_overlays.py \
  --input "$WORK_DIR/raw_video.mp4" \
  --output "$WORK_DIR/final_video.mp4" \
  --config "$WORK_DIR/overlay_config.json"
```

### Overlay Config Format (with background box — REQUIRED for memes)

```json
{
  "overlays": [
    {
      "text": "How it feels when you hear\nthat first gobble of the year",
      "font_size": 48,
      "position": "center_top",
      "start": 0,
      "end": 999,
      "background_box": {
        "color": [255, 255, 255],
        "alpha": 200,
        "padding": 30,
        "radius": 20
      },
      "text_color": [0, 0, 0, 255]
    }
  ]
}
```

### Background Box Options

| Field | Default | Description |
|-------|---------|-------------|
| `color` | [255,255,255] | RGB box color (white) |
| `alpha` | 200 | Opacity 0-255 (200 = semi-transparent) |
| `padding` | 30 | Pixels of padding around text |
| `radius` | 20 | Corner radius for rounded rectangle |

**When background_box is set:**
- Text renders as dark text on light box (no outline)
- Set `text_color` to `[0,0,0,255]` for black text (default when box is present)

**When background_box is NOT set:**
- Text renders as white with black outline (old behavior)
- Good for overlays directly on video without a box

**Positions:** center_top (PREFERRED for memes), center, center_bottom, top_left, top_right, bottom_left, bottom_right
**Note:** Setting `end` to 999 ensures the text shows for the full duration.

### Text Rules for Green Screen Memes

- **Position:** ALWAYS center_top for meme captions
- **Font size:** 48-52 for main captions
- **Max 50 chars/line** — auto-wrapped by the overlay system
- **Use \n for explicit line breaks** when you want control: `"How it feels when you hear\nthat first gobble of the year"`
- **ALWAYS use background_box** — frosted white box is the TikTok meme standard
- **Dark text on light box** — NOT white text (unreadable on white box)

## Step 5: Output Summary

After compositing, present:

1. **Final video path:** Absolute path to the output video
2. **Clip used:** Name and source of the green screen template
3. **Background:** User photo name or AI prompt used
4. **Duration:** Video length from the green screen clip
5. **Resolution:** Output resolution
6. **File size:** Output file size in MB
7. **Cost:** $0.00 for user photo, ~$0.03 for AI background

```
Output directory: ./greenscreen-YYYYMMDD-HHMMSS/
  background.jpg          -- Background image (AI-generated or user-provided)
  ai_background.jpg       -- AI background (if --prompt was used)
  raw_video.mp4           -- Composited video (before overlays)
  final_video.mp4         -- Final video with text overlays (if requested)
```

## Colorkey Tuning Guide

The new default colorkey (similarity=0.80, blend=0.30) eliminates green completely on nearly all CreatorSet clips. No need for `--aggressive-key` in most cases.

**The default is already aggressive.** Only use `--conservative-key` if non-green parts of the clip are disappearing (e.g., green clothing, green props).

### Presets

| Preset | Similarity | Blend | When to use |
|--------|-----------|-------|-------------|
| **Default** | **0.80** | **0.30** | **Standard — handles 95% of clips perfectly** |
| `--aggressive-key` | 0.90 | 0.40 | Very stubborn green or heavy green spill |
| `--conservative-key` | 0.40 | 0.15 | Clips with green elements you want to keep (e.g., green clothing, green props) |

### Manual Tuning

| Issue | Fix |
|-------|-----|
| Green still visible | Use `--aggressive-key` (sim=0.90, blend=0.40) |
| Green fringing/halo | Increase `--blend` to 0.40 |
| Clip elements being removed | Use `--conservative-key` or decrease `--similarity` to 0.50-0.60 |
| Harsh/jagged edges | Increase `--blend` to 0.35-0.40 |
| Non-standard green (lime, teal) | Change `--color` to match (e.g., `0x00CC00`) |

## Cost Reference

| Component | Cost | Time |
|-----------|------|------|
| Background (user photo) | $0.00 | instant |
| Background (AI - Nano Banana Pro) | ~$0.03 | ~10-15s |
| Compositing (ffmpeg local) | $0.00 | 5-30s |
| Text overlays (ffmpeg local) | $0.00 | 2-5s |
| **Total (user photo)** | **$0.00** | **~10-35s** |
| **Total (AI background)** | **~$0.03** | **~20-50s** |

## Troubleshooting

| Issue | Solution |
|-------|----------|
| `ffmpeg not found` | Install with `brew install ffmpeg` (macOS) or `apt install ffmpeg` (Linux) |
| `Pillow not found` | Install with `pip install Pillow` |
| Green not fully removed | Default (sim=0.80) should handle it. Try `--aggressive-key` (sim=0.90). |
| Clip elements disappearing | Use `--conservative-key` (sim=0.40, blend=0.15). |
| Harsh edges on subject | Increase `--blend` to 0.35-0.40. |
| Clip too small | Minimum 983x410px enforced. Increase `--clip-scale` to 0.6-0.8. |
| Clip at wrong position | Use `bottom_quarter` (default). Exact `x,y` for fine-tuning. y must be 700-1200. |
| Text has no background box | Add `"background_box": {"color":[255,255,255],"alpha":200,"padding":30,"radius":20}` to overlay config. |
| Text too long per line | Auto-wrapped at 50 chars. Use `\n` for explicit breaks. |
| Landscape clip on portrait output | Normal — clip fills width, leaves vertical space for captions. |
| Ken Burns stuttering | Try lower `--fps` (24) or check background image resolution is sufficient. |
| AI background generation fails | Verify ATLAS_API_KEY is set. Check `~/.env.local` or environment. |
| Audio out of sync | Re-encode: the script uses AAC 128kbps for consistency. |
| Catalog search returns nothing | Check spelling, try broader keywords. Use `list` to browse all clips. |
| Multiple iterations to fix green | Start with `--aggressive-key` and `--clip-scale 0.5` — dial back from there. |
| Position needs fine-tuning | Calculate x,y manually: X = (output_w - clip_scaled_w) / 2 for center, Y = desired pixel row. |
