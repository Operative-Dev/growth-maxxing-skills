# Shorts Pipeline - Short-Form Video Extraction

Extract short-form vertical clips from long-form videos using AI-powered scene detection and scoring.

## When to Use

- When the user wants to create TikTok/Reels/Shorts from long videos
- When you need to extract multiple clips from a single source video
- When you want AI-selected "best moments" with virality scoring
- When you need fast (lower cost) or premium (higher quality) clipping

## When NOT to Use

- For single video cloning/remaking → Use `video-api` skill
- For video analysis → Use `video-analysis` skill
- For de-editing → Use `deedit-api` skill

## Base URL

`http://localhost:8000` (local) / `http://88.198.39.45` (production)

## Authentication

```bash
Authorization: Bearer $VIDEO_API_KEY
# OR
X-API-Key: $VIDEO_API_KEY
```

## Endpoints

### Shorts Pipeline

#### POST /api/v1/shorts
Submit a video-to-shorts extraction job.

**Request:**
```json
{
  "video_url": "https://youtube.com/...",
  "num_shorts": 5,
  "target_duration_s": 30,
  "aspect_ratio": "9:16",
  "caption_style": "karaoke",
  "brand_id": "optional-brand-id",
  "client_slug": "optional-client-slug",
  "webhook_url": "https://example.com/webhook"
}
```

**Response (202 Accepted):**
```json
{
  "job_id": "uuid-string",
  "status": "queued"
}
```

**Parameters:**
- `video_url` (required): Source video URL
- `num_shorts` (default 5): Number of clips to extract
- `target_duration_s` (default 30): Target duration per clip
- `aspect_ratio` (default "9:16"): Output aspect ratio
- `caption_style`: `"karaoke"`, `"static"`, `"none"`
- `brand_id`: Use stored brand profile
- `client_slug`: Lookup brand from Supabase
- `webhook_url`: Completion callback

#### GET /api/v1/jobs/{job_id}/shorts
Get shorts manifest (list of all generated shorts).

**Response:**
```json
{
  "job_id": "uuid",
  "count": 5,
  "shorts": [
    {
      "index": 1,
      "url": "/api/v1/jobs/{id}/shorts/1",
      "duration_s": 28.5,
      "file_size_mb": 12.3
    }
  ],
  "zip_url": "/api/v1/jobs/{id}/shorts.zip"
}
```

#### GET /api/v1/jobs/{job_id}/shorts/{n}
Download a single short (1-indexed).

**Response:** MP4 video file

#### GET /api/v1/jobs/{job_id}/shorts.zip
Download all shorts as ZIP archive.

**Response:** ZIP file with manifest.json + all MP4s

#### GET /api/v1/jobs/{job_id}/candidates
Get scored candidate moments (requires job completed with candidates).

**Response:**
```json
{
  "job_id": "uuid",
  "total": 25,
  "selected_count": 5,
  "weights": {"audio_score": 0.3, "kimi_boost": 0.2, "llm_virality": 0.5},
  "target_duration": 30,
  "brand_aware": true,
  "candidates": [
    {
      "reel_start": 120.5,
      "reel_end": 150.2,
      "source_start": 120.5,
      "source_end": 150.2,
      "duration": 29.7,
      "merged_score": 0.92,
      "audio_score": 0.88,
      "kimi_boost": 0.15,
      "llm_virality": 0.85,
      "llm_scored": true,
      "llm_breakdown": {
        "hook_strength": 9,
        "retention_potential": 8,
        "shareability": 7,
        "trending_elements": ["fast_pacing", "text_overlay"]
      },
      "text_preview": "transcript snippet...",
      "selected": true,
      "selected_index": 1
    }
  ]
}
```

### Auto-Clip Pipeline

Auto-detects single-reel vs multi-reel videos and applies appropriate strategy.

#### POST /api/v1/auto-clip
Submit auto-clip job.

**Request:** Same as `/api/v1/shorts`

**Response (202):**
```json
{
  "job_id": "uuid",
  "status": "queued"
}
```

#### GET /api/v1/jobs/{job_id}/autoclips
Get autoclips manifest.

**Response:** Same structure as shorts manifest

#### GET /api/v1/jobs/{job_id}/autoclips/{n}
Download single autoclip.

#### GET /api/v1/jobs/{job_id}/autoclips.zip
Download all autoclips as ZIP.

### Clips Pipeline (Fast vs Premium)

Quality selection for clipping with automatic routing.

#### POST /api/v1/clips
Submit clip job with quality selection.

**Request:**
```json
{
  "video_url": "https://youtube.com/...",
  "quality": "fast",
  "num_shorts": 5,
  "target_duration_s": 30,
  "aspect_ratio": "9:16",
  "caption_style": "karaoke",
  "brand_id": "optional"
}
```

**Parameters:**
- `quality` (required): `"fast"` or `"premium"`
  - `fast`: Uses shorts pipeline (~10-30 min, lower cost)
  - `premium`: Uses clipping harness with review (~20-60 min, higher quality)

**Response (202):**
```json
{
  "job_id": "uuid",
  "status": "queued",
  "quality_selected": "fast"
}
```

