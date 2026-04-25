# Meme Video Templates Reference

Ready-to-use meme format templates for generating meme videos. Each template includes
Seedream T2I prompts (for base images), WAN 2.6 I2V prompts (for video generation),
and text overlay configuration (for `add_overlays.py` compositing).

All prompts use `[PLACEHOLDER]` markers for niche customization. Replace placeholders
with niche-specific details before generation.

---

## 1. Template Index

| # | Template Name                      | Panels | Duration   | Difficulty | Best Use                                |
|---|-------------------------------------|--------|------------|------------|-----------------------------------------|
| 1 | Single Scene / POV Reaction         | 1      | 5-10s      | Easy       | Relatable situations, quick reactions   |
| 2 | Drake Format (Reject/Approve)       | 2      | 10s (5+5)  | Easy       | Comparisons, preferences, hot takes     |
| 3 | Before/After (Expectation/Reality)  | 2      | 10s (5+5)  | Easy       | Disappointment humor, reality checks    |
| 4 | Panik/Kalm/Panik                    | 3      | 9-15s      | Medium     | Escalating anxiety, twist endings       |
| 5 | Expanding Brain                     | 4      | 12-20s     | Medium     | Escalating absurdity, satirical logic   |
| 6 | Roll Safe (Think About It)          | 1-2    | 5-10s      | Easy       | Flawed logic, "technically correct"     |
| 7 | Stereotype Compilation              | 3-6    | 9-30s      | Hard       | Character archetypes, "types of" lists  |
| 8 | Distracted Boyfriend (Priority Shift)| 2-3   | 10-15s     | Medium     | Temptation, shifting priorities         |

---

## 2. Per-Template Sections

---

### Template 1: Single Scene / POV Reaction

**Description:**
The simplest meme format. A single person reacts to an implied situation described
entirely by the text overlay. The video provides visual context (expression, body
language, setting) while the text carries all the humor. This is the most forgiving
format because there is only one generation to get right.

Common caption formats: "POV: when you...", "Me when...", "That one friend who...",
"Nobody: / Me:".

**Panel count:** 1

**Layout:** Full-frame single clip. Text overlay at top (caption) and optionally
bottom (punchline or handle).

**Seedream T2I Prompt:**

```
[PERSON_DESCRIPTION], [EXPRESSION_DESCRIPTION], standing in [SETTING].
[PERSON_DESCRIPTION] wears [CLOTHING]. Both hands [HAND_POSITION].
Shot on Canon EOS R5, 85mm f/1.4, shallow depth of field,
soft natural lighting, candid photo feel, 9:16 vertical portrait orientation.
No text, no watermarks, no logos.
```

Example filled in (hunting niche):
```
A man in his 30s with a short beard, wide-eyed surprised expression with
mouth slightly open, standing in a dense forest clearing at dawn.
He wears a camouflage jacket and orange vest. Both hands at his sides,
palms open. Shot on Canon EOS R5, 85mm f/1.4, shallow depth of field,
golden hour lighting filtering through trees, candid photo feel,
9:16 vertical portrait orientation. No text, no watermarks, no logos.
```

**WAN 2.6 I2V Prompt:**

```
Camera: static medium shot, eye-level, locked tripod position throughout.
[PERSON_DESCRIPTION] stands in [SETTING] wearing [CLOTHING].
Both hands [HAND_POSITION_WITH_DETAIL]. [PERSON_DESCRIPTION] displays
[EXPRESSION_DESCRIPTION] with [MICRO_MOVEMENT_1] and [MICRO_MOVEMENT_2].
[PERSON_DESCRIPTION]'s chest rises and falls with natural breathing rhythm.
[BACKGROUND_AMBIENT_DETAIL]. The lighting is [LIGHTING_DESCRIPTION].
One person only. No camera movement. No additional people.
```

Example filled in (hunting niche, ~95 words):
```
Camera: static medium shot, eye-level, locked tripod position throughout.
A bearded man in his 30s stands in a dense forest clearing at dawn wearing
a camouflage jacket and orange safety vest. Both hands hang relaxed at his
sides with fingers slightly curled. He displays a wide-eyed surprised
expression with his eyebrows raised high and his mouth falling slightly
open in disbelief. His chest rises and falls with natural breathing rhythm.
Morning mist drifts slowly between the trees behind him. The lighting is
warm golden hour filtering through dense canopy. One person only.
```

**Text Overlay Config:**

```json
{
  "overlays": [
    {
      "text": "[CAPTION_LINE_1]",
      "font_size": 52,
      "position": "center_top",
      "start_time": 0,
      "end_time": 10,
      "outline_width": 4
    },
    {
      "text": "[CAPTION_LINE_2]",
      "font_size": 52,
      "position": "center_top_line2",
      "start_time": 0,
      "end_time": 10,
      "outline_width": 4
    },
    {
      "text": "@[HANDLE]",
      "font_size": 38,
      "position": "bottom_left",
      "start_time": 0,
      "end_time": 5,
      "outline_width": 3
    },
    {
      "text": "@[HANDLE]",
      "font_size": 38,
      "position": "bottom_right",
      "start_time": 5,
      "end_time": 10,
      "outline_width": 3
    }
  ]
}
```

**Tips:**
- The expression must be STRONG and readable at a glance -- exaggerated is better than subtle.
- Keep the person relatively still; micro-movements (breathing, slight head tilt, eye shift) add life without risking artifacts.
- POV captions work best when they describe a universally relatable moment specific to the niche.
- This format is ideal for first-time meme generation because one panel means one chance to fail.
- Keep background simple (indoor, studio, or single-environment outdoor) to reduce visual noise.

---

### Template 2: Drake Format (Reject/Approve)

**Description:**
Two-panel comparison format. Panel 1 shows disapproval/rejection of one option.
Panel 2 shows approval/enthusiasm for the preferred option. Named after the Drake
"Hotline Bling" meme but works with any person. The humor comes from the contrast
between what is rejected and what is approved, often with the "approved" option
being absurd, niche-specific, or counterintuitive.

**Panel count:** 2 (hard cut between panels)

**Layout:** Two clips concatenated vertically in time (Panel 1 plays, then Panel 2).
Each panel has its own text overlay describing what is being rejected or approved.
Can also be composed as a vertical split (top/bottom) in a single frame for static posts,
but for video memes, sequential playback is standard.

**Panel 1 -- Seedream T2I Prompt (Rejection):**

```
[PERSON_DESCRIPTION], disapproving expression with furrowed brow and
slight frown, [PERSON_DESCRIPTION] holds up one hand palm-out in a
"stop" or dismissive gesture. The other hand rests on chest.
[PERSON_DESCRIPTION] wears [CLOTHING]. Standing in [SETTING] with
[BACKGROUND_COLOR] wall behind. Shot on Canon EOS R5, 85mm f/1.4,
warm natural light, candid photo feel, 9:16 vertical portrait orientation.
No text, no watermarks, no logos.
```

**Panel 2 -- Seedream T2I Prompt (Approval):**

