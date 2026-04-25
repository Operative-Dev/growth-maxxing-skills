#!/usr/bin/env python3
"""
Classify a reference video into a generation strategy based on Kimi K2.5
analysis, scene detection data, and optional user modifications.

Strategies:
  SINGLE       — ≤15s, ≤1 scene change, continuous flowing motion
  CHAINED      — >15s, few scene changes, same setting throughout
  MONTAGE      — 4+ scene changes, avg segment <3s, rapid cuts
  GREEN_SCREEN — Kimi detects green/solid color background

Outputs strategy.json with strategy type, confidence, reasoning, segment
definitions, and relevant Kimi sections for prompt writing.
"""

import argparse
import json
import os
import re
import sys

# Import shared utilities from video-gen skill
VIDEO_GEN_SCRIPTS = os.path.join(
    os.path.expanduser("~"), ".claude", "skills", "video-gen", "scripts"
)
sys.path.insert(0, VIDEO_GEN_SCRIPTS)
from utils import get_video_info, detect_scene_changes


# ---------------------------------------------------------------------------
# Scoring constants
# ---------------------------------------------------------------------------

STRATEGIES = ["SINGLE", "CHAINED", "MONTAGE", "GREEN_SCREEN"]

# Keywords in Kimi analysis text (case-insensitive)
KIMI_KEYWORDS = {
    "GREEN_SCREEN": [
        "green screen", "greenscreen", "chroma key", "solid color background",
        "solid background", "green backdrop",
    ],
    "MONTAGE": [
        "montage", "rapid cuts", "rapid-cut", "quick cuts", "fast cuts",
        "compilation", "multiple scenes", "jump cut",
    ],
    "SINGLE": [
        "continuous", "flowing", "single shot", "one-shot", "unbroken",
        "steady cam", "no cuts",
    ],
    "CHAINED": [
        "slow transition", "gradual", "sequential", "progression",
        "same setting", "same location",
    ],
}

# Stock manifest strategy hints
STOCK_STRATEGY_MAP = {
    "single": "SINGLE",
    "chained": "CHAINED",
    "montage": "MONTAGE",
}


# ---------------------------------------------------------------------------
# Scoring engine
# ---------------------------------------------------------------------------

def _score_duration(duration):
    """Score strategies based on video duration."""
    scores = {"SINGLE": 0, "CHAINED": 0, "MONTAGE": 0, "GREEN_SCREEN": 0}
    if duration <= 15:
        scores["SINGLE"] += 3
    elif duration <= 45:
        scores["CHAINED"] += 3
        scores["MONTAGE"] += 1
    else:
        scores["CHAINED"] += 2
        scores["MONTAGE"] += 2
    return scores


def _score_scene_changes(scene_changes, duration):
    """Score strategies based on scene change frequency."""
    scores = {"SINGLE": 0, "CHAINED": 0, "MONTAGE": 0, "GREEN_SCREEN": 0}
    num_cuts = len(scene_changes)

    if num_cuts == 0:
        scores["SINGLE"] += 3
    elif num_cuts <= 1:
        scores["SINGLE"] += 2
    elif num_cuts <= 3:
        scores["CHAINED"] += 2
    else:
        # 4+ cuts
        scores["MONTAGE"] += 3

    # Cuts per second
    if duration > 0:
        cuts_per_sec = num_cuts / duration
        if cuts_per_sec > 0.5:
            scores["MONTAGE"] += 5
        elif cuts_per_sec > 0.2:
            scores["MONTAGE"] += 2
        elif cuts_per_sec < 0.05 and num_cuts <= 1:
            scores["SINGLE"] += 2

    # Average segment duration
    if num_cuts > 0 and duration > 0:
        avg_seg = duration / (num_cuts + 1)
        if avg_seg < 3:
            scores["MONTAGE"] += 2
        elif avg_seg > 10:
            scores["CHAINED"] += 1

    return scores


