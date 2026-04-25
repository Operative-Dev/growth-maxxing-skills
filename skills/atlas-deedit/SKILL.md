---
name: atlas-deedit
description: De-edit videos using Atlas Cloud API and Wan 2.7 video editing models. Extract video components, remove/add elements, and reassemble with AI-powered editing. Features include batch scene processing with checkpoint/resume, cost tracking, audio preservation, scene templates, and visual diff validation.
---

# Atlas De-Edit

## Overview

This skill enables **de-editing** workflows using the Atlas Cloud API with Wan 2.7 video models. De-editing is the process of taking a finished video, breaking it down into editable components, and reconstructing it with modifications — all via AI.

### What You Can Do

| Operation | Description |
|-----------|-------------|
| **Element Removal** | Remove objects, text, watermarks, or unwanted elements from video |
| **Element Addition** | Add new objects, text overlays, or visual elements |
| **Style Transfer** | Transform video into hand-drawn, cinematic, or artistic styles |
| **Scene Modification** | Change time of day, season, colors, or background |
| **Quality Enhancement** | Upscale, stabilize, de-blur, or restore old footage |
| **Structure Cloning** | Extract timing/pacing from viral videos and recreate with new content |

## Quick Start

### Prerequisites

1. **Atlas Cloud API Key** — Set as environment variable:
   ```bash
   export ATLAS_API_KEY="your-api-key-here"
   ```
   Get your key at: https://www.atlascloud.ai/console

2. **Moonshot API Key** (for video analysis) — Set as environment variable:
   ```bash
   export MOONSHOT_API_KEY="your-moonshot-key-here"
   ```
   Get your key at: https://platform.moonshot.cn/

3. **Python Dependencies** — Install required packages:
   ```bash
   pip install requests opencv-python numpy openai
   ```

4. **FFmpeg** — Required for video/audio manipulation:
   ```bash
   # Ubuntu/Debian
   sudo apt-get install ffmpeg
   
   # macOS
   brew install ffmpeg
   ```

## ⚠️ CRITICAL: Audio & Music Handling

**Atlas Cloud Wan 2.7 only edits VIDEO FRAMES — it does NOT process audio.**

If the edit instruction mentions **music, sound effects, or audio replacement**, you MUST handle it as a **post-processing step via ffmpeg AFTER the Atlas de-edit completes.**

### Music Workflow (DO NOT use AI-generated beeps)

Never generate placeholder music with `sine`/`aevalsrc` — it sounds like beeps. Instead:

**Option A: Download royalty-free music from Pixabay Audio CDN**
```bash
# Pixabay has free, no-attribution-required tracks
curl -sL -o /tmp/music.mp3 "https://cdn.pixabay.com/audio/2022/01/18/audio_d0a13f69d2.mp3"

# Trim to match video duration
ffmpeg -y -i /tmp/music.mp3 -t <VIDEO_DURATION> -c copy /tmp/music_trimmed.mp3

# Replace original audio with the music track
ffmpeg -y -i <deedited_video.mp4> -i /tmp/music_trimmed.mp3 \
  -map 0:v -map 1:a -c:v copy -c:a aac -b:a 128k -shortest \
  <final_output.mp4>
```

**Option B: Use AI music generation tools (e.g., Suno, Udio API)**
If an AI music API is available, generate a proper track and mux it in.

### Audio Replacement Pattern

When the user asks to "remove sound effects and add a song":

1. Run Atlas de-edit to remove visual elements (text, watermarks, etc.)
2. Strip original audio: `-an` flag or `-map 0:v` only
3. Download/generate proper music (Pixabay CDN preferred for speed)
4. Mux new audio with the edited video via ffmpeg

```bash
# Full pipeline: de-edit + audio swap
python scripts/deedit_video.py -i "<video_url>" -p "Remove text overlays" -o /tmp/clean.mp4

# Download upbeat royalty-free track
curl -sL -o /tmp/music.mp3 "https://cdn.pixabay.com/audio/2022/01/18/audio_d0a13f69d2.mp3"

# Trim and mux
ffmpeg -y -i /tmp/clean.mp4 -i /tmp/music.mp3 \
  -map 0:v -map 1:a -c:v copy -c:a aac -b:a 128k -shortest \
  /tmp/final.mp4
```

