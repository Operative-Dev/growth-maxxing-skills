# De-Edit API - Video De-Editing

Remove text overlays, watermarks, objects, and other elements from videos using AI-powered video editing.

## When to Use

- When you need to remove text overlays or captions from videos
- When you need to remove watermarks or logos
- When you need to remove unwanted objects or people
- When you need to swap audio tracks
- When you need cinematic color grading or quality enhancement

## When NOT to Use

- For simple video cloning → Use `video-api` skill
- For short-form clip extraction → Use `shorts-pipeline` skill
- For video analysis → Use `video-analysis` skill

## Base URL

`http://localhost:8000` (local) / `http://88.198.39.45` (production)

## Authentication

```bash
Authorization: Bearer $VIDEO_API_KEY
# OR
X-API-Key: $VIDEO_API_KEY
```

## Endpoints

### POST /api/v1/deedit
Submit a video de-edit job.

**Request:**
```json
{
  "video_url": "https://tiktok.com/...",
  "options": [
    "remove_text_overlays",
    "remove_watermarks",
    "remove_background",
    "remove_objects_people",
    "swap_audio",
    "cinematic_grade",
    "enhance_quality"
  ],
  "music_style": "upbeat",
  "webhook_url": "https://example.com/webhook"
}
```

**Parameters:**
- `video_url` (required): URL of video to de-edit
- `options` (required): Array of edit operations (at least one)
- `music_style`: `"upbeat"`, `"calm"`, `"energetic"`, `"corporate"` (only used with `swap_audio`)
- `webhook_url`: Completion callback

**De-Edit Options:**

| Option | Description | Atlas Instruction |
|--------|-------------|-------------------|
| `remove_text_overlays` | Remove all text overlays, captions, subtitles | "Remove all text overlays, captions, and subtitles from the video" |
| `remove_watermarks` | Remove watermarks, logos, branding marks | "Remove all watermarks, logos, and branding marks from the video" |
| `remove_background` | Make background transparent or neutral | "Remove the background and make it transparent or replace with a clean neutral background" |
| `remove_objects_people` | Remove unwanted objects/people | "Remove unwanted objects and people from the video while preserving the main subject" |
| `swap_audio` | Replace audio with generated music | Handled via ffmpeg post-processing |
| `cinematic_grade` | Apply cinematic color grading | "Apply cinematic color grading with enhanced contrast and film-like quality" |
| `enhance_quality` | Upscale, stabilize, denoise | "Enhance video quality with upscaling, stabilization, and noise reduction" |

**Response (202 Accepted):**
```json
{
  "job_id": "uuid-string",
  "status": "queued"
}
```

### GET /api/v1/jobs/{job_id}
Poll for job status (same as video-api).

**Response:**
```json
{
  "job_id": "uuid",
  "status": "completed",
  "job_type": "deedit",
  "step": "audio_swap",
  "step_number": 5,
  "total_steps": 6,
  "progress_pct": 85,
  "download_url": "https://supabase.com/...",
  "result": "/path/to/deedited.mp4"
}
```

### GET /api/v1/jobs/{job_id}/video
Download the de-edited video.

**Response:** MP4 video file

## Common Patterns

### Pattern 1: Remove Text and Watermarks

```bash
# Submit de-edit job
curl -X POST http://localhost:8000/api/v1/deedit \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "video_url": "https://tiktok.com/...",
    "options": ["remove_text_overlays", "remove_watermarks"]
  }'

# Poll for completion
while true; do
  STATUS=$(curl -s -H "Authorization: Bearer $VIDEO_API_KEY" \
    http://localhost:8000/api/v1/jobs/$JOB_ID | jq -r '.status')
  [ "$STATUS" = "completed" ] && break
  sleep 10
done

# Download result
curl -H "Authorization: Bearer $VIDEO_API_KEY" \
  http://localhost:8000/api/v1/jobs/$JOB_ID/video \
  -o deedited.mp4
```

### Pattern 2: Swap Audio with Music

```bash
curl -X POST http://localhost:8000/api/v1/deedit \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "video_url": "https://tiktok.com/...",
    "options": ["swap_audio"],
    "music_style": "energetic"
  }'
```

### Pattern 3: Full Enhancement

```bash
curl -X POST http://localhost:8000/api/v1/deedit \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "video_url": "https://tiktok.com/...",
    "options": [
      "remove_text_overlays",
      "remove_watermarks",
      "cinematic_grade",
      "enhance_quality"
    ]
  }'
```

## Pipeline Flow

```
1. Download source video
2. Upload to Atlas Cloud
3. Apply Atlas Wan 2.7 video-edit (text/object removal)
4. Download result
5. Apply audio swap via ffmpeg (if requested)
6. Upload to Supabase Storage
7. Mark complete
```

## Job Timeout

- **Timeout:** 60 minutes (3600 seconds)
- **Typical Duration:** 5-20 minutes depending on video length and options

## API Features (inherited from video-api)

### Rate Limiting
De-edit is a **heavy tier** endpoint — 60 requests/minute per API key.
- Check `X-RateLimit-Remaining` header before bulk submissions
- On 429, read `Retry-After` header and wait

### Request IDs
Every response includes `X-Request-Id` header (8 chars). Include your own for traceability.

### Error Format
All errors return structured envelopes:
```json
{ "error": { "code": "BAD_REQUEST", "message": "At least one edit option must be selected", "retryable": false, "request_id": "abc12345" } }
```

## Error Handling

### Common Errors

| Status | Error | Cause |
|--------|-------|-------|
| 400 | `BAD_REQUEST` | No options selected |
| 400 | `URL_REJECTED` | URL not in allowlist |
| 404 | `JOB_NOT_FOUND` | Job doesn't exist |
| 409 | `JOB_STILL_RUNNING` | Download attempted before complete |
| 410 | `RESULT_MISSING` | Output file not found |
| 429 | `RATE_LIMITED` | Heavy tier limit exceeded (60/min) |
| 500 | `INTERNAL_ERROR` | Atlas processing failed |

## Related Skills

- [[video-api]] - For video cloning
- [[video-analysis]] - For analyzing videos before de-editing
- [[render-api]] - For adding overlays after de-editing
