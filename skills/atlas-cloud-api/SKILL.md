# Atlas Cloud API - Video and Image Generation

External API for AI video generation (WAN 2.7, Seedance) and image generation (Seedream) via Atlas Cloud.

## When to Use

- When you need direct access to Atlas Cloud video generation
- When you need image generation for influencers or assets
- When you need face swap/animation (WAnimate)
- When the Video API doesn't expose the specific Atlas feature you need

## When NOT to Use

- For standard video cloning → Use `video-api` skill (higher-level)
- For short-form clips → Use `shorts-pipeline` skill
- For video analysis → Use `video-analysis` skill
- For slideshows → Use `slideshow-api` skill

## Base URL

`https://api.atlascloud.ai/api/v1/model`

## Authentication

```bash
Authorization: Bearer $ATLAS_API_KEY
```

API key stored in environment variable `ATLAS_API_KEY`.

## Endpoints

### POST /generateVideo
Generate AI video from image or text.

**Request:**
```json
{
  "model": "kwaivgi/kling-v3.0-pro/image-to-video",
  "image": "https://storage.com/starting-frame.jpg",
  "prompt": "A person walking through a sunny park, natural movement",
  "duration": 10,
  "cfg_scale": 0.5,
  "sound": true
}
```

**Parameters:**
- `model` (required): Model identifier
  - `kwaivgi/kling-v3.0-pro/image-to-video` - Kling 3.0 Pro (recommended)
  - `alibaba/seedance/2.0` - Seedance 2.0
  - `alibaba/seedance/2.0-fast` - Seedance 2.0 Fast
  - `alibaba/wan-2.7` - WAN 2.7
  - `alibaba/wan-2.2/animate-mix` - WAnimate 2.2 (face swap)
- `image`: Starting image URL (for image-to-video)
- `video`: Reference video URL (for video-to-video)
- `prompt`: Text prompt describing desired motion/scene
- `duration`: Video duration in seconds (model-dependent, typically 5-15)
- `cfg_scale`: Classifier-free guidance scale (0.0-1.0, default 0.5)
- `sound`: Whether to generate audio (default true)
- `negative_prompt`: What to avoid in generation

**Response (202 Accepted):**
```json
{
  "data": {
    "id": "prediction-uuid",
    "status": "processing",
    "created_at": "2026-04-25T10:00:00Z"
  }
}
```

### GET /prediction/{prediction_id}
Check generation status.

**Response (processing):**
```json
{
  "data": {
    "id": "prediction-uuid",
    "status": "processing",
    "created_at": "2026-04-25T10:00:00Z",
    "started_at": "2026-04-25T10:00:05Z"
  }
}
```

**Response (completed):**
```json
{
  "data": {
    "id": "prediction-uuid",
    "status": "completed",
    "created_at": "2026-04-25T10:00:00Z",
    "started_at": "2026-04-25T10:00:05Z",
    "completed_at": "2026-04-25T10:02:30Z",
    "outputs": [
      "https://atlascloud.ai/outputs/video.mp4"
    ]
  }
}
```

**Response (failed):**
```json
{
  "data": {
    "id": "prediction-uuid",
    "status": "failed",
    "error": "Generation failed: motion too complex"
  }
}
```

**Statuses:** `pending`, `processing`, `completed`, `failed`

### POST /generateImage
Generate AI images.

**Request:**
```json
{
  "model": "bytedance/seedream-v5.0-lite",
  "prompt": "Professional headshot of a fitness coach, confident smile, gym background",
  "size": "512x512",
  "n": 1
}
```

**Parameters:**
- `model` (required): Model identifier
  - `bytedance/seedream-v5.0-lite` - Seedream v5.0 Lite
  - `openai/gpt-image-2` - GPT-Image-2 (via Atlas)
- `prompt` (required): Image description
- `size`: `"512x512"`, `"1024x1024"`, `"1024x1536"`, etc.
- `n`: Number of images (default 1)
- `quality`: `"low"`, `"medium"`, `"high"`, `"auto"`

**Response:**
```json
{
  "data": {
    "outputs": [
      "https://atlascloud.ai/outputs/image.png"
    ]
  }
}
```

## Models Reference

### Video Generation Models

| Model | Use Case | Max Duration | Cost/sec |
|-------|----------|--------------|----------|
| `kwaivgi/kling-v3.0-pro/image-to-video` | High quality, realistic motion | 10s | ~$0.10 |
| `alibaba/seedance/2.0` | Best quality, cinematic | 15s | $0.127 |
| `alibaba/seedance/2.0-fast` | Fast generation, good quality | 15s | $0.101 |
| `alibaba/wan-2.7` | Budget option, max 10s | 10s | $0.10 |
| `alibaba/wan-2.2/animate-mix` | Face swap/animation | 10s | ~$0.08 |

### Image Generation Models

