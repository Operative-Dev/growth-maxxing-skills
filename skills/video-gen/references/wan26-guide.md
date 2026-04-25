# WAN 2.6 Image-to-Video: Comprehensive Prompt Engineering Guide

A field-tested guide for generating high-quality AI video with WAN 2.6 on fal.ai. These techniques were developed through iterative experimentation (v1 through v3) and dramatically improve output quality.

## Core Principles

### 1. State-Based Prompts (Most Important)

Describe what IS happening, not what will happen. WAN 2.6 generates smoother motion when given a continuous present state rather than a sequence of actions.

**Bad:** "She picks up the spatula and stirs the pan"
**Good:** "She stirs the frying pan contents with a wooden spatula in her right hand, using slow steady circular motions"

**Bad:** "He walks to the desk and sits down"
**Good:** "He sits at the wooden desk, both hands resting on the keyboard, typing with steady rhythmic finger movements"

The model interprets sequences as multiple actions to pack into the duration, causing jerky transitions. A single continuous state produces smooth, natural motion.

### 2. Hand Inventory (Always Describe Both Hands)

WAN 2.6 is prone to generating phantom objects, extra fingers, and hands doing unexpected things. The fix: explicitly describe what BOTH hands are doing in every prompt.

**Bad:** "She stirs the pot"
**Good:** "She stirs the pot with a metal spoon in her right hand. Her left hand holds the pot handle, keeping it steady."

Rules:
- Always mention right hand AND left hand
- Describe what each hand HOLDS or WHERE it rests
- Never use "or" (e.g., "left hand on counter or handle") — ambiguity causes drift
- If a hand is empty, say where it is: "Her left hand rests flat on the countertop"

### 3. Camera Lock

Always start your prompt with a camera description that prevents the model from drifting into close-ups, pans, or angle changes.

**Template:** "Static [wide/medium] shot from [height], locked camera position throughout, no zoom or pan."

Common heights:
- "table level" — for desk/kitchen scenes shot from sitting position
- "chest height" — for standing scenes
- "eye level" — for face-to-face conversations
- "low angle" — for dramatic shots looking up

### 4. Prompt Length: 80-120 Words, Max 800 Characters

WAN 2.6 has a soft limit around 800 characters. Prompts beyond this get truncated or cause the model to ignore later details. Stay concise.

Structure:
1. Camera description (1 sentence)
2. Subject state and action (2-3 sentences)
3. Both hands described (1-2 sentences)
4. Environment anchors (1 sentence)
5. Lighting (a few words)

### 5. Anchor Persistent Scene Elements

Mention objects that should remain stable throughout the video. This prevents them from disappearing or morphing.

**Example:** "A MacBook laptop with a code editor sits on the wooden table in the foreground."

Good anchors: furniture, screens, appliances, architectural features. These ground the scene and reduce visual drift.

---

## Negative Prompt Cheat Sheet

### Anti-Phantom (Prevents Extra Objects)
```
extra objects in hands, phantom objects, objects appearing, duplicate spatula,
extra utensils, floating objects
```

### Anti-Drift (Prevents Camera/Identity Changes)
```
camera movement, zoom, camera pan, close-up, camera shift, camera shake,
camera drift, angle change, identity drift, face morphing, object warping
```

### Anti-Hand (Prevents Hand Deformations)
```
extra fingers, deformed hands, mangled hands, duplicate limbs, extra arms
```

### Anti-Camera (Prevents Unwanted Motion)
```
fast motion, jerky motion, sudden movement, frozen pose, motion blur,
sudden jerky movement
```

### Anti-Quality (Standard Quality Guards)
```
text, watermarks, low quality, worst quality, blurry, defects
```

### Proven Combined Negative Prompt

This is the battle-tested negative prompt that works well across most scenes:

```
camera movement, zoom, camera pan, close-up, camera shift,
extra objects in hands, phantom objects, objects appearing, morphing,
extra fingers, deformed hands, mangled hands, duplicate limbs,
identity drift, face morphing, object warping,
sudden jerky movement, frozen pose, motion blur,
extra people, text, watermarks, low quality, worst quality, blurry, defects
```

---

## Generation Modes

### Single 15-Second (Recommended for Most Cases)

**Parameters:**
- `duration`: "15"
- `enable_prompt_expansion`: false
- `multi_shots`: false
- `resolution`: "1080p"

**When to use:** Continuous single-action scenes (cooking, typing, walking). The flowing narrative approach produces the most natural motion.

**Prompt style:** One continuous state description. No shot markers or time codes.

### Chained Nx5-Second (Arbitrary Length)

**Parameters per segment:**
- `duration`: "5"
- `enable_prompt_expansion`: false
- `multi_shots`: false
- `resolution`: "1080p"
- Same `seed` for ALL segments

**When to use:** Scenes with distinct activity changes where each 5s window shows one action. Best for fine-grained control over many short activities. For videos over 30s with fewer activity changes, prefer Nx15s.

**Pipeline:**
1. Generate segment 1 from first frame
2. For each subsequent segment i (2 through N):
   a. Extract last frame of segment i-1
   b. Generate segment i from that last frame
3. Stitch all N segments with cross-dissolve (0.4s)

**Key findings:**
- Same seed across all segments produces consistent motion style
- Cross-dissolve (0.4s) hides segment seams without losing too much duration
- Each segment prompt should describe ONE activity only
- Total output: `N*5 - (N-1)*0.4` seconds
- For 3 segments (15s target): ~14.2s final
- For 9 segments (45s target): ~41.8s final

