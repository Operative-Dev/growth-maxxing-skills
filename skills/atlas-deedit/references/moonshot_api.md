# Moonshot (Kimi) API Reference

## Overview

Moonshot AI provides access to the Kimi K2.5 model with vision capabilities. This is used by the video analyzer for pre-edit content analysis.

**Base URL:** `https://api.moonshot.cn/v1`

**Documentation:** https://platform.moonshot.cn/docs

## Authentication

API key can be provided via:
- Environment variable: `MOONSHOT_API_KEY`
- Direct parameter in code

```python
import os
from openai import OpenAI

client = OpenAI(
    api_key=os.environ["MOONSHOT_API_KEY"],
    base_url="https://api.moonshot.cn/v1"
)
```

## Video Analysis API

### Model

**Recommended model:** `kimi-k2-5`
- Vision capabilities for image/frame analysis
- Strong at content understanding and instruction generation
- Supports JSON output mode

### Request Format

```python
response = client.chat.completions.create(
    model="kimi-k2-5",
    messages=[{
        "role": "user",
        "content": [
            # Multiple images (frames)
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,..."}},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,..."}},
            # Text prompt
            {"type": "text", "text": "Analyze these video frames and..."}
        ]
    }],
    temperature=0.3,
    response_format={"type": "json_object"}
)
```

### Parameters

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `model` | string | required | Model ID, e.g. `kimi-k2-5` |
| `messages` | array | required | Conversation messages |
| `temperature` | float | 0.7 | Randomness (0-1). Lower = more consistent |
| `response_format` | object | null | Set `{"type": "json_object"}` for structured output |
| `max_tokens` | int | auto | Maximum tokens in response |

### Image Format

Images must be base64-encoded JPEG:

```python
import cv2
import base64

# Read image
frame = cv2.imread("frame.jpg")

# Encode to JPEG
_, buffer = cv2.imencode('.jpg', frame)
base64_image = base64.b64encode(buffer).decode('utf-8')

# Create data URL
data_url = f"data:image/jpeg;base64,{base64_image}"
```

**Image size recommendations:**
- Max dimension: 1080px recommended
- Quality: 85% JPEG balance
- Format: JPEG (smaller than PNG for API)

### Response Format

```json
{
  "id": "chatcmpl-abc123",
  "object": "chat.completion",
  "created": 1234567890,
  "model": "kimi-k2-5",
  "choices": [{
    "index": 0,
    "message": {
      "role": "assistant",
      "content": "{\"video_type\": \"product_ad\", ...}"
    },
    "finish_reason": "stop"
  }],
  "usage": {
    "prompt_tokens": 1234,
    "completion_tokens": 567,
    "total_tokens": 1801
  }
}
```

### Error Handling

| Status | Meaning | Action |
|--------|---------|--------|
| 401 | Invalid API key | Check `MOONSHOT_API_KEY` |
| 429 | Rate limit | Add delay between requests |
| 400 | Bad request | Check image format/size |
| 500 | Server error | Retry with backoff |

### Rate Limits

- Default: 20 requests per minute
- Image analysis: Counts as single request regardless of frame count
- Contact support for increased limits

## Pricing

As of 2026:

| Model | Input (text) | Input (image) | Output |
|-------|--------------|---------------|--------|
| kimi-k2-5 | ¥X / 1K tokens | ¥X / image | ¥X / 1K tokens |

Video analysis cost estimate:
- 8 frames + analysis prompt: ~¥X-¥Y per video
- Much cheaper than trial-and-error video edits

## Best Practices

### Frame Selection

- **8 frames** — Good for videos up to 30 seconds
- **12 frames** — Recommended for longer or complex videos
- **4 frames** — Quick check for simple videos

Distribute evenly across timeline:
```python
total_frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)
num_samples = 8
positions = [int(i * total_frames / num_samples) for i in range(num_samples)]
```

### Prompt Engineering

**Be specific about output format:**
```
Provide your analysis in this exact JSON format:
{
  "video_type": "product_ad|testimonial|...",
  "scene_breakdown": [...],
  ...
}
```

**Request specific detection:**
```
Identify all watermarks, text overlays, and brand logos visible in frames.
```

### Temperature Settings

| Use Case | Temperature | Why |
|----------|-------------|-----|
| Consistent analysis | 0.1-0.3 | Same video → similar results |
| Creative suggestions | 0.5-0.7 | More varied edit ideas |
| Template selection | 0.2 | Reliable classification |

## Example: Full Analysis Request

```python
import os
from openai import OpenAI
import cv2
import base64

# Initialize
client = OpenAI(
    api_key=os.environ["MOONSHOT_API_KEY"],
    base_url="https://api.moonshot.cn/v1"
)

# Extract and encode frames
cap = cv2.VideoCapture("video.mp4")
frames = []
for i in range(8):
    pos = int(i * cap.get(cv2.CAP_PROP_FRAME_COUNT) / 8)
    cap.set(cv2.CAP_PROP_POS_FRAMES, pos)
    ret, frame = cap.read()
    if ret:
        _, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        frames.append(base64.b64encode(buffer).decode())
cap.release()

# Build request
content = []
for f in frames:
    content.append({
        "type": "image_url",
        "image_url": {"url": f"data:image/jpeg;base64,{f}"}
    })

content.append({
    "type": "text",
    "text": """Analyze these video frames. 
    Identify: video type, watermarks, text overlays, quality issues.
    Provide scene breakdown and edit recommendations.
    Return as JSON."""
})

# Send request
response = client.chat.completions.create(
    model="kimi-k2-5",
    messages=[{"role": "user", "content": content}],
    temperature=0.3,
    response_format={"type": "json_object"}
)

# Parse result
import json
analysis = json.loads(response.choices[0].message.content)
print(analysis)
```

## Integration with Batch Processing

The analyzer generates configs compatible with `batch_process_scenes.py`:

```python
# 1. Analyze
analysis = analyzer.analyze_video("input.mp4")
config = analyzer.generate_batch_config(analysis)

# 2. Save
with open("config.json", "w") as f:
    json.dump(config, f)

# 3. Process
# batch_process_scenes.py reads the config and executes
```

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Large frames rejected | Resize to max 1080px before encoding |
| JSON parse fails | Check `response_format` is set correctly |
| Inconsistent results | Lower temperature (0.1-0.2) |
| Missing elements in analysis | Add explicit "list all X" to prompt |
| Slow responses | Reduce frame count or image size |
| Cost too high | Use fewer frames or lower quality JPEG |

## Resources

- **Platform:** https://platform.moonshot.cn/
- **Docs:** https://platform.moonshot.cn/docs
- **Model info:** Kimi K2.5 with vision capabilities