#### GET /api/v1/jobs/{job_id}/clips
Get clips manifest.

**Response:**
```json
{
  "job_id": "uuid",
  "count": 5,
  "quality": "premium",
  "clips": [...],
  "zip_url": "/api/v1/jobs/{id}/clips.zip",
  "review_report_url": "/api/v1/jobs/{id}/clips/review-report"
}
```

#### GET /api/v1/jobs/{job_id}/clips/{n}
Download single clip.

#### GET /api/v1/jobs/{job_id}/clips.zip
Download all clips as ZIP.

#### GET /api/v1/jobs/{job_id}/clips/review-report
Get review report (premium only).

**Response:** JSON review report with quality scores and refinement notes.

## Common Patterns

### Pattern 1: Extract Shorts and Download All

```bash
# Submit shorts job
curl -X POST http://localhost:8000/api/v1/shorts \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "video_url": "https://youtube.com/watch?v=...",
    "num_shorts": 5,
    "target_duration_s": 30
  }'

# Poll until complete
while true; do
  STATUS=$(curl -s -H "Authorization: Bearer $VIDEO_API_KEY" \
    http://localhost:8000/api/v1/jobs/$JOB_ID | jq -r '.status')
  [ "$STATUS" = "completed" ] && break
  sleep 10
done

# Download ZIP with all shorts
curl -H "Authorization: Bearer $VIDEO_API_KEY" \
  http://localhost:8000/api/v1/jobs/$JOB_ID/shorts.zip \
  -o shorts.zip
```

### Pattern 2: Get Individual Shorts

```bash
# Get manifest
curl -H "Authorization: Bearer $VIDEO_API_KEY" \
  http://localhost:8000/api/v1/jobs/$JOB_ID/shorts

# Download specific shorts
for i in 1 2 3 4 5; do
  curl -H "Authorization: Bearer $VIDEO_API_KEY" \
    http://localhost:8000/api/v1/jobs/$JOB_ID/shorts/$i \
    -o short_$i.mp4
done
```

### Pattern 3: Premium Clips with Review

```bash
# Submit premium clips
curl -X POST http://localhost:8000/api/v1/clips \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "video_url": "...",
    "quality": "premium",
    "num_shorts": 3
  }'

# After completion, get review report
curl -H "Authorization: Bearer $VIDEO_API_KEY" \
  http://localhost:8000/api/v1/jobs/$JOB_ID/clips/review-report \
  | jq .
```

### Pattern 4: Analyze Candidates

```bash
# Get scored candidates (shows why each clip was selected)
curl -H "Authorization: Bearer $VIDEO_API_KEY" \
  http://localhost:8000/api/v1/jobs/$JOB_ID/candidates \
  | jq '.candidates | sort_by(.merged_score) | reverse'
```

## Job Timeouts

| Pipeline | Timeout | Typical Duration |
|----------|---------|------------------|
| shorts | ~3 hours | 10-30 min |
| autoclip | ~4 hours | 15-45 min |
| clips (fast) | ~3 hours | 10-30 min |
| clips (premium) | ~4 hours | 20-60 min |

## API Features (inherited from video-api)

### Rate Limiting
All shorts/clips endpoints are **heavy tier** — 60 requests/minute per API key.
- Check `X-RateLimit-Remaining` header before bulk submissions
- On 429, read `Retry-After` header and wait
- Heavy tier resets every 60 seconds (sliding window in Redis)

### Request IDs
Every response includes `X-Request-Id` header (8 chars). Include your own `X-Request-Id` header for traceability.

### Pagination
`GET /api/v1/jobs` returns a `pagination` field:
```json
{
  "pagination": { "total": 100, "limit": 50, "offset": 0, "has_more": true }
}
```
Use `offset` + `limit` to page through results.

### Error Format
All errors return structured envelopes:
```json
{ "error": { "code": "RATE_LIMITED", "message": "...", "retryable": true, "request_id": "abc12345" } }
```

## Error Handling

### Common Errors

| Status | Error | Cause |
|--------|-------|-------|
| 409 | `job_still_running` | Results not ready yet |
| 410 | `candidates_unavailable` | Job created before candidate scoring feature |
| 422 | `wrong_job_type` | Using shorts endpoint on non-shorts job |
| 400 | `bad_request` | Invalid quality parameter |
| 429 | `rate_limited` | Heavy tier limit exceeded (60/min) — retry after `Retry-After` seconds |

### Job Status Polling

```bash
# Check job status - note job_type in response
curl -H "Authorization: Bearer $VIDEO_API_KEY" \
  http://localhost:8000/api/v1/jobs/$JOB_ID

# For shorts/autoclip jobs, status includes:
# {
#   "job_type": "shorts" | "autoclip" | "clips",
#   "result": {
#     "count": 5,
#     "manifest_url": "/api/v1/jobs/{id}/shorts",
#     "zip_url": "/api/v1/jobs/{id}/shorts.zip"
#   }
# }
```

## Related Skills

- [[video-api]] - For single video cloning
- [[video-analysis]] - For analyzing videos before clipping
- [[brand-api]] - For using brand profiles with clips
- [[render-api]] - For adding overlays to clips