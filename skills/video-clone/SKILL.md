---
name: video-clone
description: Clone/recreate any social media video using AI — auto-classifies input and routes to the correct generation strategy
argument-hint: <video-url-or-path> [--modify "instructions"] [--audio keep|generate|none|<url>] [--overlay "text"] [--person <image>] [--influencer <name>] [--duration N] [--seed N] [--strategy SINGLE|CHAINED|MONTAGE|GREEN_SCREEN] [--client-context <path>]
allowed-tools: Bash, Read, Write, Edit, Glob, Grep
---

# /video-clone — Clone Any Social Media Video with AI

Master orchestrator skill that downloads any social media video (TikTok, Instagram, YouTube) or accepts a local file, analyzes it with Kimi K2.5, auto-classifies the generation strategy (SINGLE, CHAINED, MONTAGE, GREEN_SCREEN), applies user modifications, and produces a cloned video using the appropriate generation pipeline. Unlike individual skills, this skill handles the full end-to-end workflow including download, classification, routing, audio, and overlays.

## MANDATORY PIPELINE CHECKLIST

**EVERY step must be followed in order. DO NOT skip any step.**

| # | Step | Tool/Script | Output | Required? |
|---|------|------------|--------|-----------|
| 1 | Download/validate video | `download_video.py` | `reference.mp4` + `download_result.json` | YES |
| 2 | Extract audio | `extract_audio.py` | `original.aac` + `audio_result.json` | YES |
| 3 | Kimi K2.5 analysis | `analyze_video_kimi.py` | `kimi_analysis.md` + `.json` | YES |
| 4 | Extract frames | `extract_frames.py` | 7 analysis frames + `first_frame.jpg` | YES |
| 5 | Stock footage detection | `detect_stock_footage.py` | `stock_manifest.json` | YES |
| 6 | Classify video | `classify_video.py` | `strategy.json` | YES |
| 7 | **Prepare conditioning image** | `prepare_conditioning.py` | `conditioning_frame.jpg` + manifest | **YES** |
| 8 | Claude reviews + writes prompts | Read all data + apply motion mods | `prompts.json` | YES |
| 9 | Generate video (route by strategy) | varies by strategy | `raw_video.mp4` | YES |
| 10 | Audio handling | ffmpeg re-mux or WAN audio | `video_with_audio.mp4` | IF audio |
| 11 | Text overlays | `add_overlays.py` | `final_video.mp4` | IF overlays |

### Three Rules for Conditioning Images

These are non-negotiable. The conditioning image determines ~70% of WAN 2.6 output quality.

1. **ALWAYS clean the image.** Every conditioning frame gets text/watermark/overlay removal. No exceptions. Text in the conditioning image causes "swimming" artifacts in generated video.
2. **Apply visual changes TO THE IMAGE, not the prompt.** Content swaps, setting changes, style changes — these go through Seedream edit-sequential on the conditioning image. The prompt only controls motion and timing. If the user says "change food to vegan," the conditioning image must show vegan food.
3. **Chain outputs forward.** For CHAINED/MONTAGE with shared subjects: extract last frame from generated segment N → re-prepare it (text removal + visual mods) → use as conditioning for segment N+1. This prevents drift and maintains visual consistency.

## Quick Start

Parse the user's arguments:
- `<video-url-or-path>` — required. TikTok/Instagram/YouTube URL or local file path
- `--modify "instructions"` — optional. Natural language describing what to change from the original
- `--audio keep|generate|none|<url>` — optional. Audio strategy (default: `keep` if video has audio, `none` otherwise)
- `--overlay "text"` — optional. Text overlay for the final video
- `--person <image>` — optional. Reference image for person replacement
- `--influencer <name>` — optional. Influencer name from roster
- `--duration N` — optional. Target duration override in seconds
- `--seed N` — optional. Random seed (default: 42)
- `--strategy SINGLE|CHAINED|MONTAGE|GREEN_SCREEN` — optional. Force a specific strategy (overrides classification)
- `--client-context <path>` — optional. Brand context JSON file

### Validation Checklist

1. **ffmpeg available:** Run `which ffmpeg && which ffprobe` — both must be on PATH
2. **yt-dlp available (for URLs):** Run `which yt-dlp` — needed for downloading from social media
3. **browser-use available (for Instagram):** Run `which browser-use` — headless Chromium fallback for Instagram Reels. Install: `pip install browser-use && browser-use install`
4. **ATLAS_API_KEY set:** Check `echo $ATLAS_API_KEY` or verify `.env.local` has `ATLAS_API_KEY`
5. **ALIBABA_CODING_API_KEY set:** For Kimi K2.5 analysis — check `echo $ALIBABA_CODING_API_KEY` or `.env.local`
6. **Python deps:** Verify `python3 -c "from PIL import Image; import requests"`

