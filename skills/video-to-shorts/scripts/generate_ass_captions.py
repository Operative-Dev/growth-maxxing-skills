#!/usr/bin/env python3
"""Convert WhisperX word-level JSON into ASS subtitle files with karaoke-style highlighting."""

import argparse
import json
import sys
from pathlib import Path


STYLES = {
    "karaoke_yellow": {
        "description": "Viral default: white text, bright yellow karaoke highlight (OpusClip-inspired)",
        "fontname": "Montserrat",
        "fontsize": 90,
        "primary_colour": "&H00FFFFFF",
        "secondary_colour": "&H0000FFFF",
        "outline_colour": "&H00000000",
        "back_colour": "&H00000000",
        "bold": 1,
        "italic": 0,
        "underline": 0,
        "strikeout": 0,
        "scale_x": 100,
        "scale_y": 100,
        "spacing": 0,
        "angle": 0,
        "border_style": 1,
        "outline": 4,
        "shadow": 2,
        "alignment": 2,
        "margin_l": 60,
        "margin_r": 60,
        "margin_v": 280,
        "encoding": 1,
        "use_karaoke": True,
        "uppercase": False,
        "default_max_words": 4,
    },
    "karaoke_bold": {
        "description": "All-caps punchy: larger white text with neon green karaoke highlight",
        "fontname": "Montserrat",
        "fontsize": 110,
        "primary_colour": "&H00FFFFFF",
        "secondary_colour": "&H0000FF00",
        "outline_colour": "&H00000000",
        "back_colour": "&H00000000",
        "bold": 1,
        "italic": 0,
        "underline": 0,
        "strikeout": 0,
        "scale_x": 100,
        "scale_y": 100,
        "spacing": 0,
        "angle": 0,
        "border_style": 1,
        "outline": 6,
        "shadow": 2,
        "alignment": 2,
        "margin_l": 60,
        "margin_r": 60,
        "margin_v": 280,
        "encoding": 1,
        "use_karaoke": True,
        "uppercase": True,
        "default_max_words": 4,
    },
    "minimal_white": {
        "description": "Clean, no karaoke highlighting: plain white text per word-group",
        "fontname": "Inter",
        "fontsize": 72,
        "primary_colour": "&H00FFFFFF",
        "secondary_colour": "&H00FFFFFF",
        "outline_colour": "&H00000000",
        "back_colour": "&H00000000",
        "bold": 0,
        "italic": 0,
        "underline": 0,
        "strikeout": 0,
        "scale_x": 100,
        "scale_y": 100,
        "spacing": 0,
        "angle": 0,
        "border_style": 1,
        "outline": 3,
        "shadow": 0,
        "alignment": 2,
        "margin_l": 60,
        "margin_r": 60,
        "margin_v": 320,
        "encoding": 1,
        "use_karaoke": False,
        "uppercase": False,
        "default_max_words": 8,
    },
}


MAX_LINE_DURATION = 3.5
MAX_WORD_GAP = 0.5
PUNCTUATION_GLUE_GAP = 0.2


def fmt_ass_time(seconds: float) -> str:
    # ASS uses H:MM:SS.CC (centiseconds, 2 digits). Clamp negatives to zero.
    if seconds < 0:
        seconds = 0.0
    total_cs = int(round(seconds * 100))
    hours = total_cs // 360000
    rem = total_cs % 360000
    minutes = rem // 6000
    rem = rem % 6000
    secs = rem // 100
    cs = rem % 100
    return f"{hours}:{minutes:02d}:{secs:02d}.{cs:02d}"


def escape_ass_text(text: str) -> str:
    # Escape ASS special chars. Must run AFTER karaoke tags are assembled, but
    # we need to escape only the literal word content, not the tag braces.
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def load_whisperx(path: Path) -> dict:
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        print(f"[captions] ERROR: words JSON not found: {path}", file=sys.stderr)
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"[captions] ERROR: malformed JSON in {path}: {e}", file=sys.stderr)
        sys.exit(1)

    if not isinstance(data, dict) or "segments" not in data:
        print("[captions] ERROR: JSON missing 'segments' key", file=sys.stderr)
        sys.exit(1)
    if not data["segments"]:
        print("[captions] ERROR: 'segments' is empty", file=sys.stderr)
        sys.exit(1)
    return data


