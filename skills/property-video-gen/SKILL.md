---
name: property-video-gen
description: Generate property showcase montage videos from real estate listings with text overlays showing key property details
argument-hint: <address or MLS#> [--duration-per-image N] [--text "overlay"] [--aspect-ratio 9:16|16:9] [--style modern|classic|minimal]
allowed-tools: Bash, Read, Write, Edit, Glob, Grep
---

# /property-video-gen — Property Showcase Video Generator

Generate TikTok/Reels-style property showcase montage videos from real estate listings. Automatically finds the listing via Firecrawl search, scrapes property data + all MLS photos, downloads them, stitches a Ken Burns zoom montage video, and adds property info text overlays (address, price, beds/baths/sqft).

## Shared Utilities

Reuses scripts from other skills by path (NOT copied):
- `~/.openclaw/workspace/skills/meal-video-gen/scripts/stitch_montage.py` — `images_to_montage()` function with `--ken-burns` and center-crop fill
- `~/.openclaw/workspace/skills/video-gen/scripts/add_overlays.py` — Text overlay compositing with ffmpeg
- `~/.openclaw/workspace/skills/video-gen/scripts/utils.py` — `find_system_font()`, `get_video_info()`

Scripts specific to property-video-gen:
- `~/.openclaw/workspace/skills/property-video-gen/scripts/scrape_listing.py` — Search + scrape via Firecrawl API, parse Redfin data, download photos via CDN probing
- `~/.openclaw/workspace/skills/property-video-gen/scripts/build_property_overlays.py` — Build overlay config from property data, optional LLM hook

## Arguments

- `<address or MLS#>` — Property address or MLS number (**required**)
- `--duration-per-image N` — Seconds per photo (default: 1.5, slower than meals since viewers study rooms)
- `--text "text"` — Custom overlay text (default: auto-generated from property data)
- `--aspect-ratio` — `9:16` (TikTok/Reels, default) or `16:9` (YouTube)
- `--style` — Overlay style:
  - `modern` (default) — Clean sans-serif, bold price, semi-transparent backgrounds
  - `classic` — Traditional serif look
  - `minimal` — Just price + address, nothing else

## MANDATORY PIPELINE CHECKLIST

**EVERY step must be followed in order. DO NOT skip any step.**

| # | Step | Tool/Script | Output | Required? |
|---|------|------------|--------|-----------|
| 1 | Search + scrape + download | `scrape_listing.py pipeline` | `property_data.json` + photos | YES |
| 2 | Review photos | Show user downloaded photos | User approval | YES |
| 3 | Configure overlays | Claude builds overlay config | `overlay_config.json` | YES |
| 4 | Stitch montage | `stitch_montage.py --images --ken-burns` | `raw_video.mp4` | YES |
| 5 | Add text overlays | `add_overlays.py` | `final_video.mp4` | YES |
| 6 | Output summary | Show preview + details | — | YES |

## Quick Start

Parse the user's arguments, then:

### Validation Checklist

1. **ffmpeg available:** Run `which ffmpeg && which ffprobe` — both must be on PATH
2. **Python deps:** Verify `Pillow` installed: `python3 -c "from PIL import Image"`
3. **Firecrawl API key:** Verify `FIRECRAWL_API_KEY` exists in environment or `.env.local`

If any check fails, tell the user what is missing and how to fix it.

### Create Work Directory

```bash
WORK_DIR="./property-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$WORK_DIR"
```

## Step 1: Search + Scrape + Download Photos

Use the `pipeline` subcommand for end-to-end operation:

```bash
python3 ~/.openclaw/workspace/skills/property-video-gen/scripts/scrape_listing.py pipeline \
  --query "<address or MLS#>" \
  --output-dir "$WORK_DIR"
```