If any check fails, tell the user what's missing and how to fix it.

### User Modification Parsing

Parse `--modify` text into structured categories. **Visual mods go to the IMAGE (Step 7). Motion mods go to the PROMPT (Step 8).**

| Category | Example | Applied To | Step |
|----------|---------|-----------|------|
| Content swap | "change food to vegan" | **IMAGE** via Seedream | 7 (conditioning) |
| Setting change | "make it a gym" | **IMAGE** via Seedream | 7 (conditioning) |
| Style change | "warmer colors, golden hour" | **IMAGE** via Seedream | 7 (conditioning) |
| Person swap | "use our influencer" | **IMAGE** via replace_person | 7 (conditioning) |
| Motion change | "slower movement" | **PROMPT** descriptors | 8 (prompts) |
| Camera change | "dolly zoom instead of static" | **PROMPT** descriptors | 8 (prompts) |
| Audio change | "upbeat music" | Audio phase | 10 |
| Duration change | "make it 30s" | Classification + segments | 6 |
| Overlay text | "add: POV cooking" | Overlay phase | 11 |

Write the parsed modifications to `$WORK_DIR/user_mods.json` with two keys:
```json
{
  "visual_mods": "change the food to vegan dishes, warmer lighting",
  "motion_mods": "slower, more deliberate movements",
  "person_ref": null,
  "audio": "keep",
  "duration": null,
  "overlay": null
}
```

**The `visual_mods` string is passed directly to `prepare_conditioning.py --visual-mods`.**

## Step 1: Download/Validate Video

Create the work directory and download or validate the input:

```bash
WORK_DIR="./video-clone-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$WORK_DIR/source" "$WORK_DIR/audio" "$WORK_DIR/frames" "$WORK_DIR/stock" "$WORK_DIR/previews"
python3 ~/.claude/skills/video-clone/scripts/download_video.py \
  --input "<video-url-or-path>" \
  --output-dir "$WORK_DIR/source" \
  --max-duration 300
```

Read the result:
```
Read $WORK_DIR/source/download_result.json
```

Key fields: `video_path`, `platform`, `download_method`, `title`, `description`, `author`, `hashtags`, `duration`, `resolution`, `has_audio`.

**Download chain (automatic, handled by the script):**

1. **yt-dlp** (primary) — works for YouTube, TikTok, many platforms
2. **browser-use** (fallback) — headless Chromium loads the page, extracts the CDN video URL from embedded JSON (`video_versions` for Instagram, `playAddr` for TikTok). No account needed. This is the primary method for **Instagram Reels** since yt-dlp requires login for Instagram.
3. **Firecrawl hint** (last resort) — if both fail, writes `firecrawl_hint.json` for Claude to try AgentCash scrape

**How browser-use fallback works (Instagram):**
- Opens the Reel URL in headless Chromium — Instagram shows the login wall but still loads video data in the page source
- Extracts `video_versions[0].url` from the embedded GraphQL JSON (the `scontent-*.cdninstagram.com` CDN URL)
- Downloads the MP4 directly via curl
- No Instagram account or API key needed

**If all downloaders fail** — the script writes `firecrawl_hint.json`. Use AgentCash to scrape the URL:

1. Use `mcp__agentcash__discover_api_endpoints` on `https://stableenrich.dev` to find the Firecrawl scrape endpoint
2. Scrape the video page URL to find embedded video links
3. Download the video URL directly with `curl -L -o "$WORK_DIR/source/reference.mp4" "<direct-video-url>"`
4. Re-run `get_video_info()` on the downloaded file

## Step 2: Extract Audio

Extract the audio track for later re-muxing:

```bash
python3 ~/.claude/skills/video-clone/scripts/extract_audio.py \
  --video "$WORK_DIR/source/reference.mp4" \
  --output "$WORK_DIR/audio/original.aac" \
  --format aac
```

Read the result:
```
Read $WORK_DIR/audio/audio_result.json
```

Key fields: `has_audio`, `audio_path`, `codec`, `duration`, `sample_rate`, `channels`.

**Audio Decision Matrix:**

| Has Audio? | `--audio` flag | Action |
|-----------|----------------|--------|
| Yes | `keep` (default) | Save `original.aac` → re-mux in Step 9 |
| Yes | `generate` | Ignore original → use WAN `--generate-audio` in Step 8 |
| Yes | `none` | Skip audio entirely |
| No | `generate` | Use WAN `--generate-audio` in Step 8 |
| No | `<url>` | Pass `--audio <url>` to WAN in Step 8 |
| No | `none` (default) | No audio |