| Model | Use Case | Sizes |
|-------|----------|-------|
| `bytedance/seedream-v5.0-lite` | Fast portraits | 512x512, 1024x1024 |
| `openai/gpt-image-2` | High quality, character consistency | 1024x1536, etc. |

## Common Patterns

### Pattern 1: Generate Video and Poll

```bash
# Submit generation
RESPONSE=$(curl -X POST https://api.atlascloud.ai/api/v1/model/generateVideo \
  -H "Authorization: Bearer $ATLAS_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "kwaivgi/kling-v3.0-pro/image-to-video",
    "image": "https://storage.com/frame.jpg",
    "prompt": "Natural walking motion",
    "duration": 10
  }')

PREDICTION_ID=$(echo $RESPONSE | jq -r '.data.id')

# Poll for completion
while true; do
  STATUS_RESP=$(curl -s \
    "https://api.atlascloud.ai/api/v1/model/prediction/$PREDICTION_ID" \
    -H "Authorization: Bearer $ATLAS_API_KEY")
  
  STATUS=$(echo $STATUS_RESP | jq -r '.data.status')
  echo "Status: $STATUS"
  
  if [ "$STATUS" = "completed" ]; then
    VIDEO_URL=$(echo $STATUS_RESP | jq -r '.data.outputs[0]')
    echo "Video ready: $VIDEO_URL"
    break
  elif [ "$STATUS" = "failed" ]; then
    echo "Generation failed"
    exit 1
  fi
  
  sleep 10
done

# Download video
curl -L "$VIDEO_URL" -o output.mp4
```

### Pattern 2: Face Swap with WAnimate

```bash
curl -X POST https://api.atlascloud.ai/api/v1/model/generateVideo \
  -H "Authorization: Bearer $ATLAS_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "alibaba/wan-2.2/animate-mix",
    "image": "https://storage.com/person-face.jpg",
    "video": "https://storage.com/source-video.mp4",
    "mode": "wan-pro"
  }'
```

### Pattern 3: Generate Influencer Portrait

```bash
curl -X POST https://api.atlascloud.ai/api/v1/model/generateImage \
  -H "Authorization: Bearer $ATLAS_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "bytedance/seedream-v5.0-lite",
    "prompt": "Professional headshot of a fitness coach in their 30s, confident smile, gym background, photorealistic portrait",
    "size": "512x512",
    "n": 1
  }'
```

### Pattern 4: GPT-Image-2 with Reference

```bash
curl -X POST https://api.atlascloud.ai/api/v1/model/generateImage \
  -H "Authorization: Bearer $ATLAS_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "openai/gpt-image-2",
    "prompt": "Same person at the beach, casual pose",
    "image": "https://storage.com/reference-person.jpg",
    "size": "1024x1536",
    "quality": "medium"
  }'
```

## Pricing

Current pricing (check Atlas Cloud dashboard for latest):

| Model | Price |
|-------|-------|
| Seedance 2.0 | $0.127/s |
| Seedance 2.0 Fast | $0.101/s |
| WAN 2.7 | $0.10/s |
| Kling 3.0 Pro | ~$0.10/s |
| WAnimate 2.2 | ~$0.08/s |
| Seedream v5.0 Lite | ~$0.02/image |
| GPT-Image-2 | Varies by quality |

## Rate Limits

Atlas Cloud has rate limits based on account tier:
- Standard: ~10 concurrent generations
- Higher tiers: More concurrent, higher priority

Check response headers for rate limit info:
- `X-RateLimit-Limit`
- `X-RateLimit-Remaining`

## Error Handling

### Common Errors

| Status | Error | Cause |
|--------|-------|-------|
| 400 | `Bad Request` | Invalid parameters |
| 401 | `Unauthorized` | Invalid API key |
| 429 | `Rate Limited` | Too many requests |
| 500 | `Internal Error` | Atlas service error |

### Error Response

```json
{
  "error": "Invalid model",
  "message": "Model not found or not available"
}
```

## Integration with Video API

The Video API uses Atlas Cloud internally:
- `/api/v1/clone` → Seedance/WAN 2.7
- `/api/v1/video-reshoot` → Kling 3.0 Pro
- `/api/v1/deedit` → WAN 2.7 video-edit
- Daily viral swaps → WAnimate 2.2

Use Atlas Cloud API directly when you need:
- Custom parameters not exposed by Video API
- Direct control over generation
- Features not yet wrapped by Video API

**Note:** When calling through the Video API, Atlas Cloud rate limits are managed by the Video API's own rate limiting layer (60 req/min for heavy endpoints, 300 req/min for light). See [[video-api]] for details.

## Related Skills

- [[video-api]] - For high-level video operations
- [[video-analysis]] - For analysis before generation
- [[slideshow-api]] - For GPT-Image-2 slideshows
- [[onboarding-api]] - For influencer generation