```
[PERSON_DESCRIPTION], enthusiastic smiling expression with raised eyebrows,
[PERSON_DESCRIPTION] points forward with right index finger in an
approving gesture. Left hand relaxed at side. [PERSON_DESCRIPTION] wears
[SAME_CLOTHING_AS_PANEL_1]. Standing in [SAME_SETTING] with
[SAME_BACKGROUND_COLOR] wall behind. Shot on Canon EOS R5, 85mm f/1.4,
warm natural light, candid photo feel, 9:16 vertical portrait orientation.
No text, no watermarks, no logos.
```

**Panel 1 -- WAN 2.6 I2V Prompt (Rejection, ~100 words):**

```
Camera: static medium close-up, eye-level, locked tripod, no movement.
[PERSON_DESCRIPTION] stands in [SETTING] wearing [CLOTHING] against a
[BACKGROUND_COLOR] wall. Both hands are visible at chest height.
[PERSON_DESCRIPTION] slowly raises the right hand palm-out in a dismissive
stop gesture while the left hand rests flat against the chest. The face
displays a disapproving expression with furrowed eyebrows and a slight
downward frown, head turning slightly away to the left. Chest rises
and falls with natural breathing. Soft even studio lighting illuminates
the scene. One person only.
```

**Panel 2 -- WAN 2.6 I2V Prompt (Approval, ~100 words):**

```
Camera: static medium close-up, eye-level, locked tripod, no movement.
[PERSON_DESCRIPTION] stands in [SETTING] wearing [SAME_CLOTHING] against
a [SAME_BACKGROUND_COLOR] wall. Both hands are visible at chest height.
[PERSON_DESCRIPTION] slowly extends the right arm forward, pointing with
the index finger in an approving gesture, while the left hand drops
relaxed to the side. The face displays an enthusiastic wide smile with
raised eyebrows and bright eyes, head nodding once with satisfaction.
Chest rises and falls with natural breathing. Same soft studio lighting
as before. One person only.
```

**Text Overlay Config:**

```json
{
  "overlays": [
    {
      "text": "[REJECTED_OPTION]",
      "font_size": 48,
      "position": "center_top",
      "start_time": 0,
      "end_time": 5,
      "outline_width": 4
    },
    {
      "text": "[APPROVED_OPTION]",
      "font_size": 48,
      "position": "center_top",
      "start_time": 5,
      "end_time": 10,
      "outline_width": 4
    },
    {
      "text": "@[HANDLE]",
      "font_size": 38,
      "position": "bottom_right",
      "start_time": 0,
      "end_time": 10,
      "outline_width": 3
    }
  ]
}
```

**Tips:**
- Use the SAME person description and clothing in both panels for visual consistency.
- The background should be simple and identical -- a solid-color wall is ideal.
- The approved option should be more specific/niche than the rejected one for maximum relatability within the target audience.
- Hard cut between panels (no crossfade) is essential to the Drake format feel.
- Keep gestures simple: palm-out reject, finger-point approve. Avoid complex hand-object interactions.

---

### Template 3: Before/After (Expectation vs Reality)

**Description:**
Two-panel contrast format showing the gap between expectation and reality.
Panel 1 shows the optimistic, confident, or idealized version of a situation.
Panel 2 shows the defeated, disappointed, or chaotic reality. The same person
appears in both panels but with dramatically different energy and expression.
This format works universally because everyone experiences the gap between
how they imagine something will go and how it actually goes.

**Panel count:** 2 (hard cut between panels)

**Layout:** Two clips concatenated. Panel 1 labeled "Expectation" / "How I think
it will go" / "The plan". Panel 2 labeled "Reality" / "How it actually goes" /
"What actually happens".

**Panel 1 -- Seedream T2I Prompt (Expectation):**

```
[PERSON_DESCRIPTION], confident proud expression with chin slightly raised
and a subtle smirk, standing tall with good posture in [SETTING].
Both hands [CONFIDENT_HAND_POSITION]. [PERSON_DESCRIPTION] wears [CLOTHING].
Clean organized [SETTING_DETAILS] in background.
Shot on Canon EOS R5, 85mm f/1.4, bright even lighting, candid photo feel,
9:16 vertical portrait orientation. No text, no watermarks, no logos.
```

**Panel 2 -- Seedream T2I Prompt (Reality):**

```
[PERSON_DESCRIPTION], exhausted defeated expression with drooping shoulders
and tired eyes, slouching slightly in [SAME_SETTING].
Both hands [DEFEATED_HAND_POSITION]. [PERSON_DESCRIPTION] wears
[SAME_CLOTHING_BUT_DISHEVELED]. Slightly messy [SETTING_DETAILS] in background.
Shot on Canon EOS R5, 85mm f/1.4, slightly dimmer lighting, candid photo feel,
9:16 vertical portrait orientation. No text, no watermarks, no logos.
```

**Panel 1 -- WAN 2.6 I2V Prompt (Expectation, ~95 words):**

```
Camera: static medium shot, eye-level, locked tripod, no camera movement.
[PERSON_DESCRIPTION] stands confidently in [SETTING] wearing [CLOTHING].
Both hands [CONFIDENT_HAND_POSITION_DETAIL]. The person displays a proud
confident expression with chin tilted slightly upward, a subtle satisfied
smirk on the lips, and steady focused eyes. Shoulders are squared and
posture is upright. The chest rises and falls with calm measured breathing.
The background shows [CLEAN_SETTING_DETAILS]. Bright even lighting
illuminates the entire scene warmly. One person only. No camera movement.
```

**Panel 2 -- WAN 2.6 I2V Prompt (Reality, ~100 words):**

```
Camera: static medium shot, eye-level, locked tripod, no camera movement.
[PERSON_DESCRIPTION] stands slouching in [SAME_SETTING] wearing [SAME_CLOTHING]
now slightly disheveled. Both hands [DEFEATED_HAND_POSITION_DETAIL].
The person displays an exhausted defeated expression with drooping eyelids,
a slight downward frown, and shoulders sagging forward. The head tilts
slowly downward as if losing energy. A long slow exhale causes the chest
to deflate visibly. The background shows [SLIGHTLY_MESSY_SETTING_DETAILS].
The lighting is slightly dimmer and flatter than before. One person only.
No camera movement.
```

**Text Overlay Config:**

```json
{
  "overlays": [
    {
      "text": "Expectation:",
      "font_size": 52,
      "position": "center_top",
      "start_time": 0,
      "end_time": 5,
      "outline_width": 4
    },
    {
      "text": "[EXPECTATION_DESCRIPTION]",
      "font_size": 42,
      "position": "center_top_line2",
      "start_time": 0,
      "end_time": 5,
      "outline_width": 3
    },
    {
      "text": "Reality:",
      "font_size": 52,
      "position": "center_top",
      "start_time": 5,
      "end_time": 10,
      "outline_width": 4
    },
    {
      "text": "[REALITY_DESCRIPTION]",
      "font_size": 42,
      "position": "center_top_line2",
      "start_time": 5,
      "end_time": 10,
      "outline_width": 3
    },
    {
      "text": "@[HANDLE]",
      "font_size": 38,
      "position": "bottom_right",
      "start_time": 0,
      "end_time": 10,
      "outline_width": 3
    }
  ]
}
```

**Tips:**
- The contrast in ENERGY is more important than the contrast in setting. Same room, same clothes, different vibe.
- Disheveled clothing means: untucked shirt, rolled sleeves, loose collar. Do NOT change the outfit entirely.
- The "reality" panel can include subtle environmental changes (messy desk, spilled items) but keep it simple for WAN.
- This format works best when the "expectation" is genuinely aspirational and the "reality" is painfully accurate.