Record the audio decision in `$WORK_DIR/audio_decision.json`.

## Step 3: Kimi K2.5 Video Analysis

Send the full reference video to Kimi K2.5 for deep analysis:

```bash
python3 ~/.claude/skills/video-gen/scripts/analyze_video_kimi.py \
  "$WORK_DIR/source/reference.mp4" "$WORK_DIR"
```

Outputs:
- `$WORK_DIR/kimi_analysis.md` — Full analysis text
- `$WORK_DIR/kimi_analysis.json` — Analysis with metadata

Kimi provides:
1. **Frame-by-frame breakdown** — timestamps, body positions, hands, camera, objects, lighting
2. **Scene composition & camera work** — angle, height, stability, framing
3. **Text overlay strategy** — suggested captions, positions, timing
4. **Viral Trait Report** — 7 extractable traits + checklist summary
5. **Subject & motion details** — clothing, movement quality, gestures
6. **Environment & lighting** — setting, light direction, color palette
7. **Recreation prompt suggestions** — **duration-aware**: for videos ≤15s, a single flowing prompt + 3 optional segments; for longer videos, N segment prompts covering the full duration (up to 6 segments, ~10s each). The function `build_analysis_prompt(duration)` in `analyze_video_kimi.py` handles this automatically. Constants: `MAX_CHAINED_SEGMENTS = 6`, `_SEGMENT_TARGET_S = 10`.

**This takes 1-3 minutes.** Monitor for progress.

## Step 4: Extract Frames

Extract 7 analysis frames + conditioning image:

```bash
python3 ~/.claude/skills/video-gen/scripts/extract_frames.py \
  "$WORK_DIR/source/reference.mp4" "$WORK_DIR/frames"
```

Outputs:
- 7 analysis frames at 0%, 15%, 30%, 50%, 70%, 85%, 100%
- `$WORK_DIR/frames/first_frame.jpg` — conditioning image
- `$WORK_DIR/frames/frame_manifest.json`

## Step 5: Stock Footage Detection

Detect where creator content ends and stock/b-roll footage begins:

```bash
python3 ~/.claude/skills/video-gen/scripts/detect_stock_footage.py \
  "$WORK_DIR/source/reference.mp4" "$WORK_DIR/stock" \
  --min-duration 0.3
```

Read the manifest:
```
Read $WORK_DIR/stock/stock_manifest.json
```

Key fields: `creator_end`, `has_stock_footage`, `generation_plan`, `stock_clips[]`.

## Step 6: Classify Video

Run the classifier with all collected data:

```bash
python3 ~/.claude/skills/video-clone/scripts/classify_video.py \
  --kimi-analysis "$WORK_DIR/kimi_analysis.json" \
  --video "$WORK_DIR/source/reference.mp4" \
  --output "$WORK_DIR/strategy.json" \
  --stock-manifest "$WORK_DIR/stock/stock_manifest.json" \
  --user-mods '{"content": "...", "duration": "...", "strategy": "..."}'
```

If `--strategy` was passed by the user, include it in `--user-mods` to override classification:
```bash
  --user-mods '{"strategy": "MONTAGE"}'
```

Read the strategy:
```
Read $WORK_DIR/strategy.json
```

**Strategy Classification Logic:**

| Strategy | Criteria | Generation Path |
|----------|----------|----------------|
| SINGLE | ≤15s, ≤1 scene change, continuous motion | `generate_single.py` (1x 15s) |
| CHAINED | >15s, few changes, same setting | `generate_chained.py` (Nx 15s) |
| MONTAGE | 4+ scene changes, avg segment <3s | `generate_single.py` x N + `stitch_video_montage.py` |
| GREEN_SCREEN | Green/solid color background detected | `composite_greenscreen.py` |

Key fields: `strategy`, `confidence`, `reasoning`, `segments[]`, `generation_hints`, `kimi_sections`.

## Step 7: Prepare Conditioning Image

**MANDATORY. Runs before prompt writing. The conditioning image is ~70% of output quality.**

```bash
python3 ~/.claude/skills/video-clone/scripts/prepare_conditioning.py \
  --frame "$WORK_DIR/frames/first_frame.jpg" \
  --output-dir "$WORK_DIR/conditioning" \
  --visual-mods "$(jq -r '.visual_mods // empty' $WORK_DIR/user_mods.json)" \
  --person-ref "<person-image-if-provided>" \
  --person-prompt "<custom-prompt-if-provided>"
```

Omit `--person-ref` if no person replacement requested. Omit `--visual-mods` if no visual changes.

### What This Does (3 sub-steps, always in this order)

