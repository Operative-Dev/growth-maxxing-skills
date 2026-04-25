#!/usr/bin/env python3
"""Score transcript candidate segments against a 5-dim viral rubric.

Uses Kimi K2.5 text-only via the Alibaba Coding API. Given a WhisperX
transcript and a list of candidate windows (from highlight_reel_audio),
this script packages each segment's text and asks Kimi for per-dimension
scores in strict JSON. Emits llm_scores.json.

Input:
  --transcript      transcript.json (words + segments)
  --candidates      candidate_windows.json (from highlight_reel_audio)
  --rubric          Path to scoring_rubric.md (default: skill config)
  --output          llm_scores.json
  --model           alibaba/kimi-k2.5 (default)

Output llm_scores.json:
  {
    "segments": [
      {
        "reel_start": 12.4,
        "reel_end": 54.3,
        "text": "...",
        "hook": 8, "emotion": 6, "novelty": 7, "clarity": 9, "payoff": 7,
        "total": 37, "virality": 0.74,
        "reason": "..."
      },
      ...
    ]
  }
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

_SKILLS_ROOT = Path.home() / ".claude" / "skills"
sys.path.insert(0, str(_SKILLS_ROOT / "video-gen" / "scripts"))

try:
    from utils import _post_with_retries, load_keys  # type: ignore
except ImportError as e:
    print(f"ERROR: cannot import from video-gen utils: {e}", file=sys.stderr)
    sys.exit(2)


KIMI_BASE_URL = "https://coding-intl.dashscope.aliyuncs.com/apps/anthropic/v1/messages"
DEFAULT_MODEL = "kimi-k2.5"  # via Alibaba Coding API (Anthropic-compatible format)


def _source_to_reel(source_ts: float, segments: list) -> float | None:
    """Convert a source-time timestamp to reel-time.

    Returns None if the timestamp falls in a gap (no peak covers it).
    """
    for seg in segments:
        ss = float(seg.get("source_start", 0.0))
        se = float(seg.get("source_end", ss))
        if ss <= source_ts <= se + 0.01:
            rs = float(seg.get("reel_start", 0.0))
            return round(rs + (source_ts - ss), 3)
    return None


def _slice_transcript(
    transcript: dict,
    start: float,
    end: float,
    reel_segments: list | None = None,
) -> str:
    """Concatenate all words that fall within [start, end].

    If ``reel_segments`` is provided, ``start``/``end`` are in source time
    and are first converted to reel time so they can be matched against the
    transcript (which is always in reel time).
    """
    if reel_segments:
        reel_start = _source_to_reel(start, reel_segments)
        reel_end = _source_to_reel(end, reel_segments)
        if reel_start is None or reel_end is None:
            return ""  # falls in a gap — no transcript
        start, end = reel_start, reel_end

    out = []
    for seg in transcript.get("segments", []):
        seg_start = float(seg.get("start", 0.0))
        seg_end = float(seg.get("end", 0.0))
        if seg_end < start or seg_start > end:
            continue
        text = (seg.get("text") or "").strip()
        if text:
            out.append(text)
    if not out:
        for w in transcript.get("words", []):
            ws = float(w.get("start", 0.0))
            we = float(w.get("end", 0.0))
            if we < start or ws > end:
                continue
            out.append(w.get("word", ""))
    return " ".join(out).strip()


_RUBRIC_PROMPT = """You are a social media editor scoring a candidate clip for viral potential.

Score the clip against these 5 dimensions, each on a 0-10 integer scale:

1. HOOK — Does the first 3 seconds grab attention?
2. EMOTION — Does it evoke laughter, gasp, tears, or "whoa"?
3. NOVELTY — Is it surprising, counterintuitive, or a hot take?
4. CLARITY — Is it self-contained, understandable without outside context?
5. PAYOFF — Does it resolve with a punchline, reveal, or conclusion?

Return ONLY a strict JSON object with this exact shape (no prose, no markdown):

