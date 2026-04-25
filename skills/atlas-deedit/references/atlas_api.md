# Atlas Cloud API Reference

## Overview

Atlas Cloud provides a unified API for accessing 300+ AI models including Wan 2.7 for video editing.

**Base URL:** `https://api.atlascloud.ai`

**Authentication:** Bearer token in Authorization header
```
Authorization: Bearer $ATLASCLOUD_API_KEY
```

## Video Editing Endpoints

### Submit Video Edit Job

```
POST /api/v1/model/predict/
```

Submit a video editing job using Wan 2.7 video-edit model.

**Request Headers:**
```
Authorization: Bearer {api_key}
Content-Type: application/json
```

**Request Body:**
```json
{
  "model": "wan-2.7-videoedit",
  "inputs": {
    "input_video_urls": ["https://.../video.mp4"],
    "prompt": "Remove the watermark and add a sunset sky",
    "duration_seconds": 10,
    "resolution": "1080p",
    "aspect_ratio": "9:16",
    "reference_image_urls": ["https://.../style.jpg"]
  }
}
```

**Parameters:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `model` | string | Yes | Model slug: `wan-2.7-videoedit` |
| `inputs.input_video_urls` | array | Yes | Array of video URLs to edit |
| `inputs.prompt` | string | Yes | Natural language editing instruction |
| `inputs.duration_seconds` | int | No | Output duration (2-10s, default: 10) |
| `inputs.resolution` | string | No | `720p` or `1080p` (default: 720p) |
| `inputs.aspect_ratio` | string | No | `16:9`, `9:16`, `1:1`, `4:3`, `3:4` |
| `inputs.reference_image_urls` | array | No | Reference images for style/element guidance |
| `inputs.negative_prompt` | string | No | What to avoid in output |

**Response:**
```json
{
  "data": {
    "id": "pred_abc123",
    "status": "processing",
    "created_at": "2026-01-01T00:00:00Z"
  }
}
```

### Check Job Status

```
GET /api/v1/model/prediction/{prediction_id}
```

Poll for job completion status.

**Response (Processing):**
```json
{
  "data": {
    "id": "pred_abc123",
    "status": "processing",
    "created_at": "2026-01-01T00:00:00Z"
  }
}
```

**Response (Completed):**
```json
{
  "data": {
    "id": "pred_abc123",
    "status": "completed",
    "outputs": [
      "https://storage.atlascloud.ai/outputs/result.mp4"
    ],
    "metrics": {
      "predict_time": 45.2
    },
    "created_at": "2026-01-01T00:00:00Z",
    "completed_at": "2026-01-01T00:00:45Z"
  }
}
```

**Response (Failed):**
```json
{
  "data": {
    "id": "pred_abc123",
    "status": "failed",
    "error": "Error message here",
    "created_at": "2026-01-01T00:00:00Z"
  }
}
```

### Upload Media

```
POST /api/v1/media/upload/
```

Upload local files to Atlas Cloud storage (returns public URL).

**Request Headers:**
```
Authorization: Bearer {api_key}
Content-Type: multipart/form-data
```

**Request Body:**
```
file: <binary file data>
```

**Response:**
```json
{
  "data": {
    "url": "https://storage.atlascloud.ai/uploads/...",
    "filename": "video.mp4",
    "size": 1234567
  }
}
```

## Available Models

### Wan 2.7 Video Models

| Model Slug | Mode | Duration | Input | Use Case |
|------------|------|----------|-------|----------|
| `wan-2.7-t2v` | Text-to-Video | 2-15s | Text only | Generate video from description |
| `wan-2.7-i2v` | Image-to-Video | 2-15s | Image | Animate still image |
| `wan-2.7-videoedit` | Video Edit | 2-10s | Video + instruction | De-edit, remove/add elements |
| `wan-2.7-r2v` | Reference-to-Video | 2-10s | Reference images | Character consistent video |

### Other Video Models

- **Seedance 2.0** — Best for facial realism, up to 60s
- **Kling 3.0** — Best for cinematic narrative, 4K output

## Editing Instructions Guide

### Element Operations

