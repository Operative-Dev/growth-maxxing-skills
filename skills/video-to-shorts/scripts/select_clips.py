#!/usr/bin/env python3
"""Merge all selection signals and pick the top-N viral clips.

Combines:
  - Audio-energy candidates (highlight_reel_audio output)
  - Kimi reel analysis (optional, text hints)
  - LLM rubric scores (per-segment virality)

Supports both single-reel and multi-reel modes:
  - Single-reel: --candidates + --reel-map (existing behavior)
  - Multi-reel: --reels-manifest (merges candidates from all reels)

Output: clips.json = list of final clips with source timestamps and provenance.

Algorithm:
1. Start from candidate_windows.json (reel-time windows) or reels_manifest (multi-reel)
2. For each, compute:
     audio_score  — normalized rank from highlight_reel_audio
     llm_score    — virality 0-1 from score_transcript_llm
     kimi_boost   — +10% if window overlaps a Kimi "highlight" keyword span
3. merged_score = w_audio * audio + w_llm * llm + w_kimi * kimi
4. Snap start/end to nearest scene boundary within ±2s
5. Enforce min/max duration (15-90s, target --duration)
6. Greedy top-N with IoU>0.5 dedupe (GLOBAL for multi-reel)
7. Convert to source timestamps via reel_map.json(s)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


def _load(path: str | None) -> Any:
    if not path:
        return None
    p = Path(path)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text())
    except json.JSONDecodeError as e:
        print(f"[select] could not parse {p}: {e}", file=sys.stderr)
        return None


def _normalize(values: list[float]) -> list[float]:
    if not values:
        return []
    lo = min(values)
    hi = max(values)
    if hi - lo < 1e-9:
        return [0.5] * len(values)
    return [(v - lo) / (hi - lo) for v in values]


def _iou(a: tuple[float, float], b: tuple[float, float]) -> float:
    inter_start = max(a[0], b[0])
    inter_end = min(a[1], b[1])
    inter = max(0.0, inter_end - inter_start)
    if inter <= 0:
        return 0.0
    union = max(a[1], b[1]) - min(a[0], b[0])
    if union <= 0:
        return 0.0
    return inter / union


def _snap_to_sentence_boundary(
    start: float,
    end: float,
    transcript: dict | None,
    tol: float = 10.0,
    max_total_adjustment: float = 30.0,
    payoff_threshold: float = 3.0,
) -> tuple[float, float, dict]:
    """Snap clip boundaries to sentence/word boundaries using transcript.

    Args:
        start: Current clip start time (seconds)
        end: Current clip end time (seconds)
        transcript: WhisperX transcript with word-level timestamps
        tol: Maximum adjustment per boundary (seconds, default 10.0)
        max_total_adjustment: Maximum total adjustment (seconds, default 30.0)
        payoff_threshold: Minimum payoff score to try extending clip (default 3.0)

    Returns:
        (adjusted_start, adjusted_end, debug_info) where debug_info contains
        details about the snapping for debugging.

    A sentence boundary is defined as:
    - End of a word that ends with punctuation (., !, ?, ...)
    - OR a pause > 0.5s between consecutive words

    For clip start, we prefer to start at a word start boundary.
    For clip end, we prefer to end at a sentence boundary.
    """
    debug_info = {
        "original_start": start,
        "original_end": end,
        "start_snapped": False,
        "end_snapped": False,
        "start_snapped_to": None,
        "end_snapped_to": None,
        "start_word": None,
        "end_word": None,
        "reason": None,
    }

    if not transcript:
        debug_info["reason"] = "no transcript provided"
        return start, end, debug_info

    words = transcript.get("words") or []
    segments = transcript.get("segments") or []

    if not words and not segments:
        debug_info["reason"] = "transcript has no words or segments"
        return start, end, debug_info

    # Identify sentence boundaries
    sentence_end_times: list[tuple[float, str]] = []  # (time, punctuation)
    sentence_start_times: list[float] = []

    # Process segments for sentence boundaries
    for seg in segments:
        seg_end = float(seg.get("end", 0.0))
        seg_text = (seg.get("text") or "").strip()
        # Check if segment ends with sentence-ending punctuation
        if seg_text and seg_text[-1] in ".!?…":
            sentence_end_times.append((seg_end, seg_text[-1]))
            # Next segment start is a sentence start
            seg_start = float(seg.get("start", 0.0))
            sentence_start_times.append(seg_start)

    # Also check word-level for sentence boundaries (pause > 0.5s)
    for i, word in enumerate(words):
        w_end = float(word.get("end", 0.0))
        w_text = (word.get("word") or "").strip()
        # Check punctuation at end of word
        if w_text and w_text[-1] in ".!?…":
            if not any(abs(t - w_end) < 0.1 for t, _ in sentence_end_times):
                sentence_end_times.append((w_end, w_text[-1]))
        # Check for pause between words
        if i < len(words) - 1:
            next_start = float(words[i + 1].get("start", 0.0))
            pause = next_start - w_end
            if pause > 0.5:
                # This word end is a natural sentence boundary
                if not any(abs(t - w_end) < 0.1 for t, _ in sentence_end_times):
                    sentence_end_times.append((w_end, "pause"))
                # Next word start is a sentence start
                if not any(abs(t - next_start) < 0.1 for t in sentence_start_times):
                    sentence_start_times.append(next_start)

    # Sort boundaries
    sentence_end_times.sort(key=lambda x: x[0])
    sentence_start_times.sort()

    # For clip START: find nearest word start within tolerance
    adjusted_start = start
    best_start_adj = tol + 1.0
    start_word_text = None

    # First, try sentence starts (clean entry points)
    for ss in sentence_start_times:
        adj = ss - start
        if abs(adj) <= tol and abs(adj) < abs(best_start_adj):
            # Prefer starting slightly earlier (negative adjustment) or minimal adjustment
            if adj <= 0 or abs(adj) < 1.0:
                best_start_adj = adj
                adjusted_start = ss
                start_word_text = "sentence_start"

    # If no sentence start found, try word starts
    if abs(adjusted_start - start) > tol:
        for word in words:
            w_start = float(word.get("start", 0.0))
            adj = w_start - start
            if abs(adj) <= tol and abs(adj) < abs(best_start_adj):
                # Prefer starting at a word boundary
                if abs(adj) < abs(best_start_adj):
                    best_start_adj = adj
                    adjusted_start = w_start
                    start_word_text = word.get("word") or ""

    if abs(adjusted_start - start) <= tol:
        debug_info["start_snapped"] = True
        debug_info["start_snapped_to"] = round(adjusted_start, 3)
        debug_info["start_word"] = start_word_text

    # For clip END: find nearest sentence end within tolerance
    adjusted_end = end
    best_end_adj = tol + 1.0
    end_word_text = None
    end_punctuation = None

    for se, punct in sentence_end_times:
        adj = se - end
        # Prefer ending slightly later (positive adjustment) to capture full sentence
        if abs(adj) <= tol and (adj >= 0 or abs(adj) < abs(best_end_adj)):
            if abs(adj) < abs(best_end_adj) or (adj >= 0 and best_end_adj < 0):
                best_end_adj = adj
                adjusted_end = se
                end_word_text = "sentence_end"
                end_punctuation = punct

    # If no sentence end found, try word ends
    if abs(adjusted_end - end) > tol:
        for word in words:
            w_end = float(word.get("end", 0.0))
            adj = w_end - end
            if abs(adj) <= tol and abs(adj) < abs(best_end_adj):
                best_end_adj = adj
                adjusted_end = w_end
                end_word_text = word.get("word") or ""

    if abs(adjusted_end - end) <= tol:
        debug_info["end_snapped"] = True
        debug_info["end_snapped_to"] = round(adjusted_end, 3)
        debug_info["end_word"] = end_word_text
        debug_info["end_punctuation"] = end_punctuation

    # Validate: clip must not be too short or inverted
    if adjusted_end < adjusted_start + 1.0:
        debug_info["reason"] = "snapped clip would be too short (< 1s)"
        return start, end, debug_info

    # Validate: don't adjust too much total
    total_adj = abs(adjusted_start - start) + abs(adjusted_end - end)
    if total_adj > max_total_adjustment:
        debug_info["reason"] = f"total adjustment {total_adj:.2f}s exceeds max {max_total_adjustment}s"
        # Revert to less aggressive adjustment
        # Keep the better snap and revert the other
        if abs(adjusted_start - start) > abs(adjusted_end - end):
            adjusted_start = start
            debug_info["start_snapped"] = False
            debug_info["start_snapped_to"] = None
        else:
            adjusted_end = end
            debug_info["end_snapped"] = False
            debug_info["end_snapped_to"] = None

    # Validate: clip duration shouldn't change dramatically
    original_dur = end - start
    new_dur = adjusted_end - adjusted_start
    if abs(new_dur - original_dur) > max_total_adjustment:
        debug_info["reason"] = f"duration change {abs(new_dur - original_dur):.2f}s exceeds max"
        return start, end, debug_info

    if not debug_info["start_snapped"] and not debug_info["end_snapped"]:
        debug_info["reason"] = "no suitable boundaries within tolerance"

    return round(adjusted_start, 3), round(adjusted_end, 3), debug_info

def _snap_to_scene(start: float, end: float, boundaries: list[float], tol: float = 2.0) -> tuple[float, float]:
    if not boundaries:
        return start, end
    best_s = start
    best_ds = tol + 1
    for b in boundaries:
        ds = abs(b - start)
        if ds < best_ds and ds <= tol:
            best_ds = ds
            best_s = b
    best_e = end
    best_de = tol + 1
    for b in boundaries:
        de = abs(b - end)
        if de < best_de and de <= tol:
            best_de = de
            best_e = b
    if best_e <= best_s + 1.0:
        return start, end
    return best_s, best_e


def _clamp_duration(start: float, end: float, min_d: float, max_d: float, target: float) -> tuple[float, float]:
    """Clamp clip duration to valid range. Now respects existing variable lengths.
    
    If the clip is already within [min_d, max_d], keep it as-is.
    Only adjust if it falls outside the bounds.
    Target is used only as a fallback for extreme cases.
    """
    dur = end - start
    if dur >= min_d and dur <= max_d:
        # Clip duration is valid, keep it as-is (variable length)
        return start, end
    
    # Only adjust if outside bounds
    if dur < min_d:
        # Expand to minimum
        mid = (start + end) / 2.0
        half = min_d / 2.0
        return max(0.0, mid - half), mid + half
    elif dur > max_d:
        # Shrink to maximum, prefer keeping peak content
        mid = (start + end) / 2.0
        half = max_d / 2.0
        return max(0.0, mid - half), mid + half
    
    return start, end


def _reel_to_source(reel_ts: float, reel_map: dict) -> float:
    segments = reel_map.get("segments") or []
    if not segments:
        return reel_ts
    for seg in segments:
        rs = float(seg.get("reel_start", 0.0))
        re_ = float(seg.get("reel_end", rs + (seg.get("duration") or 0.0)))
        if rs <= reel_ts <= re_ + 0.01:
            src_start = float(seg.get("source_start", 0.0))
            return round(src_start + (reel_ts - rs), 3)
    # past the last segment — clamp to last segment end
    last = segments[-1]
    return round(float(last.get("source_end", last.get("source_start", 0.0))), 3)


_KIMI_HIGHLIGHT_RE = re.compile(
    r"\b(highlight|key moment|hook|punchline|climax|peak|most engaging|most important|best moment)\b",
    re.IGNORECASE,
)


def _kimi_hint_spans(kimi: dict | None) -> list[tuple[float, float]]:
    """Very rough extraction of timestamp ranges near 'highlight' keywords in Kimi text."""
    if not kimi:
        return []
    text = (kimi.get("analysis") or kimi.get("analysis_annotated") or "")
    if not isinstance(text, str):
        return []
    hints: list[tuple[float, float]] = []
    for line in text.splitlines():
        if not _KIMI_HIGHLIGHT_RE.search(line):
            continue
        # Look for MM:SS patterns in that line
        ts_pairs = re.findall(r"(\d{1,2}):(\d{2})", line)
        if not ts_pairs:
            continue
        seconds = [int(mm) * 60 + int(ss) for mm, ss in ts_pairs]
        if len(seconds) == 1:
            t = seconds[0]
            hints.append((max(0.0, t - 3.0), t + 7.0))
        else:
            hints.append((min(seconds), max(seconds)))
    return hints


def _kimi_boost(window: tuple[float, float], spans: list[tuple[float, float]]) -> float:
    if not spans:
        return 0.0
    for s in spans:
        if _iou(window, s) > 0.1:
            return 1.0
    return 0.0


def main() -> int:
    ap = argparse.ArgumentParser(description="Merge signals and pick top-N clips.")
    ap.add_argument("--candidates", default=None, help="candidate_windows.json (single-reel mode)")
    ap.add_argument("--reel-map", default=None, help="reel_map.json (single-reel mode)")
    ap.add_argument("--reels-manifest", default=None, 
                    help="reels_manifest.json (multi-reel mode, replaces --candidates and --reel-map)")
    ap.add_argument("--scenes", default=None)
    ap.add_argument("--transcript", default=None, nargs="*",
                    help="Transcript JSON(s) - can specify multiple for multi-reel")
    ap.add_argument("--kimi-reel", default=None, nargs="*",
                    help="Kimi analysis JSON(s) - can specify multiple for multi-reel")
    ap.add_argument("--llm-scores", default=None, nargs="*",
                    help="LLM scores JSON(s) - can specify multiple for multi-reel")
    ap.add_argument("--output", required=True)
    ap.add_argument("--clips", type=int, default=3,
                    help="Number of clips to select (overridden by --auto-clips)")
    ap.add_argument("--auto-clips", action="store_true",
                    help="Use Kimi's recommended clip count from kimi_reel.json")
    ap.add_argument("--duration", type=float, default=45.0,
                    help="Target clip duration (seconds) - used as guidance, not hard constraint")
    ap.add_argument("--min-duration", type=float, default=12.0,
                    help="Minimum clip duration (seconds) - clips from variable windows can be 12-60s")
    ap.add_argument("--max-duration", type=float, default=60.0,
                    help="Maximum clip duration (seconds) - clips from variable windows can be 12-60s")
    ap.add_argument("--iou-dedupe", type=float, default=0.5)
    ap.add_argument("--w-audio", type=float, default=0.30)
    ap.add_argument("--w-kimi", type=float, default=0.30)
    ap.add_argument("--w-llm", type=float, default=0.40)
    ap.add_argument(
        "--brand-profile-json",
        default=None,
        help="Optional brand profile JSON for weight overrides + banned-topic filter",
    )
    ap.add_argument(
        "--all-candidates-output",
        default=None,
        help="Optional path to write ALL enriched candidates (before top-N selection)",
    )
    args = ap.parse_args()

    # Determine mode: single-reel or multi-reel
    multi_reel_mode = bool(args.reels_manifest)
    all_reel_maps: dict[int, dict] = {}  # For multi-reel mode

    if args.reels_manifest:
        print("[select] multi-reel mode: loading from reels_manifest")
        manifest_data = _load(args.reels_manifest)
        if not manifest_data:
            print("[select] ERROR: could not load reels_manifest", file=sys.stderr)
            return 1
        
        # Load candidates from all reels
        all_candidates: list[dict] = []
        for reel_info in (manifest_data.get("reels") or []):
            reel_idx = reel_info.get("index", 0)
            cand_path = reel_info.get("candidate_windows_path")
            if cand_path and Path(cand_path).exists():
                cand_data = _load(cand_path)
                if cand_data:
                    windows = cand_data.get("windows") or []
                    for w in windows:
                        w["reel_index"] = reel_idx
                    all_candidates.extend(windows)
                    print(f"[select] loaded {len(windows)} candidates from reel {reel_idx}")
            
            # Load reel map for timestamp conversion
            reel_map_path = reel_info.get("reel_map_path")
            if reel_map_path and Path(reel_map_path).exists():
                all_reel_maps[reel_idx] = _load(reel_map_path) or {}
        
        candidates = all_candidates
        print(f"[select] multi-reel: {len(candidates)} total candidates from {len(all_reel_maps)} reels")
    else:
        # Single-reel mode
        if not args.candidates or not args.reel_map:
            print("[select] ERROR: --candidates and --reel-map required in single-reel mode", file=sys.stderr)
            return 1
        
        candidates_data = _load(args.candidates) or {}
        if isinstance(candidates_data, list):
            candidates = candidates_data
        else:
            candidates = candidates_data.get("windows") or candidates_data.get("candidates") or []
        print(f"[select] single-reel mode: {len(candidates)} candidates")

    if not candidates:
        print("[select] no candidates to pick from", file=sys.stderr)
        Path(args.output).write_text(json.dumps({"clips": []}, indent=2))
        return 0

    # Brand profile (optional) can override selection weights, filter clips
    brand: dict | None = None
    if args.brand_profile_json:
        bp_path = Path(args.brand_profile_json)
        if bp_path.exists():
            try:
                brand = json.loads(bp_path.read_text())
                print(f"[select] brand-aware mode: niche={brand.get('niche')} banned={len(brand.get('banned_topics') or [])}")
            except json.JSONDecodeError as e:
                print(f"[select] brand profile parse failed: {e}", file=sys.stderr)
                brand = None

    w_audio = args.w_audio
    w_kimi = args.w_kimi
    w_llm = args.w_llm
    min_dur = args.min_duration
    max_dur = args.max_duration
    banned_topics: list[str] = []
    if brand:
        if brand.get("audio_energy_weight") is not None:
            w_audio = float(brand["audio_energy_weight"])
        if brand.get("kimi_weight") is not None:
            w_kimi = float(brand["kimi_weight"])
        if brand.get("llm_weight") is not None:
            w_llm = float(brand["llm_weight"])
        if brand.get("min_clip_duration") is not None:
            min_dur = float(brand["min_clip_duration"])
        if brand.get("max_clip_duration") is not None:
            max_dur = float(brand["max_clip_duration"])
        banned_topics = [str(t).lower().strip() for t in (brand.get("banned_topics") or []) if str(t).strip()]

    # Load supporting data
    reel_map = _load(args.reel_map) if args.reel_map else {}  # single-reel only
    scenes = _load(args.scenes) or {}
    boundaries: list[float] = scenes.get("boundaries") or []

    # Handle multiple transcripts/kimi/llm files for multi-reel
    transcripts: list[dict] = []
    if args.transcript:
        for t_path in args.transcript:
            t_data = _load(t_path)
            if t_data:
                transcripts.append(t_data)
    transcript = transcripts[0] if transcripts else {}

    kimi_data: list[dict] = []
    if args.kimi_reel:
        for k_path in args.kimi_reel:
            k_data = _load(k_path)
            if k_data:
                kimi_data.append(k_data)
    kimi = kimi_data[0] if kimi_data else {}

    llm_data: list[dict] = []
    if args.llm_scores:
        for l_path in args.llm_scores:
            l_data = _load(l_path)
            if l_data:
                llm_data.append(l_data)
    llm_scores_data = llm_data[0] if llm_data else {}

    # Collect all LLM segments from all files for multi-reel
    all_llm_segments: list[dict] = []
    for l_data in llm_data:
        all_llm_segments.extend(l_data.get("segments") or [])
    llm_segments = all_llm_segments if all_llm_segments else (llm_scores_data.get("segments") or [])

    # Determine clip count
    clip_count = args.clips
    if args.auto_clips and kimi:
        recommended = kimi.get("recommended_clips")
        if recommended and isinstance(recommended, int) and 1 <= recommended <= 10:
            clip_count = recommended
            print(f"[select] using Kimi-recommended clip count: {clip_count}")
        else:
            analysis = (kimi.get("analysis") or "").lower()
            highlight_count = analysis.count("highlight") + analysis.count("key moment")
            if highlight_count >= 8:
                clip_count = 5
            elif highlight_count >= 4:
                clip_count = 4
            else:
                clip_count = 3
            print(f"[select] estimated clip count from analysis: {clip_count}")

    # Map LLM scores by approximate window key (source_start rounded)
    llm_by_key: dict[float, dict] = {}
    for s in llm_segments:
        key = round(float(s.get("reel_start") or s.get("source_start") or 0.0), 1)
        llm_by_key[key] = s

    # Collect all Kimi hint spans
    all_kimi_spans: list[tuple[float, float]] = []
    for k in kimi_data:
        all_kimi_spans.extend(_kimi_hint_spans(k))
    kimi_spans = all_kimi_spans

    # Normalize audio scores across all candidates
    audio_scores: list[float] = []
    for c in candidates:
        raw = c.get("rank_score") or c.get("score") or c.get("prominence") or 0.0
        audio_scores.append(float(raw))
    audio_norm = _normalize(audio_scores)

    enriched: list[dict] = []
    for i, cand in enumerate(candidates):
        # Candidates from multi-reel mode already have source timestamps
        has_source_keys = ("source_start" in cand or "start" in cand)
        has_reel_keys = ("reel_start" in cand or "reel_end" in cand)
        
        # Get timestamps (prefer source timestamps for multi-reel)
        source_start = float(cand.get("source_start") or cand.get("start") or 0.0)
        source_end = float(cand.get("source_end") or cand.get("end") or (source_start + args.duration))
        
        # For scoring purposes, use reel timestamps if available
        rs = float(cand.get("reel_start") or source_start)
        re_ = float(cand.get("reel_end") or source_end)
        
        # Skip reel_to_source if already have source timestamps
        skip_reel_to_source = has_source_keys

        a = audio_norm[i]
        
        # Find matching LLM score by source timestamp
        llm = llm_by_key.get(round(source_start, 1), {})
        llm_val = float(llm.get("virality") or 0.0)
        
        # Kimi boost based on source timestamps
        kimi_b = _kimi_boost((source_start, source_end), kimi_spans)

        merged = w_audio * a + w_kimi * kimi_b + w_llm * llm_val
        
        # Penalize short clips (< 25s) that have low payoff score
        # This prevents selecting quick hot takes that don't deliver
        clip_duration = source_end - source_start
        payoff_score = float(llm.get("payoff") or 0.0)
        short_clip_penalty = 0.0
        if clip_duration < 25.0 and payoff_score < 0.5:
            # Penalize: short clip with weak payoff needs extension or should be deprioritized
            # Penalty scales inversely with duration (shorter = more penalty)
            # Penalty also scales with payoff gap (lower payoff = more penalty)
            duration_penalty = (25.0 - clip_duration) / 25.0  # 0-1, shorter clips get higher penalty
            payoff_penalty = (0.5 - payoff_score) / 0.5  # 0-1, lower payoff gets higher penalty
            short_clip_penalty = duration_penalty * payoff_penalty * 0.3  # Max 30% reduction
            merged *= (1.0 - short_clip_penalty)
            
            # Flag this clip as needing potential extension
            entry_needs_extension = True
        else:
            entry_needs_extension = False

        # Step 1: Snap to scene boundaries (visual cuts)
        snapped_scene = _snap_to_scene(source_start, source_end, boundaries, tol=2.0)
        
        # Step 2: Snap to sentence boundaries (semantic cuts) - AFTER scene snapping
        # Use the first transcript if available (for single-reel mode)
        # For multi-reel mode, try to find the right transcript based on reel_index
        transcript_for_snapping = None
        if transcripts:
            if len(transcripts) == 1:
                transcript_for_snapping = transcripts[0]
            else:
                # Multi-reel mode: find transcript for this reel
                reel_idx = cand.get("reel_index")
                if reel_idx is not None:
                    # Try to match transcript by reel_index (transcript_N.json pattern)
                    # transcript files are named transcript_01.json, transcript_02.json, etc.
                    # The transcripts list is ordered by reel index if provided
                    idx_offset = reel_idx - 1  # reel indices are 1-based
                    if 0 <= idx_offset < len(transcripts):
                        transcript_for_snapping = transcripts[idx_offset]
                if not transcript_for_snapping:
                    # Fallback: use first transcript
                    transcript_for_snapping = transcripts[0]
        
        sentence_snapped_start, sentence_snapped_end, sentence_debug = _snap_to_sentence_boundary(
            snapped_scene[0], snapped_scene[1],
            transcript_for_snapping,
            tol=10.0,  # Larger tolerance for sentence boundaries
            max_total_adjustment=30.0,
        )
        
        # Step 3: For clips with low payoff (< 3), actively try to extend to include payoff moment
        payoff_score = float(llm.get("payoff") or 0.0)
        if payoff_score < 3.0 and transcript_for_snapping:
            # Try to find a sentence boundary that might contain the payoff
            # Look for high-energy/emotional words in transcript segments
            segments = transcript_for_snapping.get("segments") or []
            for seg in segments:
                seg_text = (seg.get("text") or "").lower()
                # Look for payoff indicators: punchlines, conclusions, emotional peaks
                payoff_indicators = ["!", "!?", "so", "therefore", "that's why", "conclusion", "finally", "bottom line"]
                has_payoff_indicator = any(ind in seg_text for ind in payoff_indicators) or seg_text.endswith("!")
                
                if has_payoff_indicator:
                    seg_start = float(seg.get("start", 0.0))
                    seg_end = float(seg.get("end", seg_start))
                    
                    # If this segment is just after our current clip end, extend to include it
                    if seg_start > sentence_snapped_end and seg_start < sentence_snapped_end + 15.0:
                        # Extend clip to include this payoff segment
                        potential_new_end = seg_end + 2.0  # Add buffer after segment
                        if potential_new_end - sentence_snapped_start <= max_dur:
                            sentence_snapped_end = min(potential_new_end, sentence_snapped_end + 15.0)
                            sentence_debug["payoff_extension"] = True
                            sentence_debug["payoff_segment"] = seg_text[:50]
                            break
                    # If this segment is just before our current clip start, extend backward
                    elif seg_end < sentence_snapped_start and seg_end > sentence_snapped_start - 10.0:
                        potential_new_start = seg_start - 1.0  # Add buffer before segment
                        if sentence_snapped_end - potential_new_start <= max_dur:
                            sentence_snapped_start = max(potential_new_start, sentence_snapped_start - 10.0)
                            sentence_debug["payoff_extension_backward"] = True
                            sentence_debug["payoff_segment"] = seg_text[:50]
                            break
        
        # Step 4: Clamp to valid duration
        clamped = _clamp_duration(sentence_snapped_start, sentence_snapped_end, min_dur, max_dur, args.duration)

        # Banned topic filter
        if banned_topics:
            hit = False
            sample = (llm.get("text") or "").lower()
            if not sample and transcripts:
                sample = ""
                for t in transcripts:
                    for seg in t.get("segments", []) or []:
                        s = float(seg.get("start", 0.0))
                        e = float(seg.get("end", 0.0))
                        if e >= source_start and s <= source_end:
                            sample += " " + (seg.get("text") or "")
                sample = sample.lower()
            for banned in banned_topics:
                if banned and banned in sample:
                    hit = True
                    print(f"[select] drop {source_start:.1f}-{source_end:.1f}: matches banned '{banned}'")
                    break
            if hit:
                continue

        entry: dict[str, Any] = {
            "reel_start": round(rs, 3),
            "reel_end": round(re_, 3),
            "source_start": round(clamped[0], 3),
            "source_end": round(clamped[1], 3),
            "duration": round(clamped[1] - clamped[0], 3),
            "merged_score": round(merged, 4),
            "audio_score": round(a, 4),
            "kimi_boost": kimi_b,
            "llm_virality": llm_val,
            "llm_breakdown": {k: llm.get(k) for k in ("hook", "emotion", "novelty", "clarity", "payoff", "total", "reason") if k in llm},
            "text_preview": (llm.get("text") or "")[:240] if llm else "",
            "reel_index": cand.get("reel_index"),  # Track which reel this came from
            "_skip_reel_to_source": skip_reel_to_source,
            # Variable-length window info from highlight_reel_audio
            "content_type": cand.get("content_type"),
            "sentence_boundaries_used": cand.get("sentence_boundaries_used"),
            # Short clip penalty info
            "short_clip_penalty": round(short_clip_penalty, 4) if short_clip_penalty > 0 else None,
            "needs_extension": entry_needs_extension,
            # Boundary snapping debug info
            "original_source_start": round(source_start, 3),
            "original_source_end": round(source_end, 3),
            "scene_snapped_start": round(snapped_scene[0], 3),
            "scene_snapped_end": round(snapped_scene[1], 3),
            "sentence_snapped_start": round(sentence_snapped_start, 3),
            "sentence_snapped_end": round(sentence_snapped_end, 3),
            "boundary_snapping": {
                "scene_snap_applied": snapped_scene != (source_start, source_end),
                "sentence_snap_applied": sentence_debug.get("start_snapped") or sentence_debug.get("end_snapped"),
                "sentence_debug": sentence_debug,
            },
        }
        enriched.append(entry)

    # Sort by merged score for top-N selection
    enriched.sort(key=lambda x: x["merged_score"], reverse=True)

    # Write ALL candidates sidecar before top-N selection
    if args.all_candidates_output:
        try:
            Path(args.all_candidates_output).write_text(json.dumps({
                "candidates": enriched,
                "weights": {"audio": w_audio, "kimi": w_kimi, "llm": w_llm},
                "target_duration": args.duration,
                "n_candidates_total": len(enriched),
                "brand_aware": bool(brand),
                "multi_reel": multi_reel_mode,
            }, indent=2))
            print(f"[select] wrote {len(enriched)} candidates to {args.all_candidates_output}")
        except OSError as e:
            print(f"[select] could not write all-candidates sidecar: {e}", file=sys.stderr)

    # Global dedupe using source timestamps (IoU on source time)
    picked: list[dict] = []
    for cand in enriched:
        if len(picked) >= clip_count:
            break
        window = (cand["source_start"], cand["source_end"])
        if any(_iou(window, (p["source_start"], p["source_end"])) > args.iou_dedupe for p in picked):
            continue
        # Remove internal flag
        cand.pop("_skip_reel_to_source", None)
        picked.append(cand)

    # If we didn't fill the quota, drop dedupe and take leftovers
    if len(picked) < clip_count:
        for cand in enriched:
            cand.pop("_skip_reel_to_source", None)
            if cand in picked:
                continue
            picked.append(cand)
            if len(picked) >= clip_count:
                break

    # Build final clips output
    clips_out = []
    for i, c in enumerate(picked, 1):
        clips_out.append({
            "index": i,
            "reel_start": c["reel_start"],
            "reel_end": c["reel_end"],
            "source_start": c["source_start"],
            "source_end": c["source_end"],
            "duration": c["duration"],
            "merged_score": c["merged_score"],
            "audio_score": c["audio_score"],
            "kimi_boost": c["kimi_boost"],
            "llm_virality": c["llm_virality"],
            "llm_breakdown": c["llm_breakdown"],
            "text_preview": c["text_preview"],
            "reel_index": c.get("reel_index"),
            # Boundary snapping info for debugging
            "original_source_start": c.get("original_source_start"),
            "original_source_end": c.get("original_source_end"),
            "scene_snapped_start": c.get("scene_snapped_start"),
            "scene_snapped_end": c.get("scene_snapped_end"),
            "sentence_snapped_start": c.get("sentence_snapped_start"),
            "sentence_snapped_end": c.get("sentence_snapped_end"),
            "boundary_snapping": c.get("boundary_snapping"),
        })

    Path(args.output).write_text(json.dumps({
        "clips": clips_out,
        "weights": {"audio": w_audio, "kimi": w_kimi, "llm": w_llm},
        "target_duration": args.duration,
        "n_candidates_considered": len(candidates),
        "brand_aware": bool(brand),
        "multi_reel": multi_reel_mode,
        "sentence_boundary_snapping": True,  # Flag that sentence snapping is enabled
    }, indent=2))

    print(f"[select] picked {len(clips_out)} clips from {len(candidates)} candidates")
    for c in clips_out:
        # Show boundary snapping status in log
        snap_info = ""
        bs = c.get("boundary_snapping")
        if bs:
            if bs.get("scene_snap_applied"):
                snap_info += "scene"
            if bs.get("sentence_snap_applied"):
                snap_info += "+sent" if snap_info else "sent"
            if snap_info:
                snap_info = f" snapped={snap_info}"
        print(f"[select]   #{c['index']}  src {c['source_start']:.1f}-{c['source_end']:.1f}  "
              f"dur={c['duration']:.1f}s  merged={c['merged_score']:.3f}  "
              f"llm={c['llm_virality']:.2f}  kimi={c['kimi_boost']:.0f}{snap_info}"
              f"{'  reel=' + str(c.get('reel_index')) if c.get('reel_index') else ''}")
    print(f"[select] wrote {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())