**Sources for royalty-free music:**
- Pixabay Audio CDN: `https://cdn.pixabay.com/audio/` (no attribution required)
- Popular track patterns: search Pixabay for "upbeat", "happy", "corporate", "energetic"
   ```

### Basic Usage

```bash
# De-edit a video — remove text and add sunset sky
python scripts/deedit_video.py \
  --input-video "https://example.com/video.mp4" \
  --instruction "Remove all text overlays. Change the sky to a dramatic sunset with orange and purple clouds." \
  --output "edited_video.mp4"
```

## Workflow

### Step 1: Upload Source Video

Videos must be uploaded to Atlas Cloud first (the API requires a URL). Use the upload helper:

```bash
python scripts/upload_media.py --file "local_video.mp4"
# Returns: https://storage.atlascloud.ai/uploads/...
```

### Step 2: Define Edit Instructions

Wan 2.7 understands natural language editing commands:

| Goal | Instruction Example |
|------|---------------------|
| Remove text | `"Remove all captions and text overlays from the video"` |
| Remove objects | `"Remove the red car in the background"` |
| Add elements | `"Add a product badge in the top right corner saying 'New'"` |
| Style change | `"Transform this into a hand-drawn anime style"` |
| Scene edit | `"Change the setting from day to golden hour sunset"` |
| Quality fix | `"Stabilize the shaky camera movement"` |

### Step 3: Execute De-Edit

```bash
python scripts/deedit_video.py \
  --input-video "https://storage.atlascloud.ai/uploads/..." \
  --instruction "Remove the watermark and text. Make the background blurrier." \
  --duration 10 \
  --resolution 1080 \
  --output "result.mp4"
```

### Step 4: Poll for Result

Video editing is async. The script handles polling automatically and downloads the result when complete.

## Advanced Features

### Batch Scene Processing

For videos with multiple scenes requiring different edits, use batch processing:

```bash
# Interactive mode with scene preview and confirmation
python scripts/batch_process_scenes.py \
  -v "input.mp4" \
  -o "output.mp4" \
  -i "Remove text overlays" \
  -i "Change background to sunset beach" \
  -i "Apply cinematic color grading"
```

**Features:**
- **Auto scene detection** using histogram analysis
- **Per-scene instructions** — different edits for different parts
- **Parallel processing** — all scenes submitted together
- **Automatic retry** — failed scenes retry up to N times (default: 2)
- **Scene preview** — view representative frames before processing
- **Interactive confirmation** — approve before spending credits
- **Automatic reassembly** — stitches edited scenes back together

**Skip preview for automation:**
```bash
python scripts/batch_process_scenes.py \
  -v "input.mp4" -o "output.mp4" \
  -i "Remove watermark" --no-preview
```

**More retries for unreliable networks:**
```bash
python scripts/batch_process_scenes.py \
  -v "input.mp4" -o "output.mp4" \
  -i "Edit this scene" --max-retries 5
```

### Checkpoint / Resume

Long batch operations can be resumed if interrupted:

```bash
# Enable checkpoint (auto-saves after each scene)
python scripts/batch_process_scenes.py \
  -v "long_video.mp4" -o "output.mp4" \
  -i "Edit 1" -i "Edit 2" -i "Edit 3" \
  --checkpoint progress.json

# Resume from checkpoint
python scripts/batch_process_scenes.py \
  -v "long_video.mp4" -o "output.mp4" \
  --resume

# Or specify checkpoint file
python scripts/batch_process_scenes.py \
  -v "long_video.mp4" -o "output.mp4" \
  --checkpoint progress.json --resume
```

**What gets saved:**
- Completed scenes (won't reprocess)
- Failed scenes (will retry on resume)
- Cost tracking
- Scene boundaries
- Instructions

### Cost Tracking & Budget Guard

Set a budget limit to prevent overspending:

```bash
# Set $10 budget limit (will prompt if exceeded)
python scripts/batch_process_scenes.py \
  -v "input.mp4" -o "output.mp4" \
  -i "Remove watermark" -i "Apply style" \
  --max-cost 10.00

# Skip confirmation (fail immediately if over budget)
python scripts/batch_process_scenes.py \
  -v "input.mp4" -o "output.mp4" \
  --max-cost 5.00 --no-preview
```

**Cost report at end:**
```
================================================================
💰 SESSION COST REPORT
================================================================
Session started: 2026-01-15T10:30:00
Operations: 12

Total cost: $8.40
By operation type:
  scene_edit: $8.40