---

### Template 4: Panik/Kalm/Panik

**Description:**
Three-panel escalation format based on the "Meme Man" Panik/Kalm/Panik format.
Panel 1 presents an alarming situation (PANIK). Panel 2 resolves it with a
reassuring detail (KALM). Panel 3 introduces a new, often worse reason to panic
(PANIK again). The humor comes from the twist in Panel 3 -- the "solution" from
Panel 2 turns out to be its own problem, or a new problem emerges.

**Panel count:** 3 (hard cuts between panels)

**Layout:** Three clips concatenated. Each panel has a colored label
("PANIK" in red, "KALM" in green, "PANIK" in red again) plus descriptive text.

**Panel 1 -- Seedream T2I Prompt (PANIK):**

```
[PERSON_DESCRIPTION], panicked alarmed expression with wide eyes and
slightly open mouth, eyebrows raised high, leaning slightly backward
in [SETTING]. Both hands raised to chest level with open palms facing
forward in a startled posture. [PERSON_DESCRIPTION] wears [CLOTHING].
Shot on Canon EOS R5, 85mm f/1.4, slightly harsh overhead lighting
creating subtle shadows, candid photo feel, 9:16 vertical portrait orientation.
No text, no watermarks, no logos.
```

**Panel 2 -- Seedream T2I Prompt (KALM):**

```
[PERSON_DESCRIPTION], calm relaxed expression with a slight relieved smile,
shoulders dropped and tension released, standing comfortably in [SAME_SETTING].
Both hands lowered and relaxed at sides with loose fingers.
[PERSON_DESCRIPTION] wears [SAME_CLOTHING]. Shot on Canon EOS R5, 85mm f/1.4,
soft warm even lighting, candid photo feel, 9:16 vertical portrait orientation.
No text, no watermarks, no logos.
```

**Panel 3 -- Seedream T2I Prompt (PANIK again):**

```
[PERSON_DESCRIPTION], intensely panicked expression with even wider eyes
than before, mouth open wider, both eyebrows at maximum height, slight
backward lean in [SAME_SETTING]. Both hands gripping the sides of the head
with fingers spread. [PERSON_DESCRIPTION] wears [SAME_CLOTHING].
Shot on Canon EOS R5, 85mm f/1.4, slightly harsh overhead lighting,
candid photo feel, 9:16 vertical portrait orientation.
No text, no watermarks, no logos.
```

**Panel 1 -- WAN 2.6 I2V Prompt (PANIK, ~100 words):**

```
Camera: static medium shot, eye-level, locked tripod, no camera movement.
[PERSON_DESCRIPTION] stands in [SETTING] wearing [CLOTHING]. Both hands
are raised to chest level with open palms facing forward in a startled
defensive posture. The person displays a panicked alarmed expression with
eyes widening progressively, eyebrows shooting upward, and mouth falling
open in shock. The upper body leans slightly backward. Rapid shallow
breathing causes the chest to rise and fall quickly. The head makes a
small involuntary jerk backward. Slightly harsh overhead lighting creates
subtle facial shadows. One person only.
```

**Panel 2 -- WAN 2.6 I2V Prompt (KALM, ~95 words):**

```
Camera: static medium shot, eye-level, locked tripod, no camera movement.
[PERSON_DESCRIPTION] stands in [SAME_SETTING] wearing [SAME_CLOTHING].
Both hands lower slowly to rest at the sides with fingers uncurling and
relaxing. The person displays a calm relieved expression as the eyebrows
settle down, the mouth closes into a gentle relieved smile, and the
shoulders visibly drop and release tension. A long slow exhale causes the
chest to settle. The head tilts slightly to one side with contentment.
Soft warm even lighting fills the scene. One person only.
```

**Panel 3 -- WAN 2.6 I2V Prompt (PANIK again, ~100 words):**

```
Camera: static medium shot, eye-level, locked tripod, no camera movement.
[PERSON_DESCRIPTION] stands in [SAME_SETTING] wearing [SAME_CLOTHING].
Both hands rise rapidly to grip the sides of the head with fingers spread
wide against the temples. The person displays an intensely panicked
expression with eyes going extremely wide, mouth dropping open further
than before, and eyebrows reaching maximum height. The upper body freezes
in rigid tension. Breathing becomes rapid and shallow with quick chest
movements. The head shakes very slightly side to side in disbelief.
Slightly harsh overhead lighting returns. One person only.
```

**Text Overlay Config:**

```json
{
  "overlays": [
    {
      "text": "PANIK",
      "font_size": 60,
      "position": "center_top",
      "start_time": 0,
      "end_time": 4,
      "outline_width": 4,
      "fill_color": [255, 80, 80, 255]
    },
    {
      "text": "[PANIK_REASON_1]",
      "font_size": 42,
      "position": "center_top_line2",
      "start_time": 0,
      "end_time": 4,
      "outline_width": 3
    },
    {
      "text": "KALM",
      "font_size": 60,
      "position": "center_top",
      "start_time": 4,
      "end_time": 8,
      "outline_width": 4,
      "fill_color": [80, 200, 80, 255]
    },
    {
      "text": "[KALM_REASON]",
      "font_size": 42,
      "position": "center_top_line2",
      "start_time": 4,
      "end_time": 8,
      "outline_width": 3
    },
    {
      "text": "PANIK",
      "font_size": 60,
      "position": "center_top",
      "start_time": 8,
      "end_time": 12,
      "outline_width": 4,
      "fill_color": [255, 80, 80, 255]
    },
    {
      "text": "[PANIK_REASON_2]",
      "font_size": 42,
      "position": "center_top_line2",
      "start_time": 8,
      "end_time": 12,
      "outline_width": 3
    },
    {
      "text": "@[HANDLE]",
      "font_size": 38,
      "position": "bottom_right",
      "start_time": 0,
      "end_time": 12,
      "outline_width": 3
    }
  ]
}
```

**Tips:**
- The KALM panel should feel like a genuine relief, not sarcastic. The audience needs to relax before the twist.
- Panel 3 PANIK must be MORE intense than Panel 1. Escalation is the entire joke.
- Keep the setting and clothing identical across all three panels. The only thing changing is the expression and body language.
- "Hands gripping head" in Panel 3 is the most complex hand interaction here. Keep fingers spread (not interlaced) to reduce artifact risk.
- 3-4 seconds per panel is the sweet spot. Longer panels lose comedic timing.

---

### Template 5: Expanding Brain

**Description:**
Four-panel escalation format where each panel represents an increasingly
"enlightened" or absurd take on a topic. Panel 1 is the basic/normal approach.
Panel 2 is a slightly better idea. Panel 3 is a "galaxy brain" moment. Panel 4
is cosmic-level absurdity presented as ultimate wisdom. The humor comes from
the escalation itself -- the "smartest" option is usually the most ridiculous.

**Panel count:** 4 (hard cuts between panels)

**Layout:** Four clips concatenated. Each panel has a level label and the idea text.
Expression intensity escalates across panels.

**Panel 1 -- Seedream T2I Prompt (Normal):**

