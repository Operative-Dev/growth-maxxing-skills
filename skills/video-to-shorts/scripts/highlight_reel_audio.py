#!/usr/bin/env python3
"""
highlight_reel_audio.py — tier-1 audio-energy pre-filter for video-to-shorts.

Given a long source video, produce a ~90s "highlight reel" MP4 containing the
most energetic moments of the audio track, plus a JSON map that lets the
caller project reel timestamps back to the original source timestamps.

High-level algorithm:
  1. Extract mono 16 kHz WAV with ffmpeg.
  2. Compute a per-100ms loudness signal. Prefer ITU-R BS.1770 LUFS via
     pyloudnorm, fall back to log-scaled librosa RMS.
  3. Optionally mask by Voice Activity Detection (silero-vad -> webrtcvad ->
     no VAD) depending on --mask-mode.
  4. De-bias against a rolling baseline (chunked median + gaussian smooth).
  5. EMA-smooth, then scipy.signal.find_peaks with height/distance/prominence.
  6. Build candidate windows around each peak, optionally snap to scene
     boundaries from a supplied scenes.json.
  7. Merge overlapping candidates, rank, greedy-select until target_duration.
  8. Re-encode each window, concat with ffmpeg concat demuxer.
  9. Write reel_map.json mapping reel -> source timestamps.

See the inline comments for the gnarlier bits (baseline, VAD, concat safety).
"""

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from typing import List, Dict, Any, Optional, Tuple

# ---- Required deps --------------------------------------------------------

try:
    import numpy as np
except ImportError:
    print("[highlight_reel] ERROR: numpy is required. pip install numpy", file=sys.stderr)
    sys.exit(1)

try:
    import librosa
except ImportError:
    print("[highlight_reel] ERROR: librosa is required. pip install librosa", file=sys.stderr)
    sys.exit(1)

try:
    import soundfile as sf
except ImportError:
    print("[highlight_reel] ERROR: soundfile is required. pip install soundfile", file=sys.stderr)
    sys.exit(1)

try:
    from scipy.signal import find_peaks
    from scipy.ndimage import gaussian_filter1d
except ImportError:
    print("[highlight_reel] ERROR: scipy is required. pip install scipy", file=sys.stderr)
    sys.exit(1)

# ---- Optional deps --------------------------------------------------------

_HAS_PYLOUDNORM = False
try:
    import pyloudnorm  # noqa: F401
    _HAS_PYLOUDNORM = True
except Exception:
    _HAS_PYLOUDNORM = False

_HAS_SILERO = False
try:
    import torch  # noqa: F401
    from silero_vad import load_silero_vad, get_speech_timestamps  # noqa: F401
    _HAS_SILERO = True
except Exception:
    _HAS_SILERO = False

_HAS_WEBRTCVAD = False
try:
    import webrtcvad  # noqa: F401
    _HAS_WEBRTCVAD = True
except Exception:
    _HAS_WEBRTCVAD = False


SAMPLE_RATE = 16000
FRAME_MS = 100
FRAME_SAMPLES = int(SAMPLE_RATE * FRAME_MS / 1000)  # 1600 samples per 100ms


def log(msg: str) -> None:
    print(f"[highlight_reel] {msg}", flush=True)


# ---- ffmpeg helpers -------------------------------------------------------

def _run(cmd: List[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True)


def get_video_duration(path: str) -> float:
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", path,
    ]
    res = _run(cmd)
    if res.returncode != 0:
        log(f"ERROR: ffprobe failed: {res.stderr.strip()}")
        sys.exit(1)
    try:
        return float(res.stdout.strip())
    except ValueError:
        log("ERROR: could not parse duration from ffprobe output")
        sys.exit(1)


def extract_audio(video: str, out_wav: str) -> None:
    log(f"extracting audio to {out_wav}")
    cmd = [
        "ffmpeg", "-y", "-i", video,
        "-ac", "1", "-ar", str(SAMPLE_RATE), "-vn",
        "-loglevel", "error",
        out_wav,
    ]
    res = _run(cmd)
    if res.returncode != 0:
        log(f"ERROR: ffmpeg audio extraction failed: {res.stderr.strip()}")
        sys.exit(1)


# ---- Loudness signal ------------------------------------------------------

