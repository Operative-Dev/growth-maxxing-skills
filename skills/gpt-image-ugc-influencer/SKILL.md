---
name: gpt-image-ugc-influencer
description: >
  Generate photorealistic UGC (user-generated content) influencer images using GPT-Image-2
  that look like authentic, candid photos from real social media creators. Use this skill
  whenever the task involves creating influencer-style imagery, lifestyle content,
  branded UGC photos, social media campaign visuals, or any scenario requiring a
  photorealistic human subject in a natural, candid setting. Triggers on keywords:
  UGC, influencer image, lifestyle photo, content creator, branded content, social
  media photo, candid portrait, product showcase with model, or any request to
  generate realistic people in real-world settings. NOT for illustrations, anime,
  3D renders, or stylized art.
license: Proprietary
---

# GPT-Image-2 UGC Influencer Skill

Generate photorealistic, UGC-style influencer images using GPT-Image-2 that appear as authentic, candid social media content shot on a phone camera.

## Core Workflow

1. **Lock the character** — Define consistent physical traits for the influencer
2. **Define the scene** — Set location, time, and atmosphere
3. **Build the prompt** — Use the structured JSON schema, then convert to a natural-language GPT-Image-2 prompt
4. **Generate** — Call `generate_image` with the assembled prompt
5. **Iterate** — Preserve `character_lock` across all generations for the same campaign

## Character Locking (Mandatory for Campaigns)

For any multi-image campaign featuring the same influencer, reuse an identical `character_lock` block. Only scene, outfit, action, and environment change between shots.

**Character lock fields:**

| Field | Guidance |
|-------|----------|
| `age` | Specific range, e.g., "mid-late 20s (clearly adult)" |
| `gender_presentation` | "feminine", "masculine", "androgynous" |
| `skin_tone` | Descriptive: "fair", "medium olive", "deep brown", "warm golden" |
| `hair.color` | Specific shade: "honey blonde", "jet black", "auburn brown" |
| `hair.style` | Be precise: "soft loose waves, side-parted, polished volume" |
| `eyes` | Specific color: "hazel", "dark brown", "light blue-gray" |
| `face.shape` | "oval", "heart", "round", "square", "oblong" |
| `face.features` | Distinguishing traits: "delicate nose, high cheekbones, full lips" |
| `face.skin` | Texture note: "smooth with natural glow", "freckled", "warm undertone" |
| `body.type` | "slim", "athletic", "curvy", "petite", "tall and lean" |
| `body.framing` | How much body shows: "upper body portrait", "full body", "waist-up" |

## Scene Construction

For each new image, define:

- **Location** — Specific and vivid: "upscale restaurant booth", "sunlit rooftop gym", "coastal cafe patio"
- **Time** — Time of day with lighting implications: "golden hour", "late afternoon", "blue hour evening"
- **Atmosphere** — Mood keywords: "warm and intimate", "energetic and bright", "cozy and relaxed"

## The Complete Prompt Structure

Read `references/prompt-schema.md` for the full JSON schema. The schema has these top-level sections:

| Section | Purpose |
|---------|---------|
| `meta` | Camera, lens, resolution, aspect ratio, style tags |
| `character_lock` | Fixed identity (reuse across campaign) |
| `scene` | Location, time, atmosphere |
| `camera_perspective` | POV, distance, angle, framing, focus |
| `subject` | Action, pose, outfit, hair/makeup |
| `environment` | Interior details, lighting, background treatment |
| `vibe` | Mood, energy, content category |
| `photography_rules` | Composition, camera specs, authenticity guardrails |

## Converting JSON to GPT-Image-2 Prompt

GPT-Image-2 uses natural language prompts, not JSON. Convert the structured schema into a flowing paragraph following this order:

