# Character Card Generation Prompt Template

Use this template for generating character cards with GPT-Image-2.

## Template Overview

Character cards are multi-panel reference sheets showing:
1. Full-body front view
2. Full-body back view
3. Full-body side profile
4. Dynamic action pose
5. Facial expressions row (5 close-ups)
6. Accessories row

These cards provide consistent visual references for UGC campaigns.

---

## Base Prompt Structure

```
Create a polished character card / model sheet for [INFLUENCER_NAME].

Goal: A premium influencer-style character reference board that feels like a professional fashion / character design sheet.

Identity preservation:
• Face: [FACE_DESCRIPTION_FROM_ROSTER]
• Hair: [HAIR_DESCRIPTION_FROM_ROSTER]
• Skin tone: [SKIN_TONE]
• Standout features: [ANY_UNIQUE_MARKS/TATTOOS/ETC]

Board layout:
Design a wide horizontal character reference sheet (16:9 aspect ratio) with a clean, structured composition on a soft light gray studio background with thin white divider lines between sections.

Include these sections:
1. Full-body front view - standing straight, arms slightly away from body
2. Full-body back view - showing outfit from behind
3. Full-body side profile - facing left or right
4. Dynamic action pose - [ACTION_POSE_DESCRIPTION]
5. Facial expressions row - 5 close-up headshots: NEUTRAL, SERIOUS, HAPPY, SAD, FOCUSED
6. Accessories row - [ACCESSORIES_LIST]

Styling:
• Premium editorial / fashion model sheet aesthetic
• Crisp studio lighting, high detail, clean shadows, neutral light gray backdrop
• Modern minimalist graphic design presentation
• Semi-realistic, highly polished rendering
• Consistent outfit across all full-body views: [OUTFIT_DESCRIPTION]

Typography:
Add small clean labels in white or soft off-white sans-serif all caps:
• FRONT VIEW, BACK VIEW, SIDE PROFILE, ACTION POSE, FACIAL EXPRESSIONS, ACCESSORIES

Composition:
• Wide horizontal layout (16:9)
• Balanced spacing with thin white divider lines
• Clean premium presentation
• Feels like a modern anime/game/fashion character sheet

Quality: Ultra-detailed, 8K, professional character design reference
```

---

## Prompt Construction Rules

### 1. Identity Preservation (CRITICAL)

**Always use the full roster prompt for identity:**
- Copy the entire `prompt` field from `roster.json` for the influencer
- This ensures facial features, hair, skin texture, and distinguishing marks are preserved
- The roster prompt is a detailed headshot description — this anchors the character

**Example identity block:**
```
Identity preservation:
Candid headshot of a 26 year old East Asian man, short styled black hair with slight fade on sides, clean shaven. Mid-conversation expression, mouth slightly open. Visible pores on nose and forehead, faint under-eye circles, a couple small marks on jawline. Slightly wrinkled heather gray crew neck t-shirt. White background. Shot on Canon EOS R5, 85mm f/1.4, soft window light from left casting gentle shadow under jaw. Subtle film grain, natural skin tones, not retouched.
```

### 2. Outfit Configuration

**Load from `character-cards-template.json`:**
- Use the `outfit` field for all full-body views
- Ensure consistency: same outfit in front, back, side, and action pose

**Outfit examples by influencer:**

| Influencer | Signature Outfit |
|------------|------------------|
| marcus | Fitted heather gray crew neck, slim dark jeans, clean white sneakers, minimal black watch |
| aisha | Fitted black turtleneck, high-waisted trousers, gold hoop earrings |
| jake | Navy crew neck tee, dark denim, casual boots, leather bracelet |
| priya | Olive green crew neck, tailored trousers, delicate jewelry |
| tyler | White crew neck, light wash jeans, casual sneakers, minimal watch |
| maya | Rust orange top, casual jeans, small nose stud, natural jewelry |
| kai | Charcoal gray henley, dark jeans, clean minimalist sneakers |
| sofia | White fitted v-neck, light denim, warm approachable style |
| devin | Black bomber jacket over white tee, well-groomed beard |
| emma | Light blue chambray button-up, platinum blonde bob |

### 3. Action Poses

**Match action pose to influencer archetype:**

