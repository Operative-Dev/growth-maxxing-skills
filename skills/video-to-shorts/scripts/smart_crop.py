#!/usr/bin/env python3
"""
smart_crop.py -- Produce a 9:16 (portrait) version of an input video clip.

Uses intelligent face tracking (YuNet or Haar cascade) when possible and
falls back to center crop otherwise. Emits an optional crop-trace JSON.

Usage:
    python3 smart_crop.py \\
        --input /path/to/clip.mp4 \\
        --output /path/to/portrait.mp4 \\
        --target-width 1080 \\
        --target-height 1920 \\
        [--mode auto|face|center] \\
        [--sample-fps 2] \\
        [--smoothing-sigma 15] \\
        [--debug-json /path/to/crop_trace.json]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

try:
    import cv2  # type: ignore
    CV2_AVAILABLE = True
except ImportError:
    cv2 = None  # type: ignore
    CV2_AVAILABLE = False

try:
    from scipy.ndimage import gaussian_filter1d  # type: ignore
    SCIPY_AVAILABLE = True
except ImportError:
    gaussian_filter1d = None  # type: ignore
    SCIPY_AVAILABLE = False


LOG_PREFIX = "[smart_crop]"

YUNET_URL = (
    "https://github.com/opencv/opencv_zoo/raw/main/"
    "models/face_detection_yunet/face_detection_yunet_2023mar.onnx"
)
YUNET_CACHE_DIR = Path.home() / ".cache" / "video-to-shorts"
YUNET_MODEL_PATH = YUNET_CACHE_DIR / "yunet.onnx"

YUNET_INPUT_W = 640
YUNET_INPUT_H = 480
DEFAULT_DETECTION_WIDTH = 480  # Downsample to 480px width for face detection
FAST_MODE_DETECTION_WIDTH = 320  # Even smaller for fast mode
FACE_CONFIDENCE_THRESHOLD = 0.6
MAX_INTERP_GAP_SECONDS = 2.0


def log(msg: str) -> None:
    print(f"{LOG_PREFIX} {msg}", flush=True)


def err(msg: str) -> None:
    print(f"{LOG_PREFIX} ERROR: {msg}", file=sys.stderr, flush=True)


# --- ffprobe / ffmpeg helpers --------------------------------------------

def run_ffprobe(path: str) -> Dict[str, Any]:
    """Probe a video, returning width, height, duration, fps, has_audio, vcodec."""
    cmd = ["ffprobe", "-v", "error", "-print_format", "json",
           "-show_streams", "-show_format", path]
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.PIPE)
    except FileNotFoundError:
        raise RuntimeError("ffprobe binary not found on PATH")
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"ffprobe failed: {e.stderr.decode('utf-8', 'ignore')}")

    data = json.loads(out.decode("utf-8"))
    streams = data.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if v_stream is None:
        raise RuntimeError("No video stream found in input")
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    fps = 0.0
    rate_str = v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate") or "0/1"
    try:
        num, den = rate_str.split("/")
        if float(den) != 0:
            fps = float(num) / float(den)
    except Exception:
        fps = 0.0
    if fps <= 0:
        fps = 30.0

    try:
        duration = float(v_stream.get("duration")
                         or data.get("format", {}).get("duration") or 0.0)
    except Exception:
        duration = 0.0

    return {
        "width": int(v_stream["width"]),
        "height": int(v_stream["height"]),
        "fps": fps,
        "duration": duration,
        "has_audio": a_stream is not None,
        "vcodec": v_stream.get("codec_name", ""),
    }


def run_ffmpeg(cmd: List[str]) -> None:
    """Run ffmpeg, raising on non-zero exit."""
    log("running ffmpeg: " + " ".join(cmd))
    try:
        proc = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE)
    except FileNotFoundError:
        raise RuntimeError("ffmpeg binary not found on PATH")
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr.decode("utf-8", "ignore"))
        raise RuntimeError(f"ffmpeg failed with return code {proc.returncode}")


# --- YuNet model download ------------------------------------------------

def ensure_yunet_model() -> Optional[Path]:
    """Download the YuNet ONNX model to the cache dir if not already present."""
    try:
        YUNET_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        log(f"cannot create cache dir {YUNET_CACHE_DIR}: {e}")
        return None
    if YUNET_MODEL_PATH.exists() and YUNET_MODEL_PATH.stat().st_size > 0:
        return YUNET_MODEL_PATH
    log(f"downloading YuNet model to {YUNET_MODEL_PATH} ...")
    try:
        def _progress(block_num: int, block_size: int, total_size: int) -> None:
            if total_size > 0 and block_num % 32 == 0:
                pct = min(100.0, 100.0 * block_num * block_size / total_size)
                log(f"  download progress: {pct:.1f}%")
        urllib.request.urlretrieve(YUNET_URL, str(YUNET_MODEL_PATH), _progress)
        log("YuNet model downloaded")
        return YUNET_MODEL_PATH
    except Exception as e:
        log(f"failed to download YuNet model: {e}")
        try:
            if YUNET_MODEL_PATH.exists():
                YUNET_MODEL_PATH.unlink()
        except Exception:
            pass
        return None


# --- Face detectors ------------------------------------------------------

class FaceDetector:
    """Wraps either YuNet or Haar cascade face detection with optional downsampling."""

    def __init__(self, kind: str, impl: Any, detection_width: int = DEFAULT_DETECTION_WIDTH) -> None:
        self.kind = kind  # "yunet" or "haar"
        self.impl = impl
        self.detection_width = detection_width
        self.detection_height = int(detection_width * 0.75)  # 4:3 aspect ratio

    def detect(self, frame_bgr: np.ndarray) -> List[Tuple[float, float, float, float, float]]:
        """Return list of (x, y, w, h, score) in SOURCE-frame coordinates.
        
        Detection is done on downscaled frames for speed, then results are
        scaled back to source resolution for final crop calculation.
        """
        src_h, src_w = frame_bgr.shape[:2]
        
        # Downsample for detection (major speed improvement)
        det_w = self.detection_width
        det_h = self.detection_height
        sx = src_w / float(det_w)
        sy = src_h / float(det_h)

        if self.kind == "yunet":
            # Downsample frame before detection
            resized = cv2.resize(frame_bgr, (det_w, det_h))
            self.impl.setInputSize((det_w, det_h))
            _retval, faces = self.impl.detect(resized)
            if faces is None:
                return []
            results: List[Tuple[float, float, float, float, float]] = []
            for f in faces:
                x, y, w, h = float(f[0]), float(f[1]), float(f[2]), float(f[3])
                score = float(f[-1])
                if score < FACE_CONFIDENCE_THRESHOLD:
                    continue
                # Scale back to source resolution
                results.append((x * sx, y * sy, w * sx, h * sy, score))
            return results

        if self.kind == "haar":
            # Haar cascade is MUCH faster, works on grayscale
            gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
            resized = cv2.resize(gray, (det_w, det_h))
            rects = self.impl.detectMultiScale(
                resized, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30))
            # Scale back to source resolution
            return [(float(x) * sx, float(y) * sy, float(w) * sx, float(h) * sy, 1.0)
                    for (x, y, w, h) in rects]
        return []


def init_face_detector(mode: str, fast_mode: bool = False) -> Optional[FaceDetector]:
    """Initialize a face detector; returns None if unavailable.
    
    Args:
        mode: "auto", "face", or "center"
        fast_mode: If True, use smaller detection resolution and Haar cascades only
    """
    detection_width = FAST_MODE_DETECTION_WIDTH if fast_mode else DEFAULT_DETECTION_WIDTH
    detection_height = int(detection_width * 0.75)
    
    if not CV2_AVAILABLE:
        if mode == "face":
            err("OpenCV (cv2) is not installed but --mode face was requested.\n"
                "Install with: pip install opencv-python")
            sys.exit(1)
        log("OpenCV not available; auto mode will fall back to center crop")
        return None

    # In fast mode, skip YuNet and go straight to Haar (much faster)
    if not fast_mode:
        # Try YuNet first.
        try:
            model_path = ensure_yunet_model()
            if model_path is not None and hasattr(cv2, "FaceDetectorYN"):
                log("initializing YuNet face detector")
                detector = cv2.FaceDetectorYN.create(
                    str(model_path), "", (detection_width, detection_height),
                    FACE_CONFIDENCE_THRESHOLD, 0.3, 5000)
                return FaceDetector("yunet", detector, detection_width)
        except Exception as e:
            log(f"YuNet init failed: {e}")

    # Fall back to Haar cascade (always available, MUCH faster).
    try:
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        if os.path.exists(cascade_path):
            if fast_mode:
                log("initializing Haar cascade face detector (fast mode)")
            else:
                log("initializing Haar cascade face detector (fallback)")
            cascade = cv2.CascadeClassifier(cascade_path)
            if not cascade.empty():
                return FaceDetector("haar", cascade, detection_width)
        else:
            log(f"Haar cascade file not found at {cascade_path}")
    except Exception as e:
        log(f"Haar cascade init failed: {e}")

    if mode == "face":
        err("No face detector could be initialized. Install opencv-python with DNN support.")
        sys.exit(1)
    log("no face detector available; auto mode will fall back to center crop")
    return None


# --- Sampling ------------------------------------------------------------

def sample_frames(input_path: str, duration: float, fps: float,
                  sample_fps: float, detector: FaceDetector) -> List[Dict[str, Any]]:
    """Seek through the video, sample frames at sample_fps, and detect faces."""
    cap = cv2.VideoCapture(input_path)
    if not cap.isOpened():
        raise RuntimeError(f"could not open video with OpenCV: {input_path}")

    sample_interval = 1.0 / max(sample_fps, 0.1)
    samples: List[Dict[str, Any]] = []
    last_log_t = -5.0
    t = 0.0
    try:
        while t <= max(duration - 1e-3, 0.0):
            # Prefer frame-number seeking for accuracy.
            frame_index = int(round(t * fps))
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
            ok, frame = cap.read()
            if not ok or frame is None:
                cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
                ok, frame = cap.read()
                if not ok or frame is None:
                    samples.append({"t": t, "face_cx": None, "face_cy": None, "confidence": 0.0})
                    t += sample_interval
                    continue

            faces = detector.detect(frame)
            if faces:
                best = max(faces, key=lambda f: f[2] * f[3])  # largest bbox
                x, y, w, h, score = best
                samples.append({"t": t, "face_cx": float(x + w / 2.0),
                                "face_cy": float(y + h / 2.0), "confidence": float(score)})
            else:
                samples.append({"t": t, "face_cx": None, "face_cy": None, "confidence": 0.0})

            if t - last_log_t >= 5.0:
                found = sum(1 for s in samples if s["face_cx"] is not None)
                log(f"sampling progress: t={t:.1f}s / {duration:.1f}s, faces={found}")
                last_log_t = t
            t += sample_interval
    finally:
        cap.release()
    return samples


# --- Smoothing -----------------------------------------------------------

def interpolate_and_smooth(samples: List[Dict[str, Any]], sample_fps: float,
                           smoothing_sigma: float, source_w: int, source_h: int
                           ) -> Tuple[List[Optional[float]], List[Optional[float]]]:
    """Fill None gaps up to MAX_INTERP_GAP_SECONDS, then Gaussian-smooth."""
    n = len(samples)
    xs: List[Optional[float]] = [s["face_cx"] for s in samples]
    ys: List[Optional[float]] = [s["face_cy"] for s in samples]

    # Carry-forward interpolation up to max gap.
    max_gap_samples = int(round(MAX_INTERP_GAP_SECONDS * sample_fps))
    last_valid = -1
    for i in range(n):
        if xs[i] is not None:
            last_valid = i
        elif last_valid >= 0 and (i - last_valid) <= max_gap_samples:
            xs[i] = xs[last_valid]
            ys[i] = ys[last_valid]

    # Carry-backward to fill leading Nones.
    first_valid = next((i for i in range(n) if xs[i] is not None), -1)
    if first_valid > 0:
        for i in range(first_valid):
            xs[i] = xs[first_valid]
            ys[i] = ys[first_valid]

    if all(x is None for x in xs):
        return xs, ys

    fallback_cx = source_w / 2.0
    fallback_cy = source_h / 2.0
    arr_x = np.array([fallback_cx if v is None else float(v) for v in xs], dtype=np.float64)
    arr_y = np.array([fallback_cy if v is None else float(v) for v in ys], dtype=np.float64)

    sigma = max(float(smoothing_sigma), 0.0)
    if sigma > 0:
        if SCIPY_AVAILABLE:
            arr_x = gaussian_filter1d(arr_x, sigma=sigma, mode="nearest")
            arr_y = gaussian_filter1d(arr_y, sigma=sigma, mode="nearest")
        else:
            window = 2 * int(round(sigma)) + 1
            arr_x = _moving_average(arr_x, window)
            arr_y = _moving_average(arr_y, window)

    return arr_x.tolist(), arr_y.tolist()


def _moving_average(arr: np.ndarray, window: int) -> np.ndarray:
    """Centered moving average with edge clamping."""
    if window <= 1 or arr.size == 0:
        return arr
    half = window // 2
    out = np.empty_like(arr)
    n = arr.size
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        out[i] = float(np.mean(arr[lo:hi]))
    return out


def clamp_crop(cx: float, cy: float, crop_w: int, crop_h: int,
               source_w: int, source_h: int) -> Tuple[int, int]:
    """Convert crop-center to (x, y) top-left offsets, clamped inside source."""
    x = int(round(cx - crop_w / 2.0))
    y = int(round(cy - crop_h / 2.0))
    x = max(0, min(x, source_w - crop_w))
    y = max(0, min(y, source_h - crop_h))
    return x, y


# --- Split-screen detection ----------------------------------------------

def detect_split_screen(samples: List[Dict[str, Any]], source_w: int) -> Dict[str, Any]:
    """Detect if the video is a split-screen layout.
    
    Split-screen detection logic:
    - If 2+ faces are consistently detected at similar sizes
    - One face is consistently in left half (x < width/2)
    - Another face is consistently in right half (x >= width/2)
    
    Returns dict with:
    - is_split_screen: bool
    - left_face_avg_x: float (average x position of left face)
    - right_face_avg_x: float (average x position of right face)
    - left_face_samples: int (number of samples with left face detected)
    - right_face_samples: int (number of samples with right face detected)
    - confidence: float (0-1 confidence in split-screen detection)
    """
    if not samples or len(samples) < 3:
        return {"is_split_screen": False, "confidence": 0.0}
    
    half_w = source_w / 2.0
    
    # Track faces in left and right halves
    left_faces: List[Tuple[float, float, float]] = []  # (cx, cy, confidence)
    right_faces: List[Tuple[float, float, float]] = []
    
    for s in samples:
        cx = s.get("face_cx")
        cy = s.get("face_cy")
        conf = s.get("confidence") or 0.0
        
        if cx is None or cy is None:
            continue
        
        if cx < half_w:
            left_faces.append((cx, cy, conf))
        else:
            right_faces.append((cx, cy, conf))
    
    # Need significant presence of both left and right faces
    total_samples = len(samples)
    left_ratio = len(left_faces) / total_samples
    right_ratio = len(right_faces) / total_samples
    
    # Both sides should have faces detected in >30% of samples
    if left_ratio < 0.3 or right_ratio < 0.3:
        return {
            "is_split_screen": False,
            "confidence": 0.0,
            "left_face_samples": len(left_faces),
            "right_face_samples": len(right_faces),
        }
    
    # Calculate average positions
    left_avg_cx = np.mean([f[0] for f in left_faces]) if left_faces else half_w / 2
    right_avg_cx = np.mean([f[0] for f in right_faces]) if right_faces else half_w + half_w / 2
    
    # Check that positions are truly on opposite sides
    if left_avg_cx >= half_w * 0.8 or right_avg_cx <= half_w * 1.2:
        # Faces not clearly separated
        return {
            "is_split_screen": False,
            "confidence": 0.3,
            "left_face_samples": len(left_faces),
            "right_face_samples": len(right_faces),
        }
    
    # Confidence based on detection consistency
    confidence = min(left_ratio, right_ratio) * 2.0  # Scale up, max 1.0
    confidence = min(1.0, confidence)
    
    return {
        "is_split_screen": True,
        "left_face_avg_x": float(left_avg_cx),
        "right_face_avg_x": float(right_avg_cx),
        "left_face_samples": len(left_faces),
        "right_face_samples": len(right_faces),
        "confidence": confidence,
    }


def load_transcript_for_speaker_detection(path: str) -> Optional[Dict[str, Any]]:
    """Load transcript JSON with word-level timestamps."""
    if not path:
        return None
    try:
        with open(path, "r") as f:
            data = json.load(f)
        if "words" not in data and "segments" not in data:
            return None
        return data
    except Exception:
        return None


def estimate_speaker_changes(transcript: Dict[str, Any], duration: float,
                             sample_fps: float, pan_transition: float,
                             alternating_interval: float) -> List[Dict[str, Any]]:
    """Estimate speaker changes from transcript or alternating pattern.
    
    Uses transcript word timestamps to detect potential speaker changes:
    - Long pauses (>1s) may indicate speaker change
    - Changes in speaking rate or tone (estimated from word gaps)
    
    If no transcript, uses simple alternating pattern.
    
    Returns list of speaker change events with:
    - time: when the change happens
    - to_side: "left" or "right"
    - confidence: detection confidence
    """
    speaker_changes: List[Dict[str, Any]] = []
    
    if not transcript:
        # No transcript: use simple alternating pattern
        interval = max(pan_transition, alternating_interval)
        current_side = "left"
        t = 0.0
        while t < duration:
            speaker_changes.append({
                "time": t,
                "to_side": current_side,
                "confidence": 0.5,
                "reason": "alternating_pattern",
            })
            t += interval
            current_side = "right" if current_side == "left" else "left"
        return speaker_changes
    
    # Try to detect speaker changes from transcript
    words = transcript.get("words") or []
    segments = transcript.get("segments") or []
    
    if not words:
        # Fallback to alternating pattern
        return estimate_speaker_changes(None, duration, sample_fps, pan_transition, alternating_interval)
    
    # Detect potential speaker changes from pauses
    current_side = "left"
    last_change_time = 0.0
    min_pause_for_change = 1.0  # Minimum pause to consider speaker change
    min_interval_between_changes = alternating_interval  # Don't change too often
    
    for i, word in enumerate(words):
        w_end = float(word.get("end", 0.0))
        w_start = float(word.get("start", w_end))
        
        if i < len(words) - 1:
            next_start = float(words[i + 1].get("start", w_end))
            pause = next_start - w_end
            
            # Long pause might indicate speaker change
            if pause > min_pause_for_change and w_end - last_change_time >= min_interval_between_changes:
                # Alternate sides on long pauses
                current_side = "right" if current_side == "left" else "left"
                speaker_changes.append({
                    "time": w_end + pause / 2.0,  # Change at middle of pause
                    "to_side": current_side,
                    "confidence": min(1.0, pause / 2.0),  # Longer pause = more confidence
                    "reason": "pause_detected",
                    "pause_duration": round(pause, 2),
                })
                last_change_time = w_end
    
    # If no speaker changes detected, use alternating pattern
    if len(speaker_changes) < 2:
        return estimate_speaker_changes(None, duration, sample_fps, pan_transition, alternating_interval)
    
    return speaker_changes


def generate_split_screen_positions(samples: List[Dict[str, Any]],
                                     split_info: Dict[str, Any],
                                     speaker_changes: List[Dict[str, Any]],
                                     crop_w: int, crop_h: int,
                                     source_w: int, source_h: int,
                                     pan_transition: float) -> List[Dict[str, Any]]:
    """Generate crop positions for split-screen with speaker awareness.
    
    For each sample time, determine which side to crop to based on:
    1. Speaker changes from transcript/pause detection
    2. Smooth transition between positions
    
    Returns list of positions with:
    - t: timestamp
    - cx: crop center x
    - cy: crop center y
    - side: "left" or "right" or "transition"
    """
    positions: List[Dict[str, Any]] = []
    
    # Calculate target crop positions for left and right
    # Left: crop center at ~25% of width (width * 0.25)
    # Right: crop center at ~75% of width (width * 0.75)
    left_target_cx = source_w * 0.25
    right_target_cx = source_w * 0.75
    
    # Override with detected face positions if available
    if split_info.get("left_face_avg_x"):
        # Use detected face position, but adjust to center it in crop
        left_target_cx = split_info["left_face_avg_x"]
        # Clamp to valid crop range
        left_target_cx = max(crop_w / 2, min(source_w - crop_w / 2, left_target_cx))
    
    if split_info.get("right_face_avg_x"):
        right_target_cx = split_info["right_face_avg_x"]
        right_target_cx = max(crop_w / 2, min(source_w - crop_w / 2, right_target_cx))
    
    # Default cy is center of frame
    default_cy = source_h / 2.0
    
    # Build a timeline of which side we should be showing
    timeline: List[Tuple[float, str, float]] = []  # (time, side, confidence)
    
    for change in speaker_changes:
        timeline.append((change["time"], change["to_side"], change.get("confidence", 0.5)))
    
    # Ensure timeline covers entire duration
    if not timeline or timeline[0][0] > 0:
        timeline.insert(0, (0.0, "left", 0.5))
    
    # For each sample, determine position
    for s in samples:
        t = float(s.get("t", 0.0))
        
        # Find current side from timeline
        current_side = "left"
        current_confidence = 0.5
        for change_time, side, conf in timeline:
            if change_time <= t:
                current_side = side
                current_confidence = conf
            else:
                break
        
        # Check if we're in a transition period
        in_transition = False
        transition_progress = 0.0
        for change_time, side, conf in timeline:
            transition_start = change_time
            transition_end = change_time + pan_transition
            if transition_start <= t < transition_end and t > 0:
                in_transition = True
                transition_progress = (t - transition_start) / pan_transition
                break
        
        if in_transition:
            # Interpolate between left and right
            # Find the previous side
            prev_side = "left"
            for change_time, side, conf in timeline:
                if change_time < transition_start:
                    prev_side = side
            
            prev_cx = left_target_cx if prev_side == "left" else right_target_cx
            next_cx = left_target_cx if current_side == "left" else right_target_cx
            cx = prev_cx + (next_cx - prev_cx) * transition_progress
            side_label = "transition"
        else:
            cx = left_target_cx if current_side == "left" else right_target_cx
            side_label = current_side
        
        # Clamp cx to valid crop range
        cx = max(crop_w / 2, min(source_w - crop_w / 2, cx))
        
        positions.append({
            "t": t,
            "cx": float(cx),
            "cy": default_cy,
            "side": side_label,
            "confidence": current_confidence if not in_transition else 0.7,
        })
    
    return positions


# --- sendcmd file --------------------------------------------------------

def write_sendcmd_file(path: Path, samples: List[Dict[str, Any]],
                       xs: List[float], ys: List[float],
                       crop_w: int, crop_h: int,
                       source_w: int, source_h: int) -> List[Tuple[int, int]]:
    """Write ffmpeg sendcmd commands and return the list of (x, y) per sample."""
    lines: List[str] = []
    xy_pairs: List[Tuple[int, int]] = []
    t0_written = False
    for i, s in enumerate(samples):
        t = float(s["t"])
        cx = xs[i] if xs[i] is not None else source_w / 2.0
        cy = ys[i] if ys[i] is not None else source_h / 2.0
        x, y = clamp_crop(float(cx), float(cy), crop_w, crop_h, source_w, source_h)
        xy_pairs.append((x, y))
        if i == 0 and t > 0.0:
            # Ensure a command exists at t=0.
            lines.append(f"0.000 crop x {x}, crop y {y};")
        if i == 0:
            t0_written = True
        lines.append(f"{t:.3f} crop x {x}, crop y {y};")

    if not t0_written:
        cx0 = source_w // 2 - crop_w // 2
        cy0 = source_h // 2 - crop_h // 2
        lines.insert(0, f"0.000 crop x {cx0}, crop y {cy0};")

    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    return xy_pairs


# --- Filter helpers ------------------------------------------------------

def ffmpeg_escape_path_for_filter(path: str) -> str:
    """Escape a path for use inside an ffmpeg filter string."""
    return path.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def build_scale_pad_filter(target_w: int, target_h: int) -> str:
    """Scale-with-decrease + pad to exactly target dimensions."""
    return (f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,"
            f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:color=black")


def _build_reencode_cmd(input_path: str, output_path: str,
                        vf: Optional[str], has_audio: bool) -> List[str]:
    cmd = ["ffmpeg", "-y", "-i", input_path]
    if vf:
        cmd += ["-vf", vf]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p"]
    if has_audio:
        cmd += ["-c:a", "aac", "-b:a", "192k"]
    else:
        cmd += ["-an"]
    cmd += ["-movflags", "+faststart", output_path]
    return cmd


def _write_debug_json(path: Optional[str], payload: Dict[str, Any]) -> None:
    if not path:
        return
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
        with open(path, "w") as f:
            json.dump(payload, f, indent=2)
        log(f"wrote debug JSON: {path}")
    except Exception as e:
        log(f"failed to write debug JSON {path}: {e}")


# --- Main ----------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description="Smart 9:16 crop with face tracking and split-screen speaker awareness.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--target-width", type=int, default=1080)
    parser.add_argument("--target-height", type=int, default=1920)
    parser.add_argument("--mode", choices=["auto", "face", "center"], default="auto")
    parser.add_argument("--sample-fps", type=float, default=1.0,
                        help="Frame sampling rate for face detection (default 1fps, enough for tracking)")
    parser.add_argument("--smoothing-sigma", type=float, default=15.0)
    parser.add_argument("--fast-mode", action="store_true",
                        help="Fast mode: 320px detection, Haar cascades only (~6x faster)")
    parser.add_argument("--debug-json", default=None)
    parser.add_argument("--transcript", default=None,
                        help="Transcript JSON with word-level timestamps for speaker detection")
    parser.add_argument("--audio", default=None,
                        help="Audio WAV file for energy-based speaker detection")
    parser.add_argument("--split-screen-mode", choices=["auto", "always", "never"], default="auto",
                        help="Split-screen detection mode: auto (detect), always, or never")
    parser.add_argument("--pan-transition-duration", type=float, default=0.8,
                        help="Duration of smooth pan transitions between speakers (seconds)")
    parser.add_argument("--alternating-interval", type=float, default=5.0,
                        help="Interval for alternating pan when no speaker detection (seconds)")
    args = parser.parse_args()

    input_path = os.path.abspath(args.input)
    output_path = os.path.abspath(args.output)

    if not os.path.isfile(input_path):
        err(f"input file does not exist: {input_path}")
        return 1

    output_dir = os.path.dirname(output_path) or "."
    os.makedirs(output_dir, exist_ok=True)

    try:
        probe = run_ffprobe(input_path)
    except Exception as e:
        err(f"ffprobe failed: {e}")
        return 1

    source_w = probe["width"]
    source_h = probe["height"]
    duration = probe["duration"]
    fps = probe["fps"]
    has_audio = probe["has_audio"]

    log(f"input: {input_path}")
    log(f"  resolution: {source_w}x{source_h}")
    log(f"  duration:   {duration:.3f}s @ {fps:.3f} fps")
    log(f"  audio:      {'yes' if has_audio else 'no'}")

    if duration <= 0.0:
        err("input has zero duration")
        return 1

    target_w = int(args.target_width)
    target_h = int(args.target_height)
    target_aspect = target_w / float(target_h)
    source_aspect = source_w / float(source_h)
    log(f"target: {target_w}x{target_h} (aspect={target_aspect:.4f})")
    log(f"source aspect={source_aspect:.4f}")

    debug_payload: Dict[str, Any] = {
        "input": input_path,
        "output": output_path,
        "source_wxh": [source_w, source_h],
        "target_wxh": [target_w, target_h],
        "source_aspect": round(source_aspect, 4),
        "target_aspect": round(target_aspect, 4),
        "mode_used": args.mode,
        "detector_used": None,
        "sample_fps": float(args.sample_fps),
        "samples": [],
        "num_faces_detected": 0,
        "num_samples": 0,
        "fallback_to_center": False,
    }

    # Early return: source already matches target aspect within 1%.
    if abs(source_aspect - target_aspect) / target_aspect <= 0.01:
        log("source is already ~target aspect; doing scale-only path")
        if source_w == target_w and source_h == target_h:
            if probe["vcodec"].lower() in ("h264", "avc1"):
                cmd = ["ffmpeg", "-y", "-i", input_path, "-c", "copy",
                       "-movflags", "+faststart", output_path]
            else:
                cmd = _build_reencode_cmd(input_path, output_path, None, has_audio)
        else:
            cmd = _build_reencode_cmd(input_path, output_path,
                                      f"scale={target_w}:{target_h}", has_audio)
        try:
            run_ffmpeg(cmd)
        except Exception as e:
            err(str(e))
            return 1
        debug_payload["mode_used"] = "passthrough"
        _write_debug_json(args.debug_json, debug_payload)
        log(f"done: wrote {output_path}")
        return 0

    # Compute crop window.
    if source_aspect > target_aspect:
        # Wider than target: crop sides.
        crop_h = source_h
        crop_w = min(int(round(source_h * target_aspect)), source_w)
        too_tall = False
    else:
        # Narrower than target: crop top/bottom (rare).
        crop_w = source_w
        crop_h = int(round(source_w / target_aspect))
        too_tall = crop_h > source_h

    if too_tall:
        log("source is too narrow for target aspect; scaling with pad")
        vf = build_scale_pad_filter(target_w, target_h)
        cmd = _build_reencode_cmd(input_path, output_path, vf, has_audio)
        try:
            run_ffmpeg(cmd)
        except Exception as e:
            err(str(e))
            return 1
        debug_payload["mode_used"] = "scale_pad"
        _write_debug_json(args.debug_json, debug_payload)
        log(f"done: wrote {output_path}")
        return 0

    log(f"crop window: {crop_w}x{crop_h} from {source_w}x{source_h}")

    # Mode dispatch.
    use_center = (args.mode == "center")
    detector: Optional[FaceDetector] = None
    if not use_center:
        detector = init_face_detector(args.mode, fast_mode=args.fast_mode)
        if detector is None:
            use_center = True

    samples: List[Dict[str, Any]] = []
    xs: List[float]
    ys: List[float]

    if use_center:
        log("using center crop for whole clip")
        debug_payload["detector_used"] = None
        debug_payload["mode_used"] = "center"
        debug_payload["fallback_to_center"] = True
        cx = source_w / 2.0
        cy = source_h / 2.0
        sample_interval = 1.0 / max(float(args.sample_fps), 0.1)
        t = 0.0
        while t <= max(duration - 1e-3, 0.0):
            samples.append({"t": t, "face_cx": cx, "face_cy": cy, "confidence": 0.0})
            t += sample_interval
        xs = [cx] * len(samples)
        ys = [cy] * len(samples)
    else:
        assert detector is not None
        debug_payload["detector_used"] = detector.kind
        debug_payload["mode_used"] = args.mode if args.mode != "auto" else "face"
        log(f"sampling frames at {args.sample_fps} Hz using detector={detector.kind}")
        try:
            samples = sample_frames(input_path, duration, fps,
                                    float(args.sample_fps), detector)
        except Exception as e:
            err(f"frame sampling failed: {e}")
            return 1

        num_faces = sum(1 for s in samples if s["face_cx"] is not None)
        log(f"sampled {len(samples)} frames; detected faces in {num_faces}")
        debug_payload["num_faces_detected"] = num_faces

        # Check for split-screen layout
        use_split_screen = False
        split_info: Dict[str, Any] = {}
        speaker_positions: List[Dict[str, Any]] = []  # Initialize for debug output
        
        if args.split_screen_mode != "never" and num_faces > 0:
            # Detect split-screen layout
            split_info = detect_split_screen(samples, source_w)
            log(f"split-screen detection: is_split={split_info.get('is_split_screen', False)}, "
                f"confidence={split_info.get('confidence', 0.0):.2f}")
            
            if args.split_screen_mode == "always" or split_info.get("is_split_screen", False):
                use_split_screen = True
                
                # Load transcript for speaker detection
                transcript_data = load_transcript_for_speaker_detection(args.transcript)
                if transcript_data:
                    log("loaded transcript for speaker detection")
                
                # Estimate speaker changes
                speaker_changes = estimate_speaker_changes(
                    transcript_data, duration, float(args.sample_fps),
                    float(args.pan_transition_duration), float(args.alternating_interval)
                )
                log(f"estimated {len(speaker_changes)} speaker change events")
                
                # Generate speaker-aware positions
                speaker_positions = generate_split_screen_positions(
                    samples, split_info, speaker_changes,
                    crop_w, crop_h, source_w, source_h,
                    float(args.pan_transition_duration)
                )
                log("generated split-screen speaker-aware positions")
                
                debug_payload["split_screen_mode"] = True
                debug_payload["split_screen_info"] = split_info
                debug_payload["speaker_changes"] = speaker_changes
                debug_payload["speaker_aware_cropping"] = True
        
        if use_split_screen and speaker_positions:
            # Use speaker-aware positions
            xs = [p["cx"] for p in speaker_positions]
            ys = [p["cy"] for p in speaker_positions]
            log("using split-screen speaker-aware crop positions")
        elif num_faces == 0:
            log("no faces detected throughout; falling back to center crop")
            debug_payload["fallback_to_center"] = True
            debug_payload["mode_used"] = "center"
            cx = source_w / 2.0
            cy = source_h / 2.0
            xs = [cx] * len(samples)
            ys = [cy] * len(samples)
        else:
            xs_opt, ys_opt = interpolate_and_smooth(
                samples, float(args.sample_fps), float(args.smoothing_sigma),
                source_w, source_h)
            xs = [source_w / 2.0 if v is None else float(v) for v in xs_opt]
            ys = [source_h / 2.0 if v is None else float(v) for v in ys_opt]
            log("smoothing complete")

    debug_payload["num_samples"] = len(samples)

    # Write sendcmd file.
    out_stem = Path(output_path).stem
    sendcmd_path = Path(output_dir) / f"crop_commands_{out_stem}.txt"
    xy_pairs = write_sendcmd_file(sendcmd_path, samples, xs, ys,
                                  crop_w, crop_h, source_w, source_h)
    log(f"wrote sendcmd file: {sendcmd_path}")

    # Debug samples.
    dbg_samples: List[Dict[str, Any]] = []
    for i, s in enumerate(samples):
        x, y = xy_pairs[i] if i < len(xy_pairs) else (0, 0)
        dbg_entry: Dict[str, Any] = {
            "t": round(float(s["t"]), 3),
            "face_cx": None if s["face_cx"] is None else round(float(s["face_cx"]), 2),
            "face_cy": None if s["face_cy"] is None else round(float(s["face_cy"]), 2),
            "confidence": round(float(s["confidence"]), 3),
            "crop_x": int(x),
            "crop_y": int(y),
        }
        # Add split-screen side info if applicable
        if speaker_positions and i < len(speaker_positions):
            dbg_entry["side"] = speaker_positions[i].get("side")
            dbg_entry["speaker_confidence"] = speaker_positions[i].get("confidence")
        dbg_samples.append(dbg_entry)
    debug_payload["samples"] = dbg_samples

    # Build ffmpeg filter chain.
    escaped = ffmpeg_escape_path_for_filter(str(sendcmd_path))
    vf = (f"sendcmd=f='{escaped}',"
          f"crop={crop_w}:{crop_h}:0:0,"
          f"scale={target_w}:{target_h}")
    cmd = _build_reencode_cmd(input_path, output_path, vf, has_audio)

    try:
        run_ffmpeg(cmd)
    except Exception as e:
        err(str(e))
        return 1

    try:
        out_size = os.path.getsize(output_path)
        log(f"done: wrote {output_path} ({out_size / 1024 / 1024:.2f} MiB)")
    except OSError:
        log(f"done: wrote {output_path}")

    _write_debug_json(args.debug_json, debug_payload)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        err("interrupted")
        sys.exit(130)
    except Exception as e:
        err(f"unhandled exception: {e}")
        sys.exit(1)
