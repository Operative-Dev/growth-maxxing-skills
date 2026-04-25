# Video API - Core Video Generation

Core video generation and job management API for cloning, recreating, and processing videos using AI.

## When to Use

- When the user wants to clone or recreate a video
- When you need to submit a video generation job and poll for completion
- When you need to check job status, download results, or manage jobs
- When you need cost estimates before submitting jobs
- When you need API usage statistics or rate limit status

## When NOT to Use

- For creating short-form clips from long videos → Use `shorts-pipeline` skill
- For video analysis and recommendations → Use `video-analysis` skill
- For removing text/watermarks from videos → Use `deedit-api` skill
- For overlay compositing → Use `render-api` skill
- For slideshow generation → Use `slideshow-api` skill

## Base URL

Local: `http://localhost:8000`  
Production: `http://88.198.39.45`

## Authentication

```bash
Authorization: Bearer $VIDEO_API_KEY
# OR
X-API-Key: $VIDEO_API_KEY
```

API key is stored in `TOOLS.md` under "Video API" section.

## Response Headers (All Endpoints)

Every response includes these headers:

| Header | Description |
|--------|-------------|
| `X-Request-Id` | Unique request identifier (8 chars). Use provided `X-Request-Id` header value, or the API generates one. |
| `X-RateLimit-Limit` | Max requests per minute for this endpoint tier |
| `X-RateLimit-Remaining` | Remaining requests in current window |
| `X-RateLimit-Reset` | Unix timestamp when the rate limit window resets |

### Rate Limiting

Two tiers of rate limiting (sliding window, per API key, stored in Redis):

| Tier | Limit | Endpoints |
|------|-------|-----------|
| **Heavy** | 60 req/min | `/api/v1/clone`, `/api/v1/shorts`, `/api/v1/deedit`, `/api/v1/auto-clip`, `/api/v1/clips`, `/api/v1/analyze-video`, `/api/v1/generate-prompt`, `/api/v1/video-reshoot`, `/api/v1/ugc-slideshow`, `/api/v1/trigger-fresh-finds` |
| **Light** | 300 req/min | All other endpoints (jobs, brands, health, version, ready, usage, limits, render, etc.) |

When rate limited, the API returns **429** with:
```json
{
  "error": {
    "code": "RATE_LIMITED",
    "message": "Rate limit exceeded. Try again in N seconds.",
    "retryable": true,
    "details": {
      "limit": 60,
      "remaining": 0,
      "reset": 1714089600,
      "retry_after": 30
    },
    "request_id": "abc12345"
  }
}
```
Plus a `Retry-After` header with seconds to wait.

**Client-side tip:** On 429, read `Retry-After` header and wait before retrying. Use exponential backoff as fallback.

## Endpoints

### Health & Status

#### GET /health
Health check endpoint.

**Response:**
```json
{
  "status": "ok"
}
```

#### GET /version
API version information.

**Response:**
```json
{
  "api_version": "0.4.12.0",
  "git_sha": "abc123...",
  "sedeo_skill_version": "..."
}
```

#### GET /ready
Dependency readiness check (Redis, skills dir, work root, Python).

**Response:**
```json
{
  "ready": true,
  "redis": true,
  "skills_dir": true,
  "work_root": true,
  "skill_python": true
}
```

### Video Cloning

#### POST /api/v1/clone
Submit a video clone/remake job.