1. **Remove text/watermarks/overlays** — ALWAYS runs, no exceptions. Uses `remove_text.py` (Seedream edit-sequential). Text in the conditioning image causes "swimming" artifacts in generated video where the model tries to animate the baked-in text.

2. **Apply visual modifications** — If `user_mods.json` has `visual_mods`, applies them to the cleaned image via Nano Banana Pro Edit Ultra (primary, better pose/composition preservation) with Seedream edit-sequential fallback. This is how content swaps ("change food to vegan"), setting changes ("make it a gym"), and style changes ("warmer colors") get into the conditioning image. The prompt alone won't do it — WAN 2.6 derives its visual content from the image, not the text.

3. **Person replacement** — If `--person`/`--influencer` provided AND face detected in frame analysis, replaces the person using Nano Banana Pro (primary) / Seedream (fallback).

### Output

```
$WORK_DIR/conditioning/
  text_removed.jpg              — After text/watermark removal
  visually_modified.jpg         — After visual mods (if any)
  person_replaced.jpg           — After person replacement (if any)
  conditioning_frame.jpg        — FINAL conditioning image (use this)
  conditioning_manifest.json    — Pipeline manifest with all paths + costs
```

Read the manifest:
```
Read $WORK_DIR/conditioning/conditioning_manifest.json
```

### Face Detection (from frame analysis)

- `face_detected: YES` → proceed with person replacement if `--person`/`--influencer` provided
- `face_detected: NO` → skip person replacement, use faceless prompt style

### Cost

| Sub-step | Cost | When |
|----------|------|------|
| Text removal | ~$0.03 | Always |
| Visual mods | ~$0.03 | If visual_mods provided |
| Person replacement | ~$0.03 | If person ref provided |
| **Total** | **$0.03-0.09** | **Per conditioning frame** |

For CHAINED mode with N segments, each segment needs a re-prepared conditioning image: total = N x $0.03-0.09.

## Step 8: Claude Reviews Data + Writes Prompts

**CRITICAL: You MUST have completed Steps 3-7 before writing prompts.**

### 8a. Read All Analysis Data

Read these files in order:
1. `$WORK_DIR/kimi_analysis.md` — Kimi's full analysis
2. `$WORK_DIR/frames/frame_manifest.json` — Frame paths
3. Read each of the 7 extracted frames using the Read tool
4. `$WORK_DIR/conditioning/conditioning_manifest.json` — Conditioning image pipeline result
5. **Read the final conditioning image** `$WORK_DIR/conditioning/conditioning_frame.jpg` — this is what prompts must describe
6. `$WORK_DIR/stock/stock_manifest.json` — Stock footage data
7. `$WORK_DIR/strategy.json` — Classification result
8. `$WORK_DIR/user_mods.json` — User modifications
9. Client context file (if `--client-context` provided)

### 8b. Frame + Kimi Combined Analysis

For each frame, cross-reference with Kimi's motion analysis:
- **Camera:** angle, height, movement (from Kimi Section 2)
- **Subject:** posture, clothing, facing direction
- **Both hands:** what each holds or where each rests
- **Motion:** action, speed, direction (from Kimi frame-by-frame)
- **Objects:** items being interacted with
- **Background:** persistent elements
- **Lighting:** type, direction, color temperature

**IMPORTANT:** Describe what is in the **conditioning image** (post-modification), not the original reference. If the conditioning image now shows vegan food instead of burgers, describe vegan food.

### 8c. Apply Motion/Camera Modifications to Prompts

Only motion and camera changes go into prompts (visual changes are already in the conditioning image):
- **Motion changes:** "slower movement," "more energetic" → adjust motion descriptors
- **Camera changes:** "dolly zoom," "handheld shake" → update camera description
- **Duration changes:** adjust segment count/boundaries

### 8d. Write Prompts by Strategy

Follow the WAN 2.6 prompt rules from `/video-gen`:

1. **Camera description first** (from Kimi analysis)
2. **State-based language** — describe what IS happening, not what will happen
3. **Both hands ALWAYS** — every prompt describes right and left hand
4. **80-120 words, max 800 characters**
5. **Single activity per segment** (chained/montage modes)
6. **Anchor persistent elements** across all segments
7. **Describe the conditioning image, not the original** — if visual mods changed the content, prompts must match

**Negative prompt (use for all):**
```
camera movement, zoom, camera pan, close-up, camera shift, extra objects in hands, phantom objects, objects appearing, morphing, extra fingers, deformed hands, mangled hands, duplicate limbs, identity drift, face morphing, object warping, sudden jerky movement, frozen pose, motion blur, extra people, text, watermarks, low quality, worst quality, blurry, defects
```