def extract_words(data: dict) -> list:
    # Flatten segments -> a single list of word dicts with guaranteed start/end floats.
    out = []
    for seg_idx, seg in enumerate(data["segments"]):
        words = seg.get("words")
        if not words:
            print(
                f"[captions] WARN: segment {seg_idx} has no 'words' array, skipping",
                file=sys.stderr,
            )
            continue

        seg_start = seg.get("start")
        seg_end = seg.get("end")

        # Find words that are missing timestamps -> interpolate from seg start/end.
        missing_indices = [
            i for i, w in enumerate(words)
            if w.get("start") is None or w.get("end") is None
        ]
        if missing_indices and seg_start is not None and seg_end is not None:
            n = len(words)
            span = max(seg_end - seg_start, 0.001)
            per_word = span / n
            for i in missing_indices:
                w_start = seg_start + i * per_word
                w_end = seg_start + (i + 1) * per_word
                if words[i].get("start") is None:
                    words[i]["start"] = w_start
                if words[i].get("end") is None:
                    words[i]["end"] = w_end

        for w in words:
            if w.get("start") is None or w.get("end") is None:
                # Still missing and no segment fallback -> drop.
                continue
            text = (w.get("word") or "").strip()
            if not text:
                continue
            try:
                ws = float(w["start"])
                we = float(w["end"])
            except (TypeError, ValueError):
                continue
            if we < ws:
                we = ws
            out.append({"word": text, "start": ws, "end": we})
    return out


def filter_and_shift(words: list, start: float, end: float) -> list:
    # Keep only words intersecting [start, end], clip to window, shift so start->0.
    if start is None and end is None:
        return words
    lo = start if start is not None else float("-inf")
    hi = end if end is not None else float("inf")
    out = []
    for w in words:
        ws, we = w["start"], w["end"]
        # Word must at least partially overlap the window.
        if we <= lo or ws >= hi:
            continue
        clipped_start = max(ws, lo)
        clipped_end = min(we, hi)
        shift = start if start is not None else 0.0
        out.append({
            "word": w["word"],
            "start": clipped_start - shift,
            "end": clipped_end - shift,
        })
    return out


def is_punctuation_glue(prev_word: str, next_word: str, gap: float) -> bool:
    # Heuristic: "Mr." followed by "Smith" with tiny gap stays glued.
    if gap >= PUNCTUATION_GLUE_GAP:
        return False
    if not prev_word.endswith("."):
        return False
    if not next_word:
        return False
    return next_word[0].isupper()


def group_into_lines(words: list, max_words: int) -> list:
    lines = []
    current = []
    for i, w in enumerate(words):
        if not current:
            current.append(w)
            continue

        prev = current[-1]
        gap = w["start"] - prev["end"]
        line_start = current[0]["start"]
        would_duration = w["end"] - line_start

        force_break = False
        if len(current) >= max_words:
            force_break = True
        if would_duration > MAX_LINE_DURATION:
            force_break = True
        if gap > MAX_WORD_GAP:
            force_break = True

        # Punctuation glue overrides a gap-based break (but not max-words/duration).
        if force_break and gap > MAX_WORD_GAP and len(current) < max_words:
            if is_punctuation_glue(prev["word"], w["word"], gap):
                force_break = False

        if force_break:
            lines.append(current)
            current = [w]
        else:
            current.append(w)

    if current:
        lines.append(current)
    return lines


def apply_case(text: str, uppercase: bool) -> str:
    return text.upper() if uppercase else text


def build_karaoke_text(line_words: list, uppercase: bool) -> str:
    # Assemble {\k<cs>}word per entry. Duration clamped to minimum 10cs.
    parts = []
    for i, w in enumerate(line_words):
        dur_s = w["end"] - w["start"]
        cs = int(round(dur_s * 100))
        if cs <= 0:
            cs = 10
        word_txt = escape_ass_text(apply_case(w["word"], uppercase))
        # Trailing space between words except last.
        suffix = " " if i < len(line_words) - 1 else ""
        parts.append(f"{{\\k{cs}}}{word_txt}{suffix}")
    return "".join(parts)


def build_plain_text(line_words: list, uppercase: bool) -> str:
    joined = " ".join(w["word"] for w in line_words)
    return escape_ass_text(apply_case(joined, uppercase))


def format_style_line(style: dict) -> str:
    # Match the Format order exactly.
    fields = [
        "Default",
        style["fontname"],
        str(style["fontsize"]),
        style["primary_colour"],
        style["secondary_colour"],
        style["outline_colour"],
        style["back_colour"],
        str(style["bold"]),
        str(style["italic"]),
        str(style["underline"]),
        str(style["strikeout"]),
        str(style["scale_x"]),
        str(style["scale_y"]),
        str(style["spacing"]),
        str(style["angle"]),
        str(style["border_style"]),
        str(style["outline"]),
        str(style["shadow"]),
        str(style["alignment"]),
        str(style["margin_l"]),
        str(style["margin_r"]),
        str(style["margin_v"]),
        str(style["encoding"]),
    ]
    return "Style: " + ",".join(fields)


