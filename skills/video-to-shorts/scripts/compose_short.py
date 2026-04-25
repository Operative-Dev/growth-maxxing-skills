#!/usr/bin/env python3
"""Compose a single short: trim + smart_crop + burn ASS captions + optional B-roll.

Steps:
1. Trim the source to [source_start, source_end] → clip_raw.mp4
2. Smart-crop to 9:16 (or pass-through if already 9:16) → clip_crop.mp4
3. Filter transcript to [source_start, source_end] and generate ASS → clip.ass
4. Burn captions via ffmpeg ass filter → clip_cap.mp4
5. (Optional) Overlay B-roll PIP in upper-third for first 3-5s → clip_broll.mp4
6. Loudnorm + final export → short_NN.mp4
7. Write meta sidecar with title/hashtag suggestions
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

_SKILL_ROOT = Path.home() / ".claude" / "skills" / "video-to-shorts"
_SCRIPTS = _SKILL_ROOT / "scripts"
sys.path.insert(0, str(_SCRIPTS))


def _run(cmd: list[str], label: str) -> None:
    print(f"[compose][{label}] {' '.join(cmd[:8])}...")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write(r.stderr)
        raise RuntimeError(f"{label} failed (rc={r.returncode})")


def _ffprobe_duration(path: Path) -> float:
    try:
        out = subprocess.check_output([
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ])
        return float(out.decode().strip())
    except Exception:
        return 0.0


def trim_source(source: Path, out: Path, start: float, end: float) -> None:
    dur = max(0.1, end - start)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{start:.3f}",
        "-i", str(source),
        "-t", f"{dur:.3f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(out),
    ]
    _run(cmd, "trim")


def smart_crop_to_9x16(src: Path, dest: Path, width: int, height: int,
                        transcript: Optional[Path] = None) -> None:
    script = _SCRIPTS / "smart_crop.py"
    cmd = [
        sys.executable, str(script),
        "--input", str(src),
        "--output", str(dest),
        "--target-width", str(width),
        "--target-height", str(height),
        "--mode", "auto",
    ]
    if transcript:
        cmd.extend(["--transcript", str(transcript)])
    _run(cmd, "smart_crop")


def generate_ass(transcript_path: Path, out_ass: Path, style: str, source_start: float, source_end: float, w: int, h: int) -> None:
    script = _SCRIPTS / "generate_ass_captions.py"
    cmd = [
        sys.executable, str(script),
        "--words", str(transcript_path),
        "--output", str(out_ass),
        "--style", style,
        "--start", f"{source_start:.3f}",
        "--end", f"{source_end:.3f}",
        "--video-width", str(w),
        "--video-height", str(h),
    ]
    _run(cmd, "ass")


def burn_ass(src: Path, ass_path: Path, dest: Path) -> None:
    # Escape the ass path for ffmpeg filter (single quote + backslash)
    escaped = str(ass_path).replace("\\", "\\\\").replace(":", r"\:").replace("'", r"\'")
    vf = f"ass='{escaped}'"
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(src),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-c:a", "copy",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(dest),
    ]
    _run(cmd, "burn_ass")


def overlay_broll(main: Path, broll: Path, dest: Path, broll_duration: float = 3.0) -> None:
    """PIP the B-roll in the upper ~35% of frame for the first N seconds."""
    # Scale broll to 1080x620 (fits 9:16 upper band), overlay top-center, alpha fade out
    filter_complex = (
        "[1:v]scale=1080:-1,setpts=PTS-STARTPTS,"
        f"fade=t=out:st={max(0.1, broll_duration - 0.5)}:d=0.5:alpha=1[ov];"
        f"[0:v][ov]overlay=(W-w)/2:100:enable='between(t,0,{broll_duration})'[v]"
    )
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(main),
        "-i", str(broll),
        "-filter_complex", filter_complex,
        "-map", "[v]", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-c:a", "copy",
        "-pix_fmt", "yuv420p",
        str(dest),
    ]
    _run(cmd, "broll_overlay")


def loudnorm_export(src: Path, dest: Path) -> None:
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(src),
        "-af", "loudnorm=I=-14:LRA=11:TP=-1.5",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        str(dest),
    ]
    _run(cmd, "loudnorm")


_EMOJI_RE = None


def _strip_emoji(s: str) -> str:
    """Remove emoji / pictographic chars from a string.

    Lazily compiles a regex the first time it's called so import time stays
    cheap. Covers the main pictographic Unicode blocks TikTok titles use.
    """
    global _EMOJI_RE
    if _EMOJI_RE is None:
        import re as _re
        _EMOJI_RE = _re.compile(
            "["
            "\U0001F600-\U0001F64F"  # emoticons
            "\U0001F300-\U0001F5FF"  # symbols & pictographs
            "\U0001F680-\U0001F6FF"  # transport & map
            "\U0001F700-\U0001F77F"  # alchemical
            "\U0001F780-\U0001F7FF"  # geometric
            "\U0001F800-\U0001F8FF"  # supplemental arrows
            "\U0001F900-\U0001F9FF"  # supplemental symbols
            "\U0001FA00-\U0001FA6F"  # chess
            "\U0001FA70-\U0001FAFF"  # symbols & pictographs ext-a
            "\U00002600-\U000026FF"  # misc symbols
            "\U00002700-\U000027BF"  # dingbats
            "]+",
            flags=_re.UNICODE,
        )
    return _EMOJI_RE.sub("", s)


def _apply_emoji_policy(s: str, policy: str) -> str:
    """Trim emoji to the count allowed by the brand policy."""
    if policy == "generous":
        return s
    if policy == "none":
        return _strip_emoji(s).strip()
    # "minimal" — keep at most the first 2 pictographs, strip the rest.
    import re as _re
    keep = 2
    # Split into chunks of emoji / non-emoji
    result: list[str] = []
    remaining_budget = keep
    # Walk characters; track emoji blocks and bleed budget through them.
    i = 0
    emoji_re = _re.compile(
        "["
        "\U0001F600-\U0001F64F"
        "\U0001F300-\U0001F5FF"
        "\U0001F680-\U0001F6FF"
        "\U0001F700-\U0001F77F"
        "\U0001F780-\U0001F7FF"
        "\U0001F800-\U0001F8FF"
        "\U0001F900-\U0001F9FF"
        "\U0001FA00-\U0001FA6F"
        "\U0001FA70-\U0001FAFF"
        "\U00002600-\U000026FF"
        "\U00002700-\U000027BF"
        "]",
        flags=_re.UNICODE,
    )
    for ch in s:
        if emoji_re.match(ch):
            if remaining_budget > 0:
                result.append(ch)
                remaining_budget -= 1
            # else drop
        else:
            result.append(ch)
    return "".join(result).strip()


def _title_tone_hint(tone: str | None) -> str:
    """Map a brand title_tone to a one-line hint for prompt / heuristic use."""
    if not tone:
        return ""
    tone = tone.lower()
    if tone == "question":
        return "Phrase the title as a question that hooks curiosity."
    if tone == "listicle":
        return "Phrase the title as 'N things/reasons/ways...'."
    if tone == "statement":
        return "Phrase the title as a bold, declarative statement."
    return f"Use a {tone} tone."


def suggest_title_and_tags(
    text: str,
    brand_profile: dict | None = None,
) -> tuple[str, list[str]]:
    """Title extraction + tag generation, optionally branded.

    Brand hooks (all optional):
      * brand_profile['title_tone']       — tweaks the title form
      * brand_profile['voice']             — advisory only (no external LLM here)
      * brand_profile['preferred_hashtags'] — always appended
      * brand_profile['banned_hashtags']    — stripped from output
      * brand_profile['emoji_policy']       — 'none' | 'minimal' | 'generous'

    When no brand is supplied the behavior is identical to the pre-brand
    version of this function.
    """
    import re

    text = (text or "").strip()
    if not text:
        base_title = "Untitled short"
        base_tags = ["viral", "shorts", "fyp"]
    else:
        m = re.split(r"(?<=[.!?])\s+", text)
        base_title = m[0] if m else text
        if len(base_title) > 80:
            base_title = base_title[:77].rstrip() + "..."

        words = [w.lower().strip(".,!?\"'") for w in text.split() if len(w) > 4]
        seen: set[str] = set()
        tags: list[str] = []
        for w in words:
            if w in seen:
                continue
            if not w.isalpha():
                continue
            seen.add(w)
            tags.append(w)
            if len(tags) >= 5:
                break
        base_tags = tags or ["viral", "shorts", "fyp"]

    if not brand_profile:
        return base_title, base_tags

    # Brand tone re-shaping (rule-based; we don't call out to Kimi here to
    # keep compose_short hermetic).
    title = base_title
    tone = (brand_profile.get("title_tone") or "").lower()
    if tone == "question" and title and not title.rstrip().endswith("?"):
        title = title.rstrip(".!") + "?"
    elif tone == "listicle":
        # Only prepend if it doesn't already look like a listicle.
        if not re.match(r"^\s*\d+\s", title):
            title = f"3 things: {title}"
    elif tone == "statement" and title.endswith("?"):
        title = title.rstrip("? ") + "."

    # Emoji policy
    title = _apply_emoji_policy(title, brand_profile.get("emoji_policy") or "minimal")

    # Hashtag processing
    banned = {
        str(t).lower().lstrip("#").strip()
        for t in (brand_profile.get("banned_hashtags") or [])
    }
    preferred = [
        str(t).lstrip("#").strip()
        for t in (brand_profile.get("preferred_hashtags") or [])
        if str(t).strip()
    ]

    tags = [t for t in base_tags if t.lower() not in banned]
    # Append preferred hashtags (dedupe case-insensitively), keeping original
    # order from the brand profile to honor user intent.
    seen_lower = {t.lower() for t in tags}
    for p in preferred:
        if p.lower() not in seen_lower:
            tags.append(p)
            seen_lower.add(p.lower())
    # Cap at ~10 to avoid hashtag spam
    tags = tags[:10] or ["viral", "shorts", "fyp"]

    return title, tags


def main() -> int:
    ap = argparse.ArgumentParser(description="Compose a single short clip.")
    ap.add_argument("--source", required=True, help="source.mp4")
    ap.add_argument("--transcript", required=True)
    ap.add_argument("--clip", default="{}", help="clips.json entry as inline JSON (optional if --clip-json-file provided)")
    ap.add_argument("--clip-json-file", help="JSON file containing one clip object")
    ap.add_argument("--output", required=True, help="Final short_NN.mp4 path")
    ap.add_argument("--work-dir", required=True, help="Scratch dir for intermediates")
    ap.add_argument("--style", default="karaoke_yellow")
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--broll", default=None, help="Optional B-roll mp4 to PIP in first 3-4s")
    ap.add_argument("--broll-duration", type=float, default=3.0)
    ap.add_argument(
        "--brand-profile-json",
        default=None,
        help="Optional brand profile JSON for branded title/hashtag/emoji rules.",
    )
    args = ap.parse_args()

    brand_profile: dict | None = None
    if args.brand_profile_json:
        bp_path = Path(args.brand_profile_json)
        if bp_path.exists():
            try:
                brand_profile = json.loads(bp_path.read_text())
            except json.JSONDecodeError as e:
                print(f"[compose] brand profile parse failed: {e}", file=sys.stderr)
                brand_profile = None

    source = Path(args.source)
    if not source.exists():
        print(f"[compose] source missing: {source}", file=sys.stderr)
        return 1

    if args.clip_json_file:
        clip = json.loads(Path(args.clip_json_file).read_text())
    else:
        clip = json.loads(args.clip)

    work = Path(args.work_dir)
    work.mkdir(parents=True, exist_ok=True)

    idx = clip.get("index", 1)
    src_start = float(clip["source_start"])
    src_end = float(clip["source_end"])
    dur = max(0.1, src_end - src_start)

    clip_raw = work / f"clip_{idx:02d}_raw.mp4"
    clip_crop = work / f"clip_{idx:02d}_crop.mp4"
    clip_ass = work / f"clip_{idx:02d}.ass"
    clip_cap = work / f"clip_{idx:02d}_cap.mp4"
    clip_broll = work / f"clip_{idx:02d}_broll.mp4"

    print(f"[compose] clip {idx}: {src_start:.2f}-{src_end:.2f} ({dur:.1f}s)")

    # 1. Trim
    trim_source(source, clip_raw, src_start, src_end)

    # 2. Smart crop → 9:16
    # 2. Smart crop → 9:16 (pass transcript for split-screen speaker detection)
    smart_crop_to_9x16(clip_raw, clip_crop, args.width, args.height,
                       transcript=Path(args.transcript) if args.transcript else None)

    # 3. Generate ASS (using source-time transcript) + 4. Burn captions
    # If caption generation or burn fails (e.g. no speech in segment),
    # fall back to captionless output rather than killing the whole short.
    try:
        generate_ass(Path(args.transcript), clip_ass, args.style, src_start, src_end, args.width, args.height)
        burn_ass(clip_crop, clip_ass, clip_cap)
        current = clip_cap
    except RuntimeError as e:
        print(f"[compose] caption generation/burn skipped: {e}", file=sys.stderr)
        current = clip_crop

    # 5. Optional B-roll overlay
    if args.broll and Path(args.broll).exists():
        try:
            overlay_broll(current, Path(args.broll), clip_broll, broll_duration=args.broll_duration)
            current = clip_broll
        except Exception as e:
            print(f"[compose] broll overlay skipped: {e}", file=sys.stderr)

    # 6. Loudnorm + final export
    final_path = Path(args.output)
    final_path.parent.mkdir(parents=True, exist_ok=True)
    loudnorm_export(current, final_path)

    # 7. Meta sidecar
    text = clip.get("text_preview") or ""
    title, tags = suggest_title_and_tags(text, brand_profile=brand_profile)
    meta = {
        "index": idx,
        "title": title,
        "hashtags": tags,
        "source_start": src_start,
        "source_end": src_end,
        "duration": round(_ffprobe_duration(final_path), 3),
        "merged_score": clip.get("merged_score"),
        "llm_virality": clip.get("llm_virality"),
        "llm_breakdown": clip.get("llm_breakdown"),
        "text_preview": text,
        # Include boundary snapping debug info
        "original_source_start": clip.get("original_source_start"),
        "original_source_end": clip.get("original_source_end"),
        "scene_snapped_start": clip.get("scene_snapped_start"),
        "scene_snapped_end": clip.get("scene_snapped_end"),
        "sentence_snapped_start": clip.get("sentence_snapped_start"),
        "sentence_snapped_end": clip.get("sentence_snapped_end"),
        "boundary_snapping": clip.get("boundary_snapping"),
    }
    meta_path = final_path.with_suffix(".meta.json")
    meta_path.write_text(json.dumps(meta, indent=2))

    print(f"[compose] wrote {final_path}")
    print(f"[compose] wrote {meta_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
