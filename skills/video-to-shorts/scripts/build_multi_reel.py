#!/usr/bin/env python3
"""Build multiple highlight reels from a long video based on chapters.

For each chapter/segment:
  1. Extract audio energy profile for that segment
  2. Build a 60-90s highlight reel from that segment
  3. Write reel_N.mp4 and reel_map_N.json

Outputs:
  - reel_01.mp4, reel_02.mp4, ... (one per chapter)
  - reel_map_01.json, reel_map_02.json, ... (timestamp maps)
  - reels_manifest.json (master index with metadata)

Memory safety: Builds reels SEQUENTIALLY, not parallel, to avoid RAM exhaustion.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

# Reuse utilities from highlight_reel_audio.py
_SCRIPTS = Path(__file__).resolve().parent


def log(msg: str) -> None:
    print(f"[build_multi_reel] {msg}", flush=True)


def get_video_duration(path: str) -> float:
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", path,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        return 0.0
    try:
        return float(res.stdout.strip())
    except ValueError:
        return 0.0


def extract_audio_segment(video: str, out_wav: str, start: float, duration: float) -> bool:
    """Extract audio segment to mono 16kHz WAV."""
    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{start:.3f}",
        "-i", video,
        "-t", f"{duration:.3f}",
        "-ac", "1", "-ar", "16000", "-vn",
        "-loglevel", "error",
        out_wav,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        log(f"WARNING: ffmpeg audio extraction failed: {res.stderr.strip()}")
        return False
    return True


def extract_segment_video(video: str, out_mp4: str, start: float, duration: float) -> bool:
    """Extract video segment (with audio) for processing."""
    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{start:.3f}",
        "-i", video,
        "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        "-loglevel", "error",
        out_mp4,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        log(f"WARNING: ffmpeg segment extraction failed: {res.stderr.strip()}")
        return False
    return True


def call_highlight_reel_audio(
    video_segment: str,
    output_dir: str,
    target_duration: float,
    segment_start_offset: float,  # offset to add to timestamps for source mapping
    source_video: str,
) -> dict | None:
    """Call highlight_reel_audio.py on a segment.

    Returns reel_map dict adjusted to source timestamps, or None on failure.
    """
    import importlib.util

    # Load highlight_reel_audio as module to reuse its functions
    hra_path = _SCRIPTS / "highlight_reel_audio.py"
    spec = importlib.util.spec_from_file_location("highlight_reel_audio", hra_path)
    if spec is None or spec.loader is None:
        log("ERROR: could not load highlight_reel_audio.py")
        return None

    hra = importlib.util.module_from_spec(spec)
    sys.modules["highlight_reel_audio"] = hra
    spec.loader.exec_module(hra)

    # Create temp output dir for this segment's reel
    segment_output = os.path.join(output_dir, "_segment_work")
    os.makedirs(segment_output, exist_ok=True)

    try:
        # Get segment duration
        segment_duration = get_video_duration(video_segment)

        # Handle short segments (< 120s) - use entire segment as reel
        if segment_duration < 120.0:
            log(f"WARNING: segment is short ({segment_duration:.1f}s), using entire segment as reel. Consider refining chapter detection for better energy-based selection.")
            # Even for short segments, try to find the peak moment for metadata
            audio_wav = os.path.join(segment_output, "audio_short.wav")
            peak_time_offset = 0.0
            peak_height = 0.0
            if extract_audio_segment(video_segment, audio_wav, 0, segment_duration):
                try:
                    loudness, num_frames = hra.compute_loudness(audio_wav)
                    if loudness is not None and len(loudness) > 0:
                        # Find the peak in the short segment
                        peak_idx = int(loudness.argmax())
                        FRAME_MS = 100
                        peak_time_offset = float(peak_idx) * (FRAME_MS / 1000.0)
                        peak_height = float(loudness[peak_idx])
                        log(f"short segment peak found at {peak_time_offset:.1f}s (height={peak_height:.1f} dB)")
                        os.unlink(audio_wav)
                except Exception as e:
                    log(f"WARNING: could not find peak in short segment: {e}")
                    try:
                        os.unlink(audio_wav)
                    except OSError:
                        pass
            reel_path = os.path.join(output_dir, "segment_reel.mp4")
            shutil.copyfile(video_segment, reel_path)

            # Build reel_map with source offsets
            reel_map = {
                "source_video": source_video,
                "source_duration": get_video_duration(source_video),
                "reel_video": reel_path,
                "reel_duration": round(segment_duration, 3),
                "target_duration": target_duration,
                "num_peaks_detected": 0,
                "num_peaks_selected": 1,
                "mask_mode": "none",
                "segments": [{
                    "reel_start": 0.0,
                    "reel_end": round(segment_duration, 3),
                    "source_start": round(segment_start_offset, 3),
                    "source_end": round(segment_start_offset + segment_duration, 3),
                    "peak_time": round(segment_start_offset + segment_duration / 2, 3),
                    "peak_height_db": 0.0,
                    "prominence": 0.0,
                    "rank_score": 0.0,
                }],
            }

            # Clean up segment work dir
            shutil.rmtree(segment_output, ignore_errors=True)
            return reel_map

        # For longer segments, call the full highlight_reel_audio pipeline
        # We need to modify the function to accept segment boundaries
        # For now, extract audio and run simplified peak detection

        audio_wav = os.path.join(segment_output, "audio.wav")
        if not extract_audio_segment(video_segment, audio_wav, 0, segment_duration):
            shutil.rmtree(segment_output, ignore_errors=True)
            return None

        # Compute loudness using hra's functions
        loudness, num_frames = hra.compute_loudness(audio_wav)

        # VAD mask
        vad_mask = hra.compute_vad_mask(audio_wav, num_frames, "speech")
        if vad_mask is not None:
            masked_signal = loudness.copy()
            masked_signal[~vad_mask] = -70.0
        else:
            masked_signal = loudness.copy()

        # Baseline de-bias
        baseline = hra.compute_baseline(masked_signal, chunk_frames=300)
        relative = masked_signal - baseline

        # EMA smooth
        smoothed = hra.ema_smooth(relative, alpha=0.2)

        # Peak detection
        FRAME_MS = 100
        frames_per_sec = 1000.0 / FRAME_MS
        min_dist_frames = int(5.0 * frames_per_sec)  # 5s min distance

        from scipy.signal import find_peaks
        peak_idx, peak_props = find_peaks(
            smoothed,
            height=3.0,
            distance=max(1, min_dist_frames),
            prominence=2.0,
        )

        log(f"segment peaks: {len(peak_idx)} detected")

        # Build candidate windows
        candidates = []
        for i, idx in enumerate(peak_idx):
            pt = float(idx) / frames_per_sec
            peak_db = float(peak_props["peak_heights"][i])
            prom = float(peak_props["prominences"][i])

            s = max(0.0, pt - 5.0)
            e = min(segment_duration, pt + 10.0)

            candidates.append({
                "start": round(s, 3),
                "end": round(e, 3),
                "peak_time": pt,
                "peak_height_db": peak_db,
                "prominence": prom,
            })

        if not candidates:
            # Fallback: use segment center
            mid = segment_duration / 2
            candidates = [{
                "start": 0.0,
                "end": segment_duration,
                "peak_time": mid,
                "peak_height_db": 0.0,
                "prominence": 0.0,
            }]

        # Intro/outro filter (relative to segment)
        intro_skip = min(30.0, segment_duration * 0.1)
        outro_skip = min(30.0, segment_duration * 0.1)
        candidates = [
            c for c in candidates
            if intro_skip <= c["peak_time"] <= (segment_duration - outro_skip)
        ]

        # Merge overlapping
        merged = hra.merge_candidates(candidates)

        # Rank and score
        for m in merged:
            m["rank_score"] = round(hra.rank_score(m), 3)

        # Sort and select until target duration
        merged_sorted = sorted(merged, key=lambda c: c["rank_score"], reverse=True)
        selected: list[dict] = []
        total = 0.0
        hard_cap = target_duration + 10.0
        for c in merged_sorted:
            dur = c["end"] - c["start"]
            if total + dur > hard_cap:
                continue
            selected.append(c)
            total += dur
            if total >= target_duration:
                break

        if not selected and merged_sorted:
            selected = [merged_sorted[0]]
            total = selected[0]["end"] - selected[0]["start"]

        if not selected:
            shutil.rmtree(segment_output, ignore_errors=True)
            return None

        # Sort by source time
        selected.sort(key=lambda c: c["start"])

        log(f"segment selected {len(selected)} clips, total {total:.1f}s")

        # Extract windows and concat
        work_parts_dir = tempfile.mkdtemp(prefix="reel_parts_", dir=segment_output)
        part_paths: list[str] = []
        successful_segments: list[dict] = []

        for i, seg in enumerate(selected):
            part_path = os.path.join(work_parts_dir, f"part_{i:03d}.mp4")
            seg_start = max(0.0, round(seg["start"], 3))
            seg_end = min(segment_duration, round(seg["end"], 3))
            seg_dur = round(seg_end - seg_start, 3)
            if seg_dur <= 0.1:
                continue

            ok = hra.extract_window(video_segment, seg_start, seg_dur, part_path)
            if ok and os.path.exists(part_path) and os.path.getsize(part_path) > 0:
                part_paths.append(part_path)
                successful_segments.append({**seg, "start": seg_start, "end": seg_end})
            else:
                log(f"skipping failed window {i}")

        if not part_paths:
            shutil.rmtree(work_parts_dir, ignore_errors=True)
            shutil.rmtree(segment_output, ignore_errors=True)
            return None

        reel_path = os.path.join(output_dir, "segment_reel.mp4")
        log(f"concatenating {len(part_paths)} parts -> {reel_path}")
        if not hra.concat_windows(part_paths, reel_path, work_parts_dir):
            shutil.rmtree(work_parts_dir, ignore_errors=True)
            shutil.rmtree(segment_output, ignore_errors=True)
            return None

        # Build reel_map with source offset adjustment
        reel_duration = get_video_duration(reel_path)
        segments_out = []
        reel_cursor = 0.0
        for seg in successful_segments:
            seg_dur = seg["end"] - seg["start"]
            segments_out.append({
                "reel_start": round(reel_cursor, 3),
                "reel_end": round(reel_cursor + seg_dur, 3),
                "source_start": round(segment_start_offset + seg["start"], 3),
                "source_end": round(segment_start_offset + seg["end"], 3),
                "peak_time": round(segment_start_offset + seg["peak_time"], 3),
                "peak_height_db": round(float(seg["peak_height_db"]), 3),
                "prominence": round(float(seg["prominence"]), 3),
                "rank_score": round(float(seg.get("rank_score", 0.0)), 3),
            })
            reel_cursor += seg_dur

        reel_map = {
            "source_video": source_video,
            "source_duration": get_video_duration(source_video),
            "reel_video": reel_path,
            "reel_duration": round(reel_duration, 3),
            "target_duration": target_duration,
            "num_peaks_detected": len(peak_idx),
            "num_peaks_selected": len(segments_out),
            "mask_mode": "speech",
            "segments": segments_out,
            "chapter_offset": round(segment_start_offset, 3),
        }

        # Cleanup
        shutil.rmtree(work_parts_dir, ignore_errors=True)
        shutil.rmtree(segment_output, ignore_errors=True)

        return reel_map

    except Exception as e:
        log(f"ERROR: highlight reel generation failed: {e}")
        shutil.rmtree(segment_output, ignore_errors=True)
        return None


def build_multi_reel(
    video: str,
    chapters: list[dict],
    output_dir: str,
    reel_duration: float = 90.0,
    max_reels: int = 6,
) -> dict:
    """Build multiple highlight reels from chapters.

    Args:
        video: Source video path.
        chapters: List of chapter dicts from detect_chapters.py.
        output_dir: Directory to write outputs.
        reel_duration: Target duration per reel (default 90s).
        max_reels: Maximum reels to produce.

    Returns:
        reels_manifest dict with metadata.
    """
    os.makedirs(output_dir, exist_ok=True)

    source_duration = get_video_duration(video)
    reels: list[dict] = []

    # Limit chapters to max_reels
    chapters_to_process = chapters[:max_reels]

    log(f"processing {len(chapters_to_process)} chapters sequentially")
    log(f"source video: {video} ({source_duration:.1f}s)")
    log(f"target reel duration: {reel_duration}s")

    for i, chapter in enumerate(chapters_to_process):
        reel_idx = i + 1
        log(f"\n=== Chapter {reel_idx}: {chapter['title']} [{chapter['start']:.1f}-{chapter['end']:.1f}] ===")

        chapter_duration = chapter["end"] - chapter["start"]

        # Skip very short chapters (< 30s)
        if chapter_duration < 30.0:
            log(f"skipping short chapter ({chapter_duration:.1f}s)")
            continue

        # Create reel-specific output dir
        reel_output_dir = os.path.join(output_dir, f"reel_{reel_idx:02d}")
        os.makedirs(reel_output_dir, exist_ok=True)

        # Extract chapter segment for processing
        segment_path = os.path.join(reel_output_dir, "chapter_segment.mp4")
        if not extract_segment_video(video, segment_path, chapter["start"], chapter_duration):
            log(f"WARNING: could not extract chapter segment, skipping")
            shutil.rmtree(reel_output_dir, ignore_errors=True)
            continue

        # Build highlight reel for this segment
        # Target reel duration is proportional to chapter size, but capped
        target_for_chapter = min(reel_duration, chapter_duration * 0.75)

        reel_map = call_highlight_reel_audio(
            video_segment=segment_path,
            output_dir=reel_output_dir,
            target_duration=target_for_chapter,
            segment_start_offset=chapter["start"],
            source_video=video,
        )

        if reel_map is None:
            log(f"WARNING: reel generation failed for chapter {reel_idx}")
            shutil.rmtree(reel_output_dir, ignore_errors=True)
            continue

        # Rename reel to standard location
        reel_path = os.path.join(output_dir, f"reel_{reel_idx:02d}.mp4")
        segment_reel = reel_map["reel_video"]
        if os.path.exists(segment_reel):
            shutil.move(segment_reel, reel_path)
            reel_map["reel_video"] = reel_path

        # Write reel_map
        reel_map_path = os.path.join(output_dir, f"reel_map_{reel_idx:02d}.json")
        Path(reel_map_path).write_text(json.dumps(reel_map, indent=2))

        # Write candidate_windows for this reel
        candidates_path = os.path.join(output_dir, f"candidate_windows_{reel_idx:02d}.json")
        candidates = {
            "reel_index": reel_idx,
            "chapter": chapter,
            "windows": [
                {
                    "start": seg["reel_start"],
                    "end": seg["reel_end"],
                    "peak_time": seg["peak_time"] - chapter["start"],  # reel-relative peak
                    "peak_height_db": seg["peak_height_db"],
                    "prominence": seg["prominence"],
                    "rank_score": seg["rank_score"],
                    "source_start": seg["source_start"],
                    "source_end": seg["source_end"],
                }
                for seg in reel_map["segments"]
            ],
        }
        Path(candidates_path).write_text(json.dumps(candidates, indent=2))

        # Record in manifest
        reels.append({
            "index": reel_idx,
            "chapter": chapter,
            "reel_path": reel_path,
            "reel_map_path": reel_map_path,
            "candidate_windows_path": candidates_path,
            "reel_duration": reel_map["reel_duration"],
            "source_coverage": {
                "start": chapter["start"],
                "end": chapter["end"],
            },
            "num_segments": reel_map["num_peaks_selected"],
        })

        # Clean up chapter segment (memory safety)
        try:
            os.unlink(segment_path)
        except OSError:
            pass

        # Also clean up reel output dir if empty
        try:
            shutil.rmtree(reel_output_dir, ignore_errors=True)
        except OSError:
            pass

        log(f"reel_{reel_idx:02d} complete: {reel_map['reel_duration']:.1f}s, {reel_map['num_peaks_selected']} segments")

    # Build manifest
    manifest = {
        "source_video": video,
        "source_duration": round(source_duration, 3),
        "reel_duration_target": reel_duration,
        "max_reels": max_reels,
        "reels": reels,
        "num_reels": len(reels),
        "total_reel_duration": sum(r["reel_duration"] for r in reels),
    }

    manifest_path = os.path.join(output_dir, "reels_manifest.json")
    Path(manifest_path).write_text(json.dumps(manifest, indent=2))

    log(f"\n=== MULTI-REEL COMPLETE ===")
    log(f"produced {len(reels)} reels from {len(chapters_to_process)} chapters")
    log(f"total reel duration: {manifest['total_reel_duration']:.1f}s")
    log(f"wrote {manifest_path}")

    return manifest


def main() -> int:
    ap = argparse.ArgumentParser(description="Build multiple highlight reels from chapters.")
    ap.add_argument("--video", required=True, help="Source video path")
    ap.add_argument("--chapters", required=True, help="Path to chapters.json")
    ap.add_argument("--output-dir", required=True, help="Directory for outputs")
    ap.add_argument("--reel-duration", type=float, default=90.0,
                    help="Target reel duration (default: 90s)")
    ap.add_argument("--max-reels", type=int, default=6,
                    help="Maximum reels to produce (default: 6)")
    args = ap.parse_args()

    if not os.path.exists(args.video):
        log(f"ERROR: video not found: {args.video}")
        return 1

    if not os.path.exists(args.chapters):
        log(f"ERROR: chapters file not found: {args.chapters}")
        return 1

    chapters_data = json.loads(Path(args.chapters).read_text())
    chapters = chapters_data.get("chapters") or []

    if not chapters:
        log("ERROR: no chapters in chapters.json")
        return 1

    try:
        manifest = build_multi_reel(
            video=args.video,
            chapters=chapters,
            output_dir=args.output_dir,
            reel_duration=args.reel_duration,
            max_reels=args.max_reels,
        )
    except Exception as e:
        log(f"ERROR: multi-reel build failed: {e}")
        return 1

    return 0 if manifest["num_reels"] > 0 else 1


if __name__ == "__main__":
    sys.exit(main())