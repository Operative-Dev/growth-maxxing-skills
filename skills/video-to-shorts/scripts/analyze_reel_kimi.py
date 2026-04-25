#!/usr/bin/env python3
"""Run Kimi K2.5 video analysis on the 90s highlight reel.

Thin wrapper around video-gen/scripts/analyze_video_kimi.py — calls the
existing analyzer on the reel, then translates each timestamp back to the
original source using reel_map.json.

Inputs:
  --reel           Path to highlight_reel.mp4
  --reel-map       Path to reel_map.json (from highlight_reel_audio.py)
  --output-dir     Where to write kimi_reel.json

Output:
  kimi_reel.json = Kimi analyzer result + source_timestamp mapping
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

_SKILLS_ROOT = Path.home() / ".claude" / "skills"
sys.path.insert(0, str(_SKILLS_ROOT / "video-gen" / "scripts"))

try:
    from analyze_video_kimi import analyze_video  # type: ignore
except ImportError as e:
    print(f"ERROR: cannot import analyze_video_kimi: {e}", file=sys.stderr)
    print("Expected at: ~/.claude/skills/video-gen/scripts/analyze_video_kimi.py", file=sys.stderr)
    sys.exit(2)


_TS_RE = re.compile(r"\b(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?\b")


def _reel_to_source(reel_ts: float, reel_map: dict) -> float | None:
    """Given a timestamp on the reel, return the equivalent source timestamp."""
    segments = reel_map.get("segments") or []
    if not segments:
        return None
    cursor = 0.0
    for seg in segments:
        reel_start = float(seg.get("reel_start", cursor))
        reel_end = float(seg.get("reel_end", reel_start + (seg.get("duration") or 0.0)))
        if reel_start <= reel_ts <= reel_end + 0.01:
            src_start = float(seg.get("source_start", 0.0))
            offset_in_seg = reel_ts - reel_start
            return round(src_start + offset_in_seg, 3)
        cursor = reel_end
    return None


def _annotate_timestamps_in_text(text: str, reel_map: dict) -> str:
    """Find MM:SS(.ms)? patterns in the text and append the source timestamp."""
    def repl(m: re.Match) -> str:
        mm = int(m.group(1))
        ss = int(m.group(2))
        ms = int(m.group(3) or 0) / (10 ** len(m.group(3))) if m.group(3) else 0.0
        reel_ts = mm * 60 + ss + ms
        src = _reel_to_source(reel_ts, reel_map)
        if src is None:
            return m.group(0)
        src_mm = int(src // 60)
        src_ss = src - src_mm * 60
        return f"{m.group(0)} (src {src_mm:02d}:{src_ss:05.2f})"

    return _TS_RE.sub(repl, text)


def main() -> int:
    ap = argparse.ArgumentParser(description="Kimi K2.5 analysis of highlight reel.")
    ap.add_argument("--reel", required=True)
    ap.add_argument("--reel-map", required=True)
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--reel-index", type=int, default=0,
                    help="Reel index for multi-reel tracking (default: 0)")
    args = ap.parse_args()

    reel_path = Path(args.reel)
    if not reel_path.exists():
        print(f"[analyze_reel_kimi] reel not found: {reel_path}", file=sys.stderr)
        return 1

    reel_map_path = Path(args.reel_map)
    if not reel_map_path.exists():
        print(f"[analyze_reel_kimi] reel map not found: {reel_map_path}", file=sys.stderr)
        return 1

    reel_map = json.loads(reel_map_path.read_text())
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Compress reel if it exceeds Kimi's ~15MB practical limit for CDN/base64 upload.
    # Kimi's API has a 20MB base64 string limit, and CDN URLs sometimes fail to
    # download on their side. Compressing to 720p + moderate CRF keeps quality good
    # enough for scene/content analysis while staying well under the limit.
    reel_size = reel_path.stat().st_size
    analyze_path = reel_path
    if reel_size > 15 * 1024 * 1024:
        compressed_path = out_dir / "reel_for_kimi.mp4"
        print(f"[analyze_reel_kimi] reel is {reel_size / 1024 / 1024:.1f}MB > 15MB, compressing to 720p...")
        rc = subprocess.run([
            "ffmpeg", "-y", "-i", str(reel_path),
            "-vf", "scale=-2:720",
            "-c:v", "libx264", "-crf", "28",
            "-c:a", "aac", "-b:a", "64k",
            "-movflags", "+faststart",
            str(compressed_path),
        ], capture_output=True, text=True, timeout=120)
        if rc.returncode == 0 and compressed_path.exists():
            new_size = compressed_path.stat().st_size
            print(f"[analyze_reel_kimi] compressed to {new_size / 1024 / 1024:.1f}MB → {compressed_path}")
            analyze_path = compressed_path
        else:
            print(f"[analyze_reel_kimi] compression failed (rc={rc}), using original", file=sys.stderr)

    # Delegate to Kimi analyzer. It writes kimi_analysis.json into the dir.
    print(f"[analyze_reel_kimi] calling analyze_video on {analyze_path}")
    try:
        kimi_result = analyze_video(str(analyze_path), str(out_dir))
    except Exception as e:
        print(f"[analyze_reel_kimi] Kimi call failed: {e}", file=sys.stderr)
        return 1

    analysis_text = kimi_result.get("analysis") or ""
    annotated = _annotate_timestamps_in_text(analysis_text, reel_map)

    # Recommend optimal number of clips based on content density
    recommended_clips = 3  # default fallback
    try:
        # Simple heuristic: count highlight/key moment indicators
        highlight_count = analysis_text.lower().count("highlight") + analysis_text.lower().count("key moment")
        if highlight_count >= 8:
            recommended_clips = 5
        elif highlight_count >= 4:
            recommended_clips = 4
        elif highlight_count >= 2:
            recommended_clips = 3
        else:
            recommended_clips = 2
        print(f"[analyze_reel_kimi] recommended_clips={recommended_clips} (highlight_count={highlight_count})")
    except Exception as e:
        print(f"[analyze_reel_kimi] could not compute recommended_clips: {e}", file=sys.stderr)
        recommended_clips = 3

    enriched = {
        "reel_index": args.reel_index,
        "reel_path": str(reel_path),
        "reel_map": str(reel_map_path),
        "reel_duration": reel_map.get("reel_duration"),
        "source_duration": reel_map.get("source_duration"),
        "segments": reel_map.get("segments"),
        "kimi_model": kimi_result.get("model"),
        "kimi_cdn_url": kimi_result.get("cdn_url"),
        "analysis": analysis_text,
        "analysis_annotated": annotated,
        "recommended_clips": recommended_clips,
        "raw": {k: v for k, v in kimi_result.items() if k not in ("analysis",)},
    }

    # Output path depends on reel_index
    if args.reel_index > 0:
        out_path = out_dir / f"kimi_reel_{args.reel_index:02d}.json"
    else:
        out_path = out_dir / "kimi_reel.json"
    out_path.write_text(json.dumps(enriched, indent=2))
    print(f"[analyze_reel_kimi] wrote {out_path}")
    print(f"[analyze_reel_kimi] analysis length={len(analysis_text)} chars")
    return 0


if __name__ == "__main__":
    sys.exit(main())
