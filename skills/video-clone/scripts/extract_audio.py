#!/usr/bin/env python3
"""
Extract audio track from a video file via ffmpeg.

Outputs an AAC file and audio_result.json with metadata (codec, duration,
sample rate, channels).  If the video has no audio stream the script succeeds
with has_audio=false and no output file.
"""

import argparse
import json
import os
import subprocess
import sys


def _probe_audio(video_path):
    """Return audio stream info dict or None if no audio stream exists."""
    cmd = [
        "ffprobe", "-v", "quiet", "-select_streams", "a:0",
        "-show_entries", "stream=codec_name,duration,sample_rate,channels",
        "-of", "json", video_path,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        data = json.loads(result.stdout)
        streams = data.get("streams", [])
        return streams[0] if streams else None
    except (subprocess.TimeoutExpired, json.JSONDecodeError, IndexError):
        return None


def extract_audio(video_path, output_path, fmt="aac"):
    """Extract audio from *video_path* into *output_path*.

    Returns a dict suitable for writing as audio_result.json.
    """
    video_path = os.path.abspath(video_path)
    if not os.path.isfile(video_path):
        return {"has_audio": False, "error": f"Video not found: {video_path}"}

    probe = _probe_audio(video_path)
    if probe is None:
        print("[extract_audio] No audio stream detected.")
        return {
            "has_audio": False,
            "audio_path": None,
            "codec": None,
            "duration": None,
            "sample_rate": None,
            "channels": None,
        }

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

    # Build extraction command
    if fmt == "aac":
        codec_args = ["-c:a", "aac", "-b:a", "128k"]
    elif fmt == "copy":
        codec_args = ["-c:a", "copy"]
    else:
        codec_args = ["-c:a", fmt]

    cmd = [
        "ffmpeg", "-y", "-i", video_path,
        "-vn",  # no video
        *codec_args,
        "-map", "0:a:0",
        output_path,
    ]

    print(f"[extract_audio] Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        print(f"[extract_audio] ffmpeg stderr:\n{result.stderr}", file=sys.stderr)
        return {"has_audio": True, "error": f"ffmpeg failed: {result.stderr[-500:]}"}

    duration = probe.get("duration")
    if duration is not None:
        try:
            duration = float(duration)
        except (ValueError, TypeError):
            duration = None

    sample_rate = probe.get("sample_rate")
    if sample_rate is not None:
        try:
            sample_rate = int(sample_rate)
        except (ValueError, TypeError):
            sample_rate = None

    channels = probe.get("channels")
    if channels is not None:
        try:
            channels = int(channels)
        except (ValueError, TypeError):
            channels = None

    info = {
        "has_audio": True,
        "audio_path": os.path.abspath(output_path),
        "codec": probe.get("codec_name", fmt),
        "duration": duration,
        "sample_rate": sample_rate,
        "channels": channels,
    }
    print(f"[extract_audio] Done — {info['codec']} "
          f"{info['duration']:.1f}s {info['sample_rate']}Hz {info['channels']}ch")
    return info


def main():
    parser = argparse.ArgumentParser(description="Extract audio from video via ffmpeg")
    parser.add_argument("--video", required=True, help="Path to input video")
    parser.add_argument("--output", required=True, help="Output audio file path")
    parser.add_argument("--format", default="aac", choices=["aac", "copy", "mp3", "wav"],
                        help="Audio codec/format (default: aac)")
    args = parser.parse_args()

    result = extract_audio(args.video, args.output, fmt=args.format)

    # Write result JSON next to output
    result_path = os.path.join(os.path.dirname(os.path.abspath(args.output)), "audio_result.json")
    with open(result_path, "w") as f:
        json.dump(result, f, indent=2)
    print(f"[extract_audio] Result written to {result_path}")

    if result.get("error"):
        sys.exit(1)


if __name__ == "__main__":
    main()
