# WAN 2.6 Prompt Templates by Scene Type

Copy-paste templates for common scenes. Replace bracketed `[placeholders]` with specifics from your frame analysis. All templates follow the rules: state-based, both hands, camera lock, 80-120 words.

---

## Kitchen / Cooking

### Stovetop Stirring
```
Static wide shot from table level, locked camera position throughout, no zoom or pan.
[Subject description] stands at the stovetop in [kitchen description].
[He/She] stirs [contents] in the [pan/pot] with a [utensil] in [his/her] right hand,
using slow steady circular motions.
[His/Her] left hand [rests on the counter / holds the handle / grips a towel].
[His/Her] posture is upright and relaxed, with minimal body movement.
[Persistent objects in scene].
[Lighting description]. One person only.
```

### Oven Interaction
```
Static wide shot from table level, locked camera position throughout, no zoom or pan.
[Subject description] bends down at the oven in [kitchen description].
[He/She] holds a [baking tray/dish] with both hands, [sliding it in / pulling it out] carefully.
Both hands grip the edges of the [tray/dish] firmly.
[His/Her] posture is bent forward at the waist, looking down at the oven.
[Persistent objects in scene].
[Lighting description]. One person only.
```

### Cutting / Chopping
```
Static medium shot from counter level, locked camera, no zoom or pan.
[Subject description] stands at the [cutting board/counter] in [kitchen description].
[His/Her] right hand holds a [knife type], making slow steady downward cuts through [ingredient].
[His/Her] left hand holds the [ingredient] steady, fingers curled safely away from the blade.
[His/Her] posture is upright, leaning slightly forward over the cutting board.
[Persistent objects in scene].
[Lighting description]. One person only.
```

---

## Desk / Workspace

### Typing at Computer
```
Static wide shot from [desk level / over-shoulder], locked camera position throughout, no zoom or pan.
[Subject description] sits at a [desk description] in [room description].
Both hands rest on the keyboard, fingers typing with steady rhythmic movements.
[His/Her] gaze is fixed on the [monitor/laptop] screen showing [screen content].
[His/Her] posture is [upright / slightly hunched], seated in [chair description].
[Persistent objects: monitor, mouse, coffee cup, etc.].
[Lighting description]. One person only.
```

### Writing / Drawing
```
Static medium shot from desk level, locked camera, no zoom or pan.
[Subject description] sits at [desk description].
[His/Her] right hand holds a [pen/pencil/stylus], making slow steady [writing/drawing] motions on [paper/tablet].
[His/Her] left hand rests flat on the [paper/desk], keeping it steady.
[His/Her] gaze is focused downward on [his/her] work.
[Persistent objects in scene].
[Lighting description]. One person only.
```

### Phone Call at Desk
```
Static medium shot from desk level, locked camera, no zoom or pan.
[Subject description] sits at [desk description].
[His/Her] right hand holds a phone pressed to [his/her] right ear.
[His/Her] left hand rests on the desk, occasionally gesturing with small movements.
[His/Her] mouth moves slightly as [he/she] speaks, expression [calm/engaged/focused].
[Persistent objects in scene].
[Lighting description]. One person only.
```

---

## Standing / Walking

### Standing Conversation
```
Static medium shot from chest height, locked camera, no zoom or pan.
[Subject description] stands [facing camera / at an angle] in [location].
[His/Her] right hand [gestures gently / holds a drink / rests at side].
[His/Her] left hand [mirrors gesture / holds item / rests at side].
[His/Her] mouth moves slightly as [he/she] speaks, with subtle head nods.
Body sways gently with natural standing motion.
[Background anchors].
[Lighting description]. [Number] person[s] only.
```

### Walking
```
Static wide shot from [waist/chest] height, locked camera, no zoom or pan.
[Subject description] walks [slowly/steadily] [toward camera / across frame / along path] in [location].
[His/Her] right arm swings naturally at [his/her] side.
[His/Her] left hand [holds bag / swings at side / in pocket].
[His/Her] stride is relaxed and even, with natural body movement.
[Background anchors: buildings, trees, sidewalk].
[Lighting description]. [Number] person[s] only.
```

---

## Outdoor