This single command:
1. Searches Firecrawl for the listing (prefers Redfin)
2. Scrapes the listing page for markdown
3. Parses property data (address, price, beds/baths/sqft, MLS#)
4. Auto-detects Redfin CDN region from image URLs
5. Probes CDN for all MLS photos and downloads them
6. Writes `property_data.json` and `listing_raw.md`

### Optional: Provide region code

If auto-detection fails, provide the Redfin region code:

```bash
python3 ~/.openclaw/workspace/skills/property-video-gen/scripts/scrape_listing.py pipeline \
  --query "<address>" \
  --output-dir "$WORK_DIR" \
  --region 10
```

### Manual step-by-step (if pipeline fails)

```bash
# Search only
python3 scrape_listing.py search --query "<address>"

# Scrape a specific URL
python3 scrape_listing.py scrape --url "<redfin_url>" --output "$WORK_DIR/listing_raw.md"

# Parse scraped markdown
python3 scrape_listing.py parse --input "$WORK_DIR/listing_raw.md" --output "$WORK_DIR/property_data.json"

# Download photos by MLS
python3 scrape_listing.py download-photos --mls <MLS#> --region <CODE> --output-dir "$WORK_DIR"
```

### Supplement data from scraped markdown

If the parser missed any fields, manually extract them from `listing_raw.md` and update `property_data.json`:
- Address, Price, Beds/Baths/Sqft, MLS number, Description

## Step 2: Review Photos

Show the user all downloaded photos for review:
- List all photos in `$WORK_DIR/photos/` with their filenames
- Read/display a few key photos for the user to verify quality
- Confirm photo count matches expectations
- Ask user if they want to exclude any photos or reorder

## Step 3: Configure Overlays

Use the `build_property_overlays.py` script:

```bash
# Default: clean data-only overlays (address, price, stats)
python3 ~/.openclaw/workspace/skills/property-video-gen/scripts/build_property_overlays.py \
  --property-data "$WORK_DIR/property_data.json" \
  --output "$WORK_DIR/overlay_config.json" \
  --num-photos <COUNT>

# With LLM-generated creative hook (optional):
python3 ~/.openclaw/workspace/skills/property-video-gen/scripts/build_property_overlays.py \
  --property-data "$WORK_DIR/property_data.json" \
  --output "$WORK_DIR/overlay_config.json" \
  --num-photos <COUNT> \
  --hook

# With custom hook text:
python3 ~/.openclaw/workspace/skills/property-video-gen/scripts/build_property_overlays.py \
  --property-data "$WORK_DIR/property_data.json" \
  --output "$WORK_DIR/overlay_config.json" \
  --num-photos <COUNT> \
  --hook-text "sf dream under 2m"
```

### When to use --hook

Only use `--hook` when the user explicitly asks for a creative/TikTok-style hook. Default is clean data overlays only. The hook is generated by Qwen LLM using the property data for context.

### Overlay Layout

**Default (no hook):**
- Address at center_top — always visible
- Price at center_bottom — always visible
- Stats (beds/baths/sqft) at center — flash for 3 seconds

**With hook:**
- Hook at center_top — always visible
- Address at center — flash for 4 seconds
- Price at center_bottom — always visible
- Stats at center — flash for 3 seconds after address

### Style Variants

- `--style modern` (default) — Bold sizes, clean look
- `--style classic` — Slightly smaller, includes lot size + year built
- `--style minimal` — Just address + price, no stats

### Custom Overlays

If the user provides `--text "custom text"`, pass it as `--hook-text` to the script.

## Step 4: Stitch Montage

Build the property montage from downloaded photos with Ken Burns center-zoom:

```bash
python3 ~/.openclaw/workspace/skills/meal-video-gen/scripts/stitch_montage.py \
  --images $WORK_DIR/photos/photo_00.jpg $WORK_DIR/photos/photo_01.jpg ... \
  --output "$WORK_DIR/raw_video.mp4" \
  --duration 1.5 \
  --fps 30 \
  --resolution "1080x1920" \
  --ken-burns
```

### IMPORTANT: Always use --ken-burns for property videos

The `--ken-burns` flag applies a subtle slow center-zoom to each photo, creating professional-looking camera movement. Without it, photos are static hard cuts.

The montage uses **center-crop fill** by default (no black bars). Images fill the entire frame with edges cropped. Use `--pad` only if you specifically want black bars.

### Important Notes

- Pass ALL photo paths in order (photo_00.jpg, photo_01.jpg, ..., photo_24.jpg)
- Use `--duration 1.5` for property videos (slower than meal videos — viewers want to study rooms)
- For `--aspect-ratio 16:9` use `--resolution "1920x1080"`
- The main/exterior photo (photo_00) should be FIRST

### Duration Control

| Photos | Duration/Image | Total Duration |
|--------|---------------|----------------|
| 10 | 1.5s | ~15s |
| 15 | 1.5s | ~22.5s |
| 20 | 1.5s | ~30s |
| 25 | 1.5s | ~37.5s |
| 25 | 1.0s | ~25s |
| 25 | 2.0s | ~50s |

Adjust `--duration` based on user preference and photo count.

## Step 5: Add Text Overlays

Apply the overlay config to the raw video:

```bash
python3 ~/.openclaw/workspace/skills/video-gen/scripts/add_overlays.py \
  --input "$WORK_DIR/raw_video.mp4" \
  --output "$WORK_DIR/final_video.mp4" \
  --config "$WORK_DIR/overlay_config.json"
```

## Step 6: Output Summary

Present to the user:

1. **Final video path:** Absolute path to `final_video.mp4`
2. **Duration:** Total video length
3. **Resolution:** Output resolution
4. **Photos used:** Count and source
5. **Property summary:** Address, price, beds/baths/sqft
6. **All downloaded photos:** List for user reference

```
Output directory: ./property-YYYYMMDD-HHMMSS/
  photos/                    -- Downloaded MLS photos
    photo_00.jpg             -- Main/exterior photo
    photo_01.jpg             -- Interior photos
    ...
  listing_raw.md             -- Raw scraped markdown
  property_data.json         -- Extracted property data
  overlay_config.json        -- Text overlay config
  raw_video.mp4              -- Montage before overlays
  final_video.mp4            -- Final video with text overlays
```

## Photo Discovery: Redfin CDN Patterns

The `scrape_listing.py` script probes Redfin's CDN to discover ALL MLS photos without needing to render JavaScript. The URL patterns are:

### Big photo (hero/main image)
```
https://ssl.cdn-redfin.com/photo/{region}/bigphoto/{suffix}/{mls}_{version}.jpg
```

### Medium photos (gallery)
```
https://ssl.cdn-redfin.com/photo/{region}/mbphotov3/{suffix}/genMid.{mls}_{index}_{version}.jpg
```

### Variables
- `{region}` — Redfin region code (e.g., 627 for WV, 10 for SF). Auto-detected from scraped image URLs.
- `{suffix}` — Last 3 digits of MLS number (e.g., MLS 282104 -> suffix 104)
- `{mls}` — Full MLS number
- `{version}` — Photo version (typically 0-20+). The script probes to find the latest.
- `{index}` — Photo index for medium photos (1, 2, 3, ... up to 24+)

## Fallback Strategies

If Redfin CDN probing fails:

1. **Extract URLs from markdown** — The scraper captures image URLs embedded in the page
2. **Try Zillow** — Search and scrape Zillow as fallback (different CDN pattern)
3. **Manual photo URLs** — Ask user to provide photo URLs directly

## Troubleshooting

| Issue | Solution |
|-------|----------|
| `ffmpeg not found` | Install with `brew install ffmpeg` (macOS) or `apt install ffmpeg` (Linux) |
| No Redfin listing found | Try Zillow search: `--query "<address> site:zillow.com"` |
| CDN probing finds 0 photos | Check region code — look at image URLs in scraped markdown |
| Wrong region code | Pass `--region <code>` manually, extract from CDN URLs in markdown |
| MLS number not found | Look in scraped markdown for "MLS#", "Listing ID", or similar patterns |
| Photos are low quality | The `genMid` photos are medium-res; for higher res try `bigphoto` pattern for each index |
| Overlays not visible | Check font_size is large enough (44+ for address, 56+ for price) |
| Video too long | Reduce `--duration-per-image` to 1.0s or remove some photos |
| Video too short | Increase `--duration-per-image` to 2.0-2.5s |
| FIRECRAWL_API_KEY missing | Set in environment or add to `.env.local` file |
| Ken Burns slow on many photos | Each image is processed individually; 25 photos at 1.5s takes ~30-60s |
