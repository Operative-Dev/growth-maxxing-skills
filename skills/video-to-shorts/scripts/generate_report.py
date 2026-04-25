#!/usr/bin/env python3
"""Generate comprehensive metadata reports for video-to-shorts pipeline.

Reads clips.json, llm_scores.json, kimi_reel.json and produces:
  - report.json: Machine-readable report with all clips ranked
  - report.md: Human-readable markdown report with analysis

Usage:
  python generate_report.py --clips clips.json --llm-scores llm_scores.json \
    --kimi-reel kimi_reel.json --output-dir ./reports
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def _load_json(path: Path | str | None) -> dict | None:
    """Load JSON file if it exists."""
    if not path:
        return None
    p = Path(path)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text())
    except json.JSONDecodeError as e:
        print(f"[report] warning: could not parse {p}: {e}", file=sys.stderr)
        return None


def _format_timestamp(seconds: float) -> str:
    """Format seconds as MM:SS."""
    mins = int(seconds // 60)
    secs = int(seconds % 60)
    return f"{mins:02d}:{secs:02d}"


def _format_duration(seconds: float) -> str:
    """Format duration in human-readable form."""
    if seconds < 60:
        return f"{seconds:.1f}s"
    mins = int(seconds // 60)
    secs = int(seconds % 60)
    return f"{mins}m {secs}s"


def generate_json_report(
    clips_data: dict,
    llm_scores: dict | None,
    kimi_reel: dict | None,
    output_path: Path,
) -> dict:
    """Generate machine-readable JSON report."""
    clips = clips_data.get("clips", [])
    weights = clips_data.get("weights", {})
    
    # Build enriched clip data
    enriched_clips = []
    for clip in clips:
        enriched = {
            "rank": clip.get("index"),
            "source_timestamp": {
                "start": clip.get("source_start"),
                "end": clip.get("source_end"),
                "formatted": f"{_format_timestamp(clip.get('source_start', 0))} - {_format_timestamp(clip.get('source_end', 0))}",
            },
            "duration_seconds": clip.get("duration"),
            "duration_formatted": _format_duration(clip.get("duration", 0)),
            "scores": {
                "composite": {
                    "value": clip.get("merged_score"),
                    "rank": None,  # Will be filled
                },
                "audio": {
                    "value": clip.get("audio_score"),
                    "weight": weights.get("audio", 0.3),
                },
                "kimi": {
                    "value": clip.get("kimi_boost"),
                    "weight": weights.get("kimi", 0.3),
                },
                "llm": {
                    "value": clip.get("llm_virality"),
                    "weight": weights.get("llm", 0.4),
                },
            },
            "virality_breakdown": clip.get("llm_breakdown", {}),
            "text_preview": clip.get("text_preview", ""),
        }
        enriched_clips.append(enriched)
    
    # Sort by composite score and assign ranks
    sorted_clips = sorted(enriched_clips, key=lambda x: x["scores"]["composite"]["value"], reverse=True)
    for i, clip in enumerate(sorted_clips, 1):
        clip["scores"]["composite"]["rank"] = i
    
    report = {
        "summary": {
            "total_clips": len(clips),
            "target_duration": clips_data.get("target_duration"),
            "weights_used": weights,
            "brand_aware": clips_data.get("brand_aware", False),
        },
        "clips": sorted_clips,
        "kimi_analysis": {
            "reel_duration": kimi_reel.get("reel_duration") if kimi_reel else None,
            "source_duration": kimi_reel.get("source_duration") if kimi_reel else None,
            "recommended_clips": kimi_reel.get("recommended_clips") if kimi_reel else None,
        } if kimi_reel else None,
        "llm_stats": {
            "total_segments_scored": len(llm_scores.get("segments", [])) if llm_scores else 0,
            "model_used": llm_scores.get("model") if llm_scores else None,
        } if llm_scores else None,
    }
    
    output_path.write_text(json.dumps(report, indent=2))
    print(f"[report] wrote JSON report: {output_path}")
    return report


def generate_markdown_report(
    clips_data: dict,
    llm_scores: dict | None,
    kimi_reel: dict | None,
    output_path: Path,
) -> str:
    """Generate human-readable Markdown report."""
    clips = clips_data.get("clips", [])
    weights = clips_data.get("weights", {})
    
    lines = [
        "# Video-to-Shorts Analysis Report",
        "",
        "## Summary",
        "",
        f"- **Total Clips Generated:** {len(clips)}",
        f"- **Target Duration:** {clips_data.get('target_duration', 45)} seconds",
        f"- **Brand Aware:** {'Yes' if clips_data.get('brand_aware') else 'No'}",
        "",
        "### Scoring Weights",
        "",
        f"| Signal | Weight |",
        f"|--------|--------|",
        f"| Audio Energy | {weights.get('audio', 0.3):.0%} |",
        f"| Kimi Analysis | {weights.get('kimi', 0.3):.0%} |",
        f"| LLM Virality | {weights.get('llm', 0.4):.0%} |",
        "",
    ]
    
    if kimi_reel:
        lines.extend([
            "### Source Video Info",
            "",
            f"- **Source Duration:** {_format_duration(kimi_reel.get('source_duration', 0))}",
            f"- **Highlight Reel Duration:** {_format_duration(kimi_reel.get('reel_duration', 0))}",
            f"- **Kimi Recommended Clips:** {kimi_reel.get('recommended_clips', 'N/A')}",
            "",
        ])
    
    lines.extend([
        "## Clip Rankings (by Composite Score)",
        "",
        "Clips are ranked by their composite virality score, which combines audio energy, Kimi semantic analysis, and LLM rubric scoring.",
        "",
    ])
    
    # Sort clips by merged_score
    sorted_clips = sorted(clips, key=lambda x: x.get("merged_score", 0), reverse=True)
    
    for rank, clip in enumerate(sorted_clips, 1):
        idx = clip.get("index", rank)
        start = clip.get("source_start", 0)
        end = clip.get("source_end", 0)
        duration = clip.get("duration", end - start)
        composite = clip.get("merged_score", 0)
        audio = clip.get("audio_score", 0)
        kimi = clip.get("kimi_boost", 0)
        llm = clip.get("llm_virality", 0)
        breakdown = clip.get("llm_breakdown", {})
        text = clip.get("text_preview", "")[:200]
        
        lines.extend([
            f"### #{rank} — Short {idx:02d}",
            "",
            f"**Timestamp:** {_format_timestamp(start)} - {_format_timestamp(end)} ({_format_duration(duration)})",
            "",
            "**Scores:**",
            "",
            f"| Metric | Value |",
            f"|--------|-------|",
            f"| Composite | {composite:.3f} |",
            f"| Audio | {audio:.3f} |",
            f"| Kimi Boost | {'Yes' if kimi else 'No'} |",
            f"| LLM Virality | {llm:.2f} |",
            "",
        ])
        
        if breakdown:
            lines.extend([
                "**Virality Breakdown (0-10 scale):**",
                "",
                f"| Dimension | Score |",
                f"|-----------|-------|",
            ])
            for dim in ["hook", "emotion", "novelty", "clarity", "payoff"]:
                score = breakdown.get(dim, "N/A")
                lines.append(f"| {dim.capitalize()} | {score} |")
            lines.append("")
            
            if breakdown.get("reason"):
                lines.extend([
                    f"**LLM Reasoning:** {breakdown['reason']}",
                    "",
                ])
        
        lines.extend([
            f"**Transcript Preview:** \"{text}\"",
            "",
            "---",
            "",
        ])
    
    # Add recommendations section
    lines.extend([
        "## Recommendations",
        "",
    ])
    
    if sorted_clips:
        top_clip = sorted_clips[0]
        lines.extend([
            f"1. **Best Performing Clip:** Short {top_clip.get('index', 1):02d} at {_format_timestamp(top_clip.get('source_start', 0))}",
            f"   - Composite score: {top_clip.get('merged_score', 0):.3f}",
            "",
        ])
    
    # Analyze score distribution
    if len(sorted_clips) >= 2:
        scores = [c.get("merged_score", 0) for c in sorted_clips]
        avg_score = sum(scores) / len(scores)
        lines.extend([
            f"2. **Average Composite Score:** {avg_score:.3f}",
            "",
        ])
        
        # Check for low LLM scores
        low_llm = [c for c in sorted_clips if c.get("llm_virality", 1) < 0.5]
        if low_llm:
            lines.extend([
                f"3. **Note:** {len(low_llm)} clip(s) have low LLM virality scores (< 0.5). Consider reviewing these for content quality.",
                "",
            ])
    
    lines.extend([
        "## Technical Details",
        "",
        f"- **Pipeline Version:** video-to-shorts v1",
        f"- **Candidates Considered:** {clips_data.get('n_candidates_considered', 'N/A')}",
        "",
        "---",
        "",
        "*Generated by video-to-shorts pipeline*",
    ])
    
    content = "\n".join(lines)
    output_path.write_text(content)
    print(f"[report] wrote Markdown report: {output_path}")
    return content


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate video-to-shorts metadata reports.")
    ap.add_argument("--clips", required=True, help="Path to clips.json")
    ap.add_argument("--llm-scores", default=None, help="Path to llm_scores.json")
    ap.add_argument("--kimi-reel", default=None, help="Path to kimi_reel.json")
    ap.add_argument("--output-dir", required=True, help="Directory to write reports")
    args = ap.parse_args()
    
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Load input files
    clips_data = _load_json(args.clips)
    if not clips_data:
        print(f"[report] error: could not load clips from {args.clips}", file=sys.stderr)
        return 1
    
    llm_scores = _load_json(args.llm_scores)
    kimi_reel = _load_json(args.kimi_reel)
    
    # Generate reports
    json_path = output_dir / "report.json"
    md_path = output_dir / "report.md"
    
    generate_json_report(clips_data, llm_scores, kimi_reel, json_path)
    generate_markdown_report(clips_data, llm_scores, kimi_reel, md_path)
    
    print(f"[report] done — reports written to {output_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())