def _score_kimi_keywords(kimi_text):
    """Score strategies based on keyword presence in Kimi analysis."""
    scores = {"SINGLE": 0, "CHAINED": 0, "MONTAGE": 0, "GREEN_SCREEN": 0}
    text_lower = kimi_text.lower()

    for strategy, keywords in KIMI_KEYWORDS.items():
        for kw in keywords:
            if kw in text_lower:
                if strategy == "GREEN_SCREEN":
                    scores[strategy] += 5
                elif strategy == "MONTAGE":
                    scores[strategy] += 3
                else:
                    scores[strategy] += 2
                break  # Only count once per strategy

    return scores


def _score_stock_manifest(stock_manifest):
    """Score based on stock footage detection recommendations."""
    scores = {"SINGLE": 0, "CHAINED": 0, "MONTAGE": 0, "GREEN_SCREEN": 0}
    if not stock_manifest:
        return scores

    plan = stock_manifest.get("generation_plan", "")
    if isinstance(plan, str):
        mapped = STOCK_STRATEGY_MAP.get(plan.lower())
        if mapped:
            scores[mapped] += 2

    return scores


def _score_user_mods(user_mods):
    """Score based on user modification requests."""
    scores = {"SINGLE": 0, "CHAINED": 0, "MONTAGE": 0, "GREEN_SCREEN": 0}
    if not user_mods:
        return scores

    # Duration override
    duration_req = user_mods.get("duration")
    if duration_req:
        try:
            d = float(duration_req)
            if d > 15:
                scores["CHAINED"] += 2
            if d > 60:
                scores["MONTAGE"] += 1
        except (ValueError, TypeError):
            pass

    # Explicit strategy request
    strategy_req = user_mods.get("strategy", "").upper()
    if strategy_req in STRATEGIES:
        scores[strategy_req] += 10  # Override weight

    return scores


def _merge_scores(*score_dicts):
    """Sum multiple score dicts."""
    merged = {"SINGLE": 0, "CHAINED": 0, "MONTAGE": 0, "GREEN_SCREEN": 0}
    for sd in score_dicts:
        for k, v in sd.items():
            merged[k] += v
    return merged


# ---------------------------------------------------------------------------
# Segment definitions
# ---------------------------------------------------------------------------

def _build_segments(strategy, duration, scene_changes):
    """Build segment definitions for the chosen strategy."""
    if strategy == "SINGLE":
        return [{
            "index": 0,
            "start": 0,
            "end": min(duration, 15),
            "duration": min(duration, 15),
            "type": "full",
        }]

    if strategy == "CHAINED":
        # Split into ~15s segments
        seg_duration = 15
        segments = []
        t = 0
        idx = 0
        while t < duration:
            end = min(t + seg_duration, duration)
            segments.append({
                "index": idx,
                "start": round(t, 2),
                "end": round(end, 2),
                "duration": round(end - t, 2),
                "type": "chained",
            })
            t = end
            idx += 1
        return segments

    if strategy == "MONTAGE":
        # Use scene changes as cut points
        cuts = [0] + [sc["timestamp"] for sc in scene_changes] + [duration]
        segments = []
        for idx in range(len(cuts) - 1):
            start = cuts[idx]
            end = cuts[idx + 1]
            if end - start < 0.1:
                continue
            segments.append({
                "index": idx,
                "start": round(start, 2),
                "end": round(end, 2),
                "duration": round(end - start, 2),
                "type": "montage_segment",
            })
        return segments

    if strategy == "GREEN_SCREEN":
        return [{
            "index": 0,
            "start": 0,
            "end": min(duration, 15),
            "duration": min(duration, 15),
            "type": "greenscreen",
        }]

    return []


# ---------------------------------------------------------------------------
# Kimi section extraction
# ---------------------------------------------------------------------------