```
[PERSON_DESCRIPTION], neutral thoughtful expression with slightly furrowed brow,
looking slightly upward as if thinking. Standing in [SETTING].
Both hands [NEUTRAL_POSITION]. [PERSON_DESCRIPTION] wears [CLOTHING].
Plain [BACKGROUND_COLOR] background. Shot on Canon EOS R5, 85mm f/1.4,
flat even lighting, candid photo feel, 9:16 vertical portrait orientation.
No text, no watermarks, no logos.
```

**Panel 2 -- Seedream T2I Prompt (Impressed):**

```
[PERSON_DESCRIPTION], mildly impressed expression with one eyebrow raised
and a slight knowing smile. Standing in [SAME_SETTING].
Both hands [SLIGHTLY_ENGAGED_POSITION]. [PERSON_DESCRIPTION] wears
[SAME_CLOTHING]. Plain [SAME_BACKGROUND_COLOR] background.
Shot on Canon EOS R5, 85mm f/1.4, slightly brighter lighting than before,
candid photo feel, 9:16 vertical portrait orientation.
No text, no watermarks, no logos.
```

**Panel 3 -- Seedream T2I Prompt (Enlightened):**

```
[PERSON_DESCRIPTION], intensely amazed expression with both eyebrows raised
very high and mouth open in an excited wide smile, eyes bright and wide.
Standing in [SAME_SETTING]. Both hands raised with index fingers pointing
upward. [PERSON_DESCRIPTION] wears [SAME_CLOTHING].
Plain [SAME_BACKGROUND_COLOR] background.
Shot on Canon EOS R5, 85mm f/1.4, bright dramatic lighting from slightly
below, candid photo feel, 9:16 vertical portrait orientation.
No text, no watermarks, no logos.
```

**Panel 4 -- Seedream T2I Prompt (Cosmic Enlightenment):**

```
[PERSON_DESCRIPTION], transcendently blissful expression with eyes closed
and serene wide smile, head tilted slightly upward as if receiving divine
knowledge. Standing in [SAME_SETTING]. Both hands raised to shoulder
height with palms facing upward in a receiving gesture.
[PERSON_DESCRIPTION] wears [SAME_CLOTHING].
Plain [SAME_BACKGROUND_COLOR] background with soft bright glow.
Shot on Canon EOS R5, 85mm f/1.4, dramatic bright backlighting creating
a halo effect, candid photo feel, 9:16 vertical portrait orientation.
No text, no watermarks, no logos.
```

**Panel 1 -- WAN 2.6 I2V Prompt (Normal, ~90 words):**

```
Camera: static medium close-up, eye-level, locked tripod, no movement.
[PERSON_DESCRIPTION] stands in [SETTING] wearing [CLOTHING] against a
[BACKGROUND_COLOR] background. Both hands [NEUTRAL_POSITION_DETAIL].
The person displays a neutral thoughtful expression with a slightly
furrowed brow, looking upward as if contemplating a basic idea. The eyes
shift slightly to the side in thought. Chest rises and falls with calm
even breathing. Flat even lighting illuminates the face uniformly.
One person only. No camera movement.
```

**Panel 2 -- WAN 2.6 I2V Prompt (Impressed, ~95 words):**

```
Camera: static medium close-up, eye-level, locked tripod, no movement.
[PERSON_DESCRIPTION] stands in [SAME_SETTING] wearing [SAME_CLOTHING]
against a [SAME_BACKGROUND_COLOR] background. Both hands
[SLIGHTLY_ENGAGED_POSITION_DETAIL]. The person displays a mildly
impressed expression as one eyebrow rises slowly and the corner of the
mouth curls upward into a knowing half-smile. The head tilts slightly
with dawning appreciation. A subtle slow nod begins. Chest rises and falls
with steady breathing. Slightly brighter lighting warms the face.
One person only. No camera movement.
```

**Panel 3 -- WAN 2.6 I2V Prompt (Enlightened, ~100 words):**

```
Camera: static medium close-up, eye-level, locked tripod, no movement.
[PERSON_DESCRIPTION] stands in [SAME_SETTING] wearing [SAME_CLOTHING]
against a [SAME_BACKGROUND_COLOR] background. Both hands rise slowly with
both index fingers extending and pointing upward in a eureka gesture.
The person displays an intensely amazed expression with both eyebrows
rising very high, eyes going wide with excitement, and mouth opening into
a broad exhilarated smile. The head lifts slightly with sudden realization.
Breathing quickens subtly with excitement. Bright dramatic lighting from
slightly below creates upward shadows on the face. One person only.
```

**Panel 4 -- WAN 2.6 I2V Prompt (Cosmic Enlightenment, ~100 words):**

```
Camera: static medium close-up, eye-level, locked tripod, no movement.
[PERSON_DESCRIPTION] stands in [SAME_SETTING] wearing [SAME_CLOTHING]
against a [SAME_BACKGROUND_COLOR] background with soft bright glow.
Both hands rise slowly to shoulder height with palms turning upward in
a receiving gesture, fingers gently spread. The person displays a
transcendently blissful expression as the eyes close peacefully and
a wide serene smile spreads across the face. The head tilts slowly upward
as if bathing in divine light. Deep slow breathing causes a gentle rhythmic
rise and fall. Dramatic bright backlighting creates a halo glow effect.
One person only.
```

**Text Overlay Config:**

```json
{
  "overlays": [
    {
      "text": "[BASIC_IDEA]",
      "font_size": 44,
      "position": "center_top",
      "start_time": 0,
      "end_time": 4,
      "outline_width": 4
    },
    {
      "text": "[BETTER_IDEA]",
      "font_size": 44,
      "position": "center_top",
      "start_time": 4,
      "end_time": 8,
      "outline_width": 4
    },
    {
      "text": "[GALAXY_BRAIN_IDEA]",
      "font_size": 44,
      "position": "center_top",
      "start_time": 8,
      "end_time": 12,
      "outline_width": 4
    },
    {
      "text": "[COSMIC_ABSURD_IDEA]",
      "font_size": 44,
      "position": "center_top",
      "start_time": 12,
      "end_time": 16,
      "outline_width": 4
    },
    {
      "text": "@[HANDLE]",
      "font_size": 38,
      "position": "bottom_right",
      "start_time": 0,
      "end_time": 16,
      "outline_width": 3
    }
  ]
}
```

**Tips:**
- Each panel must show CLEAR escalation in expression intensity. Subtle differences will not read in short clips.
- The 4th panel idea should be genuinely funny through absurdity. It is the punchline of the entire meme.
- Consistent clothing and background across all 4 panels is critical. Only expression, lighting intensity, and hand position change.
- Keep panels to 3-4 seconds each. At 4 panels, total video should be 12-16 seconds.
- The "halo glow" in Panel 4 can be achieved with Seedream via "bright backlighting." Do NOT ask for actual halos or supernatural effects.
- Avoid having the person hold any objects. Hands-only gestures reduce artifact risk significantly.

---

### Template 6: Roll Safe (Think About It)

**Description:**
Based on the "Roll Safe" meme featuring a person pointing to their temple with
a knowing/clever expression. The text presents logic that sounds reasonable at first
but is hilariously flawed upon reflection. Classic format: "Can't [bad thing] if you
[absurd avoidance strategy]." Can also be used for genuinely clever life hacks
presented with comedic swagger.

**Panel count:** 1 (or 2 for setup/punchline timing)

