# Render API - Video Overlay Compositing

Add text, image, GIF, and video overlays to videos using FFmpeg-based compositing.

## When to Use

- When you need to add text overlays to videos
- When you need to add logos, watermarks, or branding
- When you need to composite images or GIFs over video
- When you need green screen (chroma key) compositing
- When you need to burn in captions or subtitles

## When NOT to Use

- For AI video generation → Use `video-api` skill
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

### GET /api/v1/render/health
Check render service health.

**Response:**
```json
{
  "service": "render",
  "status": "healthy",
  "ffmpeg": true,
  "ffprobe": true,
  "output_dir": "/tmp/video-api/renders",
  "active_jobs": 2,
  "total_jobs": 45
}
```

### POST /api/v1/render
Submit a render job with overlays.

**Request:**
```json
{
  "video_url": "https://storage.com/video.mp4",
  "video_width": 1080,
  "video_height": 1920,
  "video_duration": 30.5,
  "overlays": [
    {
      "type": "text",
      "text": "Subscribe Now!",
      "x": 540,
      "y": 1800,
      "font_size": 72,
      "color": "#FFFFFF",
      "font_family": "sans-serif",
      "start_time": 0,
      "duration": 5
    },
    {
      "type": "image",
      "url": "https://storage.com/logo.png",
      "x": 50,
      "y": 50,
      "width": 200,
      "height": 100,
      "start_time": 0,
      "end_time": 30
    },
    {
      "type": "gif",
      "url": "https://storage.com/animation.gif",
      "x": 800,
      "y": 1600,
      "width": 200,
      "height": 200,
      "start_time": 5,
      "duration": 10
    },
    {
      "type": "video",
      "url": "https://storage.com/overlay.mp4",
      "x": 0,
      "y": 0,
      "width": 1080,
      "height": 1920,
      "start_time": 10,
      "end_time": 20
    }
  ],
  "webhook_url": "https://example.com/webhook"
}
```

**Overlay Types:**

### Text Overlay
```json
{
  "type": "text",
  "text": "Hello World",
  "x": 100,
  "y": 100,
  "font_size": 48,
  "color": "#FFFFFF",
  "font_family": "sans-serif",
  "start_time": 0,
  "end_time": 10,
  "duration": 10
}
```

### Image Overlay
```json
{
  "type": "image",
  "url": "https://example.com/image.png",
  "x": 50,
  "y": 50,
  "width": 200,
  "height": 200,
  "start_time": 0,
  "end_time": 30
}
```

### GIF Overlay
```json
{
  "type": "gif",
  "url": "https://example.com/animation.gif",
  "x": 100,
  "y": 100,
  "width": 300,
  "height": 300,
  "start_time": 5,
  "duration": 10
}
```

### Video Overlay (with Chroma Key)
```json
{
  "type": "video",
  "url": "https://example.com/green-screen.mp4",
  "x": 0,
  "y": 0,
  "width": 1080,
  "height": 1920,
  "start_time": 0,
  "end_time": 15
}
```

**Notes:**
- Video overlays automatically apply chroma key (green screen removal)
- Coordinates are in pixels relative to video dimensions
- Timing can use `start_time` + `end_time` OR `start_time` + `duration`
- Omit timing for full video duration

**Response (202 Accepted):**
```json
{
  "job_id": "render-uuid",
  "status": "queued",
  "progress_pct": 0,
  "created_at": "2026-04-25T10:00:00Z",
  "completed_at": null,
  "error": null,
  "download_url": null,
  "output_path": null
}
```

### GET /api/v1/render/{job_id}
Check render job status.

**Response:**
```json
{
  "job_id": "render-uuid",
  "status": "completed",
  "progress_pct": 100,
  "created_at": "2026-04-25T10:00:00Z",
  "completed_at": "2026-04-25T10:02:30Z",
  "error": null,
  "download_url": "/api/v1/render/render-uuid/video",
  "output_path": "/tmp/video-api/renders/render-uuid/rendered.mp4"
}
```

**Statuses:** `queued`, `processing`, `completed`, `failed`

### GET /api/v1/render/{job_id}/video
Download the rendered video.

**Response:** MP4 video file

## Common Patterns