**Request:**
```json
{
  "video_url": "https://tiktok.com/...",
  "person_ref": "https://storage.com/ref-image.jpg",
  "audio": "keep",
  "model": "fast",
  "duration": 10,
  "conditioning": "auto",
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

**Key Parameters:**
- `video_url` (required): URL of video to clone
- `person_ref` (required): Person reference image URL
- `audio`: `"keep"`, `"generate"`, or `"none"`
- `model`: `"fast"` (Seedance 2.0 Fast) or `"full"` (Seedance 2.0)
- `duration`: Target duration in seconds (null for auto)
- `conditioning`: `"auto"`, `"image"`, `"video"`, `"both"`
- `engine`: `"auto"`, `"sedeo"`, `"wan27"`
- `brand_id`: Lookup stored brand profile
- `client_slug`: Lookup brand from Supabase
- `webhook_url`: Callback URL for completion

#### POST /api/v1/estimate
Get cost/time estimate before submitting.

**Request:**
```json
{
  "video_url": "https://tiktok.com/...",
  "duration": 10,
  "model": "fast"
}
```

**Response:**
```json
{
  "estimated_cost_usd": 1.02,
  "estimated_seconds": 90,
  "notes": "Seedance fast $0.101/s × 10s..."
}
```

### Job Management

#### GET /api/v1/jobs
List jobs with pagination.

**Query Parameters:**
- `limit` (default 50, max 200)
- `offset` (default 0)

**Response:**
```json
{
  "jobs": [
    {
      "job_id": "uuid",
      "status": "completed",
      "step": "uploading",
      "progress_pct": 95,
      "created_at": 1234567890.0
    }
  ],
  "total": 100,
  "pagination": {
    "total": 100,
    "limit": 50,
    "offset": 0,
    "has_more": true
  }
}
```

**Pagination:** The `pagination` object provides standardized pagination info. Use `offset` + `limit` for subsequent pages. `has_more` tells you if there are additional pages.

#### GET /api/v1/jobs/{job_id}
Get detailed job status.

**Response:**
```json
{
  "job_id": "uuid",
  "status": "completed",
  "job_type": "clone",
  "step": "uploading",
  "step_number": 11,
  "total_steps": 11,
  "progress_pct": 100,
  "error": null,
  "result": "/path/to/video.mp4",
  "sedeo_mode_used": "REFERENCE_VIDEO",
  "fallback_used": null,
  "cache_hit": false,
  "generation_time_s": 45.2,
  "total_time_s": 120.5,
  "degraded_features": null,
  "download_url": "https://supabase.com/...",
  "webhook_status": "delivered",
  "webhook_attempts": 1
}
```

**Job Types:** `clone`, `shorts`, `autoclip`, `clips`, `deedit`, `analysis`, `analysis_storyboard_revision`, `analysis_video_generation`, `video_prompt`, `prompt_images`, `prompt_video`, `video_reshoot`, `ugc_slideshow`, `ugc_format_analysis`, `ugc_hashtag_search`

**Statuses:** `queued`, `running`, `completed`, `failed`, `cancelled`

#### GET /api/v1/jobs/{job_id}/video
Download the completed video.

**Response:** Video file (MP4) or redirect to Supabase URL.

**Errors:**
- 409: Job not ready (still running)
- 410: Job failed
- 422: Wrong job type (use shorts/clips endpoints)

#### GET /api/v1/jobs/{job_id}/logs
Get subprocess logs for debugging.

**Query Parameters:**
- `step`: Filter to specific step name (optional)

**Response:** Plain text logs (tail 8KB per file)

#### POST /api/v1/jobs/{job_id}/cancel
Cancel a running job.

**Response (202):**
```json
{
  "job_id": "uuid",
  "status": "cancelled",
  "changed": true
}
```

#### DELETE /api/v1/jobs/{job_id}
Delete job and clean up resources.

**Response:** 204 No Content

### Usage & Limits

#### GET /api/v1/usage
Get API usage statistics for the current billing period (last 30 days).

**Response:**
```json
{
  "total_requests_month": 142,
  "jobs_created_month": 142,
  "jobs_completed_month": 135,
  "jobs_failed_month": 3,
  "billing_period_start": "2026-04-01T00:00:00+00:00",
  "billing_period_end": "2026-05-01T00:00:00+00:00",
  "rate_limit_status": {
    "heavy": { "used": 12, "limit": 60, "remaining": 48 },
    "light": { "used": 45, "limit": 300, "remaining": 255 }
  }
}
```

#### GET /api/v1/limits
Get current rate limit configuration and remaining quota.

**Response:**
```json
{
  "heavy_limit_per_minute": 60,
  "light_limit_per_minute": 300,
  "heavy_remaining": 48,
  "light_remaining": 255,
  "heavy_reset": 1714089600,
  "light_reset": 1714089600
}
```

## Common Patterns

### Pattern 1: Submit and Poll

```bash
# Submit job
curl -X POST http://localhost:8000/api/v1/clone \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: unique-key-123" \
  -d '{"video_url": "...", "person_ref": "..."}'