Budget: $10.00
Used: 84.0% ($8.40)
Remaining: $1.60
================================================================
```

### Audio Preservation

Keep original audio through the editing process:

```bash
# Extract, split, and reattach audio after scene edits
python scripts/batch_process_scenes.py \
  -v "input.mp4" -o "output.mp4" \
  -i "Remove background" -i "Add CTA" \
  --preserve-audio
```

**What it does:**
1. Extracts full audio track
2. Splits audio into scene-aligned segments
3. Processes video scenes (visual only)
4. Merges each edited scene with its audio segment
5. Concatenates final video with continuous audio

### Scene Templates

Use pre-built instruction sets for common UGC patterns:

```bash
# List available templates
python scripts/scene_templates.py list

# Use a template
python scripts/batch_process_scenes.py \
  -v "input.mp4" -o "output.mp4" \
  --template ugc-product-ad
```

**Built-in Templates:**

| Template | Use Case | Instructions |
|----------|----------|--------------|
| `ugc-product-ad` | Product showcase | Remove watermarks, add glow, clean background |
| `testimonial-clean` | Testimonial videos | Remove background noise, enhance face lighting |
| `before-after` | Transformation reveal | Label segments, consistent grading |
| `unboxing` | Unboxing content | Clean backdrop, product shadows, enhance colors |
| `tutorial-clean` | Tutorial/Demo | Remove UI popups, highlight cursor |
| `viral-clone` | Clone viral format | Remove branding, catalog elements |
| `cinematic-b-roll` | Cinematic footage | Color grade, film grain, stabilize |
| `podcast-clip` | Podcast excerpts | Waveform viz, speaker highlight |
| `reaction-video` | Reaction format | Ensure visibility, add borders |
| `asmr-clean` | ASMR content | Remove distractions, enhance close-ups |

**Custom templates JSON format:**
```json
{
  "my-template": {
    "name": "My Custom Template",
    "description": "What this template does",
    "instructions": [
      "First scene edit instruction",
      "Second scene edit instruction",
      "Third scene edit instruction"
    ],
    "final_scene_instruction": "Optional: applied to last scene only",
    "aspect_ratio": "9:16",
    "resolution": 1080
  }
}
```

```bash
# Use custom templates
python scripts/batch_process_scenes.py \
  -v "input.mp4" -o "output.mp4" \
  --template my-template \
  --template-file custom_templates.json
```

### Scene Boundary Editor

Review and adjust auto-detected scene boundaries before processing:

```bash
# Interactive editor
python scripts/scene_boundary_editor.py "input.mp4"

# Auto-detect only (no interactive edit)
python scripts/scene_boundary_editor.py "input.mp4" --auto

# Load and edit existing boundaries
python scripts/scene_boundary_editor.py "input.mp4" --load boundaries.json

# Adjust detection sensitivity
python scripts/scene_boundary_editor.py "input.mp4" --threshold 50
```

**Editor controls:**
- `[n]` Next boundary
- `[p]` Previous boundary
- `[j]` Jump to specific frame
- `[a]` Add new boundary
- `[d]` Delete current boundary
- `[←/→]` Nudge boundary ±1 frame
- `[s]` Save and quit
- `[q]` Quit without saving

**Use edited boundaries in batch processing:**
```bash
# First, edit and save boundaries
python scripts/scene_boundary_editor.py "input.mp4" -o scene_cuts.json

# Then use in batch processing
python scripts/batch_process_scenes.py \
  -v "input.mp4" -o "output.mp4" \
  --boundaries-file scene_cuts.json \
  -i "Edit 1" -i "Edit 2"
```

### AI Video Analysis (Kimi 2.5)

Use Kimi 2.5 vision to analyze video before editing. Generates intelligent editing recommendations:

```bash
# Standard analysis (8 frames)
python scripts/video_analyzer.py "input.mp4" -o analysis.json

# Quick scan for rapid assessment
python scripts/video_analyzer.py "input.mp4" --depth quick --frames 4

# Deep analysis for complex videos
python scripts/video_analyzer.py "input.mp4" --depth deep --frames 12

