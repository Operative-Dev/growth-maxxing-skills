---
name: video-gen
description: Generate AI video from a reference video using frame analysis and WAN 2.6 Flash on Atlas Cloud
argument-hint: <video-path> [--mode single|chained-5s|chained-15s] [--duration N] [--overlay "text"] [--reference <influencer-image>] [--influencer <name>] [--no-replace]
allowed-tools: Bash, Read, Write, Edit, Glob, Grep
---

# /video-gen — AI Video Generation from Reference Video

Generate a new AI video that recreates the motion and scene of a reference video, using WAN 2.6 Flash image-to-video on Atlas Cloud (alibaba/wan-2.6/image-to-video-flash). You analyze frames visually, generate optimized prompts, and run the generation pipeline. Supports arbitrary-length videos through segment chaining. All generation runs through Atlas Cloud API — images are base64 encoded locally, no external upload service needed.

## MANDATORY PIPELINE CHECKLIST

**EVERY step must be followed in order. DO NOT skip any step.**

| # | Step | Script | Output | Required? |
|---|------|--------|--------|-----------|
| 1 | Extract frames | `extract_frames.py` | `frames/first_frame.jpg` + 7 analysis frames | YES |
| 1.5 | Stock detection | `detect_stock_footage.py` | `stock/stock_manifest.json` + `generation_plan` | YES |
| 2 | Kimi video analysis | `analyze_video_kimi.py` | `kimi_analysis.md` + `.json` | **YES — DO NOT SKIP** |
| 3 | Claude frame analysis | Read frames + Kimi analysis | Combined analysis notes | YES |
| 4 | Generate prompts | Manual (using Kimi + Claude) | `prompts.json` | YES |
| 4.5 | Remove text overlays | `remove_text.py` | `frames/text_removed_frame.jpg` | If video has text |
| 5 | Person replacement | `replace_person.py` | `influencer_frame.jpg` | **Conditional** — skip if faceless or `--no-replace` |
| 6 | User review | Show prompts + conditioning image | User approval | YES |
| 7 | Generate video | `generate_single.py` or `generate_chained.py` | `final_video.mp4` | YES |
| 8 | Text overlays | `add_overlays.py` | `final_video.mp4` with text | If requested |
| 9 | Output summary | Show preview + details | — | YES |

**CRITICAL: Step 2 (Kimi analysis) provides camera movement, subject motion, and scene transition data that CANNOT be determined from still frames alone. Skipping it leads to wrong prompts (e.g., writing "locked camera" for a walking selfie).**

## Quick Start

Parse the user's arguments:
- `<video-path>` — required, path to the reference video file
- `--mode single|chained-5s|chained-15s` — optional:
  - `single` (default): one 15s flowing video
  - `chained-5s`: multiple 5s segments stitched together (fine-grained control)
  - `chained-15s`: multiple 15s segments stitched together (smoother, fewer seams)
- `--duration N` — optional, target duration in seconds (default: 15)
  - For `chained-5s`: rounded up to nearest multiple of 5
  - For `chained-15s`: rounded up to nearest multiple of 15
  - For `single`: ignored (always 15s)
- `--overlay "text"` — optional, text to overlay on the final video
- `--seed N` — optional, random seed (default: 42)
- `--reference <image-path>` — optional, path to influencer reference image (face/portrait). When provided, the person in the first frame is replaced with this influencer using Seedream v5.0 Lite Edit Sequential on Atlas Cloud. The replaced frame becomes the conditioning image for video generation.
- `--influencer <name>` — optional, look up influencer by name/id in roster.json. If neither `--reference` nor `--influencer` is provided, a random influencer is auto-selected from the roster (generating a roster first if needed).
- `--no-replace` — optional, explicitly skip influencer replacement (Step 5). Use for faceless videos or when you want to keep the original person. When set, the conditioning image is the (text-removed) first frame as-is.

### Validation Checklist

1. **Video exists:** Verify the video file exists at the given path
2. **ffmpeg available:** Run `which ffmpeg && which ffprobe` — both must be on PATH
3. **ATLAS_API_KEY set:** Check `echo $ATLAS_API_KEY` or verify `.env.local` has `ATLAS_API_KEY`
4. **Python deps:** Verify `Pillow` and `requests` are installed: `python3 -c "from PIL import Image; import requests"`
6. **Alibaba Coding API (for Kimi analysis):** Check `echo $ALIBABA_CODING_API_KEY` or verify `.env.local` has `ALIBABA_CODING_API_KEY`

If any check fails, tell the user what's missing and how to fix it.