### Sitting on Bench / Cafe
```
Static wide shot from eye level, locked camera position throughout, no zoom or pan.
[Subject description] sits on [bench/chair] at [outdoor location].
[His/Her] right hand [holds coffee cup / rests on armrest / gestures].
[His/Her] left hand [mirrors / holds phone / rests in lap].
[His/Her] posture is relaxed, [leaning back / sitting upright].
[Background anchors: trees, buildings, other furniture].
[Natural daylight / golden hour / overcast lighting]. One person only.
```

### Gardening / Outdoor Activity
```
Static wide shot from waist height, locked camera, no zoom or pan.
[Subject description] [kneels/stands] in [garden/yard description].
[His/Her] right hand [holds tool / reaches for plant / digs].
[His/Her] left hand [supports body / holds pot / steadies tool].
[His/Her] movements are slow and deliberate.
[Background anchors: fence, house, plants].
[Lighting description]. One person only.
```

---

## Social / Group

### Two People Talking
```
Static wide shot from chest height, locked camera, no zoom or pan.
Two people stand [facing each other / side by side] in [location].
[Person 1 description]: right hand [gesture], left hand [position].
[Person 2 description]: right hand [gesture], left hand [position].
Both speak with subtle mouth movements and natural head nods.
Bodies sway gently with natural standing motion.
[Background anchors].
[Lighting description]. Two people only.
```

---

## Negative Prompt (Use With All Templates)

```
camera movement, zoom, camera pan, close-up, camera shift,
extra objects in hands, phantom objects, objects appearing, morphing,
extra fingers, deformed hands, mangled hands, duplicate limbs,
identity drift, face morphing, object warping,
sudden jerky movement, frozen pose, motion blur,
extra people, text, watermarks, low quality, worst quality, blurry, defects
```

---

## Chained Mode: Splitting Into N Segments

### Chained-5s: N Segments of 5 Seconds Each

Calculate `N = ceil(target_duration / 5)`. Each segment describes ONE continuous activity state.

Example for a 15s video (3 segments):
1. **Segment 1 (0-5s):** First activity state
2. **Segment 2 (5-10s):** Second activity state
3. **Segment 3 (10-15s):** Third activity state

Example for a 45s cooking video (9 segments):
1. **Segment 1 (0-5s):** Opening the refrigerator, taking out ingredients
2. **Segment 2 (5-10s):** Setting ingredients on the counter
3. **Segment 3 (10-15s):** Washing vegetables at the sink
4. **Segment 4 (15-20s):** Chopping vegetables on cutting board
5. **Segment 5 (20-25s):** Heating oil in the pan
6. **Segment 6 (25-30s):** Adding vegetables to the pan
7. **Segment 7 (30-35s):** Stirring vegetables in the pan
8. **Segment 8 (35-40s):** Seasoning the dish
9. **Segment 9 (40-45s):** Plating the finished dish

### Chained-15s: N Segments of 15 Seconds Each

Calculate `N = ceil(target_duration / 15)`. Each segment is a full flowing narrative.

Example for a 45s cooking video (3 segments):
1. **Segment 1 (0-15s):** Preparing ingredients at the counter — washing, chopping, arranging
2. **Segment 2 (15-30s):** Cooking at the stovetop — heating, adding ingredients, stirring
3. **Segment 3 (30-45s):** Finishing and plating — seasoning, transferring to plate, garnishing

Example for a 60s workspace video (4 segments):
1. **Segment 1 (0-15s):** Sitting at desk, typing on laptop, reviewing code
2. **Segment 2 (15-30s):** Leaning back, sipping coffee, reading from monitor
3. **Segment 3 (30-45s):** Writing notes on paper, referencing the screen
4. **Segment 4 (45-60s):** Returning to typing, focused coding session

### Rules for ALL Chained Segments (Any Count, Any Duration)

- ONE activity per segment (no transitions within a segment)
- Keep camera lock identical across ALL segments
- Keep clothing/appearance description identical across ALL segments
- Keep environment anchors identical across ALL segments
- Each segment gets its own prompt but shares the same negative prompt and seed
- For very long videos (6+ segments), group related activities to avoid excessive scene changes
- Transitions between segments should feel natural — the last frame of segment N becomes the starting image for segment N+1, so describe states that flow logically
- For chained-15s, use 0.5s fade; for chained-5s, use 0.4s fade