#### SINGLE Strategy Prompts
One flowing narrative prompt covering the full scene. Max 15s output.

#### CHAINED Strategy Prompts
N prompts (one per ~15s segment). Save as JSON array.
- Keep camera, clothing, anchors IDENTICAL across all segments
- Segment N+1 uses a RE-PREPARED conditioning image from segment N's last frame (see Step 9)

#### MONTAGE Strategy Prompts
One prompt per segment. Each segment generated independently.
- Food/product montages: static overhead, locked camera
- Action montages: match Kimi's per-segment camera description
- Include `trim_duration` for each segment (from reference timing)
- If segments share a subject/character, note which segment's output feeds the next (see Step 9)

#### GREEN_SCREEN Strategy Prompts
Generate or find a background image, then composite the green screen clip.
- Use `catalog_search.py` to find a matching green screen clip, OR
- Use `generate_base_image.py` to create a custom background

### 8e. Save Prompts + User Review

Write prompts to `$WORK_DIR/prompts.json`:

```json
{
  "strategy": "CHAINED",
  "segments": [
    {
      "index": 0,
      "prompt": "Static medium shot...",
      "conditioning_frame": "conditioning/conditioning_frame.jpg",
      "duration": 15
    }
  ],
  "negative_prompt": "...",
  "seed": 42,
  "visual_mods_applied": "changed food to vegan dishes",
  "motion_mods_applied": "slower movement"
}
```

Present to user:
- Strategy + confidence
- Conditioning image (show the prepared image, not the raw frame)
- All prompts with word/character counts
- Visual modifications applied to conditioning image
- Motion modifications applied to prompts
- Estimated cost and time (from `strategy.json` generation_hints + conditioning prep cost)

Ask: "Ready to generate? You can edit any prompt before proceeding."

Wait for user approval.

## Step 9: Generate Video (Route by Strategy)

### SINGLE Strategy

```bash
python3 ~/.claude/skills/video-gen/scripts/generate_single.py \
  --image "$WORK_DIR/conditioning/conditioning_frame.jpg" \
  --prompt "<prompt>" \
  --negative "<negative-prompt>" \
  --seed 42 \
  --output "$WORK_DIR/raw_video.mp4" \
  --duration 15 \
  --resolution 1080p \
  --shot-type single
```

Optional: `--generate-audio` (if audio decision = generate), `--audio <url>` (if audio URL provided)

### CHAINED Strategy (with forward-chained conditioning)

**IMPORTANT: Do NOT just pass all prompts to `generate_chained.py` directly.** The default chained script extracts the raw last frame and uses it as-is for the next segment. This causes drift — text reappears, visual mods fade out, person replacement degrades.

Instead, generate each segment manually with conditioning re-preparation between segments:

```bash
# Segment 1: use the prepared conditioning image
python3 ~/.claude/skills/video-gen/scripts/generate_single.py \
  --image "$WORK_DIR/conditioning/conditioning_frame.jpg" \
  --prompt "<segment 1 prompt>" \
  --negative "<negative-prompt>" \
  --seed 42 \
  --output "$WORK_DIR/segments/seg_1.mp4" \
  --duration 15 \
  --resolution 1080p

# Extract last frame from segment 1
ffmpeg -y -sseof -0.05 -i "$WORK_DIR/segments/seg_1.mp4" -frames:v 1 -q:v 2 \
  "$WORK_DIR/segments/seg_1_last_frame.jpg"

# RE-PREPARE conditioning for segment 2 (text removal + visual mods + person replacement)
python3 ~/.claude/skills/video-clone/scripts/prepare_conditioning.py \
  --frame "$WORK_DIR/segments/seg_1_last_frame.jpg" \
  --output-dir "$WORK_DIR/segments/seg_2_conditioning" \
  --visual-mods "<same visual mods as Step 7>" \
  --person-ref "<same person ref if applicable>" \
  --continuation

# Segment 2: use the re-prepared conditioning image
python3 ~/.claude/skills/video-gen/scripts/generate_single.py \
  --image "$WORK_DIR/segments/seg_2_conditioning/conditioning_frame.jpg" \
  --prompt "<segment 2 prompt>" \
  --negative "<negative-prompt>" \
  --seed 42 \
  --output "$WORK_DIR/segments/seg_2.mp4" \
  --duration 15 \
  --resolution 1080p

# ... repeat for each segment ...

# Stitch all segments with cross-dissolve
# (use ffmpeg xfade or generate_chained.py's stitch_with_crossfade function)
```

This costs ~$0.03-0.09 extra per segment for conditioning prep, but prevents:
- Text/watermarks bleeding back from generated frames
- Visual modifications fading out after segment 1
- Person replacement drifting back to original appearance

