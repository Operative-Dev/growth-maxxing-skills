# UGC Influencer Prompt Schema

The complete JSON structure for designing GPT-Image-2 UGC prompts. Not all fields are required for every shot — omit what does not apply.

## Top-Level Structure

```json
{
  "meta": { ... },
  "character_lock": { ... },
  "scene": { ... },
  "camera_perspective": { ... },
  "subject": { ... },
  "environment": { ... },
  "vibe": { ... },
  "photography_rules": { ... }
}
```

---

## `meta` — Capture Metadata

```json
{
  "quality": "ultra photorealistic",
  "resolution": "8k",
  "camera": "iPhone 15 Pro",
  "lens": "24mm wide",
  "aspect_ratio": "4:5",
  "style": "natural portrait, warm ambient lighting, candid lifestyle, shallow depth of field"
}
```

| Field | Type | Description |
|-------|------|-------------|
| `quality` | string | Always "ultra photorealistic" |
| `resolution` | string | "8k" or "4k" |
| `camera` | string | Phone model for UGC feel: "iPhone 15 Pro", "Samsung Galaxy S24", "iPhone 14" |
| `lens` | string | Phone lens: "24mm wide", "13mm ultra-wide", "77mm telephoto" |
| `aspect_ratio` | string | Target ratio: "4:5", "9:16", "16:9", "1:1" |
| `style` | string | Comma-separated style keywords |

**Camera options by vibe:**

| Vibe | Camera | Lens |
|------|--------|------|
| Casual everyday | iPhone 15 Pro | 24mm wide |
| Travel scenic | iPhone 15 Pro | 13mm ultra-wide |
| Portrait / beauty | iPhone 15 Pro | 77mm telephoto / Portrait mode |
| Android user feel | Samsung Galaxy S24 | 24mm wide |

---

## `character_lock` — Fixed Identity (Campaign-Level)

Reuse this block identically across every image in a campaign. See SKILL.md for field guidance.

```json
{
  "age": "mid-late 20s",
  "gender_presentation": "feminine",
  "skin_tone": "fair",
  "hair": {
    "color": "light blonde",
    "style": "soft loose waves, side-parted"
  },
  "eyes": "light blue-gray",
  "face": {
    "shape": "oval",
    "features": "soft refined features, delicate nose",
    "skin": "smooth natural complexion"
  },
  "body": {
    "type": "slim",
    "framing": "upper body seated portrait"
  }
}
```

---

## `scene` — Setting & Atmosphere

```json
{
  "location": "upscale restaurant booth",
  "time": "late afternoon",
  "atmosphere": "warm, elegant, intimate"
}
```

| Field | Tips |
|-------|------|
| `location` | Be specific. "Third-wave coffee shop with exposed brick" beats "cafe" |
| `time` | Include lighting implication: "golden hour — warm side lighting" |
| `atmosphere` | 3-4 mood words max. These guide the overall emotional tone |

---

## `camera_perspective` — Viewer Position

```json
{
  "pov": "seated across the table",
  "camera_mode": "standard iPhone photo",
  "distance": "1-1.5 meters",
  "angle": "straight-on slightly above table level",
  "framing": "vertical portrait, subject centered slightly right",
  "focus": "sharp focus on subject, softly blurred background",
  "depth": "natural shallow depth of field"
}
```

| Field | Common Values |
|-------|---------------|
| `pov` | "friend sitting next to them", "across the table", "standing 2 meters away", "selfie arm's length" |
| `camera_mode` | "standard iPhone photo", "Portrait mode", "0.5x ultra-wide casual snap" |
| `distance` | "arm's length (selfie)", "1 meter", "2-3 meters", "across the room" |
| `angle` | "slightly above eye level", "straight-on", "low angle looking up", "candid from the side" |
| `framing` | Composition notes: "subject left third", "centered", "environmental with lots of background" |
| `focus` | "face sharp, background soft", "subject and product sharp, rest blurred" |
| `depth` | "shallow depth of field", "deep focus everything sharp", "natural phone bokeh" |

---

## `subject` — Action, Pose, Appearance

### Full Structure

```json
{
  "action": "sitting in a booth, lightly touching her hair, looking off to the side",
  "pose": {
    "position": "seated upright in brown leather booth",
    "posture": "elegant, relaxed, poised",
    "left_hand": "resting on table near menu",
    "right_hand": "raised near ear, adjusting hair",
    "head": {
      "tilt": "slight turn to the right",
      "gaze": "looking away from camera, thoughtful"
    },
    "expression": "gentle closed-mouth smile, calm and confident"
  },
  "outfit": {
    "top": { "type": "fitted V-neck", "color": "ivory", "fit": "sleek tailored" },
    "bottom": { "type": "high-waisted trousers", "color": "camel" },
    "jewelry": { "earrings": "small gold hoops", "necklace": "delicate chain" },
    "other_details": ["white manicure", "gold bracelet"]
  },
  "hair_makeup": {
    "hair": "soft blonde waves with smooth finish",
    "makeup": "natural glam, luminous skin, soft pink-nude lips"
  }
}
```

