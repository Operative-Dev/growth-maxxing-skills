---
name: video-to-shorts
description: Turn long videos (podcasts, interviews, lectures, streams) into viral TikTok/Reels-style shorts with auto-selected hot moments, burned-in karaoke captions, smart 9:16 crop, and optional B-roll.
---

# /video-to-shorts — Long-form to Viral Shorts

Ingest any long video, find the most engaging 30–60 second moments using a cheap three-tier pipeline (audio energy → Kimi analysis → transcript LLM scoring), crop to 9:16, burn in karaoke-style captions, optionally overlay Pexels B-roll, and export a pack of shorts ready to post.

## Two Modes: Single-Reel (default) and Multi-Reel

**Single-Reel Mode** (default): Works well for videos < 60 minutes. Creates one 90-300s highlight reel covering the most energetic moments.

**Multi-Reel Mode** (`--multi-reel`): Optimized for 1-3 hour videos. Creates multiple chapter-aware reels for dramatically better coverage.

| Video Duration | Recommended Mode | Coverage |
|---------------|------------------|----------|
| < 30 min | Single-reel (default) | ~100% or best effort |
| 30-60 min | Single-reel (default) | ~5-10% via 300s reel |
| 60-120 min | Multi-reel (`--multi-reel`) | ~5% across 3-4 reels |
| 120-180 min | Multi-reel (`--multi-reel`) | ~5% across 4-6 reels |

## Pipeline Overview

### Single-Reel Pipeline (9 steps)

```
1. download_long.py          — yt-dlp / browser-use (full source)
2. highlight_reel_audio.py   — audio energy peaks → 90-300s highlight reel (TIER 1)
3. scene_boundaries.py       — PySceneDetect on reel (for snap/dedupe)
4. transcribe_whisperx.py    — WhisperX word-level transcript of reel
5. analyze_reel_kimi.py      — Kimi K2.5 on the reel (TIER 2, ~$0.08)
6. score_transcript_llm.py   — Kimi scoring per-segment vs rubric (TIER 3, ~$0.05)
7. select_clips.py           — merge signals → pick top-N clips
8. pexels_broll.py           — (optional) fetch B-roll from Pexels
9. compose_short.py          — trim + smart_crop + burn ASS + B-roll + normalize
```

### Multi-Reel Pipeline (11 steps)

```
1. download_long.py          — yt-dlp (up to 3 hours)
2. detect_chapters.py        — YouTube chapters → audio silence → fixed segments
3. build_multi_reel.py       — Build N reels from chapters (sequential, memory-safe)
4. scene_boundaries.py (×N)  — Per-reel scene detection
5. transcribe_whisperx.py (×N) — Per-reel transcription
6. analyze_reel_kimi.py (×selected) — Kimi on sampled reels (cost control)
7. score_transcript_llm.py (×selected) — LLM scoring on sampled reels
8. select_clips.py           — Global merge + dedupe across all reels
9. pexels_broll.py           — (optional) B-roll
10. compose_short.py (×clips) — Final composition
11. generate_report.py       — Metadata reports
```

## Arguments

### Core Arguments

- `<video_url_or_file>` — YouTube/TikTok/IG/Twitter URL or local file (**required**)
- `--clips N` — Number of shorts to produce (default: 3)
- `--auto-clips` — Let Kimi decide the optimal number of clips
- `--duration SEC` — Target clip duration, 15–90 (default: 45)
- `--output-dir DIR` — Output directory (**required**)
- `--style STYLE` — Caption style: `karaoke_yellow` (default), `karaoke_bold`, `minimal_white`
- `--broll` — Enable Pexels B-roll overlay

### Single-Reel Arguments

- `--reel-duration SEC` — Highlight reel length (default: 300s = 5 min)
- `--max-download-duration SEC` — Max video duration (default: 10800 = 3 hours)

### Multi-Reel Arguments (new)

- `--multi-reel` — Enable multi-reel pipeline for long videos
- `--chapter-method METHOD` — Chapter detection: `auto` (default), `youtube`, `audio`, `fixed`
- `--max-reels N` — Maximum reels to build (default: 6)
- `--kimi-reel-samples N` — Reels to analyze with Kimi (default: 3, cost control)
- `--thorough` — Analyze ALL reels with Kimi (higher cost, ~$0.48)

### Other Arguments

- `--width W` — Output width (default: 1080)
- `--height H` — Output height (default: 1920)
- `--whisper-model MODEL` — Whisper model size (default: base)
- `--whisper-lang LANG` — Force language for transcription
- `--skip-kimi` — Skip tier-2 Kimi analysis
- `--skip-llm` — Skip tier-3 transcript scoring