1. **Camera & lens** (from `meta` + `photography_rules.camera_specs`)
2. **Subject description** (from `character_lock` + `subject`)
3. **Action & pose** (from `subject.action` + `subject.pose`)
4. **Outfit & accessories** (from `subject.outfit`)
5. **Hair & makeup** (from `subject.hair_makeup`)
6. **Environment** (from `environment.interior_details`)
7. **Lighting** (from `environment.lighting`)
8. **Camera perspective** (from `camera_perspective`)
9. **Background** (from `environment.background`)
10. **Vibe & mood** (from `vibe`)
11. **Authenticity rules** (from `photography_rules.authenticity` + `photography_rules.realism`)

## Prompt Assembly Rules

- **Start with the camera** — "iPhone 15 Pro, 24mm wide, portrait mode"
- **Use specific brands sparingly** — Generic is safer: "luxury sedan" vs "Mercedes S-Class"
- **Emphasize naturalness** — Words like "candid", "unposed", "natural skin texture", "soft shadows"
- **Specify focus behavior** — "sharp focus on subject, softly blurred background"
- **End with vibe** — Finish on mood keywords to guide the emotional tone

### Prompt Formatting

Format the final natural-language prompt with **clear paragraph breaks** between major sections. Group related details together. Do not output a single dense block of text.

Use this paragraph structure:

**Paragraph 1 — Camera & Technical:** iPhone model, lens, camera mode, distance, angle, focus behavior.

**Paragraph 2 — Subject Description:** Character physical traits from `character_lock` (age, hair, skin, face, body type).

**Paragraph 3 — Action & Pose:** What the subject is doing, hand positions, posture, head tilt, gaze direction, expression.

**Paragraph 4 — Outfit & Styling:** Clothing, jewelry, accessories, notable details.

**Paragraph 5 — Environment & Lighting:** Location specifics, interior details, light sources, shadow quality, background blur.

**Paragraph 6 — Vibe & Authenticity:** Mood keywords, candid feel, skin texture callout, exclusion language.

Guidelines:
- Keep each paragraph to 2-4 sentences
- Separate paragraphs with a blank line
- Vary sentence rhythm — mix short punchy details with flowing descriptions
- The final prompt should read like a vivid scene description, not a specification sheet

### Prompt Length

Aim for **150-400 words** in the final natural-language prompt sent to `generate_image`.
- Under 150 words: usually too vague, lacks the specificity that makes UGC feel authentic
- Over 400 words: risk of truncation or information overload; the model may lose focus on key details

If your assembled prompt exceeds 400 words, trim by:
1. Removing redundant adjectives (keep only the most specific one)
2. Collapsing detailed pose descriptions into flowing natural language
3. Keeping `character_lock` as a reference; only include the most scene-relevant traits in the prompt body

### No Meta-Commentary in Final Prompt

The prompt passed to `generate_image` must contain **only the image description**. Never include:
- Design rationale or explanations ("This prompt emphasizes...")
- Section headers or labels ("Subject:", "Environment:", "[Paragraph 3]")
- Notes to yourself ("TODO: adjust skin tone", "could also try...")
- Markdown formatting (bullet points, headers, code blocks)

If you want to explain your choices to the user, do so **before or after** the `generate_image` call, not inside the prompt itself.

## Aspect Ratios by Platform

| Platform | Ratio | Use Case | Framing Guidance |
|----------|-------|----------|-----------------|
| Instagram Feed | 4:5 | Portrait posts | Waist-up or full body, moderate detail density |
| Instagram Stories / Reels / TikTok | 9:16 | Full-screen vertical | Tighter framing (upper body), subject fills more of frame |
| Instagram Carousel (multi) | 4:5 or 1:1 | Swipeable series | Consistent framing and character position across series |
| Twitter/X | 16:9 or 4:5 | Timeline posts | Standard portrait, subject left or center |
| LinkedIn | 1.91:1 or 4:5 | Professional content | Polished but still candid, no extreme angles |
| YouTube Thumbnail | 16:9 | Thumbnails | Face fills ~30% of frame, strong eye contact, high contrast |
| Pinterest | 2:3 | Pins | Full outfit or scene visible, aspirational styling |