def _extract_kimi_sections(kimi_text):
    """Extract key sections from Kimi analysis for prompt writing."""
    sections = {}
    if not kimi_text:
        return sections

    # Try to extract numbered sections or markdown headers
    header_pattern = re.compile(
        r'(?:^|\n)(?:#{1,3}\s*)?(?:\d+[\.\)]\s*)?(.+?)(?:\n|$)(.*?)(?=(?:\n(?:#{1,3}\s*)?(?:\d+[\.\)]\s*))|$)',
        re.DOTALL
    )

    # Simpler approach: split by common section headers
    section_names = [
        "frame-by-frame", "scene composition", "camera",
        "text overlay", "viral trait", "subject", "motion",
        "environment", "lighting", "recreation prompt",
    ]

    text_lower = kimi_text.lower()
    for name in section_names:
        idx = text_lower.find(name)
        if idx != -1:
            # Grab up to 500 chars from that point
            snippet = kimi_text[idx:idx + 500]
            # Trim to next section header
            next_header = re.search(r'\n(?:#{1,3}|\d+[\.\)])\s', snippet[10:])
            if next_header:
                snippet = snippet[:10 + next_header.start()]
            sections[name.replace("-", "_").replace(" ", "_")] = snippet.strip()

    # Always include full text reference
    sections["full_text"] = kimi_text

    return sections


# ---------------------------------------------------------------------------
# Main classifier
# ---------------------------------------------------------------------------

def classify_video(kimi_analysis_path, video_path, output_path,
                   stock_manifest_path=None, user_mods=None):
    """Classify video and output strategy.json."""

    # Load Kimi analysis
    kimi_text = ""
    kimi_data = {}
    if kimi_analysis_path and os.path.isfile(kimi_analysis_path):
        with open(kimi_analysis_path) as f:
            kimi_data = json.load(f)
        kimi_text = kimi_data.get("analysis", kimi_data.get("text", ""))
        # If it's a .md file referenced in the JSON
        md_path = kimi_data.get("markdown_path")
        if md_path and os.path.isfile(md_path):
            with open(md_path) as f:
                kimi_text = f.read()
    elif kimi_analysis_path and kimi_analysis_path.endswith(".md"):
        if os.path.isfile(kimi_analysis_path):
            with open(kimi_analysis_path) as f:
                kimi_text = f.read()

    # Get video info
    vinfo = get_video_info(video_path)
    duration = vinfo.get("duration", 0)

    # Detect scene changes
    scene_changes = detect_scene_changes(video_path, threshold=30.0)
    print(f"[classify] Duration: {duration:.1f}s, Scene changes: {len(scene_changes)}")

    # Load stock manifest if available
    stock_manifest = None
    if stock_manifest_path and os.path.isfile(stock_manifest_path):
        with open(stock_manifest_path) as f:
            stock_manifest = json.load(f)

    # Parse user mods
    if isinstance(user_mods, str):
        try:
            user_mods = json.loads(user_mods)
        except json.JSONDecodeError:
            user_mods = {"content": user_mods}

    # Compute scores
    s_duration = _score_duration(duration)
    s_scenes = _score_scene_changes(scene_changes, duration)
    s_kimi = _score_kimi_keywords(kimi_text)
    s_stock = _score_stock_manifest(stock_manifest)
    s_user = _score_user_mods(user_mods)

    total = _merge_scores(s_duration, s_scenes, s_kimi, s_stock, s_user)

    # Pick winner
    best_strategy = max(STRATEGIES, key=lambda s: total[s])
    best_score = total[best_strategy]
    total_points = sum(total.values()) or 1
    confidence = round(best_score / total_points, 2)

    # Build reasoning
    score_breakdown = {
        "duration": s_duration,
        "scene_changes": s_scenes,
        "kimi_keywords": s_kimi,
        "stock_manifest": s_stock,
        "user_mods": s_user,
        "total": total,
    }

    reasoning_parts = []
    if s_duration[best_strategy] > 0:
        reasoning_parts.append(f"duration ({duration:.1f}s) favors {best_strategy}")
    if s_scenes[best_strategy] > 0:
        reasoning_parts.append(f"{len(scene_changes)} scene changes support {best_strategy}")
    if s_kimi[best_strategy] > 0:
        reasoning_parts.append(f"Kimi analysis keywords match {best_strategy}")
    if s_stock[best_strategy] > 0:
        reasoning_parts.append(f"stock detection recommends {best_strategy}")
    if s_user[best_strategy] > 0:
        reasoning_parts.append(f"user modifications lean toward {best_strategy}")

    # Build segments
    segments = _build_segments(best_strategy, duration, scene_changes)

    # Extract Kimi sections for prompt writing
    kimi_sections = _extract_kimi_sections(kimi_text)

    result = {
        "strategy": best_strategy,
        "confidence": confidence,
        "reasoning": "; ".join(reasoning_parts) if reasoning_parts else f"default classification: {best_strategy}",
        "scores": total,
        "score_breakdown": score_breakdown,
        "video_info": {
            "duration": duration,
            "width": vinfo.get("width", 0),
            "height": vinfo.get("height", 0),
            "fps": vinfo.get("fps", 0),
            "scene_changes": len(scene_changes),
            "scene_change_timestamps": [sc["timestamp"] for sc in scene_changes],
        },
        "segments": segments,
        "segment_count": len(segments),
        "kimi_sections": kimi_sections,
        "user_mods": user_mods,
        "generation_hints": _generation_hints(best_strategy, segments, duration, user_mods),
    }

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(result, f, indent=2)

    print(f"[classify] Strategy: {best_strategy} (confidence={confidence:.0%})")
    print(f"[classify] Segments: {len(segments)}, Reasoning: {result['reasoning']}")
    print(f"[classify] Written to {output_path}")

    return result


