# Video Analysis - AI-Powered Video Analysis

Analyze videos to determine processing options, generate storyboards, and create remakes from analysis.

## When to Use

- When you need to analyze a video before deciding which pipeline to use
- When you want AI recommendations for face swap, de-edit, shorts, or remake
- When you need a structured prompt package from a reference video
- When you want to generate videos from storyboards with revision support
- When you need one-shot video remakes (video-reshoot)

## When NOT to Use

- For simple video cloning → Use `video-api` skill
- For short-form clip extraction → Use `shorts-pipeline` skill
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

### Video Analysis

#### POST /api/v1/analyze-video
Submit a video for comprehensive analysis.

**Request:**
```json
{
  "video_url": "https://tiktok.com/...",
  "analysis_type": "full",
  "user_id": "supabase-user-uuid",
  "client_id": "optional-client-uuid",
  "client_slug": "optional-brand-slug",
  "brand_id": "optional-brand-profile-id",
  "auto_generate_remake_assets": true,
  "webhook_url": "https://example.com/webhook"
}
```

**Parameters:**
- `video_url` (required): Video to analyze
- `analysis_type`: `"quick"` (~30s) or `"full"` (~2-3 min)
- `user_id` (required when Supabase enabled): Supabase auth user ID
- `client_id`: Supabase client ID for library grouping
- `client_slug`: Lookup brand guide from Supabase
- `brand_id`: Use stored brand profile
- `auto_generate_remake_assets`: Auto-generate prompts and storyboard
- `webhook_url`: Completion callback

**Response (202 Accepted):**
```json
{
  "job_id": "analysis-job-uuid",
  "analysis_id": "analysis-workspace-uuid",
  "status": "queued"
}
```

#### GET /api/v1/analyze/{analysis_id}
Get saved analysis record.

**Response:**
```json
{
  "analysis_id": "uuid",
  "user_id": "user-uuid",
  "client_id": "client-uuid",
  "client_slug": "brand-slug",
  "source_video_url": "https://...",
  "status": "completed",
  "current_phase": "analysis_complete",
  "latest_job_id": "job-uuid",
  "last_error": null,
  "job_refs": {
    "analysis": "job-uuid",
    "storyboard_revision": null,
    "video_generation": null
  },
  "analysis": {
    "face_swap": {
      "is_candidate": true,
      "confidence": 0.92,
      "reasons": ["Clear single face", "Good lighting"],
      "detected_faces": 1,
      "face_visibility": "clear",
      "lighting_quality": "good",
      "recommended_approach": "wan27",
      "summary": "Excellent candidate for face swap",
      "estimated_cost_usd": 0.5,
      "estimated_cost_tokens": 50,
      "complexity": "simple",
      "estimated_duration_s": 15,
      "has_subtitles": false,
      "subtitle_aware_recommendation": "wan27"
    },
    "deedit": {
      "has_removable_elements": true,
      "confidence": 0.85,
      "elements": [...],
      "overall_difficulty": "medium",
      "recommended_options": ["remove_text_overlays", "remove_watermarks"],
      "summary": "Text overlays and watermarks detected",
      "estimated_cost_usd": 0.3,
      "estimated_cost_tokens": 30,
      "creative_suggestions": [...]
    },
    "shorts": {
      "is_suitable": true,
      "confidence": 0.88,
      "reasons": ["Multiple engaging moments", "Good audio"],
      "estimated_clips": 5,
      "content_type": "tutorial",
      "audio_quality": "good",
      "visual_engagement": "high",
      "summary": "Excellent for shorts extraction",
      "estimated_cost_tokens": 100
    },
    "remake": {
      "is_suitable": true,
      "confidence": 0.90,
      "recommended_engine": "sedeo",
      "recommended_mode": "video",
      "recommended_engine_display": "Sedeo 2.0",
      "recommended_mode_display": "Video Reference",
      "estimated_cost_usd": 1.5,
      "estimated_cost_tokens": 150,
      "cost_breakdown": {...},
      "estimated_duration_s": 120,
      "complexity": "medium",
      "key_challenges": ["Motion complexity"],
      "motion_fidelity_importance": "high",
      "summary": "Great candidate for full remake"
    },
    "summary": "Best use: remake with video reference",
    "recommended_action": "remake",
    "secondary_actions": ["shorts", "face_swap"],
    "scores": {
      "face_swap": 0.92,
      "deedit": 0.85,
      "shorts": 0.88,
      "remake": 0.90
    },
    "has_subtitles": false
  },
  "video_dna": {...},
  "remake_brief": {...},
  "prompt_package": {
    "video_summary": "...",
    "influencer_image_analysis": "...",
    "script_title": "...",
    "script": "...",
    "script_beats": [...],
    "kling_prompt": "...",
    "seedance_2_0_prompt": "...",
    "gpt_image_2_starting_image_prompt": "...",
    "storyboard_image_prompt": "...",
    "scenes": [...],
    "negative_prompt": "...",
    "production_notes": [...],
    "source_analysis": {...},
    "remake_brief": {...},
    "metadata": {...}
  },
  "artifacts": {
    "starting_image": {...},
    "storyboard_image": {...},
    "ending_image": {...}
  },
  "revision_history": [],
  "final_video_job_id": null,
  "created_at": 1234567890.0,
  "updated_at": 1234567890.0
}
```