### MONTAGE Strategy (with shared visual context)

For MONTAGE, extract per-segment conditioning frames, then prepare each one:

```bash
# Extract segment frames from reference video
python3 ~/.claude/skills/meal-montage-gen/scripts/segment_reference.py \
  --video "$WORK_DIR/source/reference.mp4" \
  --output-dir "$WORK_DIR/segments" \
  --threshold 25.0 \
  --min-duration 0.3 \
  --clean-frames
```

**If segments are independent** (different scenes, no shared subjects):
```bash
# Prepare each segment's conditioning image independently
for i in $(seq 1 $N); do
  python3 ~/.claude/skills/video-clone/scripts/prepare_conditioning.py \
    --frame "$WORK_DIR/segments/seg_${i}/first_frame.jpg" \
    --output-dir "$WORK_DIR/segments/seg_${i}/conditioning" \
    --visual-mods "<visual mods>" \
    --person-ref "<person ref if applicable>"
done
```

**If segments share a subject/character** (same person across cuts):
```bash
# Segment 1: prepare conditioning from reference frame
python3 ~/.claude/skills/video-clone/scripts/prepare_conditioning.py \
  --frame "$WORK_DIR/segments/seg_1/first_frame.jpg" \
  --output-dir "$WORK_DIR/segments/seg_1/conditioning" \
  --visual-mods "<visual mods>" \
  --person-ref "<person ref>"

# Generate segment 1
python3 ~/.claude/skills/video-gen/scripts/generate_single.py \
  --image "$WORK_DIR/segments/seg_1/conditioning/conditioning_frame.jpg" \
  --prompt "<seg 1 prompt>" --negative "<neg>" --seed 42 \
  --output "$WORK_DIR/segments/seg_1/generated.mp4" --duration 5

# Extract a representative frame from generated segment 1
ffmpeg -y -ss 2 -i "$WORK_DIR/segments/seg_1/generated.mp4" -frames:v 1 -q:v 2 \
  "$WORK_DIR/segments/seg_1/reference_output.jpg"

# Segment 2: use segment 1's output as the person/object reference
# Composite the generated character onto segment 2's original background
python3 ~/.claude/skills/video-clone/scripts/prepare_conditioning.py \
  --frame "$WORK_DIR/segments/seg_2/first_frame.jpg" \
  --output-dir "$WORK_DIR/segments/seg_2/conditioning" \
  --visual-mods "<visual mods>" \
  --person-ref "$WORK_DIR/segments/seg_1/reference_output.jpg"
```

Then generate each segment and stitch:

```bash
# Generate remaining segments with their prepared conditioning images
for i in $(seq 1 $N); do
  python3 ~/.claude/skills/video-gen/scripts/generate_single.py \
    --image "$WORK_DIR/segments/seg_${i}/conditioning/conditioning_frame.jpg" \
    --prompt "<segment prompt>" \
    --negative "<negative-prompt>" \
    --seed 42 \
    --output "$WORK_DIR/segments/seg_${i}/generated.mp4" \
    --duration 5 \
    --resolution 1080p \
    --shot-type single \
    --no-prompt-expansion
done

# Stitch montage
python3 ~/.claude/skills/meal-montage-gen/scripts/stitch_video_montage.py \
  --clips seg_01/generated.mp4 seg_02/generated.mp4 ... \
  --output "$WORK_DIR/raw_video.mp4" \
  --trim-durations 0.75 1.2 0.5 ... \
  --transition hard-cut \
  --resolution 1080x1920
```

### GREEN_SCREEN Strategy

1. Find or generate a background:

```bash
# Search green screen catalog
python3 ~/.claude/skills/green-screen-video-gen/scripts/catalog_search.py \
  search --query "<relevant keywords>" --limit 5

# OR generate a custom background
python3 ~/.claude/skills/meme-gen/scripts/generate_base_image.py \
  --prompt "<background description>" \
  --output "$WORK_DIR/background.jpg" \
  --aspect-ratio 9:16
```

2. Composite:

```bash
python3 ~/.claude/skills/green-screen-video-gen/scripts/composite_greenscreen.py \
  --background "$WORK_DIR/background.jpg" \
  --clip "<green-screen-clip-path>" \
  --output "$WORK_DIR/raw_video.mp4" \
  --position bottom \
  --clip-scale 0.5 \
  --ken-burns
```

## Step 10: Audio Handling

Based on the audio decision from Step 2:

### Keep Original Audio (re-mux)
```bash
ffmpeg -y \
  -i "$WORK_DIR/raw_video.mp4" \
  -i "$WORK_DIR/audio/original.aac" \
  -c:v copy -c:a aac -b:a 128k \
  -map 0:v:0 -map 1:a:0 \
  -shortest -movflags +faststart \
  "$WORK_DIR/video_with_audio.mp4"
```

### Generate Audio (WAN 2.6)
Already handled in Step 9 via `--generate-audio` flag.

### External Audio URL
Already handled in Step 9 via `--audio <url>` flag.

### No Audio
Skip this step. Copy `raw_video.mp4` → `video_with_audio.mp4` (or just use `raw_video.mp4` in Step 11).

## Step 11: Text Overlays (Optional)

If `--overlay` was provided or user requested overlays:

1. Use Kimi's text overlay strategy from Step 3 as a starting point
2. Build overlay config incorporating user text and Kimi suggestions:

```bash
python3 ~/.claude/skills/video-gen/scripts/add_overlays.py \
  --input "$WORK_DIR/video_with_audio.mp4" \
  --output "$WORK_DIR/final_video.mp4" \
  --config "$WORK_DIR/overlay_config.json"
```

Example config:
```json
{
  "overlays": [
    {
      "text": "POV: Cooking vegan",
      "font_size": 52,
      "position": "center_top",
      "start": 0,
      "end": -1
    }
  ]
}
```

Replace `"end": -1` with the actual video duration before running.

If no overlays requested, the final video is the output from Step 10 (or Step 9 if no audio).

## Output Summary

Present to the user:
1. **Preview frames** from `$WORK_DIR/previews/`
2. **Final video path** — absolute path
3. **Strategy used** — with confidence and reasoning
4. **Generation details** — segments, seed, resolution, duration, file size
5. **Modifications applied** — what was changed from the original
6. **Cost and time** — actual generation stats

```
Output directory: ./video-clone-YYYYMMDD-HHMMSS/
  source/
    reference.mp4              — Downloaded/copied source video
    download_result.json       — Download metadata
  audio/
    original.aac               — Extracted audio (if present)
    audio_result.json          — Audio metadata
  kimi_analysis.md             — Kimi K2.5 full analysis
  kimi_analysis.json           — Kimi analysis with metadata
  frames/
    first_frame.jpg            — Raw first frame (before any processing)
    frame_*.jpg                — 7 analysis frames
    frame_manifest.json        — Frame extraction manifest
  conditioning/                — Conditioning image pipeline (Step 7)
    text_removed.jpg           — After text/watermark removal
    visually_modified.jpg      — After visual mods (if any)
    person_replaced.jpg        — After person replacement (if any)
    conditioning_frame.jpg     — FINAL conditioning image
    conditioning_manifest.json — Pipeline manifest with costs
  stock/
    stock_manifest.json        — Stock footage detection
    stock_clip_*.mp4           — Extracted stock clips (if any)
  strategy.json                — Classification result
  user_mods.json               — Parsed user modifications
  prompts.json                 — Generation prompts
  segments/                    — Per-segment data (CHAINED/MONTAGE)
    seg_1.mp4                  — Generated segment 1
    seg_1_last_frame.jpg       — Last frame for chaining
    seg_2_conditioning/        — Re-prepared conditioning for seg 2
      conditioning_frame.jpg
      conditioning_manifest.json
  raw_video.mp4                — Generated video (stitched)
  video_with_audio.mp4         — With audio (if applicable)
  overlay_config.json          — Overlay configuration (if applicable)
  final_video.mp4              — Final output
  previews/                    — Preview frames
```

## Cost & Time Estimates

| Strategy | Generation Cost | Conditioning Cost | Total | Time |
|----------|----------------|-------------------|-------|------|
| SINGLE | ~$0.15-0.25 | ~$0.03-0.09 | ~$0.18-0.34 | 5-8 min |
| CHAINED (2 seg) | ~$0.25-0.50 | ~$0.06-0.18 | ~$0.31-0.68 | 14-22 min |
| CHAINED (4 seg) | ~$0.50-1.00 | ~$0.12-0.36 | ~$0.62-1.36 | 24-40 min |
| MONTAGE (8 seg) | ~$0.60-1.20 | ~$0.24-0.72 | ~$0.84-1.92 | 30-50 min |
| MONTAGE (12 seg) | ~$1.00-1.60 | ~$0.36-1.08 | ~$1.36-2.68 | 40-60 min |
| GREEN_SCREEN | ~$0.03-0.10 | ~$0.03 | ~$0.06-0.13 | 2-5 min |

Conditioning cost per frame: text removal ($0.03) + visual mods ($0.03 if applicable) + person replacement ($0.03 if applicable). Chained mode re-prepares between segments.