def _generation_hints(strategy, segments, duration, user_mods):
    """Provide hints for the generation phase."""
    hints = {
        "generation_script": None,
        "estimated_cost_usd": None,
        "estimated_time_min": None,
        "notes": [],
    }

    if strategy == "SINGLE":
        hints["generation_script"] = "generate_single.py"
        hints["estimated_cost_usd"] = "0.15-0.25"
        hints["estimated_time_min"] = "5-8"
        hints["notes"].append("Single 5-15s generation from first frame")

    elif strategy == "CHAINED":
        n = len(segments)
        hints["generation_script"] = "generate_chained.py"
        hints["estimated_cost_usd"] = f"{0.12 * n:.2f}-{0.25 * n:.2f}"
        hints["estimated_time_min"] = f"{5 * n}-{8 * n}"
        hints["notes"].append(f"{n} chained segments, each ~15s")
        hints["notes"].append("Uses last frame of segment N as conditioning for N+1")

    elif strategy == "MONTAGE":
        n = len(segments)
        hints["generation_script"] = "generate_single.py (per segment) + stitch_video_montage.py"
        hints["estimated_cost_usd"] = f"{0.10 * n:.2f}-{0.20 * n:.2f}"
        hints["estimated_time_min"] = f"{3 * n}-{5 * n}"
        hints["notes"].append(f"{n} independent segments, generated then stitched")
        hints["notes"].append("Each segment trimmed to reference timing before stitch")

    elif strategy == "GREEN_SCREEN":
        hints["generation_script"] = "composite_greenscreen.py"
        hints["estimated_cost_usd"] = "0.03-0.10"
        hints["estimated_time_min"] = "2-5"
        hints["notes"].append("Chroma key composite over generated background")

    if user_mods:
        if user_mods.get("content"):
            hints["notes"].append(f"Content modification: {user_mods['content']}")
        if user_mods.get("person") or user_mods.get("influencer"):
            hints["notes"].append("Person replacement will run before generation")

    return hints


def main():
    parser = argparse.ArgumentParser(description="Classify video into generation strategy")
    parser.add_argument("--kimi-analysis", required=True,
                        help="Path to kimi_analysis.json or .md")
    parser.add_argument("--video", required=True, help="Path to reference video")
    parser.add_argument("--output", required=True, help="Output strategy.json path")
    parser.add_argument("--stock-manifest", default=None,
                        help="Path to stock_manifest.json (optional)")
    parser.add_argument("--user-mods", default=None,
                        help="User modifications as JSON string or simple text")
    args = parser.parse_args()

    classify_video(
        kimi_analysis_path=args.kimi_analysis,
        video_path=args.video,
        output_path=args.output,
        stock_manifest_path=args.stock_manifest,
        user_mods=args.user_mods,
    )


if __name__ == "__main__":
    main()
