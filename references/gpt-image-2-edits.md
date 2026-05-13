# GPT-Image-2 Image Editing Reference

## API Endpoint
```bash
curl -s \
  -X POST "https://api.openai.com/v1/images/edits" \
  -H "Authorization: Bearer $OPENAI_API_KEY" \
  -F "model=gpt-image-2" \
  -F "image[]=@input.png" \
  -F 'prompt=Edit this image so the subject is wearing a black leather jacket. Keep the face, pose, lighting, and background the same.' \
  | jq -r '.data[0].b64_json' | base64 --decode > edited.png
```

## Python Client — Single Image Edit
```python
from openai import OpenAI
import base64

client = OpenAI()

result = client.images.edit(
    model="gpt-image-2",
    image=open("input.png", "rb"),
    prompt="""
    Edit this image so the subject is wearing a black leather jacket.
    Keep the person's face, pose, lighting, and background the same.
    Make the edit realistic and seamless.
    """,
    size="1024x1024",
    quality="high",
)

image_base64 = result.data[0].b64_json
image_bytes = base64.b64decode(image_base64)

with open("edited.png", "wb") as f:
    f.write(image_bytes)
```

## Python Client — Multi-Image Edit (product + background reference)
```python
from openai import OpenAI
import base64

client = OpenAI()

prompt = """
Create a realistic product lifestyle image using the first image as the main product
and the second image as the background style reference. Preserve the product shape,
label, and color accurately.
"""

result = client.images.edit(
    model="gpt-image-2",
    image=[
        open("product.png", "rb"),
        open("background-reference.png", "rb"),
    ],
    prompt=prompt,
    size="1536x1024",
    quality="high",
)

with open("product-lifestyle.png", "wb") as f:
    f.write(base64.b64decode(result.data[0].b64_json))
```

## Python Client — Masked Edit
```python
from openai import OpenAI
import base64

client = OpenAI()

result = client.images.edit(
    model="gpt-image-2",
    image=open("input.png", "rb"),
    mask=open("mask.png", "rb"),
    prompt="Replace the masked area with a neon sign that says OPEN, matching the lighting of the scene.",
)

with open("masked-edit.png", "wb") as f:
    f.write(base64.b64decode(result.data[0].b64_json))
```

## Key Notes
- Returns `b64_json` in `result.data[0]`
- Supports multiple input images via `image[]` array
- Supports masks for region-specific edits
- Sizes: `1024x1024`, `1536x1024`, etc.
- Quality: `"high"`, `"medium"`