def build_ass(
    lines: list,
    style: dict,
    video_width: int,
    video_height: int,
    force_uppercase: bool,
) -> tuple:
    use_karaoke = style["use_karaoke"]
    uppercase = style["uppercase"] or force_uppercase

    header = (
        "[Script Info]\n"
        "Title: video-to-shorts captions\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {video_width}\n"
        f"PlayResY: {video_height}\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"{format_style_line(style)}\n"
        "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    dialogue_lines = []
    total_words = 0
    for line_words in lines:
        if not line_words:
            continue
        line_start = line_words[0]["start"]
        line_end = line_words[-1]["end"]
        if line_end <= line_start:
            line_end = line_start + 0.1

        if use_karaoke:
            text = build_karaoke_text(line_words, uppercase)
        else:
            text = build_plain_text(line_words, uppercase)

        dialogue_lines.append(
            f"Dialogue: 0,{fmt_ass_time(line_start)},{fmt_ass_time(line_end)},"
            f"Default,,0,0,0,,{text}"
        )
        total_words += len(line_words)

    body = "\n".join(dialogue_lines) + ("\n" if dialogue_lines else "")
    return header + body, len(dialogue_lines), total_words


def list_styles_and_exit() -> None:
    print("Available styles:")
    for name, spec in STYLES.items():
        print(f"  {name} - {spec['description']}")
    sys.exit(0)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Generate ASS captions from WhisperX word-level JSON"
    )
    p.add_argument("--words", type=str, help="Path to WhisperX JSON file")
    p.add_argument("--output", type=str, help="Path to write ASS file")
    p.add_argument("--style", type=str, default="karaoke_yellow")
    p.add_argument("--start", type=float, default=None)
    p.add_argument("--end", type=float, default=None)
    p.add_argument("--video-width", type=int, default=1080)
    p.add_argument("--video-height", type=int, default=1920)
    p.add_argument("--max-words-per-line", type=int, default=None)
    p.add_argument("--safe-zone-bottom", type=int, default=None)
    p.add_argument("--uppercase", action="store_true")
    p.add_argument("--list-styles", action="store_true")
    return p.parse_args()


def main() -> int:
    args = parse_args()

    if args.list_styles:
        list_styles_and_exit()

    if not args.words or not args.output:
        print(
            "[captions] ERROR: --words and --output are required (or use --list-styles)",
            file=sys.stderr,
        )
        return 1

    if args.style not in STYLES:
        print(
            f"[captions] ERROR: unknown style '{args.style}'. Available: "
            f"{', '.join(STYLES.keys())}",
            file=sys.stderr,
        )
        return 1

    if args.start is not None and args.end is not None and args.start >= args.end:
        print(
            f"[captions] ERROR: --start ({args.start}) must be < --end ({args.end})",
            file=sys.stderr,
        )
        return 1

    style_spec = dict(STYLES[args.style])  # shallow copy so we can override margin_v
    if args.safe_zone_bottom is not None:
        style_spec["margin_v"] = args.safe_zone_bottom

    max_words = args.max_words_per_line
    if max_words is None:
        max_words = style_spec["default_max_words"]
    if max_words < 1:
        max_words = 1

    data = load_whisperx(Path(args.words))
    words = extract_words(data)
    if not words:
        print("[captions] ERROR: no usable words extracted from JSON", file=sys.stderr)
        return 1

    words = filter_and_shift(words, args.start, args.end)
    if not words:
        # No speech in this time range — write a valid empty ASS file so
        # compose_short can continue without captions (common for wordless
        # segments like bushcraft, cooking, nature footage).
        print("[captions] WARN: no words in time range, writing empty ASS",
              file=sys.stderr)
        ass_text, n_lines, n_words = build_ass(
            [], style_spec, args.video_width, args.video_height, args.uppercase,
        )
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(ass_text, encoding="utf-8")
        print(f"[captions] Wrote empty ASS (0 words) to {out_path}")
        return 0

    lines = group_into_lines(words, max_words)

    ass_text, n_lines, n_words = build_ass(
        lines,
        style_spec,
        args.video_width,
        args.video_height,
        args.uppercase,
    )

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(ass_text, encoding="utf-8")

    if lines:
        duration = lines[-1][-1]["end"] - lines[0][0]["start"]
    else:
        duration = 0.0

    print(
        f"[captions] Wrote {n_lines} dialogue lines ({n_words} words) to {out_path}"
    )
    print(f"[captions] Style: {args.style}, duration: {duration:.1f}s")
    print(
        f"[captions] FFmpeg usage: ffmpeg -i input.mp4 "
        f'-vf "ass={out_path}" output.mp4'
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