**Layout:** Single clip with the "think about it" gesture. For 2-panel version:
Panel 1 shows the setup text while the person's expression is neutral, then Panel 2
shows the punchline as the person taps their temple and smiles.

**Single Panel -- Seedream T2I Prompt:**

```
[PERSON_DESCRIPTION], confident knowing smirk with squinted eyes suggesting
cleverness, pointing to the right temple with the right index finger.
Left hand relaxed at side. [PERSON_DESCRIPTION] wears [CLOTHING].
Standing in [SETTING] with [SIMPLE_BACKGROUND].
Shot on Canon EOS R5, 85mm f/1.4, warm natural lighting, candid photo feel,
9:16 vertical portrait orientation. No text, no watermarks, no logos.
```

**Single Panel -- WAN 2.6 I2V Prompt (~100 words):**

```
Camera: static medium close-up, eye-level, locked tripod, no camera movement.
[PERSON_DESCRIPTION] stands in [SETTING] wearing [CLOTHING] against a
[SIMPLE_BACKGROUND]. The right hand is raised with the index finger
touching the right temple, held steady in a pointing gesture. The left
hand hangs relaxed at the left side. The person displays a confident
knowing smirk with slightly squinted eyes and a self-satisfied expression,
as if sharing brilliant wisdom. The head tilts very slightly to the left
with smug confidence. Eyebrows rise subtly once. Chest rises and falls
with relaxed breathing. Warm natural lighting. One person only.
```

**2-Panel Version -- Panel 1 WAN Prompt (Setup, ~90 words):**

```
Camera: static medium close-up, eye-level, locked tripod, no camera movement.
[PERSON_DESCRIPTION] stands in [SETTING] wearing [CLOTHING] against a
[SIMPLE_BACKGROUND]. Both hands are at the sides in a neutral resting
position. The person displays a thoughtful neutral expression, looking
slightly upward as if considering a problem. The brow is slightly furrowed
in genuine thought. Chest rises and falls with calm breathing. The eyes
shift slowly as if processing an idea. Warm natural lighting.
One person only.
```

**2-Panel Version -- Panel 2 WAN Prompt (Punchline, ~100 words):**

```
Camera: static medium close-up, eye-level, locked tripod, no camera movement.
[PERSON_DESCRIPTION] stands in [SAME_SETTING] wearing [SAME_CLOTHING]
against a [SAME_BACKGROUND]. The right hand rises smoothly from the side
until the right index finger taps and holds against the right temple in
a knowing gesture. The left hand remains at the left side. The expression
transforms from neutral into a confident smirk as the eyes squint with
smug self-satisfaction and the corners of the mouth curl upward. The head
tilts slightly as if to say the idea is genius. Warm lighting.
One person only.
```

**Text Overlay Config (Single Panel):**

```json
{
  "overlays": [
    {
      "text": "Can't [PROBLEM]",
      "font_size": 48,
      "position": "center_top",
      "start_time": 0,
      "end_time": 8,
      "outline_width": 4
    },
    {
      "text": "if you [ABSURD_SOLUTION]",
      "font_size": 48,
      "position": "center_top_line2",
      "start_time": 0,
      "end_time": 8,
      "outline_width": 4
    },
    {
      "text": "@[HANDLE]",
      "font_size": 38,
      "position": "bottom_right",
      "start_time": 0,
      "end_time": 8,
      "outline_width": 3
    }
  ]
}
```

**Text Overlay Config (2-Panel):**

```json
{
  "overlays": [
    {
      "text": "[SETUP_TEXT]",
      "font_size": 48,
      "position": "center_top",
      "start_time": 0,
      "end_time": 5,
      "outline_width": 4
    },
    {
      "text": "[PUNCHLINE_TEXT]",
      "font_size": 48,
      "position": "center_top",
      "start_time": 5,
      "end_time": 10,
      "outline_width": 4
    },
    {
      "text": "@[HANDLE]",
      "font_size": 38,
      "position": "bottom_right",
      "start_time": 0,
      "end_time": 10,
      "outline_width": 3
    }
  ]
}
```

**Tips:**
- The "finger to temple" gesture is this format's signature. It MUST read clearly. Use "index finger touching right temple" -- never "tapping" rapidly (artifact risk).
- The expression must be smug/knowing, not genuinely smart. The humor is in the false confidence.
- This format works best when the "logic" initially sounds plausible. If it is too obviously stupid, the joke falls flat.
- For the 2-panel version, the transition from neutral-thinking to smug-pointing is the comedic payoff.
- Keep the person relatively still. The only meaningful movement is the finger-to-temple gesture.

---

### Template 7: Stereotype Compilation

**Description:**
Multi-panel format where each panel represents a different "type" of person in a
specific context. Format: "Types of [people] at [place/event]" or "[X] starter pack"
presented as sequential character vignettes. Each panel shows a different character
archetype with distinct body language, expression, and a text label. The humor comes
from how accurately each type is portrayed and the audience's recognition of these
archetypes within their own niche.

**Panel count:** 3-6 (each 3-5s; 4 panels is the sweet spot)

**Layout:** Sequential clips concatenated. Each panel has a type label. An intro
title card can be added as text-only (on the first panel or as a separate 2s intro).

**Per-Panel Seedream T2I Prompt Template:**

```
[PERSON_DESCRIPTION_N], [ARCHETYPE_EXPRESSION_N] expression,
[ARCHETYPE_POSE_N]. [PERSON_DESCRIPTION_N] wears [ARCHETYPE_CLOTHING_N].
Standing in [SHARED_SETTING]. Both hands [ARCHETYPE_HAND_POSITION_N].
Shot on Canon EOS R5, 85mm f/1.4, [LIGHTING_STYLE], candid photo feel,
9:16 vertical portrait orientation. No text, no watermarks, no logos.
```

Example Panel (Gym niche -- "The Selfie Guy"):
```
A young man in his early 20s with styled hair, confident self-admiring
expression with pursed lips, flexing pose with both arms raised showing
biceps. He wears a tight tank top and wireless earbuds. Standing in a
gym with weight racks visible in background. Both hands clenched in fists
at shoulder height. Shot on Canon EOS R5, 85mm f/1.4, bright gym
fluorescent lighting, candid photo feel, 9:16 vertical portrait orientation.
No text, no watermarks, no logos.
```

**Per-Panel WAN 2.6 I2V Prompt Template (~95 words):**

```
Camera: static medium shot, eye-level, locked tripod, no camera movement.
[PERSON_DESCRIPTION_N] stands in [SHARED_SETTING] wearing
[ARCHETYPE_CLOTHING_N]. Both hands [ARCHETYPE_HAND_POSITION_DETAIL_N].
The person displays [ARCHETYPE_EXPRESSION_DETAIL_N] with
[SPECIFIC_FACIAL_MOVEMENT_N]. [ARCHETYPE_BODY_LANGUAGE_N].
Chest rises and falls with [BREATHING_STYLE_N] breathing.
[ARCHETYPE_SIGNATURE_MOVEMENT_N]. [LIGHTING_DESCRIPTION]. The background
shows [SHARED_SETTING_DETAILS]. One person only. No camera movement.
```

