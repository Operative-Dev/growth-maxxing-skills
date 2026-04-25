#!/usr/bin/env python3
"""Transcribe a video to word-level timestamps using WhisperX.

Falls back to faster-whisper → openai-whisper if WhisperX isn't installed
(word timestamps will be segment-interpolated in the fallbacks).

Output transcript.json format:
  {
    "language": "en",
    "duration": 92.5,
    "words": [{"word": "hello", "start": 0.32, "end": 0.58}, ...],
    "segments": [{"text": "Hello world.", "start": 0.32, "end": 1.24, "words": [...]}, ...]
  }
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


def _ensure_mono16k_wav(video: Path, wav_path: Path) -> None:
    """ffmpeg to mono 16kHz s16 WAV — required shape for all Whisper variants."""
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(video),
        "-ac", "1",
        "-ar", "16000",
        "-c:a", "pcm_s16le",
        str(wav_path),
    ]
    subprocess.run(cmd, check=True)


def _probe_duration(path: Path) -> float:
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            stderr=subprocess.STDOUT,
        )
        return float(out.decode().strip())
    except Exception:
        return 0.0


def transcribe_whisperx(
    wav_path: Path,
    model_size: str,
    language: str | None,
    device: str,
    compute_type: str,
) -> dict | None:
    try:
        import whisperx  # type: ignore
    except ImportError:
        return None

    try:
        print(f"[transcribe] loading whisperx model={model_size} device={device}")
        model = whisperx.load_model(model_size, device, compute_type=compute_type, language=language)
        audio = whisperx.load_audio(str(wav_path))
        result = model.transcribe(audio, batch_size=16)
        detected_lang = result.get("language") or language or "en"

        # Align for word-level timestamps.
        try:
            align_model, metadata = whisperx.load_align_model(
                language_code=detected_lang, device=device
            )
            result = whisperx.align(
                result["segments"], align_model, metadata, audio, device,
                return_char_alignments=False,
            )
        except Exception as e:
            print(f"[transcribe] align step failed ({e}); proceeding without word alignment",
                  file=sys.stderr)

        segments = result.get("segments", [])
        words: list[dict] = []
        seg_out: list[dict] = []
        for seg in segments:
            text = (seg.get("text") or "").strip()
            seg_start = float(seg.get("start", 0.0))
            seg_end = float(seg.get("end", seg_start))
            seg_words: list[dict] = []
            for w in seg.get("words", []) or []:
                word_text = (w.get("word") or w.get("text") or "").strip()
                if not word_text:
                    continue
                wstart = w.get("start")
                wend = w.get("end")
                if wstart is None or wend is None:
                    continue
                entry = {
                    "word": word_text,
                    "start": round(float(wstart), 3),
                    "end": round(float(wend), 3),
                    "score": round(float(w.get("score", 1.0)), 3),
                }
                seg_words.append(entry)
                words.append(entry)
            seg_out.append({
                "text": text,
                "start": round(seg_start, 3),
                "end": round(seg_end, 3),
                "words": seg_words,
            })

        return {
            "language": detected_lang,
            "segments": seg_out,
            "words": words,
            "backend": "whisperx",
        }
    except Exception as e:
        print(f"[transcribe] whisperx failed: {e}; falling back to faster-whisper", file=sys.stderr)
        return None


def transcribe_faster_whisper(
    wav_path: Path,
    model_size: str,
    language: str | None,
    device: str,
    compute_type: str,
) -> dict | None:
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except ImportError:
        return None

    print(f"[transcribe] loading faster-whisper model={model_size}")
    model = WhisperModel(model_size, device=device, compute_type=compute_type)
    segments_gen, info = model.transcribe(
        str(wav_path), language=language, word_timestamps=True,
    )

    words: list[dict] = []
    seg_out: list[dict] = []
    for seg in segments_gen:
        seg_words = []
        for w in seg.words or []:
            entry = {
                "word": w.word.strip(),
                "start": round(float(w.start), 3),
                "end": round(float(w.end), 3),
                "score": round(float(getattr(w, "probability", 1.0)), 3),
            }
            if entry["word"]:
                seg_words.append(entry)
                words.append(entry)
        seg_out.append({
            "text": seg.text.strip(),
            "start": round(float(seg.start), 3),
            "end": round(float(seg.end), 3),
            "words": seg_words,
        })
    return {
        "language": info.language,
        "segments": seg_out,
        "words": words,
        "backend": "faster-whisper",
    }


def transcribe_openai_whisper(
    wav_path: Path, model_size: str, language: str | None
) -> dict | None:
    try:
        import whisper  # type: ignore
    except ImportError:
        return None

    print(f"[transcribe] loading openai-whisper model={model_size}")
    model = whisper.load_model(model_size)
    result = model.transcribe(
        str(wav_path),
        language=language,
        word_timestamps=True,
        verbose=False,
    )

    words: list[dict] = []
    seg_out: list[dict] = []
    for seg in result.get("segments", []):
        seg_words = []
        for w in seg.get("words", []) or []:
            entry = {
                "word": (w.get("word") or "").strip(),
                "start": round(float(w.get("start", 0.0)), 3),
                "end": round(float(w.get("end", 0.0)), 3),
                "score": round(float(w.get("probability", 1.0)), 3),
            }
            if entry["word"]:
                seg_words.append(entry)
                words.append(entry)
        seg_out.append({
            "text": seg.get("text", "").strip(),
            "start": round(float(seg.get("start", 0.0)), 3),
            "end": round(float(seg.get("end", 0.0)), 3),
            "words": seg_words,
        })
    return {
        "language": result.get("language") or language or "en",
        "segments": seg_out,
        "words": words,
        "backend": "openai-whisper",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Transcribe with WhisperX.")
    ap.add_argument("--video", required=True)
    ap.add_argument("--output", required=True, help="Path to transcript.json")
    ap.add_argument("--model", default="base", help="Whisper model size (tiny, base, small, medium, large-v3)")
    ap.add_argument("--language", default=None, help="Force language code (e.g., en); auto-detect if omitted")
    ap.add_argument("--device", default="cpu", choices=["cpu", "cuda"])
    ap.add_argument("--compute-type", default="int8", help="WhisperX compute type (default int8 for CPU)")
    args = ap.parse_args()

    video = Path(args.video)
    if not video.exists():
        print(f"[transcribe] video not found: {video}", file=sys.stderr)
        return 1

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    tmp_wav = out_path.parent / "transcribe_audio.wav"
    print(f"[transcribe] extracting mono 16kHz audio → {tmp_wav}")
    try:
        _ensure_mono16k_wav(video, tmp_wav)
    except subprocess.CalledProcessError as e:
        print(f"[transcribe] ffmpeg failed: {e}", file=sys.stderr)
        return 1

    duration = _probe_duration(video)

    # Try backends in order of quality.
    result = transcribe_whisperx(
        tmp_wav, args.model, args.language, args.device, args.compute_type,
    )
    if result is None:
        print("[transcribe] whisperx not available, trying faster-whisper")
        result = transcribe_faster_whisper(
            tmp_wav, args.model, args.language, args.device, args.compute_type,
        )
    if result is None:
        print("[transcribe] faster-whisper not available, trying openai-whisper")
        result = transcribe_openai_whisper(tmp_wav, args.model, args.language)
    if result is None:
        print(
            "[transcribe] no Whisper backend installed. "
            "pip install whisperx (preferred) or faster-whisper or openai-whisper",
            file=sys.stderr,
        )
        return 2

    result["duration"] = round(duration, 3)
    result["video"] = str(video)

    # Cleanup temp wav
    try:
        os.unlink(tmp_wav)
    except OSError:
        pass

    out_path.write_text(json.dumps(result, indent=2))
    n_words = len(result.get("words", []))
    n_segs = len(result.get("segments", []))
    print(f"[transcribe] backend={result['backend']} lang={result.get('language')} "
          f"segments={n_segs} words={n_words} duration={duration:.1f}s")
    print(f"[transcribe] wrote {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
