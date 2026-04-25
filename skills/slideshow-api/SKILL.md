# Slideshow API - AI Slide Generation

Generate slides with consistent characters using GPT-Image-2 and assemble them into videos with transitions.

## When to Use

- When you need to create slideshow videos with AI-generated images
- When you need consistent character appearance across all slides
- When you need "What I Eat in a Day" or similar content formats
- When you need lifestyle montage videos with person reference

## When NOT to Use

- For video cloning → Use `video-api` skill
- For short-form clips → Use `shorts-pipeline` skill
- For overlay compositing → Use `render-api` skill

## Base URL

`http://localhost:8000` (local) / `http://88.198.39.45` (production)

## Authentication

```bash
Authorization: Bearer $VIDEO_API_KEY
# OR
X-API-Key: $VIDEO_API_KEY
```

## Endpoints

### Slide Generation

#### POST /api/v1/slideshow/generate-slides
Generate slides using GPT-Image-2 with person reference.

**Request:**
```json
{
  "slides": [
    {
      "index": 0,
      "prompt": "A woman in athletic wear preparing a healthy breakfast smoothie in a modern kitchen, bright morning light",
      "description": "Morning smoothie prep",
      "assets": []
    },
    {
      "index": 1,
      "prompt": "Same woman eating a colorful salad bowl at a wooden table, natural lighting",
      "description": "Healthy lunch",
      "assets": []
    },
    {
      "index": 2,
      "prompt": "Same woman holding a protein shake after workout in a gym, energetic pose",
      "description": "Post-workout nutrition",
      "assets": []
    }
  ],
  "person_ref": "https://storage.com/person-reference.jpg",
  "quality": "medium",
  "output_format": "jpeg",
  "width": 1024,
  "height": 1536,
  "creation_id": "optional-supabase-creation-id",
  "webhook_url": "https://example.com/webhook"
}
```

**Parameters:**
- `slides` (required): Array of slide definitions
  - `index`: Slide order (0-based)
  - `prompt`: GPT-Image-2 prompt for this slide
  - `description`: Human-readable description
  - `assets`: Additional asset references
- `person_ref` (required): Person reference image URL for consistency
- `quality`: `"low"`, `"medium"`, `"high"`, `"auto"`
- `output_format`: `"png"`, `"jpeg"`, `"webp"`
- `width`/`height`: Output dimensions (default 1024x1536 for 9:16)
- `creation_id`: Optional Supabase slideshow_creations ID for progress tracking
- `webhook_url`: Completion callback

**Response (202 Accepted):**
```json
{
  "job_id": "gen-uuid",
  "status": "queued",
  "total_slides": 3,
  "model_used": "gpt-image-2"
}
```

#### GET /api/v1/slideshow/generate-slides/{job_id}
Get slide generation progress.

**Response:**
```json
{
  "job_id": "gen-uuid",
  "status": "completed",
  "progress": {
    "completed": 3,
    "total": 3,
    "percentage": 100
  },
  "slides": [
    {
      "index": 0,
      "prompt": "A woman in athletic wear...",
      "description": "Morning smoothie prep",
      "status": "completed",
      "url": "https://supabase.com/slide_0.jpeg",
      "error": null
    },
    {
      "index": 1,
      "prompt": "Same woman eating...",
      "status": "completed",
      "url": "https://supabase.com/slide_1.jpeg",
      "error": null
    },
    {
      "index": 2,
      "prompt": "Same woman holding...",
      "status": "completed",
      "url": "https://supabase.com/slide_2.jpeg",
      "error": null
    }
  ]
}
```

**Slide Statuses:** `pending`, `generating`, `completed`, `failed`

### Video Assembly

#### POST /api/v1/slideshow/create-video
Create video from generated slides.

**Request:**
```json
{
  "slide_urls": [
    "https://supabase.com/slide_0.jpeg",
    "https://supabase.com/slide_1.jpeg",
    "https://supabase.com/slide_2.jpeg"
  ],
  "transition_type": "fade",
  "duration_per_slide": 3,
  "slide_format": "jpeg",
  "music_url": "https://storage.com/background-music.mp3",
  "webhook_url": "https://example.com/webhook"
}
```

**Parameters:**
- `slide_urls` (required): Array of slide image URLs
- `transition_type`: `"fade"`, `"slide"`, `"none"`
- `duration_per_slide`: Seconds per slide (default 3)
- `slide_format`: `"jpeg"`, `"png"`, `"webp"`
- `music_url`: Optional background music URL
- `webhook_url`: Completion callback

**Response (202 Accepted):**
```json
{
  "job_id": "video-uuid",
  "status": "queued"
}
```

#### GET /api/v1/slideshow/create-video/{job_id}
Get video creation progress.

**Response:**
```json
{
  "job_id": "video-uuid",
  "status": "completed",
  "progress_pct": 100,
  "download_url": "https://supabase.com/slideshow.mp4",
  "error": null,
  "created_at": "2026-04-25T10:00:00Z",
  "completed_at": "2026-04-25T10:02:00Z"
}
```