Example Panel WAN Prompt (Gym niche -- "The Selfie Guy", ~100 words):
```
Camera: static medium shot, eye-level, locked tripod, no camera movement.
A young man in his early 20s with styled hair stands in a gym wearing a
tight tank top and wireless earbuds. Both hands are clenched in fists
raised to shoulder height in a flexing pose showing biceps. The person
displays a confident self-admiring expression with pursed lips and
slightly squinted eyes, turning the head slowly to find a better angle.
The body shifts weight subtly from one foot to the other while maintaining
the flex. Chest rises with held breath to maximize muscle appearance.
Bright fluorescent gym lighting. One person only.
```

**Text Overlay Config (4-panel example):**

```json
{
  "overlays": [
    {
      "text": "Types of [PEOPLE] at [PLACE]",
      "font_size": 48,
      "position": "center_top",
      "start_time": 0,
      "end_time": 16,
      "outline_width": 4
    },
    {
      "text": "The [TYPE_1]",
      "font_size": 44,
      "position": "center_bottom",
      "start_time": 0,
      "end_time": 4,
      "outline_width": 3
    },
    {
      "text": "The [TYPE_2]",
      "font_size": 44,
      "position": "center_bottom",
      "start_time": 4,
      "end_time": 8,
      "outline_width": 3
    },
    {
      "text": "The [TYPE_3]",
      "font_size": 44,
      "position": "center_bottom",
      "start_time": 8,
      "end_time": 12,
      "outline_width": 3
    },
    {
      "text": "The [TYPE_4]",
      "font_size": 44,
      "position": "center_bottom",
      "start_time": 12,
      "end_time": 16,
      "outline_width": 3
    },
    {
      "text": "@[HANDLE]",
      "font_size": 38,
      "position": "bottom_right",
      "start_time": 0,
      "end_time": 16,
      "outline_width": 3
    }
  ]
}
```

**Tips:**
- Each archetype MUST be visually distinct at a glance: different clothing, posture, and expression. The audience identifies the type before reading the label.
- 4 panels is the ideal count. 3 feels thin. 5-6 is viable but increases generation cost and risk of one bad panel ruining the set.
- Since each panel is a different character, you CAN vary the person description (age, build, hairstyle). But keep the SETTING consistent.
- The shared setting ties the compilation together. "At the gym," "in the office," "at Thanksgiving" -- the location is the connective tissue.
- This is the hardest template because you are generating 4-6 independent videos that must feel cohesive. Plan all panels before generating any.
- Save the funniest/most relatable type for the last panel. It is the punchline.

---

### Template 8: Distracted Boyfriend (Priority Shift)

**Description:**
Based on the "Distracted Boyfriend" stock photo. Shows a person turning their
attention away from one thing (representing what they should be doing or what they
currently have) toward something else (representing a temptation, new interest, or
shifting priority). The humor comes from labeling what is being ignored and what is
being looked at. Works for: technology preferences, lifestyle temptations, hobby
obsessions, and hypocritical behavior.

In video meme form, this is executed as a person visibly shifting attention from
one direction to another -- not literally walking toward something, but turning
the head, body, and gaze.

**Panel count:** 2-3