# Generate batch config automatically
python scripts/video_analyzer.py "input.mp4" -o analysis.json --generate-config
```

**What Kimi analyzes:**
- 🎯 **Video type detection** (product ad, testimonial, tutorial, unboxing, etc.)
- 👁️ **Element detection** (watermarks, text overlays, objects, people, branding)
- 🎬 **Scene breakdown** with semantic content analysis
- 🏷️ **Template recommendation** (which preset fits best)
- 🎨 **Style analysis** (current style + suggested transformations)
- ⚠️ **Quality issues** (shaky, blurry, poor lighting)
- ✏️ **Edit recommendations** prioritized by importance
- 💰 **Complexity estimate** for cost prediction

**Example workflow:**
```bash
# 1. Analyze video
python scripts/video_analyzer.py "viral_video.mp4" \
  -o analysis.json \
  --generate-config

# 2. Review analysis
cat analysis.json | jq '.edit_recommendations'

# 3. Process with recommended settings
python scripts/batch_process_scenes.py \
  -v "viral_video.mp4" \
  -o "edited.mp4" \
  --instructions-file analysis_config.json \
  --template $(cat analysis.json | jq -r '.suggested_template')
```

**Analysis output structure:**
```json
{
  "video_type": "product_ad",
  "content_summary": "Person demonstrating skincare product",
  "detected_elements": {
    "watermarks": ["TikTok username overlay"],
    "text_overlays": ["'SALE' at 0:05"],
    "objects": ["product bottle", "hands"],
    "branding": ["original brand logo bottom left"]
  },
  "scene_breakdown": [
    {
      "scene_number": 1,
      "timestamp_start": "0:00",
      "timestamp_end": "0:03",
      "content_type": "intro",
      "edit_priority": "medium",
      "suggested_edits": ["Remove TikTok watermark"]
    }
  ],
  "suggested_template": "ugc-product-ad",
  "edit_recommendations": [
    {
      "priority": 1,
      "scene": "Scene 1 (0:00-0:03)",
      "instruction": "Remove TikTok username watermark from top corner",
      "reasoning": "Distracts from product focus"
    }
  ]
}
```

### Frame Extraction + Batch Processing

For fine-grained control, extract frames, process individually, then reassemble:

```bash
# Step 1: Extract frames
python scripts/extract_frames.py \
  --video "input.mp4" \
  --output-dir "frames/" \
  --fps 24

# Step 2: Process specific frames (using Atlas Image API or local editing)
# ... modify frames as needed ...

# Step 3: Reassemble
python scripts/reassemble_video.py \
  --frames-dir "frames/" \
  --audio "original_audio.aac" \
  --output "final.mp4"
```

## API Reference

See [references/atlas_api.md](references/atlas_api.md) for complete endpoint documentation, request/response schemas, and error handling.

## Pricing

Atlas Cloud Wan 2.7 pricing (as of 2026):
- **Video Edit**: $0.10/second
- **720p output**: 16 credits/second
- **1080p output**: 24 credits/second
- Duration: 2-10 seconds per edit operation

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Video too long | Split into segments; max 10s per edit |
| High resolution fails | Use 720p or lower; 1080p+ requires more credits |
| Upload fails | Check file size (max 100MB for direct upload) |
| Edit doesn't apply | Be more specific in instructions; reference frames help |
| Async timeout | Default poll is 5 minutes; increase with `--timeout` |
| Scene edit fails | Automatic retry (2x default) will re-submit |
| Too many scenes detected | Increase `--scene-threshold` (e.g., 50 instead of 30) |
| Too few scenes detected | Decrease `--scene-threshold` (e.g., 20 instead of 30) |
| Checkpoint resume fails | Check checkpoint file is valid JSON |
| Budget exceeded error | Reduce scene count or increase `--max-cost` |
| Audio sync issues | Use `--preserve-audio` instead of manual reassembly |

## Resources

### scripts/

- `deedit_video.py` — Main de-edit workflow using Wan 2.7 video-edit
- `upload_media.py` — Upload local files to Atlas Cloud storage
- `extract_frames.py` — Extract frames from video for frame-level processing
- `reassemble_video.py` — Reassemble frames back into video
- `batch_process_scenes.py` — Batch process video scenes with individual edits
- `checkpoint_manager.py` — Checkpoint/resume functionality
- `cost_tracker.py` — Cost tracking and budget guard
- `audio_manager.py` — Audio extraction, splitting, and reattachment
- `scene_templates.py` — Pre-built instruction templates
- `scene_boundary_editor.py` — Interactive scene boundary editor
- `video_analyzer.py` — AI video analysis using Kimi 2.5

### references/

- `atlas_api.md` — Complete Atlas Cloud API documentation
- `moonshot_api.md` — Moonshot/Kimi 2.5 API documentation