## Niche Templates

Read `references/niche-templates.md` for pre-built scene templates across categories:

- **Dining & Restaurants** — cafe, fine dining, brunch, bar
- **Fitness & Wellness** — gym, yoga, running, healthy cooking
- **Travel & Hospitality** — hotel, airport, sightseeing, beach
- **Fashion & Beauty** — OOTD, makeup tutorial, skincare routine, shopping
- **Lifestyle & Home** — morning routine, WFH, cooking, reading
- **Tech & Products** — unboxing, desk setup, product review

Each template includes a ready-to-adapt `scene`, `environment`, and `vibe` block.

## Quality Checklist

Before generating, verify:

- [ ] Character lock is defined and consistent (if campaign)
- [ ] Camera specs feel "phone camera", not DSLR/pro
- [ ] Subject action is natural and unposed
- [ ] Lighting description matches the time of day
- [ ] Background has enough detail to feel real but stays blurred
- [ ] At least one foreground element adds depth (menu, coffee cup, phone, product)
- [ ] Skin texture is explicitly marked as natural (not flawless/plastic)
- [ ] Vibe words match the brand/campaign tone

## Example: Restaurant Shot

The user-provided example at `references/example-restaurant.json` demonstrates a complete upscale restaurant portrait. Use it as the gold standard for prompt depth and specificity.

## Common Mistakes to Avoid

1. **"Professional photoshoot" language** — Kills the UGC feel. Use "candid", "casual snap", "friend taking a photo"
2. **Overposed subjects** — Specify relaxed posture, natural hand positions, off-camera gaze
3. **Flawless skin** — Always include "natural skin texture", "visible pores", "soft imperfections"
4. **Generic backgrounds** — Add specific architectural or environmental details
5. **Missing foreground** — A foreground object (menu, cup, phone) adds crucial depth realism
6. **Wrong camera framing** — Phone shots are slightly imperfect; specify "slightly above eye level", "casual angle"
7. **Missing exclusion language** — Embed what you don't want directly in the prompt:
   - "not a professional photoshoot, no studio lighting"
   - "no heavy makeup, no filters, no airbrushing"
   - "not posed or staged, candid casual snap"
   - "no logos or brand names visible on clothing"
   - "no perfect symmetry, natural slight imperfections"

## Character Cards (Model Sheets)

For campaign-level consistency, reference the influencer's character card when generating UGC images. Character cards provide a visual reference board showing multiple views, poses, expressions, and accessories.

### What Character Cards Provide

Each character card contains:

| Field | Purpose |
|-------|----------|
| `signature_outfit` | The consistent "uniform" for this influencer across UGC shots |
| `signature_accessories` | Props that can appear in shots, categorized by type |
| `expression_notes` | Guidance for what each expression should convey |
| `pose_notes` | Dynamic/action pose descriptions |
| `brand_alignment` | Which brand categories this influencer works best for |

### Loading Character Card Data

Character card data is stored in:

- `influencers/character-cards.json` — Full metadata for all 10 influencers
- `influencers/character-cards-template.json` — Outfit/accessory configs
- `influencers/roster.json` — Each influencer has a `character_card` reference

To use character card data:

```python
import json

# Load roster
roster = json.load(open('influencers/roster.json'))
influencer = next(i for i in roster['influencers'] if i['id'] == 'marcus')

# Check if character card is enabled
if influencer.get('character_card', {}).get('enabled'):
    card_data_id = influencer['character_card']['card_data_id']
    
    # Load full character card data
    cards = json.load(open('influencers/character-cards.json'))
    card_data = cards['cards'][card_data_id]
    
    # Use signature outfit
    outfit = card_data['signature_outfit']
    accessories = card_data['signature_accessories']
```

### Character Card Integration in Prompts

When generating for an influencer with a character card, use the signature outfit and accessories in your prompt.