### Outfit Field Flexibility

The outfit object adapts to the scene. Use whichever fields apply:

```json
// Dining scene
"outfit": {
  "dress": { "type": "long-sleeve V-neck midi", "color": "black", "fabric": "crepe" },
  "jewelry": { "earrings": "pearl studs" }
}

// Fitness scene
"outfit": {
  "top": { "type": "sports bra", "color": "sage green", "brand_style": "minimalist seamless" },
  "bottom": { "type": "high-waist leggings", "color": "sage green" },
  "footwear": { "type": "white trainers" }
}

// Beach scene
"outfit": {
  "swimwear": { "type": "triangle bikini", "color": "terracotta", "texture": "ribbed" },
  "coverup": { "type": "linen shirt dress", "color": "white" }
}
```

---

## `environment` — Surroundings & Lighting

```json
{
  "interior_details": [
    "brown tufted leather booth",
    "wooden table and paneling",
    "exposed wooden ceiling beams"
  ],
  "lighting": {
    "type": "warm natural indoor ambient mixed with soft architectural lighting",
    "effect": "gentle flattering glow on skin",
    "shadows": "soft natural shadows, no harsh contrast"
  },
  "background": {
    "clarity": "softly blurred but recognizable",
    "elements": "glass partition, candle, wood beams, plants"
  }
}
```

| Field | Tips |
|-------|------|
| `interior_details` | 5-8 specific elements. These ground the image in a real place |
| `lighting.type` | Describe sources: "overhead fluorescents + window light", "string lights + sunset glow" |
| `lighting.effect` | How it hits the subject: "rim light on hair", "soft fill on face" |
| `lighting.shadows` | "soft and diffused", "gentle under-eye shadows", "no hard shadows" |
| `background.clarity` | Blur level: "softly blurred", "recognizable but out of focus", "slightly soft" |
| `background.elements` | What you can still make out in the blur |

---

## `vibe` — Mood & Content Category

```json
{
  "mood": "elegant, feminine, refined, quietly luxurious",
  "energy": "soft confidence, date-night chic",
  "content": "candid upscale restaurant portrait"
}
```

| Field | Purpose |
|-------|---------|
| `mood` | 3-5 adjectives for emotional tone |
| `energy` | The "feel" of the content: "high energy workout", "chill Sunday morning", "productive boss energy" |
| `content` | Content category label: "skincare routine GRWM", "airport travel vlog still", "brunch OOTD" |

---

## `photography_rules` — Quality Guardrails

```json
{
  "composition": {
    "foreground_interest": "menu visible at bottom of frame",
    "subject_priority": "subject is clear focal point",
    "balance": "architecture frames subject symmetrically"
  },
  "camera_specs": {
    "mode": "standard iPhone portrait capture",
    "focus": "face and upper body sharp",
    "exposure": "balanced for warm indoor lighting"
  },
  "authenticity": {
    "natural_skin_texture": true,
    "realistic_lighting": true,
    "no_heavy_post_processing": true,
    "candid_luxury_feel": true
  },
  "realism": {
    "skin": "natural texture, soft highlights, visible pores",
    "lighting": "true warm indoor light behavior",
    "colors": "rich wood tones, cream fabric, warm golden ambience",
    "sharpness": "crisp subject with natural background falloff"
  }
}
```

The `authenticity` block is critical. These booleans map to explicit prompt language that prevents the AI from producing overly polished, "magazine" looks.

### Mapping Authenticity Booleans to Prompt Language

When `authenticity.natural_skin_texture: true`, include:
> "natural skin texture, visible pores, soft imperfections, no flawless or plastic skin"

When `authenticity.realistic_lighting: true`, include:
> "natural phone camera lighting, no studio flashes, no professional lighting setup"

When `authenticity.no_heavy_post_processing: true`, include:
> "no filters, no heavy editing, no airbrushing, authentic phone photo quality"

When `authenticity.candid_luxury_feel: true`, include:
> "candid casual snap, not a professional photoshoot, natural phone camera quality"

These phrases should be woven into the final paragraph (Vibe & Authenticity) of the assembled prompt.

---

## Optional Fields

Add these when relevant:

### `product_placement` — For branded content

```json
{
  "product": "glass bottle of green juice",
  "placement": "held in left hand at chest level",
  "visibility": "label clearly visible, naturally angled toward camera",
  "integration": "looks like a casual sip, not a posed ad"
}
```

### `companion` — For two-person shots

```json
{
  "relationship": "friend sitting across",
  "visibility": "partial — hands and forearms visible reaching for drinks",
  "interaction": "casual conversation body language"
}
```