## Duration Planning

Use this table to help users choose the right mode and understand timing:

| Target Duration | Mode | Segments | Approx Final Duration | Est. Generation Time |
|----------------|------|----------|----------------------|---------------------|
| 15s | single | 1 | 15.0s | 3-4 min |
| 15s | chained-5s | 3 | 14.2s | 5-6 min |
| 30s | chained-5s | 6 | 28.0s | 12-15 min |
| 30s | chained-15s | 2 | 29.5s | 7-8 min |
| 45s | chained-5s | 9 | 41.8s | 18-25 min |
| 45s | chained-15s | 3 | 44.0s | 10-12 min |
| 60s | chained-5s | 12 | 55.6s | 24-30 min |
| 60s | chained-15s | 4 | 58.5s | 13-16 min |

**Formula:** `final_duration = (N * segment_length) - ((N-1) * fade_duration)`

**Recommendation:** For videos over 30s, prefer `chained-15s` mode. It produces fewer seams and generates faster. Use `chained-5s` only when the scene has many distinct activity changes that need separate prompts.

## Step 1: Extract Frames

Create a timestamped work directory and extract frames:

```bash
WORK_DIR="./video-gen-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$WORK_DIR"
python3 ~/.claude/skills/video-gen/scripts/extract_frames.py "<video-path>" "$WORK_DIR/frames"
```

This produces 7 analysis frames at 0%, 15%, 30%, 50%, 70%, 85%, 100% of the video duration, plus `first_frame.jpg` as the conditioning image. A `frame_manifest.json` is written with timestamps and paths.

## Step 1.5: Stock Footage Detection (Kimi K2.5)

Detect where creator content ends and stock/b-roll footage begins using Kimi K2.5 semantic video analysis. This is far more accurate than FFmpeg scene detection because Kimi understands content meaning (e.g., "person typing" vs "sci-fi cutaway") rather than just pixel changes.

```bash
python3 ~/.claude/skills/video-gen/scripts/detect_stock_footage.py \
  "<video-path>" "$WORK_DIR/stock" \
  --min-duration 0.3
```

To skip Kimi and fall back to FFmpeg scene detection (e.g., if no ALIBABA_CODING_API_KEY):
```bash
python3 ~/.claude/skills/video-gen/scripts/detect_stock_footage.py \
  "<video-path>" "$WORK_DIR/stock" \
  --skip-kimi --threshold 30.0 --min-duration 0.3
```

Then read the manifest:
```
Read $WORK_DIR/stock/stock_manifest.json
```

Key fields from the manifest:
- `creator_end` — timestamp (seconds) where creator content ends. Generation only covers `0` to `creator_end`.
- `detection_method` — `"kimi-k2.5"` or `"ffmpeg"` (which method was used)
- `kimi_reasoning` — Kimi's explanation of why it chose that timestamp
- `generation_plan` — Kimi's recommended generation strategy:
  - `mode`: `"single"` (one continuous generation, up to 15s) or `"chained"` (multiple 5s segments)
  - `duration`: seconds per generation (5-15 for single, 5 for chained)
  - `segment_count`: number of segments (1 for single)
  - `segments[]`: description of what each segment should show
- `stock_clips[]` — list of extracted stock clips with `clip_path`, `start`, `end`, `duration`, `description`
- `has_stock_footage` — boolean; if true, stock clips will be appended after generated segments

**Use the `generation_plan` to decide between `generate_single.py` and `generate_chained.py`.** Single mode produces better identity consistency since there's no segment boundary. Prefer single mode when the creator content has no major camera angle or outfit changes. Use chained mode when there are distinct scenes requiring different prompts.

If `has_stock_footage` is true, note the stock clip paths for Step 7 (they get passed to `generate_chained.py --stock-footage`). The generation prompts should only describe the creator content portion (0 to `creator_end`), not the stock footage.

If no stock footage is detected (entire video is creator content), proceed normally — no stock clips to append.

## Step 2: Kimi K2.5 Video Analysis

Send the FULL reference video to Kimi K2.5 for deep analysis. This uses the Alibaba Coding API to get a comprehensive breakdown that Claude cannot do alone (since Claude only sees still frames, not motion).

```bash
python3 ~/.claude/skills/video-gen/scripts/analyze_video_kimi.py "<video-path>" "$WORK_DIR"
```

This sends the video to Kimi K2.5 and saves:
- `$WORK_DIR/kimi_analysis.md` — Full analysis text
- `$WORK_DIR/kimi_analysis.json` — Analysis with metadata