**Before (without character card):**

```
outfit: casual streetwear, trendy, modern
```

**After (with character card for Marcus):**

```
outfit: Fitted heather gray crew neck t-shirt, slim dark jeans, clean white sneakers. Wearing minimal black watch and optional black frame glasses. Colors: heather gray, black, navy accents.
```

**Before (without character card):**

```
subject holding a phone, casual tech vibe
```

**After (with character card for Marcus):**

```
subject holding latest iPhone, AirPods Pro case visible nearby, slim black backpack over one shoulder. Reusable insulated water bottle in hand.
```

### Expression Matching

Use `expression_notes` to guide the emotional tone:

```python
# Match expression to scene mood
mood = 'professional'  # from scene context
expression_map = {
    'professional': 'serious',
    'friendly': 'happy',
    'relaxed': 'neutral',
    'focused': 'focused'
}
expression_key = expression_map.get(mood, 'neutral')
expression_guidance = card_data['expression_notes'][expression_key]
```

Example expression guidance for Marcus:

- `neutral`: "Calm, approachable, slight hint of thoughtfulness"
- `happy`: "Warm genuine smile, slight crinkle at eyes"
- `focused`: "Deep concentration, slight furrow, determined"

### Brand Alignment

Check `brand_alignment` to ensure influencer fits the campaign:

```python
# Verify brand fit
campaign_brand = 'growthmaxxing'
best_for = card_data['brand_alignment']['best_for']

if campaign_brand in best_for:
    print(f"✓ {influencer['name']} is a good fit for {campaign_brand}")
else:
    print(f"⚠ {influencer['name']} may not be ideal for {campaign_brand}")
    print(f"   Best for: {best_for}")
```

### Character Card-Aware Prompt Building

Full workflow for building a prompt with character card data:

1. **Load character card data** for the influencer
2. **Use signature outfit** as the base outfit description
3. **Select context-appropriate accessories** based on scene
4. **Match expression** to scene mood using expression_notes
5. **Verify brand fit** using brand_alignment

Example integration:

```
# Step 1: Load data
card_data = load_character_card('marcus')

# Step 2: Base outfit
outfit = card_data['signature_outfit']
outfit_desc = f"{outfit['top']}, {outfit['bottom']}, {outfit['footwear']}."

# Step 3: Select accessories for tech cafe scene
scene_type = 'tech_cafe'
relevant_accessories = [a for a in card_data['signature_accessories'] 
                        if a['type'] in ['tech', 'lifestyle']]
accessories_desc = "holding smartphone, AirPods Pro case on table, coffee cup nearby"

# Step 4: Match expression (professional tech scene)
expression = card_data['expression_notes']['focused']

# Step 5: Assemble into prompt
subject_block = f"{outfit_desc} {accessories_desc}. Expression: {expression}."
```

### When to Use Character Cards

**Use character cards when:**
- Generating a multi-image campaign for the same influencer
- Ensuring outfit consistency across shots
- Matching influencer archetype to brand message
- Including signature accessories as props

**Skip character cards when:**
- Single one-off image generation
- Exploring a completely different style/aesthetic
- Testing new outfit concepts outside signature style

### Character Card Files

| File | Content |
|------|---------|
| `influencers/character-cards.json` | Full metadata: outfit, accessories, expressions, brand alignment |
| `influencers/character-cards-template.json` | Outfit/accessory configs for generation |
| `influencers/cards/*.jpg` | Generated character card images |
| `skills/.../references/character-card-prompt-template.md` | Template for generating cards |

### Generating Character Cards

To generate character cards, use the script:

```bash
# Generate one card
python influencers/scripts/generate-character-cards.py --influencer marcus

# Generate all cards
python influencers/scripts/generate-character-cards.py --all

# Preview without generating
python influencers/scripts/generate-character-cards.py --dry-run --all
```

See `references/character-card-prompt-template.md` for prompt structure details.