Additional costs: Kimi analysis (~$0.02).

## Script Paths

New scripts (this skill):
- `~/.claude/skills/video-clone/scripts/download_video.py`
- `~/.claude/skills/video-clone/scripts/extract_audio.py`
- `~/.claude/skills/video-clone/scripts/classify_video.py`
- `~/.claude/skills/video-clone/scripts/prepare_conditioning.py`

Reused from video-gen (by path, NOT copied):
- `~/.claude/skills/video-gen/scripts/utils.py`
- `~/.claude/skills/video-gen/scripts/analyze_video_kimi.py`
- `~/.claude/skills/video-gen/scripts/extract_frames.py`
- `~/.claude/skills/video-gen/scripts/detect_stock_footage.py`
- `~/.claude/skills/video-gen/scripts/generate_single.py`
- `~/.claude/skills/video-gen/scripts/generate_chained.py`
- `~/.claude/skills/video-gen/scripts/remove_text.py`
- `~/.claude/skills/video-gen/scripts/replace_person.py`
- `~/.claude/skills/video-gen/scripts/add_overlays.py`

Reused from meal-montage-gen (by path, NOT copied):
- `~/.claude/skills/meal-montage-gen/scripts/segment_reference.py`
- `~/.claude/skills/meal-montage-gen/scripts/stitch_video_montage.py`
- `~/.claude/skills/meal-montage-gen/scripts/build_segment_prompts.py`

Reused from meme-gen (by path, NOT copied):
- `~/.claude/skills/meme-gen/scripts/generate_base_image.py`

Reused from green-screen-video-gen (by path, NOT copied):
- `~/.claude/skills/green-screen-video-gen/scripts/composite_greenscreen.py`
- `~/.claude/skills/green-screen-video-gen/scripts/catalog_search.py`

## Troubleshooting

| Issue | Solution |
|-------|----------|
| `yt-dlp not found` | Install with `brew install yt-dlp` (macOS) or `pip install yt-dlp` |
| `browser-use not found` | Install with `pip install browser-use && browser-use install` |
| yt-dlp download fails | Script auto-falls back to browser-use, then Firecrawl hint |
| Instagram Reel won't download | yt-dlp requires login for IG. browser-use fallback extracts CDN URL from page source without login. Ensure browser-use is installed. |
| browser-use times out | Page may be slow to load. Retry, or try a different network. Check `browser-use doctor` for issues. |
| browser-use can't find video URL | Instagram may have changed their page structure. Check if `video_versions` still exists in page source. File a hint for Firecrawl fallback. |
| TikTok URL not downloading | yt-dlp usually works for TikTok. If not, browser-use tries `playAddr` extraction. |
| `ffmpeg not found` | Install with `brew install ffmpeg` (macOS) or `apt install ffmpeg` (Linux) |
| No audio detected | Some social videos are muted. Check `audio_result.json`. Use `--audio generate` for WAN audio. |
| Wrong strategy classified | Use `--strategy MONTAGE` to force override. Check `strategy.json` score breakdown. |
| Classification confidence low | Review `score_breakdown` in `strategy.json`. Adjust user-mods to steer toward correct strategy. |
| Kimi API timeout | Video may be too large. Compress: `ffmpeg -i input.mp4 -vf scale=1080:-2 -crf 23 compressed.mp4` |
| Video too long (>300s) | Default max is 300s. For longer videos, pass `--max-duration 600` to download_video.py |
| Poor quality output | Check prompts follow WAN 2.6 rules. Most issues from missing hand descriptions or wrong camera type. |
| Drift in chained mode | Use `prepare_conditioning.py --continuation` between segments. Raw last-frame chaining causes drift. |
| Text reappears in generated video | Conditioning image still has text. Re-run `prepare_conditioning.py`. Check conditioning_manifest.json for failures. |
| Visual mods not showing in output | Mods applied only to prompt, not image. Visual changes MUST go through `prepare_conditioning.py --visual-mods`. |
| Character looks different across montage segments | Use shared-subject flow: extract reference from segment 1's output, pass as `--person-ref` for segment 2+. |
| Conditioning prep too expensive | Skip visual mods for continuation frames if the generated output already has the right content. Text removal is still mandatory. |
| Person replacement looks AI | Use Nano Banana Pro (primary). Try custom `--prompt` with natural-skin details. |
| Audio out of sync | Re-mux uses `-shortest` flag. For long videos, check source audio/video durations match. |
| Green screen composite artifacts | Try aggressive colorkey: increase similarity to 0.90, blend to 0.40. |
| Montage timing off | Adjust `trim_durations` in stitch step. Reference `segment_manifest.json` for original timing. |