## Common Patterns

### Pattern 1: Generate Slides and Create Video

```bash
# Step 1: Generate slides
curl -X POST http://localhost:8000/api/v1/slideshow/generate-slides \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "slides": [
      {"index": 0, "prompt": "Person having breakfast", "description": "Breakfast"},
      {"index": 1, "prompt": "Person having lunch", "description": "Lunch"},
      {"index": 2, "prompt": "Person having dinner", "description": "Dinner"}
    ],
    "person_ref": "https://storage.com/person.jpg",
    "quality": "medium"
  }'

# Step 2: Poll for completion
while true; do
  RESULT=$(curl -s -H "Authorization: Bearer $VIDEO_API_KEY" \
    http://localhost:8000/api/v1/slideshow/generate-slides/$GEN_JOB_ID)
  STATUS=$(echo $RESULT | jq -r '.status')
  [ "$STATUS" = "completed" ] && break
  sleep 5
done

# Step 3: Extract slide URLs
SLIDE_URLS=$(echo $RESULT | jq -r '.slides | map(.url)')

# Step 4: Create video
curl -X POST http://localhost:8000/api/v1/slideshow/create-video \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d "{
    \"slide_urls\": $SLIDE_URLS,
    \"transition_type\": \"fade\",
    \"duration_per_slide\": 3
  }"
```

### Pattern 2: "What I Eat in a Day" Video

```bash
curl -X POST http://localhost:8000/api/v1/slideshow/generate-slides \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "slides": [
      {
        "index": 0,
        "prompt": "A fit woman in athletic wear preparing a green smoothie bowl with fresh fruits in a bright modern kitchen, morning sunlight streaming through windows",
        "description": "Breakfast: Green smoothie bowl"
      },
      {
        "index": 1,
        "prompt": "Same woman eating a colorful quinoa salad with grilled chicken at a rustic wooden table, natural daylight",
        "description": "Lunch: Quinoa salad"
      },
      {
        "index": 2,
        "prompt": "Same woman holding a protein shake bottle after gym workout, gym background, energetic and satisfied expression",
        "description": "Snack: Post-workout protein"
      },
      {
        "index": 3,
        "prompt": "Same woman enjoying grilled salmon with roasted vegetables at dinner table, warm evening lighting",
        "description": "Dinner: Salmon and veggies"
      }
    ],
    "person_ref": "https://storage.com/influencer.jpg",
    "quality": "high",
    "output_format": "jpeg"
  }'
```

### Pattern 3: With Background Music

```bash
# After generating slides
curl -X POST http://localhost:8000/api/v1/slideshow/create-video \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "slide_urls": [
      "https://supabase.com/slide_0.jpeg",
      "https://supabase.com/slide_1.jpeg",
      "https://supabase.com/slide_2.jpeg"
    ],
    "transition_type": "fade",
    "duration_per_slide": 3,
    "music_url": "https://storage.com/upbeat-music.mp3"
  }'
```

## Job Timeouts

| Job Type | Timeout | Typical Duration |
|----------|---------|------------------|
| generate-slides | 30 min | ~1-2 min per slide |
| create-video | 10 min | ~1-3 min |

## API Features (inherited from video-api)

### Rate Limiting
Slideshow endpoints are **heavy tier** — 60 requests/minute per API key.
- `POST /api/v1/slideshow/generate-slides` — heavy
- `POST /api/v1/slideshow/create-video` — heavy
- Check `X-RateLimit-Remaining` header; on 429, read `Retry-After` and wait.

### Request IDs
Every response includes `X-Request-Id` header (8 chars). Include your own for traceability.

### Error Format
All errors return structured envelopes:
```json
{ "error": { "code": "BAD_REQUEST", "message": "Missing person_ref or slides", "retryable": false, "request_id": "abc12345" } }
```

## Error Handling

### Common Errors

| Status | Error | Cause |
|--------|-------|-------|
| 400 | `BAD_REQUEST` | Missing person_ref or slides |
| 400 | `VALIDATION_ERROR` | Invalid slide format |
| 404 | `JOB_NOT_FOUND` | Job doesn't exist |
| 410 | `GENERATION_FAILED` | GPT-Image-2 generation failed |
| 429 | `RATE_LIMITED` | Heavy tier limit exceeded (60/min) |

### Partial Failures

If some slides fail during generation, the job still completes with partial results:

```json
{
  "status": "completed",
  "progress": {
    "completed": 2,
    "total": 3,
    "percentage": 67
  },
  "slides": [
    {"status": "completed", "url": "..."},
    {"status": "completed", "url": "..."},
    {"status": "failed", "error": "Generation timeout"}
  ],
  "error": "1 slides failed"
}
```

## Related Skills

- [[gpt-image-ugc-influencer]] - For understanding GPT-Image-2 usage
- [[render-api]] - For adding overlays to slideshow videos
- [[video-api]] - For AI video generation alternatives
