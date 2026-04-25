#!/usr/bin/env python3
"""Detect or generate chapter boundaries for long videos.

Three-tier fallback strategy:
  1. Option A: YouTube chapters (via yt-dlp info_json) - preferred
  2. Option B: Audio silence detection (gaps > 2s) - for podcasts/interviews
  3. Option C: Fixed-time segments (15-minute chunks) - fallback

Output chapters.json:
  {
    "method": "youtube" | "audio_silence" | "fixed",
    "source_duration": 7200.5,
    "chapters": [
      {"start": 0, "end": 420, "title": "Intro", "duration": 420},
      {"start": 420, "end": 1800, "title": "Topic A", "duration": 1380},
      ...
    ]
  }
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

# Optional deps
_HAS_LIBROSA = False
try:
    import librosa  # noqa: F401
    import numpy as np  # noqa: F401
    import soundfile as sf  # noqa: F401
    _HAS_LIBROSA = True
except ImportError:
    pass


def log(msg: str) -> None:
    print(f"[detect_chapters] {msg}", flush=True)


def get_video_duration(path: str) -> float:
    """Get video duration via ffprobe."""
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", path,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        log(f"ERROR: ffprobe failed: {res.stderr.strip()}")
        return 0.0
    try:
        return float(res.stdout.strip())
    except ValueError:
        return 0.0


def extract_audio_segment(video: str, out_wav: str, start: float = 0, duration: float = 0) -> bool:
    """Extract audio segment to mono 16kHz WAV."""
    cmd = [
        "ffmpeg", "-y", "-i", video,
        "-ac", "1", "-ar", "16000", "-vn",
        "-loglevel", "error",
    ]
    if start > 0:
        cmd.extend(["-ss", f"{start:.3f}"])
    if duration > 0:
        cmd.extend(["-t", f"{duration:.3f}"])
    cmd.append(out_wav)
    res = subprocess.run(cmd, capture_output=True, text=True)
    return res.returncode == 0


# ---------------------------------------------------------------------------
# Option A: YouTube chapters via yt-dlp
# ---------------------------------------------------------------------------

def extract_youtube_chapters(source_meta_path: str | None, url: str | None) -> list[dict] | None:
    """Try to get chapters from yt-dlp info_json or by fetching metadata.

    Returns list of chapter dicts or None if unavailable.
    """
    chapters: list[dict] = []

    # First try: read from existing source_meta.json (if download already happened)
    if source_meta_path and os.path.exists(source_meta_path):
        try:
            with open(source_meta_path) as f:
                meta = json.load(f)

            # Check for embedded chapters in reference.info.json (yt-dlp output)
            info_json_path = os.path.join(os.path.dirname(source_meta_path), "reference.info.json")
            if os.path.exists(info_json_path):
                with open(info_json_path) as f:
                    yt_info = json.load(f)
                    raw_chapters = yt_info.get("chapters") or []
                    if raw_chapters:
                        for ch in raw_chapters:
                            start = float(ch.get("start_time", 0))
                            end = float(ch.get("end_time", start + 60))
                            title = ch.get("title", f"Chapter {len(chapters) + 1}")
                            chapters.append({
                                "start": round(start, 3),
                                "end": round(end, 3),
                                "title": title,
                                "duration": round(end - start, 3),
                            })
                        if chapters:
                            log(f"found {len(chapters)} chapters in yt-dlp info_json")
                            return chapters
        except Exception as e:
            log(f"could not read source_meta: {e}")

    # Second try: if we have a URL, fetch metadata with yt-dlp
    if url and (url.startswith("http://") or url.startswith("https://")):
        log(f"attempting to fetch chapters from URL: {url}")
        try:
            # Use yt-dlp to fetch just the info_json, not the whole video
            with tempfile.TemporaryDirectory() as tmpdir:
                info_path = os.path.join(tmpdir, "info.json")
                cmd = [
                    "yt-dlp",
                    "--skip-download",
                    "--write-info-json",
                    "-o", os.path.join(tmpdir, "info"),
                    url,
                ]
                # Add cookies for YouTube
                cookies_path = os.environ.get("YTDLP_COOKIES", "/opt/video-api/cookies.txt")
                if os.path.isfile(cookies_path):
                    cmd.extend(["--cookies", cookies_path])

                res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
                if res.returncode == 0 and os.path.exists(info_path):
                    with open(info_path) as f:
                        yt_info = json.load(f)
                    raw_chapters = yt_info.get("chapters") or []
                    for ch in raw_chapters:
                        start = float(ch.get("start_time", 0))
                        end = float(ch.get("end_time", start + 60))
                        title = ch.get("title", f"Chapter {len(chapters) + 1}")
                        chapters.append({
                            "start": round(start, 3),
                            "end": round(end, 3),
                            "title": title,
                            "duration": round(end - start, 3),
                        })
                    if chapters:
                        log(f"found {len(chapters)} chapters from yt-dlp metadata fetch")
                        return chapters
        except Exception as e:
            log(f"yt-dlp metadata fetch failed: {e}")

    return None


# ---------------------------------------------------------------------------
# Option B: Audio silence detection
# ---------------------------------------------------------------------------

def detect_silence_gaps(video: str, min_gap_seconds: float = 2.0,
                        min_chapter_duration: float = 60.0) -> list[dict] | None:
    """Detect silence gaps > min_gap_seconds as potential chapter boundaries.

    Returns list of chapter dicts or None if librosa unavailable.
    """
    if not _HAS_LIBROSA:
        log("librosa/soundfile not available, skipping audio silence detection")
        return None

    try:
        import numpy as np
        import librosa
        import soundfile as sf
    except ImportError:
        return None

    duration = get_video_duration(video)
    if duration < 300:  # < 5 min, not worth splitting
        log("video too short for silence-based chapters")
        return None

    log(f"extracting audio for silence detection ({duration:.1f}s video)")
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        audio_path = tmp.name

    try:
        if not extract_audio_segment(video, audio_path):
            log("audio extraction failed for silence detection")
            return None

        log("loading audio for silence analysis...")
        audio, sr = sf.read(audio_path)
        if audio.ndim > 1:
            audio = np.mean(audio, axis=1)
        audio = audio.astype(np.float32)

        # Compute RMS energy in 100ms frames
        frame_ms = 100
        hop_length = int(sr * frame_ms / 1000)
        rms = librosa.feature.rms(y=audio, hop_length=hop_length, center=False)[0]

        # Convert to dB
        rms_db = 20 * np.log10(rms + 1e-10)

        # Find frames below threshold (silence)
        silence_threshold = -40  # dB
        silent_frames = rms_db < silence_threshold

        # Find contiguous silence regions
        silent_regions: list[tuple[float, float]] = []
        in_silence = False
        start_frame = 0
        for i, is_silent in enumerate(silent_frames):
            if is_silent and not in_silence:
                in_silence = True
                start_frame = i
            elif not is_silent and in_silence:
                in_silence = False
                start_time = start_frame * frame_ms / 1000
                end_time = i * frame_ms / 1000
                gap_duration = end_time - start_time
                if gap_duration >= min_gap_seconds:
                    silent_regions.append((start_time, end_time))

        # Handle trailing silence
        if in_silence:
            start_time = start_frame * frame_ms / 1000
            end_time = len(silent_frames) * frame_ms / 1000
            if end_time - start_time >= min_gap_seconds:
                silent_regions.append((start_time, end_time))

        log(f"found {len(silent_regions)} silence gaps >= {min_gap_seconds}s")

        if not silent_regions:
            return None

        # Convert silence gaps to chapter boundaries
        # A chapter boundary is the CENTER of a silence gap
        chapters: list[dict] = []
        prev_end = 0.0

        for silence_start, silence_end in silent_regions:
            # Chapter ends at the start of silence
            chapter_end = silence_start
            chapter_duration = chapter_end - prev_end

            # Only create chapter if it's long enough
            if chapter_duration >= min_chapter_duration:
                title = f"Segment {len(chapters) + 1}"
                chapters.append({
                    "start": round(prev_end, 3),
                    "end": round(chapter_end, 3),
                    "title": title,
                    "duration": round(chapter_duration, 3),
                })

            # Next chapter starts at the end of silence
            prev_end = silence_end

        # Final chapter from last silence to video end
        if duration - prev_end >= min_chapter_duration:
            chapters.append({
                "start": round(prev_end, 3),
                "end": round(duration, 3),
                "title": f"Segment {len(chapters) + 1}",
                "duration": round(duration - prev_end, 3),
            })

        if len(chapters) >= 2:
            log(f"silence detection produced {len(chapters)} chapters")
            return chapters
        else:
            log("silence detection found insufficient chapters")
            return None

    except Exception as e:
        log(f"silence detection failed: {e}")
        return None
    finally:
        try:
            os.unlink(audio_path)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Option C: Fixed-time segments
# ---------------------------------------------------------------------------

def generate_fixed_segments(duration: float, segment_minutes: float = 15.0,
                            max_segments: int = 12) -> list[dict]:
    """Generate fixed-length chapter segments as fallback."""
    segment_seconds = segment_minutes * 60.0
    num_segments = min(max_segments, max(1, int(math.ceil(duration / segment_seconds))))

    # Adjust segment length to fit evenly
    actual_segment_length = duration / num_segments

    chapters: list[dict] = []
    for i in range(num_segments):
        start = i * actual_segment_length
        end = min(duration, (i + 1) * actual_segment_length)
        title = f"Segment {i + 1} ({int(start/60)}-{int(end/60)} min)"
        chapters.append({
            "start": round(start, 3),
            "end": round(end, 3),
            "title": title,
            "duration": round(end - start, 3),
        })

    log(f"generated {len(chapters)} fixed {segment_minutes}-min segments")
    return chapters


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def detect_chapters(
    video: str,
    source_meta: str | None = None,
    url: str | None = None,
    method: str = "auto",
    max_chapters: int = 6,
    min_gap_seconds: float = 2.0,
    segment_minutes: float = 15.0,
) -> dict:
    """Detect chapters using three-tier fallback strategy.

    Args:
        video: Path to video file.
        source_meta: Path to source_meta.json (optional).
        url: Original URL if available (optional).
        method: "auto", "youtube", "audio", or "fixed".
        max_chapters: Maximum number of chapters to produce.
        min_gap_seconds: Minimum silence gap for audio detection.
        segment_minutes: Fixed segment length for fallback.

    Returns:
        chapters dict with method and chapters list.
    """
    duration = get_video_duration(video)
    if duration <= 0:
        raise ValueError(f"could not determine video duration: {video}")

    chapters: list[dict] | None = None
    used_method = "unknown"

    # Try methods in order based on --method preference
    methods_order = []
    if method == "auto":
        methods_order = ["youtube", "audio", "fixed"]
    elif method == "youtube":
        methods_order = ["youtube", "audio", "fixed"]
    elif method == "audio":
        methods_order = ["audio", "fixed"]
    elif method == "fixed":
        methods_order = ["fixed"]
    else:
        methods_order = ["youtube", "audio", "fixed"]

    for m in methods_order:
        if m == "youtube" and chapters is None:
            chapters = extract_youtube_chapters(source_meta, url)
            if chapters:
                used_method = "youtube"

        elif m == "audio" and chapters is None:
            chapters = detect_silence_gaps(video, min_gap_seconds)
            if chapters:
                used_method = "audio_silence"

        elif m == "fixed" and chapters is None:
            chapters = generate_fixed_segments(duration, segment_minutes)
            used_method = "fixed"

        if chapters:
            break

    if not chapters:
        chapters = generate_fixed_segments(duration, segment_minutes)
        used_method = "fixed"

    # Cap chapters to max_chapters
    if len(chapters) > max_chapters:
        log(f"capping {len(chapters)} chapters to max {max_chapters}")
        # Merge adjacent chapters to fit within limit
        merged: list[dict] = []
        merge_step = len(chapters) / max_chapters
        for i in range(max_chapters):
            start_idx = int(i * merge_step)
            end_idx = int((i + 1) * merge_step)
            if i == max_chapters - 1:
                end_idx = len(chapters)

            start = chapters[start_idx]["start"]
            end = chapters[end_idx - 1]["end"]
            title = f"Chapter {i + 1}"
            merged.append({
                "start": start,
                "end": end,
                "title": title,
                "duration": round(end - start, 3),
            })
        chapters = merged

    return {
        "method": used_method,
        "source_video": video,
        "source_duration": round(duration, 3),
        "chapters": chapters,
        "num_chapters": len(chapters),
        "config": {
            "max_chapters": max_chapters,
            "min_gap_seconds": min_gap_seconds,
            "segment_minutes": segment_minutes,
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Detect chapter boundaries for long videos.")
    ap.add_argument("--video", required=True, help="Path to source video")
    ap.add_argument("--output", required=True, help="Path to chapters.json")
    ap.add_argument("--source-meta", default=None, help="Path to source_meta.json")
    ap.add_argument("--url", default=None, help="Original video URL (for yt-dlp chapter fetch)")
    ap.add_argument("--method", choices=["auto", "youtube", "audio", "fixed"],
                    default="auto", help="Chapter detection method (default: auto)")
    ap.add_argument("--max-chapters", type=int, default=6,
                    help="Maximum number of chapters to produce (default: 6)")
    ap.add_argument("--min-gap-seconds", type=float, default=2.0,
                    help="Minimum silence gap for audio detection (default: 2.0)")
    ap.add_argument("--segment-minutes", type=float, default=15.0,
                    help="Fixed segment length in minutes (default: 15)")
    args = ap.parse_args()

    if not os.path.exists(args.video):
        log(f"ERROR: video not found: {args.video}")
        return 1

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        result = detect_chapters(
            video=args.video,
            source_meta=args.source_meta,
            url=args.url,
            method=args.method,
            max_chapters=args.max_chapters,
            min_gap_seconds=args.min_gap_seconds,
            segment_minutes=args.segment_minutes,
        )
    except Exception as e:
        log(f"ERROR: chapter detection failed: {e}")
        return 1

    output_path.write_text(json.dumps(result, indent=2))
    log(f"method={result['method']} chapters={result['num_chapters']} duration={result['source_duration']:.1f}s")
    for ch in result["chapters"]:
        log(f"  [{ch['start']:.1f}-{ch['end']:.1f}] {ch['title']} ({ch['duration']:.1f}s)")

    log(f"wrote {output_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())