{
  "hook": <int 0-10>,
  "emotion": <int 0-10>,
  "novelty": <int 0-10>,
  "clarity": <int 0-10>,
  "payoff": <int 0-10>,
  "reason": "<one short sentence>"
}

Clip text:
---
{clip_text}
---
"""


_BRAND_RUBRIC_PROMPT = """You are a social media editor scoring a candidate clip for viral potential AND brand fit.

Score the clip against these 6 dimensions, each on a 0-10 integer scale:

1. HOOK — Does the first 3 seconds grab attention?
2. EMOTION — Does it evoke laughter, gasp, tears, or "whoa"?
3. NOVELTY — Is it surprising, counterintuitive, or a hot take?
4. CLARITY — Is it self-contained, understandable without outside context?
5. PAYOFF — Does it resolve with a punchline, reveal, or conclusion?
6. BRAND_FIT — Does it align with the brand described below?
   - Brand name: {brand_name}
   - Niche: {brand_niche}
   - Voice: {brand_voice}
   - Audience: {brand_audience}
   - Description: {brand_description}
   - Banned topics (score 0 if ANY are mentioned): {banned_topics}

{brand_guide_section}{voice_guide_section}

Return ONLY a strict JSON object with this exact shape (no prose, no markdown):

{
  "hook": <int 0-10>,
  "emotion": <int 0-10>,
  "novelty": <int 0-10>,
  "clarity": <int 0-10>,
  "payoff": <int 0-10>,
  "brand_fit": <int 0-10>,
  "reason": "<one short sentence>"
}