# Poll for completion
while true; do
  STATUS=$(curl -s -H "Authorization: Bearer $VIDEO_API_KEY" \
    http://localhost:8000/api/v1/jobs/$JOB_ID | jq -r '.status')
  echo "Status: $STATUS"
  [ "$STATUS" = "completed" ] && break
  [ "$STATUS" = "failed" ] && exit 1
  sleep 10
done

# Download result
curl -H "Authorization: Bearer $VIDEO_API_KEY" \
  http://localhost:8000/api/v1/jobs/$JOB_ID/video \
  -o output.mp4
```

### Pattern 2: Clone with Brand Profile

```bash
curl -X POST http://localhost:8000/api/v1/clone \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "video_url": "https://tiktok.com/...",
    "person_ref": "https://...",
    "brand_id": "my-brand-id",
    "audio": "generate",
    "model": "full",
    "duration": 15
  }'
```

### Pattern 3: Webhook-Driven

```bash
# Submit with webhook - no polling needed
curl -X POST http://localhost:8000/api/v1/clone \
  -H "Authorization: Bearer $VIDEO_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "video_url": "...",
    "person_ref": "...",
    "webhook_url": "https://myapp.com/webhooks/video-clone"
  }'
```

Webhook payload:
```json
{
  "event": "video_clone.completed",
  "job_id": "uuid",
  "status": "completed",
  "download_url": "https://...",
  "signature": "hmac-sha256=..."
}
```

### Pattern 4: Check Rate Limits Before Heavy Operation

```bash
# Check remaining quota
curl -H "Authorization: Bearer $VIDEO_API_KEY" \
  http://localhost:8000/api/v1/limits

# Or check full usage stats
curl -H "Authorization: Bearer $VIDEO_API_KEY" \
  http://localhost:8000/api/v1/usage
```

## Error Handling

### Error Response Format (Standardized)

All errors return a structured envelope:

```json
{
  "error": {
    "code": "RATE_LIMITED",
    "message": "Rate limit exceeded. Try again in 30 seconds.",
    "retryable": true,
    "details": { ... },
    "request_id": "abc12345"
  }
}
```

**Key fields:**
- `code` — Machine-readable error code (e.g., `RATE_LIMITED`, `JOB_NOT_FOUND`)
- `message` — Human-readable description
- `retryable` — Whether the caller should retry (boolean)
- `details` — Optional object with extra context (rate limit numbers, validation errors, etc.)
- `request_id` — Request identifier for debugging

### Common Error Codes

| Status | Code | Meaning | Retryable |
|--------|------|---------|-----------|
| 400 | `BAD_REQUEST` | The request is malformed | No |
| 400 | `URL_REJECTED` | URL not in allowlist (SSRF protection) | No |
| 400 | `VALIDATION_ERROR` | Pydantic validation failed (see `details` for field errors) | No |
| 401 | `UNAUTHORIZED` | Missing or invalid API key | No |
| 404 | `JOB_NOT_FOUND` | Job doesn't exist or access denied | No |
| 409 | `JOB_STILL_RUNNING` | Job not complete yet | No |
| 409 | `JOB_NOT_READY` | Job is not in a terminal state | No |
| 409 | `BRAND_EXISTS` | Brand profile already exists | No |
| 409 | `WRONG_JOB_TYPE` | Use different endpoint for this job type | No |
| 410 | `JOB_FAILED` | Job failed, check logs | No |
| 410 | `RESULT_MISSING` | Job completed but result file gone | No |
| 422 | `REAL_PERSON_FILTER` | Content moderation rejected reference | Yes |
| 429 | `RATE_LIMITED` | Too many requests — check `Retry-After` header | Yes |
| 500 | `INTERNAL_ERROR` | Internal server error | No |
| 502 | `GENERATION_FAILED` | Atlas Cloud video generation failed | Yes |
| 502 | `UPSTREAM_ERROR` | Upstream service error (Supabase, etc.) | Yes |

### Idempotency

All job submission endpoints support idempotency:

```bash
-H "Idempotency-Key: unique-request-id"
```

- Same key + same API key = same job returned
- Keys expire after 24 hours
- Prevents duplicate jobs on retries

## Related Skills

- [[shorts-pipeline]] - For short-form clip extraction
- [[video-analysis]] - For video analysis and recommendations
- [[deedit-api]] - For text/watermark removal
- [[brand-api]] - For brand profile management
- [[render-api]] - For overlay compositing
- [[slideshow-api]] - For slideshow generation