### Storyboard Revision

#### POST /api/v1/analyze/{analysis_id}/storyboard/revise
Revise storyboard based on feedback.

**Request:**
```json
{
  "feedback": "Make the opening more energetic, add more dynamic camera movement",
  "revision_mode": "edit_in_place",
  "image_model": "gpt-image-2",
  "image_quality": "medium",
  "webhook_url": "https://example.com/webhook"
}
```

**Parameters:**
- `feedback` (required): Revision instructions
- `revision_mode`: `"edit_in_place"` or `"explore_variant"`
- `image_*`: Image generation parameters
- `webhook_url`: Completion callback

**Response (202):**
```json
{
  "job_id": "revision-job-uuid",
  "analysis_id": "analysis-uuid",
  "status": "queued"
}
```

### Video Generation from Analysis

#### POST /api/v1/analyze/{analysis_id}/generate-video
Generate final video from analysis and storyboard.

**Request:**
```json
{
  "person_ref": "https://storage.com/person.jpg",
  "influencer_image_url": "https://storage.com/person.jpg",
  "video_model": "kwaivgi/kling-v3.0-pro/image-to-video",
  "video_duration": 12,
  "video_cfg_scale": 0.5,
  "video_sound": true,
  "image_model": "gpt-image-2",
  "image_quality": "medium",
  "webhook_url": "https://example.com/webhook"
}
```

**Parameters:**
- `person_ref` (required): Person reference image URL
- `influencer_image_url`: Alias for person_ref
- `video_*`: Video generation parameters
- `image_*`: Image generation parameters
- `webhook_url`: Completion callback

**Response (202):**
```json
{
  "job_id": "video-gen-job-uuid",
  "analysis_id": "analysis-uuid",
  "status": "queued"
}
```

### Prompt Pipeline (3-Step)

Generate videos through a 3-step pipeline: extract prompt → generate images → render video.

#### POST /api/v1/generate-prompt-from-video
Step 1: Extract structured prompt package from reference video.

**Request:**
```json
{
  "video_url": "https://tiktok.com/...",
  "person_ref": "https://storage.com/person.jpg",
  "influencer_image_url": "https://storage.com/person.jpg",
  "additional_instructions": "Make it more energetic",
  "change_requests": "Change the setting to a beach",
  "rewrite_mode": "brand_fit_unique_spin",
  "uniqueness_strength": 0.65,
  "preserve_elements": ["camera_movement", "pacing"],
  "brand_id": "optional-brand-id",
  "client_slug": "optional-client-slug",
  "webhook_url": "https://example.com/webhook"
}
```

**Parameters:**
- `video_url` (required): Reference video
- `person_ref` (required): Person reference image
- `influencer_image_url`: Alias for person_ref
- `additional_instructions`: Creative constraints
- `change_requests`: Explicit changes to make
- `rewrite_mode`: `"faithful"`, `"brand_fit"`, `"unique_spin"`, `"brand_fit_unique_spin"`
- `uniqueness_strength`: 0.0-1.0 (higher = more differentiated)
- `preserve_elements`: Elements to keep from source
- `brand_id`/`client_slug`/`brand`: Brand context
- `webhook_url`: Completion callback

**Response (202):**
```json
{
  "job_id": "prompt-job-uuid",
  "status": "queued"
}
```

#### POST /api/v1/generate-prompt-images
Step 2: Generate GPT Image assets from prompt package.