**Considerations for many segments (6+):**
- Quality may degrade slightly over many generations due to cumulative last-frame conditioning
- Keep prompts highly consistent in camera/clothing/scene to prevent drift
- Generation time scales linearly: ~2-3 min per segment plus overhead

### Chained Nx15-Second (Arbitrary Length)

**Parameters per segment:**
- `duration`: "15"
- `enable_prompt_expansion`: false
- `multi_shots`: false
- `resolution`: "1080p"
- Same `seed` for ALL segments

**When to use:** Longer videos (30s+) where each 15s window shows a continuous activity. Preferred over Nx5s when there are fewer distinct activity changes, as it produces fewer seams and each segment has more natural flowing motion.

**Pipeline:**
1. Generate segment 1 from first frame (like single mode, but as part of a chain)
2. For each subsequent segment i (2 through N):
   a. Extract last frame of segment i-1
   b. Generate segment i from that last frame with its own flowing prompt
3. Stitch all N segments with cross-dissolve (0.5s recommended for 15s segments)

**Key findings:**
- 15s segments are individually smoother than 5s segments (more time for motion to develop)
- Cross-dissolve of 0.5s works well for 15s segments (proportionally shorter relative to segment)
- Each segment prompt should be a full flowing narrative (80-120 words)
- Same seed across all segments maintains consistent motion style
- Total output: `N*15 - (N-1)*0.5` seconds
- For 2 segments (30s target): ~29.5s final
- For 3 segments (45s target): ~44.0s final
- For 4 segments (60s target): ~58.5s final

### Multi-Shot (Not Recommended)

Using `multi_shots: true` and `enable_prompt_expansion: true` with shot markers (`[0:00-0:05]`) is less reliable. The model often ignores shot boundaries or produces jarky transitions. The flowing narrative approach consistently outperforms this.

---

## First Frame Selection Tips

The conditioning image (first frame) has enormous impact on output quality:

1. **Resolution matters:** Use the highest quality frame available. Minimum 720p, prefer 1080p+
2. **Clear subject:** The subject should be clearly visible and in the pose closest to the starting action
3. **Stable composition:** The frame should represent the camera angle you want maintained
4. **Good lighting:** Well-lit frames produce better results than dark or backlit ones
5. **No motion blur:** Use a sharp, clear frame — motion blur in the conditioning image propagates

---

## Common Failure Modes + Fixes

| Failure | Cause | Fix |
|---------|-------|-----|
| Phantom objects appear | Ambiguous hand description | Describe BOTH hands explicitly |
| Camera zooms/pans | No camera lock in prompt | Start with "Static [X] shot, locked camera" |
| Subject morphs/changes | Identity drift over long clip | Add "one person only" and anchor clothing |
| Extra fingers | WAN 2.6 hand weakness | Add "deformed hands, extra fingers" to negative |
| Jerky transitions | Sequence-based prompt | Use state-based description instead |
| Objects disappear | Not anchored in prompt | Mention persistent objects explicitly |
| Segment seam visible | Hard cut between segments | Use cross-dissolve (0.4s) |
| Motion style changes | Different seeds per segment | Use SAME seed for all segments |
| Prompt ignored (partial) | Prompt too long (>800 chars) | Cut to 80-120 words, remove redundancy |
| Frozen/minimal motion | Over-constrained prompt | Reduce "steady", "slow", "minimal" modifiers |
| Drift over many segments | Cumulative conditioning error | Keep all prompts camera/clothing/scene identical; consider fewer, longer segments |
| Inconsistent motion style | Seed mismatch or prompt variation | Use identical seed and nearly identical scene descriptions across all segments |
| Very long generation time | Many short segments | Prefer chained-15s over chained-5s for fewer segments when possible |

---

## Parameter Reference

| Parameter | Value | Notes |
|-----------|-------|-------|
| `prompt` | string | 80-120 words, max 800 chars |
| `image_url` | URL | fal.ai upload URL of conditioning image |
| `resolution` | "1080p" | Also supports "720p", "480p" |
| `duration` | "5" or "15" | 5s for fine-grained chained segments, 15s for single or flowing chained segments |
| `negative_prompt` | string | See cheat sheet above |
| `enable_prompt_expansion` | false | Always false — expansion adds unwanted details |
| `multi_shots` | false | Always false — flowing narrative is superior |
| `seed` | int | Use same seed across chained segments |
| `enable_safety_checker` | false | Disable for creative control |

### API Endpoint
```
wan/v2.6/image-to-video
```

### Upload
Use `fal_client.upload_file(path)` to upload conditioning images. Returns a URL.

---

## Prompt Template Structure

```
[Camera lock] [Scene context].
[Subject description] [current action/state].
[Right hand] [what it holds or does].
[Left hand] [what it holds or where it rests].
[Posture/body position].
[Persistent environment anchors].
[Lighting]. [Constraint: "One person only."]
```

**Example (95 words, 642 chars):**
```
Static wide shot from table level, locked camera position throughout, no zoom or pan.
A woman in a dark turtleneck stands at a stovetop in a modern kitchen.
She stirs food in the frying pan with a wooden spatula in her right hand,
using slow steady circular motions.
Her left hand rests flat and still on the countertop beside the stove.
Her posture is upright and relaxed, with minimal body movement.
A MacBook laptop with a code editor sits on the wooden table in the foreground.
Warm kitchen lighting. One person only.
```