| Influencer | Action Pose |
|------------|-------------|
| marcus | Walking while checking phone, or gesturing while explaining |
| aisha | Mid-stride walking confidently, or adjusting hair while laughing |
| jake | Leaning against wall with relaxed posture, or mid-conversation gesture |
| priya | Walking with purpose, or typing on laptop at cafe |
| tyler | Looking at phone while walking, or pointing at something interesting |
| maya | Laughing mid-conversation, or expressive hand gesture while talking |
| kai | Looking thoughtfully into distance, or adjusting camera settings |
| sofia | Welcoming gesture, or mid-laugh with friends |
| devin | Confident stance with arms crossed, or gesturing while leading |
| emma | Cool confident stance, or looking off-camera with slight smile |

### 4. Accessories Row

**Load from template, list as comma-separated:**
- Include 3-5 key accessories
- Display as standalone items (not worn)

**Example:**
```
6. Accessories row - iPhone, AirPods Pro case, slim black backpack, insulated water bottle, coffee cup
```

---

## Complete Example: Marcus

```text
Create a polished character card / model sheet for Marcus Chen.

Goal: A premium influencer-style character reference board that feels like a professional fashion / character design sheet.

Identity preservation:
Candid headshot of a 26 year old East Asian man, short styled black hair with slight fade on sides, clean shaven. Mid-conversation expression, mouth slightly open. Visible pores on nose and forehead, faint under-eye circles, a couple small marks on jawline. Slightly wrinkled heather gray crew neck t-shirt. White background. Shot on Canon EOS R5, 85mm f/1.4, soft window light from left casting gentle shadow under jaw. Subtle film grain, natural skin tones, not retouched.

Board layout:
Design a wide horizontal character reference sheet (16:9 aspect ratio) with a clean, structured composition on a soft light gray studio background with thin white divider lines between sections.

Include these sections:
1. Full-body front view - standing straight, arms slightly away from body
2. Full-body back view - showing outfit from behind
3. Full-body side profile - facing left or right
4. Dynamic action pose - Walking while checking phone, or gesturing while explaining something
5. Facial expressions row - 5 close-up headshots with labels: NEUTRAL, SERIOUS, HAPPY, SAD, FOCUSED
6. Accessories row - iPhone, AirPods Pro case, slim black backpack, insulated water bottle, coffee cup

Styling:
• Premium editorial / fashion model sheet aesthetic
• Crisp studio lighting, high detail, clean shadows, neutral light gray backdrop
• Modern minimalist graphic design presentation
• Semi-realistic, highly polished rendering
• Consistent outfit across all full-body views: Fitted heather gray crew neck t-shirt, slim dark jeans, clean white sneakers, minimal black watch, optional black frame glasses

Typography:
Add small clean labels in white or soft off-white sans-serif all caps:
• FRONT VIEW, BACK VIEW, SIDE PROFILE, ACTION POSE, FACIAL EXPRESSIONS, ACCESSORIES

Composition:
• Wide horizontal layout (16:9)
• Balanced spacing with thin white divider lines
• Clean premium presentation
• Feels like a modern anime/game/fashion character sheet

Quality: Ultra-detailed, 8K, professional character design reference
```

---

## Technical Specifications

| Parameter | Value |
|-----------|-------|
| Model | `gpt-image-2` |
| Size | `1536x1024` (≈16:9 aspect ratio) |
| Quality | `high` |
| Prompt Length | 400-600 words |

---

## Usage in Script

The `generate-character-cards.py` script automates this template:

1. Loads `roster.json` for identity (physical description)
2. Loads `character-cards-template.json` for outfit/action/accessories
3. Builds prompt using this template
4. Calls OpenAI GPT-Image-2 API
5. Saves output to `cards/{influencer_id}-card.jpg`

---

## Quality Checklist

Before generating, verify:

- [ ] Full roster prompt is included for identity
- [ ] Outfit matches signature style for this influencer
- [ ] Action pose matches archetype
- [ ] Accessories list is appropriate (3-5 items)
- [ ] Expression labels are correct: NEUTRAL, SERIOUS, HAPPY, SAD, FOCUSED
- [ ] Typography instructions are included
- [ ] Aspect ratio specified as 16:9

---

## Troubleshooting

### Identity inconsistency across panels
- Ensure the full roster prompt is in the identity section
- Check that outfit description is consistent

### Missing panels
- Verify all 6 sections are explicitly listed
- Check prompt didn't get truncated (keep under ~600 words)

### Wrong expressions
- Expression labels should be: NEUTRAL, SERIOUS, HAPPY, SAD, FOCUSED
- Order matters for consistent layout

### Accessories not visible
- List accessories as comma-separated items
- Ensure accessory row section is explicit