**Request:**
```json
{
  "prompt_job_id": "prompt-job-uuid",
  "model": "gpt-image-2",
  "quality": "medium",
  "output_format": "jpeg",
  "output_compression": 90,
  "starting_image_size": "1024x1536",
  "storyboard_image_size": "2048x1152",
  "ending_image_size": "1024x1536",
  "webhook_url": "https://example.com/webhook"
}
```

**Parameters:**
- `prompt_job_id` (required): Completed video_prompt job ID
- `model`: `"gpt-image-2"`
- `quality`: `"low"`, `"medium"`, `"high"`, `"auto"`
- `output_format`: `"png"`, `"jpeg"`, `"webp"`
- `output_compression`: 0-100 (for jpeg/webp)
- `*_image_size`: Image dimensions
- `webhook_url`: Completion callback

**Response (202):**
```json
{
  "job_id": "images-job-uuid",
  "status": "queued"
}
```

**Job Result (when completed):**
```json
{
  "prompt_job_id": "prompt-job-uuid",
  "openai_model": "gpt-image-2",
  "starting_image": {
    "label": "starting_frame",
    "prompt": "...",
    "size": "1024x1536",
    "quality": "medium",
    "output_format": "jpeg",
    "local_path": "/path/to/image.jpg",
    "url": "https://supabase.com/...",
    "usage": {...}
  },
  "storyboard_image": {...},
  "ending_image": {...},
  "source_storyboard_prompt": "...",
  "source_starting_prompt": "...",
  "source_ending_prompt": "..."
}
```

#### POST /api/v1/generate-prompt-video
Step 3: Render final video from images and prompt.

**Request:**
```json
{
  "prompt_job_id": "prompt-job-uuid",
  "images_job_id": "images-job-uuid",
  "model": "kwaivgi/kling-v3.0-pro/image-to-video",
  "duration": 12,
  "cfg_scale": 0.5,
  "sound": true,
  "negative_prompt": "optional-override",
  "webhook_url": "https://example.com/webhook"
}
```

**Parameters:**
- `prompt_job_id` (required): Completed video_prompt job
- `images_job_id` (required): Completed prompt_images job
- `model`: Atlas Cloud video model
- `duration`: 3-15 seconds
- `cfg_scale`: 0.0-1.0 (guidance scale)
- `sound`: Generate audio
- `negative_prompt`: Override negative prompt
- `webhook_url`: Completion callback

**Response (202):**
```json
{
  "job_id": "video-job-uuid",
  "status": "queued"
}
```

### Video Reshoot (One-Shot Coordinator)

#### POST /api/v1/video-reshoot
Complete video remake in one call (combines all 3 steps).

**Request:**
```json
{
  "video_url": "https://tiktok.com/...",
  "person_ref": "https://storage.com/person.jpg",
  "influencer_image_url": "https://storage.com/person.jpg",
  "additional_instructions": "Make it more energetic",
  "change_requests": "Change the setting to a beach",
  "rewrite_mode": "brand_fit_unique_spin",
  "uniqueness_strength": 0.65,
  "preserve_elements": ["camera_movement"],
  "brand_id": "optional-brand-id",
  "image_model": "gpt-image-2",
  "image_quality": "medium",
  "image_output_format": "jpeg",
  "starting_image_size": "1024x1536",
  "storyboard_image_size": "2048x1152",
  "ending_image_size": "1024x1536",
  "video_model": "kwaivgi/kling-v3.0-pro/image-to-video",
  "video_duration": 12,
  "video_cfg_scale": 0.5,
  "video_sound": true,
  "webhook_url": "https://example.com/webhook"
}
```

**Response (202):**
```json
{
  "job_id": "reshoot-job-uuid",
  "status": "queued"
}
```

**Result Structure:**
```json
{
  "artifacts": {
    "final_video": {
      "local_path": "/path/to/video.mp4",
      "download_url": "https://supabase.com/..."
    },
    "prompt_package": {...},
    "images": {...}
  }
}
```

## Common Patterns

### Pattern 1: Full Analysis → Remake

```bash
# Step 1: Analyze video
curl -X POST http://localhost:8000/api/v1/analyze-video \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "video_url": "https://tiktok.com/...",
    "analysis_type": "full",
    "user_id": "user-uuid",
    "auto_generate_remake_assets": true
  }'

# Step 2: Poll for analysis completion
while true; do
  ANALYSIS=$(curl -s -H "Authorization: Bearer $VIDEO_API_KEY" \
    http://localhost:8000/api/v1/analyze/$ANALYSIS_ID)
  STATUS=$(echo $ANALYSIS | jq -r '.status')
  [ "$STATUS" = "completed" ] && break
  sleep 10
done

# Step 3: Generate video from analysis
curl -X POST http://localhost:8000/api/v1/analyze/$ANALYSIS_ID/generate-video \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "person_ref": "https://storage.com/person.jpg",
    "video_duration": 12
  }'
```

