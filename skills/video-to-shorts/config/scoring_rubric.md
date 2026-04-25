# Viral Shorts Scoring Rubric

Used by `score_transcript_llm.py` to score each candidate segment against five dimensions. Each dimension is scored 0–10; total / 50 = normalized 0.0–1.0 virality score.

## Dimensions

### 1. Hook (0–10)
Does the first 3 seconds grab attention? Scroll-stoppers:
- **10**: Shocking claim, provocative question, or visual surprise
- **7–9**: Strong opening statement that sets up curiosity
- **4–6**: Decent intro but requires patience to see payoff
- **1–3**: Rambling setup, no clear reason to keep watching
- **0**: Starts mid-sentence with no context

### 2. Emotion (0–10)
Does it evoke a strong feeling?
- **10**: Genuine laugh-out-loud, gasp, or tears
- **7–9**: Clearly funny / moving / awe-inspiring
- **4–6**: Mild emotional engagement
- **1–3**: Flat delivery, no emotional content
- **0**: Boring

### 3. Novelty (0–10)
Is this information surprising or counterintuitive?
- **10**: Hot take, rare insight, "I did not know that"
- **7–9**: Interesting fact or fresh angle on familiar topic
- **4–6**: Known info but well-packaged
- **1–3**: Generic advice, nothing new
- **0**: Completely obvious / clichéd

### 4. Clarity (0–10)
Is the clip self-contained? Can a new viewer understand without context?
- **10**: Fully self-contained, makes sense in isolation
- **7–9**: Minor setup needed but meaning is clear
- **4–6**: Some ambiguity, viewer has to infer
- **1–3**: References off-screen topics / previous context
- **0**: Mid-thought, incomprehensible

### 5. Pay-off (0–10)
Does it resolve with a punchline, reveal, or satisfying conclusion?
- **10**: Strong punchline or emotional release at the end
- **7–9**: Clear conclusion or takeaway
- **4–6**: Trails off but delivers some value
- **1–3**: No clear ending, just stops
- **0**: Cut off mid-sentence

## Scoring Protocol

The LLM is given each segment as:

```
SEGMENT [start–end]:
  text: "<transcript text>"
  duration: Xs
```

And must respond with strict JSON:

```json
{
  "hook": 8,
  "emotion": 6,
  "novelty": 7,
  "clarity": 9,
  "payoff": 7,
  "total": 37,
  "virality": 0.74,
  "reason": "Opens with a bold claim about X, resolves with..."
}
```

## Weighting (tunable in select_clips.py)

Default merge weights when combining tiers:

```python
{
  "audio_energy": 0.30,   # from highlight_reel_audio.py peak rank
  "kimi_reel": 0.30,      # from analyze_reel_kimi.py scene salience
  "llm_rubric": 0.40,     # from score_transcript_llm.py
}
```

Normalized weighted sum, then greedy top-N selection with IoU>0.5 deduplication.

## Segment Construction

- **Min length**: 15s (shorter clips can't breathe)
- **Max length**: 90s (TikTok cap)
- **Target**: 30–60s
- **Boundary snapping**: Adjust start/end to nearest scene change within ±2s
- **Speech alignment**: Prefer starts that align with a sentence boundary in the transcript