def compute_loudness(wav_path: str) -> Tuple[np.ndarray, int]:
    """Return (loudness_per_100ms_in_dB, num_frames)."""
    audio, sr = sf.read(wav_path)
    if audio.ndim > 1:
        audio = np.mean(audio, axis=1)
    if sr != SAMPLE_RATE:
        audio = librosa.resample(audio.astype(np.float32), orig_sr=sr, target_sr=SAMPLE_RATE)
        sr = SAMPLE_RATE
    audio = audio.astype(np.float32)

    num_frames = int(math.ceil(len(audio) / FRAME_SAMPLES))

    # Prefer LUFS, fall back to log-RMS.
    if _HAS_PYLOUDNORM:
        try:
            log("computing LUFS loudness (pyloudnorm)")
            meter = pyloudnorm.Meter(sr, block_size=0.100)
            loudness = np.full(num_frames, -70.0, dtype=np.float32)
            # pyloudnorm's block integration is expensive per-frame; instead
            # compute an RMS-to-LUFS-ish signal: short-term loudness over
            # 100ms blocks using meter.integrated_loudness on rolling chunks
            # is too slow. Use ITU-R BS.1770 K-weighting via a workaround:
            # high-pass + shelving emulated by scipy. To keep things simple
            # and fast we use the block meter on ~400ms sliding windows and
            # map back to 100ms frames.
            block = int(sr * 0.4)
            hop = FRAME_SAMPLES
            for i in range(num_frames):
                start = max(0, i * hop - block // 2)
                end = min(len(audio), start + block)
                chunk = audio[start:end]
                if len(chunk) < int(sr * 0.1):
                    loudness[i] = -70.0
                    continue
                try:
                    val = meter.integrated_loudness(chunk)
                    if math.isfinite(val):
                        loudness[i] = float(val)
                    else:
                        loudness[i] = -70.0
                except Exception:
                    loudness[i] = -70.0
            return loudness, num_frames
        except Exception as e:
            log(f"pyloudnorm failed ({e}); falling back to log-RMS")

    log("computing log-RMS loudness (librosa)")
    rms = librosa.feature.rms(
        y=audio,
        frame_length=FRAME_SAMPLES,
        hop_length=FRAME_SAMPLES,
        center=False,
    )[0]
    # Match num_frames exactly.
    if len(rms) < num_frames:
        rms = np.concatenate([rms, np.zeros(num_frames - len(rms))])
    else:
        rms = rms[:num_frames]
    loudness = 20.0 * np.log10(rms + 1e-10)
    return loudness.astype(np.float32), num_frames


# ---- VAD ------------------------------------------------------------------

def compute_vad_mask(wav_path: str, num_frames: int, mask_mode: str) -> Optional[np.ndarray]:
    """Return a boolean mask of len num_frames (True = keep frame), or None."""
    if mask_mode == "any":
        return None

    audio, sr = sf.read(wav_path)
    if audio.ndim > 1:
        audio = np.mean(audio, axis=1)
    audio = audio.astype(np.float32)

    speech_mask = np.zeros(num_frames, dtype=bool)

    # Try silero first.
    if _HAS_SILERO:
        try:
            log("running silero VAD")
            import torch
            model = load_silero_vad()
            tensor = torch.from_numpy(audio).float()
            speech = get_speech_timestamps(tensor, model, sampling_rate=SAMPLE_RATE)
            for seg in speech:
                s_frame = int(seg["start"] / FRAME_SAMPLES)
                e_frame = int(math.ceil(seg["end"] / FRAME_SAMPLES))
                s_frame = max(0, min(num_frames, s_frame))
                e_frame = max(0, min(num_frames, e_frame))
                speech_mask[s_frame:e_frame] = True
            return speech_mask if mask_mode == "speech" else (~speech_mask)
        except Exception as e:
            log(f"silero failed ({e}); trying webrtcvad")

    if _HAS_WEBRTCVAD:
        try:
            log("running webrtcvad")
            vad = webrtcvad.Vad(2)  # aggressiveness 0-3
            # webrtcvad requires 16-bit PCM at 8/16/32/48 kHz, 10/20/30 ms frames.
            pcm = (np.clip(audio, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes()
            frame_ms = 30
            bytes_per_frame = int(SAMPLE_RATE * frame_ms / 1000) * 2  # int16
            # Build a per-30ms speech array then resample to 100ms frames.
            num_vad_frames = len(pcm) // bytes_per_frame
            vad_result = np.zeros(num_vad_frames, dtype=bool)
            for i in range(num_vad_frames):
                start = i * bytes_per_frame
                chunk = pcm[start:start + bytes_per_frame]
                try:
                    vad_result[i] = vad.is_speech(chunk, SAMPLE_RATE)
                except Exception:
                    vad_result[i] = False
            # Map 30ms frames -> 100ms frames: a 100ms frame is speech if any
            # overlapping 30ms frame is speech.
            for i in range(num_frames):
                t_start_ms = i * FRAME_MS
                t_end_ms = t_start_ms + FRAME_MS
                vs = t_start_ms // frame_ms
                ve = int(math.ceil(t_end_ms / frame_ms))
                vs = max(0, min(num_vad_frames, vs))
                ve = max(0, min(num_vad_frames, ve))
                if ve > vs and np.any(vad_result[vs:ve]):
                    speech_mask[i] = True
            return speech_mask if mask_mode == "speech" else (~speech_mask)
        except Exception as e:
            log(f"webrtcvad failed ({e}); proceeding without VAD")

    log("WARNING: no VAD backend available; ignoring --mask-mode")
    return None


# ---- Baseline & smoothing -------------------------------------------------

def compute_baseline(signal: np.ndarray, chunk_frames: int = 300) -> np.ndarray:
    """Chunked-median baseline, gaussian-smoothed. 300 frames = 30s at 100ms."""
    n = len(signal)
    baseline = np.zeros(n, dtype=np.float32)
    if n == 0:
        return baseline
    for i in range(0, n, chunk_frames):
        j = min(n, i + chunk_frames)
        baseline[i:j] = np.median(signal[i:j])
    baseline = gaussian_filter1d(baseline, sigma=50.0)
    return baseline.astype(np.float32)


def ema_smooth(signal: np.ndarray, alpha: float = 0.2) -> np.ndarray:
    out = np.zeros_like(signal, dtype=np.float32)
    if len(signal) == 0:
        return out
    out[0] = signal[0]
    for i in range(1, len(signal)):
        out[i] = alpha * signal[i] + (1.0 - alpha) * out[i - 1]
    return out


# ---- Peak -> window logic -------------------------------------------------

def load_scenes(path: Optional[str]) -> List[Dict[str, float]]:
    if not path or not os.path.exists(path):
        return []
    try:
        with open(path, "r") as f:
            data = json.load(f)
        scenes = []
        for s in data:
            try:
                scenes.append({
                    "start": float(s["start"]),
                    "end": float(s["end"]),
                    "score": float(s.get("score", 0.0)),
                })
            except (KeyError, TypeError, ValueError):
                continue
        scenes.sort(key=lambda x: x["start"])
        return scenes
    except Exception as e:
        log(f"WARNING: failed to load scenes.json ({e})")
        return []


def snap_to_scenes(start: float, end: float, peak: float,
                   scenes: List[Dict[str, float]], tol: float = 2.0) -> Tuple[float, float]:
    """Snap window.start / window.end to nearest scene boundary within tol.
    Only snap if it makes the window longer or only marginally shorter, and
    never past the peak itself."""
    if not scenes:
        return start, end

    # Start: look for scene.start within [start-tol, start+tol].
    best_start = start
    best_delta = tol + 1.0
    for s in scenes:
        if abs(s["start"] - start) <= tol and s["start"] <= peak:
            delta = s["start"] - start  # negative = longer window
            # prefer snapping (longer window) or minimal trim
            if delta <= 0 or delta < 0.5:
                if abs(delta) < abs(best_delta):
                    best_delta = delta
                    best_start = s["start"]
    # End: look for scene.end within [end-tol, end+tol].
    best_end = end
    best_delta = tol + 1.0
    for s in scenes:
        if abs(s["end"] - end) <= tol and s["end"] >= peak:
            delta = s["end"] - end  # positive = longer window
            if delta >= 0 or delta > -0.5:
                if abs(delta) < abs(best_delta):
                    best_delta = delta
                    best_end = s["end"]
    return best_start, best_end


def iou(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    s = max(a[0], b[0])
    e = min(a[1], b[1])
    inter = max(0.0, e - s)
    union = max(a[1], b[1]) - min(a[0], b[0])
    return inter / union if union > 0 else 0.0


def merge_candidates(cands: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not cands:
        return []
    cands = sorted(cands, key=lambda c: c["start"])
    merged: List[Dict[str, Any]] = [dict(cands[0])]
    merged[0]["peaks"] = [cands[0]["peak_time"]]
    for c in cands[1:]:
        last = merged[-1]
        if iou((last["start"], last["end"]), (c["start"], c["end"])) > 0.3:
            last["start"] = min(last["start"], c["start"])
            last["end"] = max(last["end"], c["end"])
            last["peaks"].append(c["peak_time"])
            last["peak_height_db"] = max(last["peak_height_db"], c["peak_height_db"])
            last["prominence"] = max(last["prominence"], c["prominence"])
        else:
            nc = dict(c)
            nc["peaks"] = [c["peak_time"]]
            merged.append(nc)
    return merged


def rank_score(c: Dict[str, Any]) -> float:
    dur = max(0.001, c["end"] - c["start"])
    return float(c["peak_height_db"]) * float(c["prominence"]) * math.sqrt(dur)


# ---- Transcript sentence boundary helpers --------------------------------

def load_transcript(path: Optional[str]) -> Optional[Dict[str, Any]]:
    """Load transcript JSON with word-level timestamps."""
    if not path or not os.path.exists(path):
        return None
    try:
        with open(path, "r") as f:
            data = json.load(f)
        # Validate it has words array
        if "words" not in data and "segments" not in data:
            log(f"WARNING: transcript has no words/segments array")
            return None
        return data
    except Exception as e:
        log(f"WARNING: failed to load transcript ({e})")
        return None


def find_sentence_boundaries(transcript: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extract sentence boundaries from transcript word-level timestamps.
    
    Returns list of sentence boundary markers with:
    - start_time: when the sentence starts
    - end_time: when the sentence ends
    - text: the sentence text
    - punctuation: ending punctuation (. ! ? ...)
    - word_count: number of words in the sentence
    """
    boundaries: List[Dict[str, Any]] = []
    
    # Use segments if available (better sentence-level grouping)
    segments = transcript.get("segments") or []
    words = transcript.get("words") or []
    
    if segments:
        for seg in segments:
            seg_text = (seg.get("text") or "").strip()
            seg_start = float(seg.get("start", 0.0))
            seg_end = float(seg.get("end", seg_start))
            seg_words = seg.get("words") or []
            
            # Check if segment ends with sentence-ending punctuation
            punctuation = None
            if seg_text:
                for p in ["...", "!", "?", "."]:
                    if seg_text.rstrip().endswith(p):
                        punctuation = p
                        break
            
            # Count words
            word_count = len(seg_words) if seg_words else len(seg_text.split())
            
            boundaries.append({
                "start_time": seg_start,
                "end_time": seg_end,
                "text": seg_text,
                "punctuation": punctuation,
                "word_count": word_count,
                "is_sentence_end": punctuation is not None,
            })
    
    # Also detect sentence boundaries from word-level pauses
    if words:
        for i, word in enumerate(words):
            w_text = (word.get("word") or "").strip()
            w_end = float(word.get("end", 0.0))
            w_start = float(word.get("start", w_end))
            
            # Check for sentence-ending punctuation in word
            has_punct = False
            for p in ["...", "!", "?", "."]:
                if w_text.endswith(p):
                    has_punct = True
                    break
            
            # Check for pause after word (>0.5s gap to next word)
            has_pause = False
            if i < len(words) - 1:
                next_start = float(words[i + 1].get("start", w_end))
                if next_start - w_end > 0.5:
                    has_pause = True
            
            if has_punct or has_pause:
                # Add boundary marker if not already in segments list
                if not any(abs(b.get("end_time", 0) - w_end) < 0.1 for b in boundaries):
                    boundaries.append({
                        "start_time": w_start,
                        "end_time": w_end,
                        "text": w_text,
                        "punctuation": w_text[-1] if has_punct else "pause",
                        "word_count": 1,
                        "is_sentence_end": True,
                    })
    
    # Sort by time
    boundaries.sort(key=lambda b: b.get("start_time", 0))
    return boundaries


def find_nearest_sentence_boundary(peak_time: float, boundaries: List[Dict[str, Any]],
                                     direction: str = "backward",
                                     max_offset: float = 30.0) -> Optional[float]:
    """Find the nearest sentence boundary before/after a peak time.
    
    Args:
        peak_time: The audio peak center time
        boundaries: List of sentence boundary markers
        direction: "backward" (find boundary before peak) or "forward" (after peak)
        max_offset: Maximum seconds to look for a boundary
    
    Returns:
        Time of the nearest suitable boundary, or None if none found within range.
    """
    if not boundaries:
        return None
    
    candidates: List[tuple] = []
    for b in boundaries:
        b_time = b.get("end_time" if direction == "backward" else "start_time", 0.0)
        offset = abs(b_time - peak_time)
        
        if direction == "backward":
            # For backward, we want boundaries BEFORE the peak (end_time < peak_time)
            if b_time < peak_time and offset <= max_offset:
                # Prefer sentence ends with punctuation
                score = offset
                if b.get("is_sentence_end"):
                    score -= 2.0  # Boost for proper sentence boundaries
                candidates.append((score, b_time, b))
        else:
            # For forward, we want boundaries AFTER the peak (start_time > peak_time)
            if b_time > peak_time and offset <= max_offset:
                score = offset
                if b.get("is_sentence_end"):
                    score -= 2.0  # Boost for proper sentence boundaries
                candidates.append((score, b_time, b))
    
    if not candidates:
        return None
    
    # Sort by score (lower is better) and return the best boundary time
    candidates.sort(key=lambda c: c[0])
    return candidates[0][1]


def find_audio_energy_boundaries(peak_time: float, loudness: np.ndarray,
                                   num_frames: int, direction: str,
                                   max_offset: float = 30.0,
                                   min_window: float = 12.0) -> Optional[float]:
    """Find natural segment boundaries using audio energy patterns.
    
    Looks for energy drops/pauses that indicate natural cut points:
    - Significant energy drop (>1.5 std below local mean)
    - Sustained low-energy region (>0.5s)
    - Transition from high to low energy
    
    Args:
        peak_time: The audio peak center time
        loudness: Per-100ms loudness values in dB
        num_frames: Total number of frames
        direction: "backward" (find boundary before peak) or "forward" (after peak)
        max_offset: Maximum seconds to look for a boundary
        min_window: Minimum window size (don't cut too close to peak)
    
    Returns:
        Time of the nearest suitable energy boundary, or None.
    """
    frames_per_sec = 1000.0 / FRAME_MS
    peak_frame = int(peak_time * frames_per_sec)
    
    if loudness is None or num_frames == 0:
        return None
    
    # Calculate local energy statistics around peak
    local_window_frames = int(5.0 * frames_per_sec)  # 5s window
    local_start = max(0, peak_frame - local_window_frames)
    local_end = min(num_frames, peak_frame + local_window_frames)
    
    if local_end <= local_start:
        return None
    
    local_energy = loudness[local_start:local_end]
    local_mean = float(np.mean(local_energy))
    local_std = float(np.std(local_energy))
    
    # Threshold for "low energy" = mean - 1.5*std (significant drop)
    low_threshold = local_mean - 1.5 * local_std
    
    # Minimum gap between high and low energy (0.5s = 5 frames)
    min_low_frames = 5
    
    if direction == "backward":
        # Look for boundary BEFORE peak (going backwards from peak)
        search_start_frame = max(0, peak_frame - int(max_offset * frames_per_sec))
        search_end_frame = peak_frame - int(min_window * frames_per_sec / 2)  # Don't cut too close
        
        if search_end_frame <= search_start_frame:
            return None
        
        # Scan backwards looking for energy drops
        best_boundary = None
        low_run = 0
        
        for frame in range(search_end_frame, search_start_frame, -1):
            if frame >= num_frames:
                continue
            energy = loudness[frame]
            
            if energy < low_threshold:
                low_run += 1
                if low_run >= min_low_frames and best_boundary is None:
                    # Found sustained low energy region
                    # Return the START of the low region (going backwards, this is the later frame)
                    best_boundary = (frame + min_low_frames) / frames_per_sec
            else:
                if low_run >= min_low_frames and best_boundary is None:
                    # Transition from low to high (going backwards) = good cut point
                    best_boundary = (frame + 1) / frames_per_sec
                low_run = 0
        
        return best_boundary
    
    else:  # forward
        # Look for boundary AFTER peak (going forwards from peak)
        search_start_frame = peak_frame + int(min_window * frames_per_sec / 2)  # Don't cut too close
        search_end_frame = min(num_frames, peak_frame + int(max_offset * frames_per_sec))
        
        if search_end_frame <= search_start_frame:
            return None
        
        # Scan forwards looking for energy drops
        best_boundary = None
        low_run = 0
        
        for frame in range(search_start_frame, search_end_frame):
            if frame >= num_frames:
                break
            energy = loudness[frame]
            
            if energy < low_threshold:
                low_run += 1
                if low_run >= min_low_frames and best_boundary is None:
                    # Found sustained low energy region
                    # Return the START of the low region
                    best_boundary = frame / frames_per_sec
            else:
                if low_run >= min_low_frames and best_boundary is None:
                    # Transition from high to low = good cut point
                    best_boundary = frame / frames_per_sec
                low_run = 0
        
        return best_boundary


def estimate_content_type(peak_time: float, boundaries: List[Dict[str, Any]],
                           transcript: Optional[Dict[str, Any]],
                           window_estimate: float = 15.0,
                           peaks_data: Optional[List[Dict[str, Any]]] = None,
                           loudness: Optional[np.ndarray] = None,
                           num_frames: int = 0) -> str:
    """Estimate content type around a peak to determine target window length.
    
    Returns:
        "hot_take" (15-25s): Quick statement, 1-2 sentences, short word count
        "mini_story" (30-45s): 2-4 sentences, moderate narrative
        "full_argument" (45-60s): 4+ sentences, complex reasoning or story
    
    When transcript is NOT available, uses audio energy patterns:
        - Peak density (how many peaks nearby)
        - Energy variation (sustained vs spiky)
        - Duration of high-energy segments
    """
    # If transcript available, use sentence-based estimation
    if boundaries and transcript:
        # Find sentences around the peak
        sentences_before = []
        sentences_after = []
        total_words = 0
        
        for b in boundaries:
            b_start = b.get("start_time", 0.0)
            b_end = b.get("end_time", b_start)
            
            # Collect sentences within +/- 30s of peak
            if b_end < peak_time and peak_time - b_end <= 30.0:
                sentences_before.append(b)
                total_words += b.get("word_count", 0)
            elif b_start > peak_time and b_start - peak_time <= 30.0:
                sentences_after.append(b)
                total_words += b.get("word_count", 0)
        
        # Estimate content type based on sentence count and word density
        sentence_count = len(sentences_before) + len(sentences_after)
        
        if sentence_count <= 2 and total_words <= 20:
            return "hot_take"
        elif sentence_count <= 4 and total_words <= 50:
            return "mini_story"
        else:
            return "full_argument"
    
    # AUDIO-ENERGY-BASED estimation (when no transcript)
    frames_per_sec = 1000.0 / FRAME_MS
    
    # Count nearby peaks (peak density analysis)
    nearby_peaks = 0
    if peaks_data:
        for p in peaks_data:
            pt = p.get("peak_time", 0.0)
            # Count peaks within +/- 30s of this peak
            if abs(pt - peak_time) <= 30.0 and pt != peak_time:
                nearby_peaks += 1
    
    # Analyze energy pattern around peak using loudness signal
    if loudness is not None and num_frames > 0:
        peak_frame = int(peak_time * frames_per_sec)
        
        # Analyze energy in window around peak
        lookback_frames = int(15.0 * frames_per_sec)  # 15s before
        lookahead_frames = int(15.0 * frames_per_sec)  # 15s after
        
        start_frame = max(0, peak_frame - lookback_frames)
        end_frame = min(num_frames, peak_frame + lookahead_frames)
        
        if end_frame > start_frame:
            window_energy = loudness[start_frame:end_frame]
            
            # Calculate energy statistics
            mean_energy = float(np.mean(window_energy))
            std_energy = float(np.std(window_energy))
            
            # Energy variance indicates content type:
            # - High variance (spiky): quick hot take with clear peak
            # - Low variance (sustained): ongoing narrative/argument
            # - Medium variance + multiple peaks: complex multi-part content
            
            energy_variation = std_energy / (abs(mean_energy) + 1e-6)  # Normalized variation
            
            # Check for sustained high-energy (above mean for extended period)
            above_mean = window_energy > mean_energy
            sustained_frames = 0
            current_run = 0
            for is_above in above_mean:
                if is_above:
                    current_run += 1
                    sustained_frames = max(sustained_frames, current_run)
                else:
                    current_run = 0
            sustained_duration = sustained_frames / frames_per_sec  # in seconds
            
            # Content type estimation logic:
            # Dense speech (many nearby peaks + high variation) = hot_take
            # Sustained energy (long above-mean runs) = mini_story or full_argument
            # Multiple moderate peaks = mini_story
            # Complex multi-peak pattern = full_argument
            
            if nearby_peaks >= 3 and energy_variation > 0.5:
                # Dense speech with high variation = multiple quick statements
                return "hot_take"
            elif sustained_duration >= 10.0:
                # Long sustained energy = full argument or story
                if nearby_peaks >= 2:
                    return "full_argument"
                else:
                    return "mini_story"
            elif nearby_peaks >= 2 and energy_variation > 0.3:
                # Multiple peaks with moderate variation = mini story
                return "mini_story"
            elif energy_variation > 0.6:
                # Very spiky energy = quick punchline/hot take
                return "hot_take"
            else:
                # Default based on peak count
                if nearby_peaks >= 3:
                    return "full_argument"
                elif nearby_peaks >= 1:
                    return "mini_story"
                else:
                    return "hot_take"
    
    # Fallback: use peak density only
    if nearby_peaks >= 4:
        return "full_argument"
    elif nearby_peaks >= 2:
        return "mini_story"
    else:
        return "hot_take"


def get_target_duration_for_content(content_type: str,
                                     min_window: float = 12.0,
                                     max_window: float = 60.0,
                                     target_window: float = 30.0) -> float:
    """Map content type to target window duration."""
    if content_type == "hot_take":
        return min(max_window, max(min_window, 20.0))  # 15-25s range, target 20s
    elif content_type == "mini_story":
        return min(max_window, max(min_window, 35.0))  # 30-45s range, target 35s
    else:  # full_argument
        return min(max_window, max(min_window, 50.0))  # 45-60s range, target 50s


def build_variable_window(peak_time: float, boundaries: List[Dict[str, Any]],
                           transcript: Optional[Dict[str, Any]],
                           effective_duration: float,
                           min_window: float, max_window: float, target_window: float,
                           segment_offset: float = 0.0,
                           peaks_data: Optional[List[Dict[str, Any]]] = None,
                           loudness: Optional[np.ndarray] = None,
                           num_frames: int = 0) -> Dict[str, Any]:
    """Build a content-aware variable-length window around a peak.
    
    When transcript is available: uses sentence boundaries for natural cuts.
    When transcript is NOT available: uses audio energy patterns for natural cuts.
    """
    # Estimate content type (works with or without transcript)
    content_type = estimate_content_type(
        peak_time, boundaries, transcript, target_window,
        peaks_data, loudness, num_frames
    )
    content_target = get_target_duration_for_content(content_type, min_window, max_window, target_window)
    
    # Try sentence boundaries first (if transcript available)
    start_boundary = None
    end_boundary = None
    use_sentence_boundaries = False
    
    if boundaries and transcript:
        start_boundary = find_nearest_sentence_boundary(peak_time, boundaries, "backward", max_offset=max_window)
        end_boundary = find_nearest_sentence_boundary(peak_time, boundaries, "forward", max_offset=max_window)
        use_sentence_boundaries = start_boundary is not None or end_boundary is not None
    
    # If no sentence boundaries, use audio energy boundaries
    use_audio_boundaries = False
    if not use_sentence_boundaries and loudness is not None and num_frames > 0:
        start_boundary = find_audio_energy_boundaries(peak_time, loudness, num_frames, "backward", max_offset=max_window, min_window=min_window)
        end_boundary = find_audio_energy_boundaries(peak_time, loudness, num_frames, "forward", max_offset=max_window, min_window=min_window)
        use_audio_boundaries = start_boundary is not None or end_boundary is not None
    
    # Calculate window
    if start_boundary is not None and end_boundary is not None:
        start = start_boundary
        end = end_boundary
    elif start_boundary is not None:
        # Only found start, extend forward to target duration
        start = start_boundary
        end = min(effective_duration, start + content_target)
    elif end_boundary is not None:
        # Only found end, extend backward to target duration
        end = end_boundary
        start = max(0.0, end - content_target)
    else:
        # No boundaries found, use symmetric target window centered on peak
        half_target = content_target / 2.0
        start = max(0.0, peak_time - half_target)
        end = min(effective_duration, peak_time + half_target)
    
    # Enforce min/max bounds
    duration = end - start
    if duration < min_window:
        # Expand to meet minimum, centered on peak
        mid = peak_time
        start = max(0.0, mid - min_window / 2.0)
        end = min(effective_duration, mid + min_window / 2.0)
    elif duration > max_window:
        # Shrink to meet maximum, keeping peak centered
        mid = peak_time
        start = max(0.0, mid - max_window / 2.0)
        end = min(effective_duration, mid + max_window / 2.0)
    
    return {
        "start": round(start + segment_offset, 3),
        "end": round(end + segment_offset, 3),
        "peak_time": round(peak_time + segment_offset, 3),
        "reel_start": round(start, 3),
        "reel_end": round(end, 3),
        "content_type": content_type,
        "target_duration": round(content_target, 3),
        "actual_duration": round(end - start, 3),
        "sentence_boundaries_used": use_sentence_boundaries,
        "audio_energy_boundaries_used": use_audio_boundaries,
    }


# ---- Window extraction / concat ------------------------------------------

def extract_window(video: str, start: float, duration: float, out_path: str) -> bool:
    """Re-encode the window to ensure concat-demuxer compatibility.

    Note on the trade-off: -c copy is faster but requires all intermediate
    files to share identical codec parameters AND cut points aligned to
    keyframes. Since peak times rarely land on keyframes and sources vary,
    we pay the re-encode cost in exchange for reliable concat.
    """
    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{start:.3f}",
        "-i", video,
        "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        "-loglevel", "error",
        out_path,
    ]
    res = _run(cmd)
    if res.returncode != 0:
        log(f"WARNING: ffmpeg window extraction failed at {start:.2f}s: {res.stderr.strip()}")
        return False
    return True


def concat_windows(parts: List[str], out_path: str, work_dir: str) -> bool:
    list_file = os.path.join(work_dir, "_concat.txt")
    with open(list_file, "w") as f:
        for p in parts:
            # ffmpeg concat demuxer wants single-quoted, escaped paths.
            abs_p = os.path.abspath(p).replace("'", "'\\''")
            f.write(f"file '{abs_p}'\n")
    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", list_file,
        "-c", "copy",
        "-movflags", "+faststart",
        "-loglevel", "error",
        out_path,
    ]
    res = _run(cmd)
    if res.returncode != 0:
        log(f"ERROR: ffmpeg concat failed: {res.stderr.strip()}")
        return False
    return True


# ---- Short-video shortcut -------------------------------------------------

def handle_short_video(video: str, duration: float, out_dir: str, target: float) -> None:
    log(f"source is short ({duration:.1f}s < 120s); using entire video as reel")
    reel_path = os.path.join(out_dir, "highlight_reel.mp4")
    shutil.copyfile(video, reel_path)
    reel_map = {
        "source_video": os.path.abspath(video),
        "source_duration": round(duration, 3),
        "reel_video": os.path.abspath(reel_path),
        "reel_duration": round(duration, 3),
        "target_duration": target,
        "num_peaks_detected": 0,
        "num_peaks_selected": 1,
        "mask_mode": "none",
        "segments": [{
            "reel_start": 0.0,
            "reel_end": round(duration, 3),
            "source_start": 0.0,
            "source_end": round(duration, 3),
            "peak_time": round(duration / 2, 3),
            "peak_height_db": 0.0,
            "prominence": 0.0,
            "rank_score": 0.0,
        }],
    }
    with open(os.path.join(out_dir, "reel_map.json"), "w") as f:
        json.dump(reel_map, f, indent=2)

    # Emit an evenly-spaced fallback candidate list so downstream steps
    # (select_clips, score_transcript_llm) have something to work with.
    # For very short videos we generate 1-3 candidate windows covering the
    # entire video in overlapping slices.
    n_candidates = max(1, min(3, int(duration // 20)))
    windows: list[dict] = []
    if n_candidates == 1 or duration < 20.0:
        windows.append({
            "start": 0.0,
            "end": round(duration, 3),
            "peak_time": round(duration / 2, 3),
            "rank_score": 1.0,
            "score": 1.0,
            "prominence": 0.0,
        })
    else:
        step = duration / n_candidates
        for i in range(n_candidates):
            s = round(i * step, 3)
            e = round(min(duration, (i + 1) * step), 3)
            windows.append({
                "start": s,
                "end": e,
                "peak_time": round((s + e) / 2, 3),
                "rank_score": 1.0,
                "score": 1.0,
                "prominence": 0.0,
            })
    cand = {
        "video": os.path.abspath(video),
        "duration": round(duration, 3),
        "n_peaks": 0,
        "mask_mode": "none",
        "short_video_shortcut": True,
        "windows": windows,
    }
    with open(os.path.join(out_dir, "candidate_windows.json"), "w") as f:
        json.dump(cand, f, indent=2)
    with open(os.path.join(out_dir, "peaks.json"), "w") as f:
        json.dump({"peaks": [], "short_video_shortcut": True}, f, indent=2)

    log(f"done (short-video shortcut, {len(windows)} fallback candidates)")


# ---- Segment-mode helpers for multi-reel --------------------------------

def extract_audio_segment(video: str, out_wav: str, start: float, duration: float) -> None:
    """Extract audio segment with ffmpeg seek for efficient processing."""
    log(f"extracting audio segment [{start:.1f}-{start+duration:.1f}]s to {out_wav}")
    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{start:.3f}",
        "-i", video,
        "-t", f"{duration:.3f}",
        "-ac", "1", "-ar", str(SAMPLE_RATE), "-vn",
        "-loglevel", "error",
        out_wav,
    ]
    res = _run(cmd)
    if res.returncode != 0:
        log(f"ERROR: ffmpeg audio segment extraction failed: {res.stderr.strip()}")
        sys.exit(1)


def handle_short_video_segment(video: str, duration: float, out_dir: str, target: float,
                                segment_offset: float, segment_start: float) -> None:
    """Handle short segment in multi-reel mode, with source timestamp mapping."""
    log(f"segment is short ({duration:.1f}s < 120s); using entire segment as reel")
    
    # Extract the segment as the reel
    reel_path = os.path.join(out_dir, "highlight_reel.mp4")
    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{segment_start:.3f}",
        "-i", video,
        "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        "-loglevel", "error",
        reel_path,
    ]
    res = _run(cmd)
    if res.returncode != 0:
        log(f"WARNING: ffmpeg segment extraction failed, copying segment")
        # Fallback: try to copy
        import shutil
        shutil.copyfile(video, reel_path)  # degraded

    full_duration = get_video_duration(video)
    reel_duration = get_video_duration(reel_path)

    reel_map = {
        "source_video": os.path.abspath(video),
        "source_duration": round(full_duration, 3),
        "reel_video": os.path.abspath(reel_path),
        "reel_duration": round(reel_duration, 3),
        "target_duration": target,
        "num_peaks_detected": 0,
        "num_peaks_selected": 1,
        "mask_mode": "none",
        "segment_mode": True,
        "segment_start": round(segment_start, 3),
        "segment_end": round(segment_start + duration, 3),
        "segments": [{
            "reel_start": 0.0,
            "reel_end": round(duration, 3),
            "source_start": round(segment_offset, 3),
            "source_end": round(segment_offset + duration, 3),
            "peak_time": round(segment_offset + duration / 2, 3),
            "peak_height_db": 0.0,
            "prominence": 0.0,
            "rank_score": 0.0,
        }],
    }
    with open(os.path.join(out_dir, "reel_map.json"), "w") as f:
        json.dump(reel_map, f, indent=2)

    # Emit candidate windows with source timestamps
    windows = [{
        "start": round(segment_offset, 3),
        "end": round(segment_offset + duration, 3),
        "peak_time": round(segment_offset + duration / 2, 3),
        "rank_score": 1.0,
        "score": 1.0,
        "prominence": 0.0,
        "reel_start": 0.0,
        "reel_end": round(duration, 3),
    }]
    cand = {
        "video": os.path.abspath(video),
        "duration": round(duration, 3),
        "n_peaks": 0,
        "mask_mode": "none",
        "short_video_shortcut": True,
        "segment_mode": True,
        "segment_start": round(segment_start, 3),
        "windows": windows,
    }
    with open(os.path.join(out_dir, "candidate_windows.json"), "w") as f:
        json.dump(cand, f, indent=2)
    with open(os.path.join(out_dir, "peaks.json"), "w") as f:
        json.dump({"peaks": [], "short_video_shortcut": True, "segment_mode": True}, f, indent=2)

    log(f"done (segment shortcut, {len(windows)} fallback candidates)")


# ---- Main -----------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--video", required=True)
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--target-duration", type=float, default=90.0)
    ap.add_argument("--min-peak-distance", type=float, default=5.0)
    ap.add_argument("--peak-window-before", type=float, default=5.0)
    ap.add_argument("--peak-window-after", type=float, default=10.0)
    ap.add_argument("--mask-mode", choices=["speech", "non-speech", "any"], default="speech")
    ap.add_argument("--scenes", default=None)
    ap.add_argument("--intro-skip", type=float, default=30.0)
    ap.add_argument("--outro-skip", type=float, default=30.0)
    ap.add_argument("--segment-start", type=float, default=0.0,
                    help="Start of video segment to process (for multi-reel mode)")
    ap.add_argument("--segment-end", type=float, default=0.0,
                    help="End of video segment (0 means full video, for multi-reel mode)")
    ap.add_argument("--transcript", default=None,
                    help="Transcript JSON with word-level timestamps (optional, improves variable windows)")
    ap.add_argument("--min-window", type=float, default=12.0,
                    help="Minimum candidate window duration (seconds)")
    ap.add_argument("--max-window", type=float, default=60.0,
                    help="Maximum candidate window duration (seconds)")
    ap.add_argument("--target-window", type=float, default=30.0,
                    help="Target candidate window duration (seconds)")
    ap.add_argument("--variable-windows", action="store_true",
                    help="Enable content-aware variable-length windows (works WITHOUT transcript using audio energy)")
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args()

    if not os.path.exists(args.video):
        log(f"ERROR: video not found: {args.video}")
        sys.exit(1)

    os.makedirs(args.output_dir, exist_ok=True)

    # Handle segment processing for multi-reel mode
    segment_start = args.segment_start
    segment_end = args.segment_end if args.segment_end > 0 else 0.0
    segment_offset = segment_start  # offset to add to timestamps for source mapping

    full_duration = get_video_duration(args.video)
    log(f"source video: {args.video} ({full_duration:.1f}s)")

    # Determine effective duration (segment or full video)
    if segment_end > 0 and segment_end > segment_start:
        effective_duration = segment_end - segment_start
        log(f"segment mode: [{segment_start:.1f}-{segment_end:.1f}] ({effective_duration:.1f}s)")
    else:
        effective_duration = full_duration
        segment_end = full_duration

    # Short-video shortcut (relative to segment)
    if effective_duration < 120.0:
        # For segments, we need to adjust handle_short_video to account for offset
        handle_short_video_segment(args.video, effective_duration, args.output_dir, 
                                    args.target_duration, segment_offset, segment_start)
        return

    # 1) Audio extraction (with seek for segment mode)
    audio_wav = os.path.join(args.output_dir, "audio.wav")
    if segment_start > 0 or segment_end < full_duration:
        # Extract audio from segment only
        extract_audio_segment(args.video, audio_wav, segment_start, effective_duration)
    else:
        extract_audio(args.video, audio_wav)

    # 2) Loudness signal (LUFS preferred, log-RMS fallback).
    loudness, num_frames = compute_loudness(audio_wav)
    log(f"loudness signal: {num_frames} frames ({num_frames * FRAME_MS / 1000:.1f}s)")

    if args.debug:
        with open(os.path.join(args.output_dir, "energy_trace.json"), "w") as f:
            json.dump({
                "frame_ms": FRAME_MS,
                "values": [round(float(x), 3) for x in loudness.tolist()],
                "segment_start": segment_start,
                "segment_end": segment_end,
            }, f)

    # 3) VAD mask.
    vad_mask = compute_vad_mask(audio_wav, num_frames, args.mask_mode)
    if vad_mask is not None:
        masked_signal = loudness.copy()
        masked_signal[~vad_mask] = -70.0
    else:
        masked_signal = loudness.copy()

    # 4) Baseline de-bias.
    baseline = compute_baseline(masked_signal, chunk_frames=300)
    relative = masked_signal - baseline

    # 5) EMA smooth.
    smoothed = ema_smooth(relative, alpha=0.2)

    # 6) Peak detection.
    frames_per_sec = 1000.0 / FRAME_MS
    min_dist_frames = int(args.min_peak_distance * frames_per_sec)
    peak_idx, peak_props = find_peaks(
        smoothed,
        height=3.0,
        distance=max(1, min_dist_frames),
        prominence=2.0,
    )
    log(f"peak detection: {len(peak_idx)} peaks found")

    peaks_raw = []
    for i, idx in enumerate(peak_idx):
        peaks_raw.append({
            "peak_frame": int(idx),
            "peak_time": round(float(idx) / frames_per_sec, 3),
            "peak_height_db": round(float(peak_props["peak_heights"][i]), 3),
            "prominence": round(float(peak_props["prominences"][i]), 3),
        })
    with open(os.path.join(args.output_dir, "peaks.json"), "w") as f:
        json.dump(peaks_raw, f, indent=2)

    # 7) Build candidate windows (empty-peaks fallback).
    scenes = load_scenes(args.scenes)

    if len(peak_idx) == 0:
        log("WARNING: zero peaks detected; falling back to evenly-split candidates")
        num_fallback = 6
        seg_dur = args.target_duration / num_fallback
        step = effective_duration / num_fallback
        fallback_candidates = []
        for i in range(num_fallback):
            center = (i + 0.5) * step
            s = max(0.0, center - seg_dur / 2)
            e = min(effective_duration, center + seg_dur / 2)
            fs = int(s * frames_per_sec)
            fe = int(e * frames_per_sec)
            avg = float(np.mean(loudness[fs:fe])) if fe > fs else -70.0
            fallback_candidates.append({
                "start": round(s + segment_offset, 3),
                "end": round(e + segment_offset, 3),
                "peak_time": round(center + segment_offset, 3),
                "peak_height_db": round(avg + 70.0, 3),
                "prominence": 1.0,
                "reel_start": round(s, 3),
                "reel_end": round(e, 3),
            })
        candidates = fallback_candidates
    else:
        # Load transcript for variable-length windows (optional enhancement)
        transcript_data = load_transcript(args.transcript) if args.transcript else None
        sentence_boundaries: List[Dict[str, Any]] = []
        if transcript_data:
            sentence_boundaries = find_sentence_boundaries(transcript_data)
            log(f"loaded {len(sentence_boundaries)} sentence boundaries from transcript")
        
        candidates = []
        for p in peaks_raw:
            pt = p["peak_time"]  # Peak time is relative to segment start (0-based)
            
            # Use variable-length windows if enabled (works with or without transcript)
            if args.variable_windows:
                # Build content-aware variable-length window
                # Works WITHOUT transcript using audio energy patterns
                var_window = build_variable_window(
                    pt, sentence_boundaries, transcript_data,
                    effective_duration,
                    args.min_window, args.max_window, args.target_window,
                    segment_offset,
                    peaks_data=peaks_raw,  # Pass all peaks for density analysis
                    loudness=loudness,     # Pass loudness signal for energy boundaries
                    num_frames=num_frames
                )
                candidate = {
                    "start": var_window["start"],
                    "end": var_window["end"],
                    "peak_time": var_window["peak_time"],
                    "peak_height_db": p["peak_height_db"],
                    "prominence": p["prominence"],
                    "reel_start": var_window["reel_start"],
                    "reel_end": var_window["reel_end"],
                    "content_type": var_window.get("content_type"),
                    "target_duration": var_window.get("target_duration"),
                    "actual_duration": var_window.get("actual_duration"),
                    "sentence_boundaries_used": var_window.get("sentence_boundaries_used"),
                    "audio_energy_boundaries_used": var_window.get("audio_energy_boundaries_used"),
                }
                # Optionally snap to scene boundaries as well
                s, e = snap_to_scenes(var_window["reel_start"], var_window["reel_end"], pt, scenes, tol=2.0)
                if s != var_window["reel_start"] or e != var_window["reel_end"]:
                    candidate["reel_start"] = round(s, 3)
                    candidate["reel_end"] = round(e, 3)
                    candidate["start"] = round(s + segment_offset, 3)
                    candidate["end"] = round(e + segment_offset, 3)
            else:
                # Original fixed-length window logic
                s = max(0.0, pt - args.peak_window_before)
                e = min(effective_duration, pt + args.peak_window_after)
                s, e = snap_to_scenes(s, e, pt, scenes, tol=2.0)
                s = max(0.0, round(s, 3))
                e = min(effective_duration, round(e, 3))
                if e <= s:
                    continue
                candidate = {
                    "start": round(s + segment_offset, 3),
                    "end": round(e + segment_offset, 3),
                    "peak_time": round(pt + segment_offset, 3),
                    "peak_height_db": p["peak_height_db"],
                    "prominence": p["prominence"],
                    "reel_start": round(s, 3),
                    "reel_end": round(e, 3),
                }
            
            if candidate.get("end") <= candidate.get("start", 0):
                continue
            candidates.append(candidate)

    # 8) Intro/outro exclusion (relative to segment).
    if effective_duration >= 120.0:
        before = len(candidates)
        # Filter based on segment-relative peak times
        candidates = [
            c for c in candidates
            if args.intro_skip <= (c["peak_time"] - segment_offset) <= (effective_duration - args.outro_skip)
        ]
        log(f"intro/outro filter: {before} -> {len(candidates)} candidates")

    # 9) Merge overlapping.
    merged = merge_candidates(candidates)
    log(f"merged candidates: {len(candidates)} -> {len(merged)}")

    for m in merged:
        m["rank_score"] = round(rank_score(m), 3)
        m["start"] = round(m["start"], 3)
        m["end"] = round(m["end"], 3)

    with open(os.path.join(args.output_dir, "candidate_windows.json"), "w") as f:
        json.dump({"windows": merged}, f, indent=2)

    # 10) Greedy selection by rank_score until target, hard cap target+10.
    merged_sorted = sorted(merged, key=lambda c: c["rank_score"], reverse=True)
    selected: List[Dict[str, Any]] = []
    total = 0.0
    hard_cap = args.target_duration + 10.0
    for c in merged_sorted:
        dur = c["end"] - c["start"]
        if total + dur > hard_cap:
            continue
        selected.append(c)
        total += dur
        if total >= args.target_duration:
            break

    if not selected and merged_sorted:
        # Worst case: take the single best candidate even if it exceeds target.
        selected = [merged_sorted[0]]
        total = selected[0]["end"] - selected[0]["start"]

    if not selected:
        log("ERROR: no candidate windows selected; cannot build reel")
        sys.exit(1)

    # Re-sort selected by source time for natural reel ordering.
    selected.sort(key=lambda c: c["start"])
    log(f"selected {len(selected)} segments, total {total:.1f}s")

    # 11) Extract each window from source video (using source timestamps).
    work_parts_dir = tempfile.mkdtemp(prefix="hl_parts_", dir=args.output_dir)
    part_paths: List[str] = []
    successful_segments: List[Dict[str, Any]] = []
    for i, seg in enumerate(selected):
        part_path = os.path.join(work_parts_dir, f"part_{i:03d}.mp4")
        # Source timestamps are absolute (already include segment_offset)
        source_start = max(0.0, round(seg["start"], 3))
        source_end = min(full_duration, round(seg["end"], 3))
        seg_dur = round(source_end - source_start, 3)
        if seg_dur <= 0.1:
            continue
        ok = extract_window(args.video, source_start, seg_dur, part_path)
        if ok and os.path.exists(part_path) and os.path.getsize(part_path) > 0:
            part_paths.append(part_path)
            successful_segments.append({**seg, "start": source_start, "end": source_end})
        else:
            log(f"skipping failed window {i}")

    if not part_paths:
        log("ERROR: all window extractions failed")
        shutil.rmtree(work_parts_dir, ignore_errors=True)
        sys.exit(1)

    reel_path = os.path.join(args.output_dir, "highlight_reel.mp4")
    log(f"concatenating {len(part_paths)} parts -> {reel_path}")
    if not concat_windows(part_paths, reel_path, work_parts_dir):
        log("ERROR: concat failed")
        shutil.rmtree(work_parts_dir, ignore_errors=True)
        sys.exit(1)

    # 12) Build reel_map.json with reel <-> source timestamp mapping.
    segments_out = []
    reel_cursor = 0.0
    for seg in successful_segments:
        seg_dur = seg["end"] - seg["start"]
        segments_out.append({
            "reel_start": round(reel_cursor, 3),
            "reel_end": round(reel_cursor + seg_dur, 3),
            "source_start": round(seg["start"], 3),
            "source_end": round(seg["end"], 3),
            "peak_time": round(seg["peak_time"], 3),
            "peak_height_db": round(float(seg["peak_height_db"]), 3),
            "prominence": round(float(seg["prominence"]), 3),
            "rank_score": round(float(seg.get("rank_score", rank_score(seg))), 3),
        })
        reel_cursor += seg_dur

    reel_duration = get_video_duration(reel_path)
    reel_map = {
        "source_video": os.path.abspath(args.video),
        "source_duration": round(full_duration, 3),
        "reel_video": os.path.abspath(reel_path),
        "reel_duration": round(reel_duration, 3),
        "target_duration": args.target_duration,
        "num_peaks_detected": int(len(peak_idx)),
        "num_peaks_selected": len(segments_out),
        "mask_mode": args.mask_mode,
        "segment_mode": segment_start > 0 or segment_end < full_duration,
        "segment_start": round(segment_start, 3) if segment_start > 0 else None,
        "segment_end": round(segment_end, 3) if segment_end < full_duration else None,
        "segments": segments_out,
    }
    with open(os.path.join(args.output_dir, "reel_map.json"), "w") as f:
        json.dump(reel_map, f, indent=2)

    # Cleanup intermediate parts.
    shutil.rmtree(work_parts_dir, ignore_errors=True)

    log(f"done: {reel_path} ({reel_duration:.1f}s, {len(segments_out)} segments)")


if __name__ == "__main__":
    main()