### Pattern 2: 3-Step Prompt Pipeline

```bash
# Step 1: Generate prompt
curl -X POST http://localhost:8000/api/v1/generate-prompt-from-video \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"video_url": "...", "person_ref": "..."}'

# Poll for completion, get prompt_job_id
PROMPT_JOB_ID=...

# Step 2: Generate images
curl -X POST http://localhost:8000/api/v1/generate-prompt-images \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d "{\"prompt_job_id\": \"$PROMPT_JOB_ID\"}"

# Poll for completion, get images_job_id
IMAGES_JOB_ID=...

# Step 3: Generate video
curl -X POST http://localhost:8000/api/v1/generate-prompt-video \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d "{\"prompt_job_id\": \"$PROMPT_JOB_ID\", \"images_job_id\": \"$IMAGES_JOB_ID\"}"
```

### Pattern 3: One-Shot Reshoot

```bash
# Single call for complete remake
curl -X POST http://localhost:8000/api/v1/video-reshoot \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "video_url": "https://tiktok.com/...",
    "person_ref": "https://storage.com/person.jpg",
    "video_duration": 12,
    "uniqueness_strength": 0.7
  }'
```

## Job Types & Timeouts

| Job Type | Timeout | Typical Duration |
|----------|---------|------------------|
| analysis | ~2 hours | 2-3 min (full) / 30s (quick) |
| analysis_storyboard_revision | ~1 hour | 1-2 min |
| analysis_video_generation | ~3 hours | 10-20 min |
| video_prompt | ~1 hour | 2-3 min |
| prompt_images | ~30 min | 1-2 min |
| prompt_video | ~2 hours | 10-15 min |
| video_reshoot | ~4 hours | 15-25 min (all steps) |

## API Features (inherited from video-api)

### Rate Limiting
Analysis endpoints are **heavy tier** — 60 requests/minute per API key.
- `POST /api/v1/analyze-video` — heavy
- `POST /api/v1/generate-prompt-from-video` — heavy
- `POST /api/v1/generate-prompt-images` — heavy
- `POST /api/v1/generate-prompt-video` — heavy
- `POST /api/v1/video-reshoot` — heavy
- `POST /api/v1/storyboard-revision` — heavy
- Check `X-RateLimit-Remaining` header; on 429, read `Retry-After` and wait.

### Request IDs
Every response includes `X-Request-Id` header (8 chars). Include your own for traceability.

### Pagination
`GET /api/v1/jobs` returns a `pagination` object:
```json
{ "pagination": { "total": 100, "limit": 50, "offset": 0, "has_more": true } }
```

### Error Format
All errors return structured envelopes:
```json
{ "error": { "code": "BAD_REQUEST", "message": "...", "retryable": false, "request_id": "abc12345" } }
```

## Error Handling

### Common Errors

| Status | Error | Cause |
|--------|-------|-------|
| 400 | `BAD_REQUEST` | Missing required person_ref |
| 404 | `JOB_NOT_FOUND` | Job or analysis not found |
| 409 | `JOB_NOT_READY` | Prerequisite job not complete |
| 422 | `VALIDATION_ERROR` | Invalid parameter combination |
| 429 | `RATE_LIMITED` | Heavy tier limit exceeded (60/min) |

### Analysis States

| Status | Meaning |
|--------|---------|
| `queued` | Waiting to start |
| `running` | Analysis in progress |
| `completed` | Analysis complete, results available |
| `failed` | Analysis failed |

### Revision History

Each analysis maintains a revision history in `revision_history`:

```json
{
  "revision_history": [
    {
      "type": "initial_analysis",
      "job_id": "job-uuid",
      "timestamp": 1234567890.0
    },
    {
      "type": "storyboard_revision",
      "job_id": "revision-job-uuid",
      "feedback": "Make it more energetic",
      "timestamp": 1234567890.0
    }
  ]
}
```

## Related Skills

- [[video-api]] - For simple video cloning
- [[shorts-pipeline]] - For extracting short clips
- [[deedit-api]] - For removing elements
- [[brand-api]] - For brand profile integration