## Quick Start

### Single-Reel (default)

```bash
python3 ~/.openclaw/workspace/skills/video-to-shorts/scripts/orchestrate.py \
  --input "https://youtube.com/watch?v=..." \
  --output-dir "./shorts-$(date +%Y%m%d-%H%M%S)" \
  --clips 3 \
  --duration 45
```

### Multi-Reel (for long videos)

```bash
python3 ~/.openclaw/workspace/skills/video-to-shorts/scripts/orchestrate.py \
  --input "https://youtube.com/watch?v=..." \
  --output-dir "./shorts-$(date +%Y%m%d-%H%M%S)" \
  --multi-reel \
  --clips 5 \
  --max-reels 6 \
  --kimi-reel-samples 3
```

### Thorough Mode (analyze all reels)

```bash
python3 ~/.openclaw/workspace/skills/video-to-shorts/scripts/orchestrate.py \
  --input "https://youtube.com/watch?v=..." \
  --output-dir "./shorts-long" \
  --multi-reel \
  --thorough \
  --clips 8
```

## Chapter Detection (Multi-Reel)

Three-tier fallback strategy:

1. **YouTube Chapters** (preferred) — Extract from yt-dlp metadata, zero cost
2. **Audio Silence Detection** — Detect gaps > 2s, good for podcasts
3. **Fixed-Time Segments** — 15-minute chunks as fallback

Configuration: `config/chapter_detection.yaml`

## Cost Comparison

### 2-Hour Video

| Mode | Kimi Calls | LLM Calls | Total Cost | Coverage |
|------|------------|-----------|------------|----------|
| Single-reel | 1 (~$0.08) | 1 (~$0.05) | **~$0.13** | 0.8% (90s/2h) |
| Multi-reel (default) | 3 (~$0.24) | 3 (~$0.15) | **~$0.39** | 4% (4 reels) |
| Multi-reel (--thorough) | 6 (~$0.48) | 6 (~$0.30) | **~$0.78** | 5% (6 reels) |

## Three Tiers of Selection

| Tier | Signal | Cost | Purpose |
|------|--------|------|---------|
| 1 | Audio energy (LUFS + VAD + peaks) | ~$0 | Preselect energetic moments |
| 2 | Kimi K2.5 visual/semantic analysis | ~$0.08/reel | Scene understanding |
| 3 | LLM transcript scoring | ~$0.05/reel | Virality rubric |

`select_clips.py` merges signals with weights: audio 0.3, kimi 0.3, llm 0.4

## Output Structure (Multi-Reel)

```
./shorts-YYYYMMDD-HHMMSS/
  source.mp4                       — Original video
  source_meta.json                 — Download metadata
  chapters.json                    — Detected chapters
  reels_manifest.json              — Master index of all reels
  reel_01.mp4, reel_02.mp4, ...    — Highlight reels
  reel_map_01.json, ...            — Reel → source timestamp maps
  candidate_windows_01.json, ...   — Per-reel candidates
  scenes_01.json, ...              — Per-reel scene boundaries
  transcript_01.json, ...          — Per-reel transcripts
  kimi_reel_01.json, ...           — Kimi analysis (sampled reels)
  llm_scores_01.json, ...          — LLM scores (sampled reels)
  clips.json                       — Final clips (global selection)
  report.json, report.md           — Analysis reports
  shorts/
    short_01.mp4, short_02.mp4, ... — Final shorts
```

## Troubleshooting

| Issue | Fix |
|-------|-----|
| `ffmpeg: Unknown filter 'ass'` | `apt install ffmpeg` (Ubuntu includes libass) |
| `ModuleNotFoundError: whisperx` | `pip install whisperx` |
| Multi-reel memory issues | Reduce `--max-reels`, system builds sequentially |
| No chapters detected | Falls back to 15-min fixed segments |
| Cost too high | Reduce `--kimi-reel-samples` (default: 3) |
| Download timeout | `--max-download-duration 0` for unlimited |

## Config Files

- `config/chapter_detection.yaml` — Chapter detection settings
- `config/multi_reel.yaml` — Multi-reel pipeline settings
- `config/scoring_rubric.md` — Virality scoring dimensions

## Non-Goals

- Multi-speaker diarization
- Auto face-swap / avatars
- Live stream ingest
- Custom B-roll generation
- Non-English caption translation (pass `--whisper-lang` to try)