Kimi produces:
1. **Frame-by-frame breakdown** — what happens at each moment, both hands, subject motion
2. **Scene composition & camera work** — angle, height, stability, framing
3. **Text overlay strategy** — suggested captions, positions, timing (NO usernames or platform watermarks)
4. **Viral Trait Report** — 7 structured traits (cultural moment, camera psychology, hook architecture, aesthetic contrast, motion & retention, niche specificity, power dynamic), each with an extractable reusable principle, plus a viral checklist summary table and core viral insight
5. **Subject & motion details** — clothing, movement quality, gestures
6. **Environment & lighting** — setting, light direction, color palette, anchor objects
7. **Recreation prompt suggestions** — Kimi's own prompt drafts for both single and chained modes

**This step takes 1-3 minutes.** Monitor the output for progress.

## Step 3: Claude Frame Analysis

Now read the Kimi analysis AND the 7 extracted frames to produce the final combined analysis.

**Read the Kimi analysis first:**
```
Read $WORK_DIR/kimi_analysis.md
```

**Then read each extracted frame image** using the Read tool (which supports images). For each frame, produce a structured analysis that BUILDS ON Kimi's motion analysis with Claude's visual detail:

### Analysis Template

For EACH frame, document:

1. **Camera:** angle (wide/medium/close), height (table/chest/eye level), any movement
2. **Subject:** posture (standing/sitting/bending), clothing, facing direction, expression
3. **Right hand:** exactly what it holds or where it rests — be specific (e.g., "grips wooden spatula mid-handle")
4. **Left hand:** exactly what it holds or where it rests — be specific (e.g., "rests flat on granite countertop")
5. **Motion:** what action is occurring, speed/intensity, direction of movement (cross-reference with Kimi's frame-by-frame breakdown)
6. **Objects:** items being interacted with, their exact positions
7. **Background:** persistent elements (furniture, appliances, architecture)
8. **Lighting:** type (warm ambient, overhead, natural), direction, color temperature

### Combining Kimi + Claude Analysis

- **Kimi sees motion** — it analyzed the full video and knows what movements happen between frames. Use this for understanding transitions and action flow.
- **Claude sees detail** — the 7 key frames give precise visual details that Kimi may have described loosely. Use this for exact hand positions, object placement, and colors.
- **Cross-reference:** If Kimi says "she picks up a spatula" between frame 2 and 3, but Claude sees the spatula already in hand at frame 3, note both the transition and the final state.
- **Viral Trait Report:** Incorporate Kimi's 7 extractable traits into prompt generation — what cultural moment, hook architecture, aesthetic contrast, and power dynamic to preserve. Reference the viral checklist summary when making creative decisions.
- **Text overlay plan:** Use Kimi's overlay suggestions as the starting point for the overlay step later. The trait report's "Hook Architecture" and "Core Viral Insight" should inform overlay text choices.

### Face Detection (MANDATORY)

After reviewing all 7 frames AND Kimi's analysis, make a **face_detected** determination:

- **`face_detected: YES`** — A human face (front, profile, or 3/4 view) is clearly visible in ANY frame. Proceed with influencer replacement in Step 5.
- **`face_detected: NO`** — No face is visible in ANY frame. The video is "faceless" (e.g., only hands, arms, torso, POV shots, over-the-shoulder without face). **SKIP Step 5 entirely.** The conditioning image will be the (text-removed) first frame as-is.

**Faceless video indicators:**
- Only hands/arms visible (cooking POV, bartender hands, crafting)
- Back of head only (never turns to camera)
- Body visible but face cropped out or obscured
- First-person POV (camera holder's perspective)
- Object-focused shots with no person at all

**Write this explicitly in your analysis notes:** `FACE DETECTION: [YES/NO] — [brief reason]`

If `--no-replace` was passed, skip Step 5 regardless of face detection.

### Important Analysis Rules

- ALWAYS describe BOTH hands separately — never skip a hand
- If a hand is obscured, note that: "Left hand not visible, likely at her side"
- Note clothing details for consistency across prompts
- Identify the primary activity in each frame
- Track which objects persist across all frames (these become anchors)
- Note Kimi's Viral Trait Report extractable traits that should influence prompt writing (hook, pacing, aesthetic contrast, power dynamic)

## Step 4: Generate Prompts

### Timing-Aware Pacing Rules

Use the **creator content duration** (from `stock_manifest.json`'s `creator_end`, or total duration if no stock footage) to choose the mode and segment count:

| Creator Duration | Mode | Segments | Rationale |
|-----------------|------|----------|-----------|
| < 5s | single 5s | 1 | Too short for chaining |
| 5-10s | chained-5s | 2 | Two activity phases |
| 10-15s | single 15s | 1 | Flowing narrative |
| 15-30s | chained-15s | 2 | Fewer seams |
| 30s+ | chained-15s | 3+ | Existing logic |

**Pacing rule:** Parse Kimi's frame-by-frame timestamps. Map each action to its real duration. Do NOT stretch a 1-second action across a 5-second segment. Segment 1 should combine quick prep actions (e.g., clap+sit), Segment 2 the main sustained action (e.g., typing). This prevents the "slow-motion" artifact where brief actions look unnaturally drawn out.

**CRITICAL: You MUST have completed Steps 2-3 (Kimi analysis + Claude frame analysis) before writing prompts.** Kimi's analysis contains camera movement, subject motion, and scene transitions that cannot be determined from still frames alone. Writing prompts without Kimi analysis WILL produce wrong camera descriptions (e.g., "static locked camera" for a walking selfie).

Using the combined Kimi + Claude analysis, generate prompts following these strict rules from the WAN 2.6 guide. **Start from Kimi's Section 7 (Recreation Prompts)** as a base, then adapt for the influencer's appearance and our WAN 2.6 rules. **Incorporate Kimi's Viral Trait Report** — preserve the extractable traits it identified (cultural moment, hook architecture, aesthetic contrast, motion & retention, power dynamic). Reference the viral checklist summary table for creative decisions:

### Prompt Rules (MUST FOLLOW ALL)

1. **Camera description first (from Kimi analysis):** Start with the camera setup matching what Kimi described.
   - **Static scene** (person at desk, sitting, standing in place): `"Static [wide/medium] shot from [height], locked camera position throughout, no zoom or pan."`
   - **Walking/moving scene** (selfie walk, handheld, tracking): `"[Selfie/handheld] [low-angle/eye-level] shot, [subject] holding camera at arm's length, continuous forward walking motion with natural bobbing."`
   - **NEVER assume "static locked camera" without checking Kimi's camera analysis.** Kimi's Section 2 (Scene Composition & Camera Work) is the source of truth for camera movement.

2. **State-based language:** Describe what IS happening, not what will happen
   - YES: "She stirs the pan with a spatula in her right hand"
   - NO: "She picks up the spatula and begins to stir"

3. **Both hands ALWAYS:** Every prompt must describe both the right hand and left hand
   - Never use "or" — no ambiguity about what hands are doing
   - If a hand is empty, say where it rests

4. **Length:** 80-120 words, maximum 800 characters total

5. **Single activity:** In chained modes, each segment describes ONE continuous activity

6. **Anchor persistent elements:** Mention objects that should remain visible throughout (screens, furniture, appliances)

7. **End with constraints:** "One person only." (or appropriate count)

### Mode-Specific Prompt Generation

**Single mode (default):** Generate ONE flowing narrative prompt covering the full scene as a continuous state. Max 15s output.

**Chained-5s mode:** Generate N separate prompts (one per 5s segment).
Calculate `N = ceil(target_duration / 5)`.
Distribute the reference video's 7 analysis frames across segments evenly:
- For N=3: Seg1 frames 0-2, Seg2 frames 3-4, Seg3 frames 5-6
- For N=6: Seg1 frames 0-1, Seg2 frame 2, Seg3 frame 3, Seg4 frame 4, Seg5 frame 5, Seg6 frame 6
- For N>7: distribute frames proportionally; adjacent segments may share a reference frame but must describe slightly different moments of the same activity
- Each prompt describes ONE continuous activity state
- Keep camera, clothing, and anchor descriptions IDENTICAL across ALL segments

**Chained-15s mode:** Generate N separate prompts (one per 15s segment).
Calculate `N = ceil(target_duration / 15)`.
Each prompt is a full flowing narrative (80-120 words) like single mode.
Distribute frames similarly across segments:
- For N=2: Seg1 frames 0-3, Seg2 frames 4-6
- For N=3: Seg1 frames 0-2, Seg2 frames 3-4, Seg3 frames 5-6
- For N=4: Seg1 frames 0-1, Seg2 frames 2-3, Seg3 frames 4-5, Seg4 frame 6
- Each prompt covers a broader activity arc (since 15s allows more motion)
- Keep camera, clothing, and anchor descriptions IDENTICAL across ALL segments
- Transitions between segments should flow logically (last frame becomes next input)

### Negative Prompt

Use this proven negative prompt for all generations:

```
camera movement, zoom, camera pan, close-up, camera shift, extra objects in hands, phantom objects, objects appearing, morphing, extra fingers, deformed hands, mangled hands, duplicate limbs, identity drift, face morphing, object warping, sudden jerky movement, frozen pose, motion blur, extra people, text, watermarks, low quality, worst quality, blurry, defects
```

## Step 4.5: Remove Text Overlays from First Frame

Remove any text overlays, captions, subtitles, or watermarks from the conditioning image BEFORE person replacement. This prevents baked-in text from the original video appearing in the generated output (which would double-up with custom overlays added later in Step 8).

```bash
python3 ~/.claude/skills/video-gen/scripts/remove_text.py \
  "$WORK_DIR/frames/first_frame.jpg" \
  "$WORK_DIR/frames/text_removed_frame.jpg"
```

This uses Seedream v5.0 Lite Edit Sequential to cleanly fill text areas with the natural background. The output `text_removed_frame.jpg` becomes the input for person replacement (Step 5).

**Skip this step** if the original video has no text overlays.

## Step 5: Influencer Replacement (Conditional)

**SKIP this step entirely if ANY of these are true:**
- `face_detected: NO` from Step 3 analysis (faceless video — only hands/arms/torso visible, no face)
- `--no-replace` flag was passed by the user

**When skipping:** The conditioning image for Step 7 is `text_removed_frame.jpg` (from Step 4.5) or `first_frame.jpg` (if no text removal was needed). Proceed directly to Step 6.

**When running (face detected AND no `--no-replace`):** Replace the person in the first frame with an AI influencer. **Primary model:** Nano Banana Pro Edit Ultra (`google/nano-banana-pro/edit-ultra`) — better at preserving pose, camera angle, and scene composition (e.g., keeps back-to-camera shots correctly). **Fallback:** Seedream v5.0 Lite Edit Sequential (`bytedance/seedream-v5.0-lite/edit-sequential`). Both perform full person replacement (face, body, hair) while preserving the original background and scene.

Nano Banana Pro requires uploaded image URLs (uses `upload_image()`). Seedream accepts base64-encoded images directly.

### Influencer Selection Priority

1. **`--reference <path>`** provided → use that image directly
2. **`--influencer <name>`** provided → look up by name/id in roster.json
3. **Neither specified (default)** → auto-find roster, pick random influencer. If no roster exists, generate one first with `generate_influencers.py`.

### Running Replacement

```bash
# With explicit reference image:
python3 ~/.claude/skills/video-gen/scripts/replace_person.py \
  --reference "<influencer-image>" \
  --scene "$WORK_DIR/frames/first_frame.jpg" \
  --output "$WORK_DIR/influencer_frame.jpg"

# Auto-select from roster (no --reference needed):
# Use text_removed_frame.jpg if available (from Step 4.5), otherwise first_frame.jpg
python3 ~/.claude/skills/video-gen/scripts/replace_person.py \
  --scene "$WORK_DIR/frames/text_removed_frame.jpg" \
  --output "$WORK_DIR/influencer_frame.jpg"
```

The script will print which influencer was auto-selected. If no roster is found, it errors with instructions to generate one.

For custom prompts (e.g., specific clothing or style):
```bash
python3 ~/.claude/skills/video-gen/scripts/replace_person.py \
  --reference "<influencer-image>" \
  --scene "$WORK_DIR/frames/first_frame.jpg" \
  --output "$WORK_DIR/influencer_frame.jpg" \
  --prompt "Replace the person with the person from the first image. Wearing a black hoodie. Same pose, background, lighting."
```

For batch processing all analysis directories (same influencer):
```bash
python3 ~/.claude/skills/video-gen/scripts/replace_person.py \
  --reference "<influencer-image>" \
  --scene "<parent-dir-with-analysis-folders>" \
  --output "<output-dir>" \
  --batch
```

### Roster Mode (Random Influencer Per Video)

Generate a diverse roster of AI influencer portraits, then randomly assign one per video:

**Step 1: Generate the roster (one-time)**
```bash
python3 ~/.claude/skills/video-gen/scripts/generate_influencers.py \
  --output "<project-dir>/influencers" \
  --seed 42
```
This creates 10 diverse influencer portraits (5 male, 5 female) with a `roster.json` manifest. Uses Seedream v5.0 Lite text-to-image on Atlas Cloud (~30s each, ~$0.032/portrait). Prompts use photorealistic techniques (specific camera/lens, skin imperfections, candid expressions, film grain) to avoid the AI look.

**Realism pass (recommended):** After generating portraits, run them through Nano Banana Pro Edit Ultra for enhanced realism:
```python
# In Python — process all portraits through nano-banana-pro realism pass
for inf in roster["influencers"]:
    img_url = upload_image(inf["image"])
    generate_image_atlas(atlas_key, "google/nano-banana-pro/edit-ultra",
        "Make this portrait look like a real candid photograph. Add natural skin texture "
        "with visible pores, subtle under-eye circles, flyaway hairs, slightly uneven skin tone. "
        "Keep the same person, pose, clothing, background. Not retouched.",
        inf["image"], images=[img_url],
        extra_params={"resolution": "4k", "output_format": "jpeg"})
```
Back up originals to `originals_backup/` before overwriting.

**Step 2: Assign and replace**
```bash
python3 ~/.claude/skills/video-gen/scripts/replace_person.py \
  --roster "<project-dir>/influencers/roster.json" \
  --scene "<parent-dir-with-analysis-folders>" \
  --seed 42
```
This randomly assigns a different influencer to each `analysis_*/` scene, saves `influencer_frame.jpg` in each directory, and writes `influencer_assignments.json` tracking who was assigned where. Prefers `text_removed_frame.jpg` as scene input when available.

Available personas: Marcus Chen, Aisha Thompson, Jake Rivera, Priya Sharma, Tyler Brooks, Maya Okafor, Kai Nakamura, Sofia Perez, Devin Washington, Emma Larsson.

**After replacement, `influencer_frame.jpg` becomes the conditioning image** for all subsequent video generation steps (replacing `first_frame.jpg`).

**CRITICAL — Prompt Identity Rule:** After person replacement, you MUST rewrite ALL prompts to describe the INFLUENCER's appearance (hair color, build, clothing as shown in the replaced frame), NOT the original creator's appearance. Failure to do this causes identity drift — WAN follows the text prompt, and if the prompt describes "long brown hair" but the conditioning image shows "short blonde hair", the model gets confused and produces inconsistent results between segments.

**Important:** The analysis (Steps 2-3) should still be based on the **original** video and frames. Only the conditioning image and the APPEARANCE DESCRIPTIONS in prompts change. Camera work, scene composition, motion, and background descriptions stay the same.

### Faceless Video Prompts (When Step 5 Is Skipped)

When `face_detected: NO` or `--no-replace` is set, prompts must be written differently:

1. **DO NOT describe a person's face, identity, or full body.** Only describe what's visible (hands, arms, torso from behind, etc.)
2. **Focus on ACTIONS and OBJECTS:** "A pair of hands stirs a cocktail shaker" not "A woman stirs a cocktail shaker"
3. **Describe visible body parts generically:** "tattooed forearm", "hands wearing black gloves", "fingers with silver rings" — match what's in the first frame
4. **Keep the POV consistent:** If the reference is first-person/POV, maintain that perspective in prompts
5. **The conditioning image is the original first frame** (text-removed if applicable) — prompts must match exactly what's in it

**Example faceless prompt:**
```
Static medium shot from above, locked camera. A pair of hands on a black rubber bar mat arrange cocktail-making tools. The right hand grips a silver jigger, the left hand steadies a rocks glass. A bottle of amber liquor, ice bucket, and metal shaker sit within reach. Warm overhead bar lighting, dark wood counter background. Hands only, no face visible.
```

Takes ~45-60 seconds per image at $0.032/image.

## Step 6: User Review

Present the generated prompt(s) and negative prompt to the user for review. Show:
- The conditioning image (`influencer_frame.jpg` if replacement ran, `text_removed_frame.jpg` if text was removed but no replacement, otherwise `first_frame.jpg`)
- Whether this is a faceless video (Step 5 was skipped) or influencer-replaced
- Mode and segment count (e.g., "chained-15s, 3 segments, ~44s output")
- Prompt(s) with word count and character count
- Negative prompt
- Seed value

Ask: "Ready to generate? You can edit any prompt before proceeding."

Wait for user approval before running generation.

## Step 7: Generate Video

**All video generation uses Atlas Cloud exclusively** with the `alibaba/wan-2.6/image-to-video-flash` model. Atlas Cloud is the ONLY provider — no fal.ai generation, no other backends.

### Atlas Cloud API Parameters

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `model` | string | `alibaba/wan-2.6/image-to-video-flash` | Model name (always this) |
| `image` | string | (required) | URL or base64 encoded image |
| `prompt` | string | (required) | Generation prompt |
| `negative_prompt` | string | — | Negative prompt |
| `duration` | integer | `5` | Duration in seconds (5-15) |
| `resolution` | string | `1080p` | `720p` or `1080p` |
| `seed` | integer | `42` | Random seed (-1 for random) |
| `shot_type` | string | `single` | `single` or `multi` camera angles |
| `enable_prompt_expansion` | boolean | `true` | Enable Atlas prompt optimizer |
| `generate_audio` | boolean | `false` | Auto-generate audio for the video |
| `audio` | string | — | Audio URL to guide generation (optional) |

### Single Mode

Use `$WORK_DIR/influencer_frame.jpg` as `--image` if `--reference` was provided, otherwise use `$WORK_DIR/frames/first_frame.jpg`.

```bash
python3 ~/.claude/skills/video-gen/scripts/generate_single.py \
  --image "$WORK_DIR/frames/first_frame.jpg" \
  --prompt "<the-prompt>" \
  --negative "<negative-prompt>" \
  --seed 42 \
  --output "$WORK_DIR/raw_video.mp4" \
  --resolution 1080p \
  --shot-type single
```

Optional flags: `--no-prompt-expansion` (to disable prompt expansion), `--shot-type multi`, `--generate-audio`, `--audio <url>`

### Chained-5s Mode

Save the N prompts (one per 5s segment) to a JSON file, then run:

```bash
python3 ~/.claude/skills/video-gen/scripts/generate_chained.py \
  --image "$WORK_DIR/frames/first_frame.jpg" \
  --prompts-json "$WORK_DIR/prompts.json" \
  --negative "<negative-prompt>" \
  --seed 42 \
  --output "$WORK_DIR/raw_video.mp4" \
  --fade 0.4 \
  --segment-duration 5 \
  --resolution 1080p \
  --stock-footage "$WORK_DIR/stock/stock_clip_01.mp4" "$WORK_DIR/stock/stock_clip_02.mp4"
```

### Chained-15s Mode

Save the N prompts (one per 15s segment) to a JSON file, then run:

```bash
python3 ~/.claude/skills/video-gen/scripts/generate_chained.py \
  --image "$WORK_DIR/frames/first_frame.jpg" \
  --prompts-json "$WORK_DIR/prompts.json" \
  --negative "<negative-prompt>" \
  --seed 42 \
  --output "$WORK_DIR/raw_video.mp4" \
  --fade 0.5 \
  --segment-duration 15 \
  --resolution 1080p \
  --stock-footage "$WORK_DIR/stock/stock_clip_01.mp4"
```

Optional flags for chained modes: `--no-prompt-expansion` (to disable), `--shot-type multi`, `--generate-audio`, `--audio <url>`

**Stock footage integration:** If `stock_manifest.json` from Step 1.5 has `has_stock_footage: true`, pass the `clip_path` values from `stock_clips[]` via `--stock-footage`. These clips are appended with a hard cut after the generated segments. Omit `--stock-footage` if there are no stock clips. Resolution mismatches are automatically normalized by `generate_chained.py`.

Generation time scales linearly with segment count:
- Single 15s: ~3-4 minutes
- 3x5s chained: ~5-6 minutes
- 9x5s chained (45s): ~18-25 minutes
- 3x15s chained (45s): ~10-12 minutes

Each segment takes ~2-3 min for 5s and ~3-4 min for 15s, plus upload/download overhead.

## Step 8: Text Overlays (Optional)

If the user specified `--overlay` or requests text overlays, use **Kimi's text overlay strategy** from Step 2 as the starting point. Kimi analyzed the video for viral text placement (excluding usernames/platform watermarks).

1. Present Kimi's overlay suggestions to the user, then ask for their overlay configuration:
   - Text content (supports `\n` for multi-line)
   - Position: center_top, center_bottom, bottom_left, bottom_right, top_left, top_right
   - Font size (default: 52 for main text, 38 for handles)
   - Timing: start and end time in seconds (set "end" to the total video duration)

2. Build a config JSON and run:

```bash
python3 ~/.claude/skills/video-gen/scripts/add_overlays.py \
  --input "$WORK_DIR/raw_video.mp4" \
  --output "$WORK_DIR/final_video.mp4" \
  --config "$WORK_DIR/overlay_config.json"
```

Example config (for a 45s video):
```json
{
  "overlays": [
    {"text": "POV: Doing stuff", "font_size": 52, "position": "center_top", "start": 0, "end": 45},
    {"text": "@handle", "font_size": 38, "position": "bottom_left", "start": 0, "end": 45}
  ]
}
```

## Step 9: Output Summary

After generation completes, present:

1. **Preview frames:** Read and show the preview images from `$WORK_DIR/previews/`
2. **File listing:** List all files in `$WORK_DIR/` with sizes
3. **Final video path:** The absolute path to the final video
4. **Generation details:** mode, segment count, seed, resolution, duration, file size

```
Output directory: ./video-gen-YYYYMMDD-HHMMSS/
  kimi_analysis.md         — Kimi K2.5 video analysis (full text)
  kimi_analysis.json       — Kimi analysis with metadata
  frames/                  — 7 analysis frames + first_frame.jpg
  frame_manifest.json      — Frame extraction manifest
  stock/                   — Stock footage detection output
    stock_manifest.json    — Stock detection results (creator_end, clips)
    stock_clip_01.mp4      — Extracted stock clips (if detected)
    stock_frame_01.jpg     — Representative frames for stock clips
  influencer_frame.jpg     — Influencer-replaced first frame (auto or explicit)
  segment_1.mp4            — Individual segments (chained modes)
  segment_2.mp4
  ...
  raw_video.mp4            — Stitched video + stock footage (X.X MB, ~Ns)
  final_video.mp4          — With overlays (if requested)
  previews/                — Preview frames
  prompts.json             — Prompts used (chained modes)
```

## Reference Documents

For detailed prompt engineering guidance, read:
- `~/.claude/skills/video-gen/references/wan26-guide.md` — Comprehensive WAN 2.6 guide
- `~/.claude/skills/video-gen/references/prompt-templates.md` — Copy-paste templates by scene type

## Troubleshooting

| Issue | Solution |
|-------|----------|
| `ffmpeg not found` | Install with `brew install ffmpeg` (macOS) or `apt install ffmpeg` (Linux) |
| `Pillow not found` | Install with `pip install Pillow` |
| `requests not found` | Install with `pip install requests` |
| Generation timeout | Atlas Cloud may be under load — retry after a few minutes |
| Poor quality output | Check that prompt follows all rules above — most issues come from sequence-based prompts or missing hand descriptions |
| Drift over many segments | Keep all prompts camera/clothing/scene identical; consider fewer, longer segments (chained-15s) |
| Very long generation time | Prefer chained-15s over chained-5s for fewer segments when possible |
| Kimi API 400/422 error | Script auto-falls back to Anthropic format; check API key is `sk-sp-` prefixed |
| Kimi timeout | Video may be too large; compress with `ffmpeg -i input.mp4 -vf scale=1080:-2 -crf 23 compressed.mp4` |
| `ALIBABA_CODING_API_KEY not found` | Set env var or add `ALIBABA_CODING_API_KEY=sk-sp-xxx` to `.env.local` |
| fal.ai upload failures | Retry logic built-in (2 retries). If persistent, check FAL_KEY and network. Error message shows attempt count. |
| Resolution mismatch (e.g. 1076x1926 vs 1080x1920) | Auto-normalized by `generate_chained.py` before stitching. No manual fix needed. |
| Stock footage not detected | Kimi may classify borderline content differently. Try `--skip-kimi --threshold 15.0` for FFmpeg fallback. Or manually extract with ffmpeg and pass via `--stock-footage`. |
| Kimi stock detection wrong timestamp | Kimi is semantic — if it misclassifies, use `--skip-kimi` with a lower FFmpeg threshold, or manually set the clip boundaries. |
| Person replacement looks too AI | Nano Banana Pro (primary) generally produces more natural results than Seedream. Also try a custom `--prompt` with more specific natural-skin details. Run influencer portraits through a nano-banana-pro realism pass. |
| Person replacement wrong angle | Nano Banana Pro preserves camera angles better than Seedream (e.g., back-to-camera stays back-to-camera). If Seedream rotates the person, the fallback to Nano Banana should fix it. |
| Actions stretched too long in output | Use Kimi's timestamps for pacing. Combine quick actions into one segment. See timing-aware pacing rules in Step 4. |
| No roster found for auto-select | Generate one first: `python3 ~/.claude/skills/video-gen/scripts/generate_influencers.py --output ./influencers --seed 42` |
| Faceless video gets influencer replacement | Check Step 3 face detection result. If `face_detected: NO`, Step 5 should be skipped automatically. Use `--no-replace` to force skip. |
| Faceless prompts describe a person | Rewrite: use "a pair of hands" / "fingers" / "an arm" instead of "she" / "he" / "a person". Match only what's visible in the first frame. |