| Goal | Example Prompt |
|------|---------------|
| Remove text | `"Remove all text overlays, captions, and watermarks"` |
| Remove object | `"Remove the red car in the background"` |
| Add element | `"Add a 'New' badge in the top right corner"` |
| Replace object | `"Replace the apple with an orange"` |
| Move object | `"Move the logo to the bottom left"` |

### Style Transformations

| Goal | Example Prompt |
|------|---------------|
| Anime style | `"Transform into hand-drawn anime style"` |
| Cinematic | `"Make this cinematic with film grain and color grading"` |
| Season change | `"Change to winter scene with snow"` |
| Time of day | `"Change to golden hour sunset lighting"` |
| Color grading | `"Apply teal and orange color grading"` |

### Quality Enhancements

| Goal | Example Prompt |
|------|---------------|
| Stabilize | `"Stabilize the shaky camera movement"` |
| Deblur | `"Make the blurry footage clearer and sharper"` |
| Upscale | `"Enhance resolution and add fine details"` |
| Colorize | `"Add color to this black and white footage"` |
| Restore | `"Remove scratches and restore this old film"` |

### Camera Controls

Use timestamp notation for multi-shot control:

```
"Shot 1 [0-3s] wide angle establishing shot. Shot 2 [3-6s] close-up of product. Shot 3 [6-10s] medium shot with hand interaction."
```

## Pricing

**Wan 2.7 Video Edit:**
- $0.10 per second
- 720p: 16 credits/second
- 1080p: 24 credits/second

**Comparison:**
- Wan 2.7: Best for editing, open weights available
- Seedance 2.0: Best for facial content ($0.081-0.10/s)
- Kling 3.0: Best for 4K cinematic (pricing varies)

## Error Handling

| Status Code | Meaning | Action |
|-------------|---------|--------|
| 200 | Success | Continue |
| 400 | Bad Request | Check request parameters |
| 401 | Unauthorized | Check API key |
| 429 | Rate Limited | Slow down requests |
| 500 | Server Error | Retry with backoff |

## Rate Limits

- Default: 10 requests per minute for video generation
- Contact support for increased limits

## Best Practices

1. **Upload before editing** — Local files must be uploaded first
2. **Shorter is better** — 5-10 second edits process faster and cheaper
3. **Specific instructions** — Be explicit about what to change
4. **Use references** — Reference images improve style consistency
5. **Poll patiently** — Video edits take 30-120 seconds typically
6. **Handle failures** — Always implement retry logic

## SDK Examples

### Python

```python
import requests
import time

API_KEY = os.environ["ATLASCLOUD_API_KEY"]
BASE_URL = "https://api.atlascloud.ai"

# Submit job
response = requests.post(
    f"{BASE_URL}/api/v1/model/predict/",
    headers={"Authorization": f"Bearer {API_KEY}"},
    json={
        "model": "wan-2.7-videoedit",
        "inputs": {
            "input_video_urls": ["https://.../input.mp4"],
            "prompt": "Remove the text overlay",
            "duration_seconds": 8
        }
    }
)

prediction_id = response.json()["data"]["id"]

# Poll for result
while True:
    status_resp = requests.get(
        f"{BASE_URL}/api/v1/model/prediction/{prediction_id}",
        headers={"Authorization": f"Bearer {API_KEY}"}
    )
    status = status_resp.json()["data"]["status"]
    
    if status == "completed":
        output_url = status_resp.json()["data"]["outputs"][0]
        print(f"Done: {output_url}")
        break
    elif status == "failed":
        print("Failed")
        break
    
    time.sleep(5)
```

### cURL

```bash
# Submit edit
curl -X POST https://api.atlascloud.ai/api/v1/model/predict/ \
  -H "Authorization: Bearer $ATLASCLOUD_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "wan-2.7-videoedit",
    "inputs": {
      "input_video_urls": ["https://.../video.mp4"],
      "prompt": "Remove the watermark",
      "duration_seconds": 10
    }
  }'

# Check status
curl https://api.atlascloud.ai/api/v1/model/prediction/{prediction_id} \
  -H "Authorization: Bearer $ATLASCLOUD_API_KEY"
```