**Layout:**
- 2-panel version: Panel 1 shows the person looking at/engaged with one direction, Panel 2 shows them turning to look the other way with excitement.
- 3-panel version: Panel 1 establishes the person with what they "have," Panel 2 shows the distraction appearing (person's head turning), Panel 3 shows full attention shift with guilty/excited expression.

**Panel 1 -- Seedream T2I Prompt (Current Focus):**

```
[PERSON_DESCRIPTION], content but slightly bored expression, looking to
the left side of frame. Both hands relaxed in front of body, loosely
clasped. [PERSON_DESCRIPTION] wears [CLOTHING]. Standing in [SETTING]
with [SIMPLE_BACKGROUND]. Shot on Canon EOS R5, 85mm f/1.4, natural
even lighting, candid photo feel, 9:16 vertical portrait orientation.
No text, no watermarks, no logos.
```

**Panel 2 -- Seedream T2I Prompt (Distraction):**

```
[PERSON_DESCRIPTION], excited wide-eyed expression with raised eyebrows,
head turned sharply to the right side of frame, body beginning to turn
right. Both hands unclasp, right hand rising slightly as if reaching.
Left hand drops to side. [PERSON_DESCRIPTION] wears [SAME_CLOTHING].
Standing in [SAME_SETTING] with [SAME_BACKGROUND].
Shot on Canon EOS R5, 85mm f/1.4, natural even lighting, candid photo feel,
9:16 vertical portrait orientation. No text, no watermarks, no logos.
```

**Panel 1 -- WAN 2.6 I2V Prompt (Current Focus, ~95 words):**

```
Camera: static medium shot, eye-level, locked tripod, no camera movement.
[PERSON_DESCRIPTION] stands in [SETTING] wearing [CLOTHING] against a
[SIMPLE_BACKGROUND]. Both hands are relaxed in front of the body with
fingers loosely clasped together. The person displays a content but
slightly bored expression while looking steadily toward the left side of
the frame. The eyes remain fixed to the left. Occasional slow blink.
Shoulders are slightly slumped with comfortable disinterest. Chest rises
and falls with slow relaxed breathing. Natural even lighting.
One person only.
```

**Panel 2 -- WAN 2.6 I2V Prompt (Distraction, ~105 words):**

```
Camera: static medium shot, eye-level, locked tripod, no camera movement.
[PERSON_DESCRIPTION] stands in [SAME_SETTING] wearing [SAME_CLOTHING]
against a [SAME_BACKGROUND]. Both hands begin clasped in front of the
body. The person's head turns slowly but deliberately from looking left
to looking right, as if something fascinating has appeared on the right
side. The expression transforms from bored contentment into wide-eyed
excited interest with eyebrows rising and mouth opening slightly. The
right hand uncurls and lifts slightly as if instinctively reaching toward
the right. The left hand drops to the side. The upper body begins
rotating to follow the gaze. Natural even lighting. One person only.
```

**Text Overlay Config:**

```json
{
  "overlays": [
    {
      "text": "[WHAT_THEY_HAVE]",
      "font_size": 44,
      "position": [80, 400],
      "start_time": 0,
      "end_time": 5,
      "outline_width": 4
    },
    {
      "text": "[WHAT_THEY_WANT]",
      "font_size": 44,
      "position": [600, 400],
      "start_time": 5,
      "end_time": 10,
      "outline_width": 4
    },
    {
      "text": "Me:",
      "font_size": 40,
      "position": "center_bottom",
      "start_time": 0,
      "end_time": 10,
      "outline_width": 3
    },
    {
      "text": "@[HANDLE]",
      "font_size": 38,
      "position": "bottom_right",
      "start_time": 0,
      "end_time": 10,
      "outline_width": 3
    }
  ]
}
```

**Tips:**
- The HEAD TURN is the key moment. It must be slow enough to read but decisive. WAN handles head turns well -- this is one of the safer motion types.
- Do NOT try to show the actual objects of attention. The text labels carry that information. The video only shows the person and their reaction.
- Keep hands simple: clasped in front for Panel 1, unclasp and separate for Panel 2. No objects.
- The "left to right" gaze direction should be consistent with your text placement. Left = what they have. Right = the temptation.
- This works especially well for niche humor where the "temptation" is something only the in-group would understand.

---

## 3. Niche Adaptation Guide

### Adapting Any Template to Any Niche

The power of these templates is that the STRUCTURE (expressions, gestures, panel timing)
stays the same regardless of niche. Only three things change:

1. **Text content** -- What the captions say (niche vocabulary, insider references)
2. **Setting/clothing** -- Where the person is and what they wear (contextual cues)
3. **Specific props** -- Rarely, and only simple ones (WAN handles objects poorly)

### Adaptation Process

**Step 1: Identify the niche emotion.**
Every meme maps a universal emotion to a specific context.
- Frustration: "When X doesn't work" (applies to any niche)
- Temptation: "When you know you shouldn't but..." (applies to any niche)
- Pride: "That feeling when you finally..." (applies to any niche)
- Gatekeeping: "Real [niche people] know..." (applies to any niche)

**Step 2: Choose the template that matches the emotion.**

| Emotion/Theme         | Best Templates              |
|----------------------|------------------------------|
| Preference/hot take  | Drake, Roll Safe            |
| Disappointment       | Before/After, Panik/Kalm    |
| Escalation/absurdity | Expanding Brain, Panik      |
| Archetypes/identity  | Stereotype Compilation      |
| Temptation/priority  | Distracted Boyfriend        |
| Relatability         | POV Reaction, Before/After  |

**Step 3: Fill in the niche-specific details.**

Replace placeholders with niche vocabulary. Examples across niches:

| Placeholder           | Hunting                      | Tech/Dev                      | Fitness                        | Cooking                        | Parenting                      |
|-----------------------|------------------------------|-------------------------------|--------------------------------|--------------------------------|--------------------------------|
| `[PERSON_DESCRIPTION]`| Man in his 40s, weathered    | Person in their 20s, casual   | Athletic woman, toned build    | Person in their 30s, friendly  | Tired parent, 30s              |
| `[CLOTHING]`          | Camo jacket, orange vest     | Hoodie, jeans                 | Gym shorts, tank top           | Apron over casual clothes      | Stained t-shirt, sweatpants    |
| `[SETTING]`           | Forest clearing, dawn        | Home office, dual monitors    | Weight room, mirrors           | Modern kitchen, counter        | Living room, toys on floor     |
| `[NICHE_PROBLEM]`     | "Buck walks away at 30 yards"| "Production server is down"   | "Skipped leg day again"        | "Recipe says 'season to taste'"| "Toddler found the markers"   |

### Niche-Specific Vocabulary Banks

**Hunting:** buck, doe, blind, stand, rack, spread, rut, tag, draw,
public land, private lease, game cam, trail cam, scent control, wind direction,
opening day, last light, blood trail, ground shrinkage, ground blind, saddle hunting

**Tech/Programming:** deploy, push to prod, merge conflict, code review, sprint,
standup, tech debt, refactor, legacy code, stack overflow, rubber duck debugging,
"it works on my machine," microservices, monolith, CI/CD, hot fix, rollback

**Fitness:** PR, one-rep max, leg day, bulk, cut, macros, pre-workout, gains,
natty, sets, reps, spot me, smith machine, free weights, cardio bunny,
gym bro, rest day, DOMS, progressive overload

**Cooking:** mise en place, seasoning, al dente, searing, deglazing, fond,
resting the meat, "to taste," sous vide, cast iron, non-stick, sharp knife,
dull knife, recipe vs reality, portion size, meal prep, "just a pinch"

**Parenting:** nap time, bedtime routine, screen time, tantrum, meltdown,
snack, picky eater, "are we there yet," bath time, car seat, diaper blowout,
"I'm not tired," sleep regression, teething, growth spurt

**Gaming:** lag, ping, ranked, casual, noob, tryhard, meta, nerf, buff,
rage quit, AFK, GG, clutch, carry, feed, toxic, grind, loot, RNG,
"one more game," respawn, sweaty lobby

### What Makes Niche Memes Viral

1. **Insider knowledge + universal emotion.** The situation is niche-specific enough
   that only people in the community truly "get it," but the emotional reaction
   (frustration, excitement, defeat) is universal. This creates a feeling of
   "this is SO us" that drives sharing.

2. **Specificity over generality.** "When the code breaks" is generic.
   "When you push to prod on Friday at 4:59 PM and the Slack alerts start" is specific.
   Specific = relatable to the in-group = viral within that group.

3. **Accuracy over exaggeration.** The best niche memes are funny because they are
   TRUE, not because they are exaggerated. The audience laughs in recognition, not
   at absurdity (unless the format calls for it, like Expanding Brain).

4. **Timing with niche events.** Hunting memes hit hardest during season.
   Fitness memes peak in January. Parenting memes spike at back-to-school.
   Tech memes land during outages and product launches.

---

## 4. Prompt Engineering for Meme Videos

### Describing Expressions That Read Well in Short Clips

Expressions must be EXAGGERATED beyond what looks natural in a still photo.
What reads as "slightly surprised" in a photograph reads as "neutral" in a
3-5 second video clip viewed on a phone screen. Scale up every expression.

**Expression intensity scale for video:**

| Intended Read  | Still Photo Level   | Video Prompt Level                        |
|----------------|---------------------|-------------------------------------------|
| Neutral        | Resting face        | "Thoughtful expression, slightly furrowed brow" |
| Happy          | Slight smile        | "Wide genuine smile, eyes crinkling, raised cheeks" |
| Surprised      | Raised eyebrows     | "Wide eyes, mouth dropping open, eyebrows at maximum height" |
| Disappointed   | Slight frown        | "Drooping eyelids, deep frown, shoulders sagging visibly" |
| Angry          | Furrowed brow       | "Deeply furrowed brow, clenched jaw, nostrils flaring" |
| Confused       | Head tilt           | "Squinting eyes, mouth twisted to one side, head tilting sharply" |
| Smug           | Half-smile          | "Knowing smirk, squinted eyes, chin raised, head tilted" |

### Keeping Motion Minimal but Alive

WAN 2.6 produces the best results with MINIMAL motion. But a completely frozen person
looks uncanny. Include these "life signals" in every prompt:

**Always include:**
- "Chest rises and falls with [calm/slow/rapid/shallow] breathing" -- the single most
  important life signal. Always specify the breathing tempo to match the emotion.
- "Occasional slow blink" or specify blink behavior for the expression.

**Selectively include (pick 1-2 per panel):**
- "Head tilts slightly to [direction]" -- safe, WAN handles this well
- "Eyes shift slowly to [direction]" -- safe for gaze changes
- "Shoulders [rise/drop/square]" -- safe for posture changes
- "Weight shifts subtly from one foot to the other" -- adds subtle body sway
- "A slow [nod/head shake]" -- safe if specified as slow

**Avoid:**
- Walking, stepping, or any foot movement beyond weight shifting
- Fast or jerky head movements
- Reaching for or picking up objects
- Interacting with furniture or surfaces
- Any full-arm extension or sweeping gesture (moderate artifact risk)

### Consistent Character Across Panels

For multi-panel memes, character consistency is critical. Follow these rules:

1. **Lock the person description.** Write one detailed description and copy-paste it
   into every panel prompt. Include:
   - Approximate age range ("in their 30s")
   - Build ("medium build," "athletic," "stocky")
   - Distinguishing feature ("short beard," "curly hair," "glasses")
   - These should be IDENTICAL across all panels.

2. **Lock the clothing.** Specify the exact same clothing in every panel. Use precise
   descriptions ("dark navy blue henley shirt with sleeves pushed to elbows") rather
   than vague ones ("casual shirt"). The more specific the clothing description, the
   more consistent WAN will render it.

3. **Lock the setting.** Use the same setting description in every panel. If the
   background includes specific elements ("white subway tile backsplash"), mention
   them in every prompt.

4. **Vary ONLY what needs to vary:** expression, hand position, lighting intensity,
   and breathing tempo. Everything else stays frozen.

### Background/Setting Consistency

**Best settings for meme videos (most controllable):**
- Solid-color wall (white, gray, light blue) -- highest consistency
- Simple indoor room (kitchen, office, gym) -- good consistency
- Single-texture backgrounds (brick wall, wood paneling) -- good consistency

**Risky settings (less controllable):**
- Outdoor nature scenes -- foliage varies between generations
- Crowded environments -- WAN may generate partial additional people
- Complex interiors with many objects -- objects shift between panels

**Setting description template:**
```
[ROOM_TYPE] with [PRIMARY_SURFACE] and [SECONDARY_ELEMENT].
[LIGHTING_SOURCE] provides [LIGHTING_QUALITY].
```

Example: "Modern kitchen with white subway tile backsplash and dark granite
countertop. Overhead recessed lighting provides bright even illumination."

---

## 5. Text Overlay Best Practices

### Font Size Guidelines

| Text Role          | Font Size | Use Case                                    |
|--------------------|-----------|---------------------------------------------|
| Main caption       | 48-60px   | Primary meme text, "POV:", template labels  |
| Secondary text     | 36-44px   | Supporting line, description, subtitle      |
| Label text         | 40-48px   | Panel labels ("Expectation:", type names)   |
| Handle/watermark   | 36-40px   | Social media handle                         |
| Status labels      | 56-64px   | "PANIK", "KALM" (needs to be BIG)          |

### Position Reference

Standard named positions used by `add_overlays.py`:

| Position Name       | Coordinates (1080x1920) | Description                        |
|---------------------|-------------------------|------------------------------------|
| `center_top`        | x=centered, y=9% height | Primary caption area              |
| `center_top_line2`  | x=centered, y=9%+62px   | Second line below primary caption |
| `center_bottom`     | x=centered, y=85% height| Bottom-center caption area        |
| `bottom_left`       | x=80px, y=h-80px        | Left-aligned bottom corner        |
| `bottom_right`      | x=w-text_w-80, y=h-80   | Right-aligned bottom corner       |

Custom positions can be specified as `[x, y]` pixel coordinates for the
1080x1920 canvas.

### Timing Rules

- **Text must appear at the same frame the panel starts.** Do not delay text appearance
  within a panel -- viewers need context immediately.
- **Text must disappear when the panel ends.** Overlapping text across panels creates
  confusion.
- **For single-panel memes,** keep text visible for the entire duration.
- **For multi-panel memes,** each text block's `start_time` and `end_time` must exactly
  match its panel's time boundaries.
- **Panel timing reference:**

  | Total Panels | Seconds per Panel | Total Duration |
  |-------------|-------------------|----------------|
  | 1           | 5-10s             | 5-10s          |
  | 2           | 5s each           | 10s            |
  | 3           | 3-5s each         | 9-15s          |
  | 4           | 3-4s each         | 12-16s         |
  | 5-6         | 3s each           | 15-18s         |

### Style Rules

**Default text style (use for most memes):**
- Fill color: white `(255, 255, 255, 255)`
- Outline color: black `(0, 0, 0, 200)`
- Outline width: 3-4px
- This combination is readable over any background.

**Colored text (use for PANIK/KALM and labels):**
- Red: `(255, 80, 80, 255)` -- danger, panic, alert
- Green: `(80, 200, 80, 255)` -- calm, safe, approved
- Yellow: `(255, 220, 50, 255)` -- caution, medium intensity
- Blue: `(80, 150, 255, 255)` -- cool, chill, informational
- Always keep the black outline even with colored text.

**Font selection:**
- **Impact-style / bold sans-serif** (HelveticaNeue Bold, system default): Use for
  classic meme formats (Drake, Expanding Brain, Panik/Kalm). This is the "meme font"
  that audiences expect.
- **Modern sans-serif** (SF Pro, Helvetica): Use for cleaner, more "social media native"
  memes (POV reactions, compilations). Feels more like TikTok/Instagram content than
  a traditional meme.
- On macOS, both are available via system fonts:
  - Bold: `/System/Library/Fonts/HelveticaNeue.ttc` (index 1 for Bold)
  - Regular: `/System/Library/Fonts/Helvetica.ttc`

**Handle placement strategy:**
- Place the social handle (`@username`) in the `bottom_left` for the first half of the
  video and `bottom_right` for the second half. This prevents TikTok's UI elements
  (which are on the right side) from permanently covering the handle throughout the
  entire video.
- Alternatively, use `bottom_right` for the entire duration if the video is short (under 7s).

---

## 6. Important Rules Summary

These rules MUST be followed for every meme video generation:

1. **Seedream prompts MUST specify camera and lens.** Always include
   "Shot on Canon EOS R5, 85mm f/1.4" (or equivalent) for photorealism.

2. **WAN 2.6 prompts MUST follow ALL structural rules:**
   - Camera description FIRST (type, angle, movement/no movement)
   - State-based descriptions (describe what IS, not what HAPPENS)
   - Both hands accounted for in every prompt
   - 80-120 word count range
   - End with "One person only."

3. **Each panel generates from its own independent base image.** Do NOT feed the last
   frame of Panel 1 as the input for Panel 2. Each panel starts fresh from its own
   Seedream-generated image. This avoids compounding WAN artifacts across panels.

4. **Text is NEVER generated inside the image or video.** All text is added as a
   post-processing overlay using `add_overlays.py` and ffmpeg compositing. Asking
   Seedream or WAN to render text will produce garbled, unreadable results.

5. **One person per panel.** WAN 2.6 handles single-person scenes reliably. Adding
   a second person creates identity-blending, ghosting, and limb-confusion artifacts.

6. **Avoid complex hand-object interactions.** Holding a phone, gripping a tool, or
   manipulating any object has approximately 40% artifact rate. Prefer hands-only
   gestures (pointing, open palms, clasped hands, fists) with no objects.

7. **Use simple backgrounds.** Solid walls, simple rooms, and single-environment settings
   produce the most consistent results across panels. Complex outdoor scenes or
   environments with many objects reduce consistency between multi-panel meme segments.

8. **Match lighting descriptions across panels.** If Panel 1 says "soft warm studio
   lighting," every subsequent panel must use the same phrase. Lighting mismatches
   between panels break visual continuity.

9. **Always include negative prompts for WAN generation:**
   ```
   camera movement, extra people, morphing, jump cuts, text, watermarks,
   subtitles, low resolution, worst quality, low quality, defects, blurry,
   motion blur on subject, changing clothes, disappearing limbs
   ```

10. **Resolution and format:** Always generate at 1080x1920 (9:16 vertical) for
    TikTok/Reels/Shorts compatibility. Use `"resolution": "1080p"` in WAN API calls.