Clip text:
---
{clip_text}
---
"""


# Hard cap for injected brand guide / voice markdown so we never blow past
# the model's context. Kimi K2.5-8k has ~8k tokens total; we keep brand
# context well under 2k chars each (~500 tokens) to leave room for the
# transcript slice.
_MAX_GUIDE_CHARS = 2000


def _load_brand_profile(path: str | None) -> dict | None:
    if not path:
        return None
    try:
        return json.loads(Path(path).read_text())
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"[score] brand profile load failed: {e}", file=sys.stderr)
        return None


def _truncate_guide(md: str | None, limit: int = _MAX_GUIDE_CHARS) -> str:
    if not md:
        return ""
    md = str(md).strip()
    if len(md) <= limit:
        return md
    return md[:limit].rstrip() + "\n…(truncated)"


def _render_brand_prompt(clip_text: str, brand: dict) -> str:
    banned = brand.get("banned_topics") or []
    guide_md = _truncate_guide(brand.get("brand_guide_md"))
    voice_md = _truncate_guide(brand.get("voice_md"))

    brand_guide_section = (
        f"BRAND GUIDE (authoritative context):\n---\n{guide_md}\n---\n\n"
        if guide_md
        else ""
    )
    voice_guide_section = (
        f"BRAND VOICE (tone + word-choice cues):\n---\n{voice_md}\n---\n\n"
        if voice_md
        else ""
    )

    return (
        _BRAND_RUBRIC_PROMPT
        .replace("{brand_name}", str(brand.get("name") or "this brand"))
        .replace("{brand_niche}", str(brand.get("niche") or "general"))
        .replace("{brand_voice}", str(brand.get("voice") or "neutral"))
        .replace("{brand_audience}", str(brand.get("target_audience") or "general"))
        .replace("{brand_description}", str(brand.get("description") or "n/a"))
        .replace("{banned_topics}", ", ".join(banned) if banned else "none")
        .replace("{brand_guide_section}", brand_guide_section)
        .replace("{voice_guide_section}", voice_guide_section)
        .replace("{clip_text}", clip_text[:4000])
    )


def _extract_json(text: str) -> dict | None:
    text = text.strip()
    # Strip markdown fences if any
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text)
    # Find first {...} balanced block
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                block = text[start : i + 1]
                try:
                    return json.loads(block)
                except json.JSONDecodeError:
                    return None
    return None


def _score_with_kimi(
    clip_text: str,
    api_key: str,
    model: str,
    brand: dict | None = None,
) -> dict:
    """Single Kimi call returning the rubric dict.

    When ``brand`` is present, uses the 6-dimension rubric with a
    ``brand_fit`` score and injects brand context into the system prompt.
    """
    if brand:
        prompt = _render_brand_prompt(clip_text, brand)
        system_msg = (
            "You are a strict JSON scoring engine for short-form video clips. "
            "You evaluate both viral potential and brand fit."
        )
    else:
        prompt = _RUBRIC_PROMPT.replace("{clip_text}", clip_text[:4000])
        system_msg = (
            "You are a strict JSON scoring engine for short-form video clips."
        )
    payload = {
        "model": model,
        "system": system_msg,
        "messages": [
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "max_tokens": 400,
    }
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
    }

    try:
        resp = _post_with_retries(
            KIMI_BASE_URL,
            json_payload=payload,
            headers=headers,
            attempts=3,
            read_timeout=60,
            label="Kimi scoring",
        )
    except Exception as e:
        print(f"[score] Kimi call failed: {e}", file=sys.stderr)
        return {"error": str(e)}

    if resp is None:
        return {"error": "no response from Kimi API"}

    try:
        data = resp.json()
    except Exception as e:
        print(f"[score] failed to parse response JSON: {e}", file=sys.stderr)
        return {"error": f"bad JSON: {e}"}

    if "error" in data:
        err = data["error"]
        print(f"[score] API error: {err}", file=sys.stderr)
        return {"error": str(err)}

    try:
        # Anthropic format: content is an array of blocks
        blocks = data.get("content") or []
        content = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
    except (KeyError, IndexError, AttributeError) as e:
        print(f"[score] unexpected Kimi response shape: {e}", file=sys.stderr)
        return {"error": "bad response shape"}

    parsed = _extract_json(content)
    if not parsed:
        return {"error": "could not parse JSON", "raw": content[:500]}
    return parsed


def _finalize_score(raw: dict, brand_aware: bool = False) -> dict:
    """Clamp & compute total / virality.

    If ``brand_aware`` is True, we expect a 6th ``brand_fit`` dimension and
    blend it into the virality score at 10% weight:
        virality = (core_5_avg * 0.9) + (brand_fit_norm * 0.1)
    This keeps scoring comparable to non-brand runs while giving brand fit
    a meaningful influence on ranking.
    """
    dims = ["hook", "emotion", "novelty", "clarity", "payoff"]
    out = {}
    total = 0
    for d in dims:
        v = raw.get(d, 0)
        try:
            v = int(v)
        except (TypeError, ValueError):
            v = 0
        v = max(0, min(10, v))
        out[d] = v
        total += v
    out["total"] = total
    if brand_aware:
        bf = raw.get("brand_fit", 0)
        try:
            bf = int(bf)
        except (TypeError, ValueError):
            bf = 0
        bf = max(0, min(10, bf))
        out["brand_fit"] = bf
        # core_5_avg in [0,1] * 0.9 + brand_fit/10 * 0.1
        out["virality"] = round((total / 50.0) * 0.9 + (bf / 10.0) * 0.1, 3)
    else:
        out["virality"] = round(total / 50.0, 3)
    out["reason"] = str(raw.get("reason") or "").strip()[:240]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="LLM rubric scoring of candidate clips.")
    ap.add_argument("--transcript", required=True)
    ap.add_argument("--candidates", required=True, help="candidate_windows.json")
    ap.add_argument("--output", required=True)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--max-segments", type=int, default=20,
                    help="Stop scoring after N candidates (default 20)")
    ap.add_argument(
        "--brand-profile-json",
        default=None,
        help="Path to a brand profile JSON — enables the 6-dim brand_fit rubric.",
    )
    ap.add_argument(
        "--reel-map",
        default=None,
        help="Path to reel_map.json — converts source-time windows to reel-time.",
    )
    args = ap.parse_args()

    # Load reel_map to convert source-time candidate windows to reel-time
    reel_segments: list | None = None
    if args.reel_map and Path(args.reel_map).exists():
        reel_map_data = json.loads(Path(args.reel_map).read_text())
        reel_segments = reel_map_data.get("segments") or []
        if reel_segments:
            print(f"[score] loaded reel_map with {len(reel_segments)} segments for source→reel conversion")

    brand = _load_brand_profile(args.brand_profile_json)
    if brand:
        print(
            f"[score] brand-aware scoring enabled: "
            f"niche={brand.get('niche')} voice={brand.get('voice')}"
        )

    transcript = json.loads(Path(args.transcript).read_text())
    candidates_data = json.loads(Path(args.candidates).read_text())
    if isinstance(candidates_data, list):
        candidates = candidates_data
    else:
        candidates = candidates_data.get("windows") or candidates_data.get("candidates") or []

    # When reel_map is provided, pre-filter candidates to only those
    # overlapping at least one reel segment. This prevents the --max-segments
    # budget from being wasted on windows that fall in gaps.
    if reel_segments and candidates:
        before = len(candidates)
        filtered = []
        for cand in candidates:
            cs = float(cand.get("start") or cand.get("reel_start") or 0.0)
            ce = float(cand.get("end") or cand.get("reel_end") or 0.0)
            for rseg in reel_segments:
                ss = float(rseg.get("source_start", 0.0))
                se = float(rseg.get("source_end", ss))
                if cs < se and ce > ss:  # overlap
                    filtered.append(cand)
                    break
        candidates = filtered
        print(f"[score] reel-map filter: {before} → {len(candidates)} candidates (overlap with {len(reel_segments)} reel segments)")

    if not candidates:
        print("[score] no candidates to score", file=sys.stderr)
        Path(args.output).write_text(json.dumps({"segments": []}, indent=2))
        return 0

    try:
        keys = load_keys()
    except Exception as e:
        print(f"[score] could not load API keys: {e}", file=sys.stderr)
        keys = {}

    api_key = (
        os.getenv("ALIBABA_CODING_API_KEY")
        or os.getenv("KIMI_API_KEY")
        or keys.get("ALIBABA_CODING_API_KEY")
        or keys.get("KIMI_API_KEY")
        or ""
    ).strip()
    if not api_key:
        print(
            "[score] ALIBABA_CODING_API_KEY not set — writing empty scores file.",
            file=sys.stderr,
        )
        Path(args.output).write_text(json.dumps({"segments": [], "error": "no api key"}, indent=2))
        return 0

    results: list[dict] = []
    limit = min(args.max_segments, len(candidates))
    for i, cand in enumerate(candidates[:limit]):
        rs = float(cand.get("start") or cand.get("reel_start") or 0.0)
        re_ = float(cand.get("end") or cand.get("reel_end") or 0.0)
        text = _slice_transcript(transcript, rs, re_, reel_segments=reel_segments)
        if not text or len(text) < 10:
            print(f"[score] skip {i+1}/{limit}: empty transcript slice [{rs:.1f}-{re_:.1f}]")
            continue

        print(f"[score] {i+1}/{limit} [{rs:.1f}-{re_:.1f}] chars={len(text)}")
        raw = _score_with_kimi(text, api_key, args.model, brand=brand)
        if raw.get("error"):
            print(f"[score]   → error: {raw['error']}")
            continue
        final = _finalize_score(raw, brand_aware=bool(brand))
        final["reel_start"] = round(rs, 3)
        final["reel_end"] = round(re_, 3)
        final["text"] = text[:600]
        results.append(final)
        print(f"[score]   → hook={final['hook']} emo={final['emotion']} "
              f"nov={final['novelty']} clar={final['clarity']} pay={final['payoff']} "
              f"= {final['total']}/50 ({final['virality']})")
        # Gentle pacing to avoid rate-limit hiccups
        time.sleep(0.4)

    Path(args.output).write_text(json.dumps({"segments": results, "model": args.model}, indent=2))
    print(f"[score] wrote {len(results)} scored segments → {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