### Pattern 1: Add Text Overlay

```bash
# Submit render with text
curl -X POST http://localhost:8000/api/v1/render \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "video_url": "https://storage.com/video.mp4",
    "overlays": [
      {
        "type": "text",
        "text": "Follow for more!",
        "x": 540,
        "y": 1800,
        "font_size": 64,
        "color": "#FFFFFF",
        "start_time": 0,
        "duration": 5
      }
    ]
  }'
```

### Pattern 2: Add Logo Watermark

```bash
curl -X POST http://localhost:8000/api/v1/render \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "video_url": "https://storage.com/video.mp4",
    "overlays": [
      {
        "type": "image",
        "url": "https://storage.com/logo.png",
        "x": 50,
        "y": 50,
        "width": 150,
        "height": 75
      }
    ]
  }'
```

### Pattern 3: Green Screen Compositing

```bash
curl -X POST http://localhost:8000/api/v1/render \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "video_url": "https://storage.com/background.mp4",
    "overlays": [
      {
        "type": "video",
        "url": "https://storage.com/green-screen-subject.mp4",
        "x": 200,
        "y": 500,
        "width": 680,
        "height": 1200,
        "start_time": 0,
        "end_time": 10
      }
    ]
  }'
```

### Pattern 4: Multiple Overlays

```bash
curl -X POST http://localhost:8000/api/v1/render \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "video_url": "https://storage.com/video.mp4",
    "video_width": 1080,
    "video_height": 1920,
    "overlays": [
      {
        "type": "image",
        "url": "https://storage.com/logo.png",
        "x": 50,
        "y": 50,
        "width": 200,
        "height": 100
      },
      {
        "type": "text",
        "text": "New Video!",
        "x": 540,
        "y": 200,
        "font_size": 72,
        "color": "#FF5733",
        "start_time": 0,
        "duration": 3
      },
      {
        "type": "text",
        "text": "Subscribe Now",
        "x": 540,
        "y": 1800,
        "font_size": 56,
        "color": "#FFFFFF",
        "start_time": 5,
        "duration": 5
      }
    ]
  }'
```

## Coordinate System

- Origin (0,0) is top-left
- X increases right
- Y increases down
- Coordinates scale with video dimensions if target differs from source

## Timing Options

| Option | Description |
|--------|-------------|
| No timing | Overlay shows for full video duration |
| `start_time` + `end_time` | Show from start to end |
| `start_time` + `duration` | Show for duration seconds from start |

## Technical Details

- **Engine:** FFmpeg with filter_complex
- **Encoding:** libx264, fast preset, CRF 23
- **Audio:** AAC 128kbps (preserved from source)
- **Output:** MP4 with faststart
- **Timeout:** 5 minutes per render

## API Features (inherited from video-api)

### Rate Limiting
Render is a **light tier** endpoint — 300 requests/minute per API key.
- Check `X-RateLimit-Remaining` header before bulk submissions
- On 429, read `Retry-After` header and wait

### Request IDs
Every response includes `X-Request-Id` header (8 chars). Include your own for traceability.

### Error Format
All errors return structured envelopes:
```json
{ "error": { "code": "VALIDATION_ERROR", "message": "...", "retryable": false, "request_id": "abc12345" } }
```

## Error Handling

### Common Errors

| Status | Error | Cause |
|--------|-------|-------|
| 400 | `VALIDATION_ERROR` | Invalid overlay parameters |
| 404 | `JOB_NOT_FOUND` | Render job doesn't exist |
| 409 | `JOB_NOT_READY` | Video not ready for download |
| 429 | `RATE_LIMITED` | Light tier limit exceeded (300/min) |
| 500 | `INTERNAL_ERROR` | FFmpeg processing error |

### Webhook Payload

```json
{
  "event": "render.completed",
  "job_id": "render-uuid",
  "status": "completed",
  "progress_pct": 100,
  "download_url": "https://...",
  "completed_at": "2026-04-25T10:02:30Z"
}
```

## Related Skills

- [[video-api]] - For AI video generation
- [[shorts-pipeline]] - For clip extraction (renders overlays on clips)
- [[slideshow-api]] - For slideshow video creation
- [[deedit-api]] - For removing elements before rendering