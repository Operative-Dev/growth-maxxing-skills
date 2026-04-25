#!/usr/bin/env python3
"""Orchestrate the multi-reel video-to-shorts pipeline.

Full pipeline for long videos (1-3 hours):
  1. Download source
  2. Detect chapters (YouTube chapters → audio silence → fixed segments)
  3. Build multiple highlight reels (one per chapter)
  4. Per-reel Tier-1 processing (scenes, transcription)
  5. Intelligent Kimi sampling (subset of reels for cost control)
  6. Global clip selection (merge and dedupe across all reels)
  7. Composition

Key flags:
  --chapter-method      youtube|audio|fixed|auto (default: auto)
  --max-reels           Maximum reels to build (default: 6)
  --kimi-reel-samples   Reels to send to Kimi (default: 3, max 6)
  --thorough            Analyze all reels with Kimi (costs more)
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent


def _run_step(name: str, cmd: list[str], log_dir: Path, required: bool = True) -> int:
    """Run a pipeline step, logging output."""
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"{name}.log"
    print(f"\n{'=' * 60}\n[multi_reel] STEP: {name}\n{'=' * 60}")
    print(f"[multi_reel] cmd: {' '.join(cmd[:10])}{'...' if len(cmd) > 10 else ''}")
    start = time.time()

    with open(log_path, "wb") as logf:
        logf.write(f"# {name}\n# cmd: {' '.join(cmd)}\n# start: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n".encode())
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        assert proc.stdout is not None
        for line in proc.stdout:
            sys.stdout.buffer.write(line)
            sys.stdout.flush()
            logf.write(line)
        rc = proc.wait()

    dt = time.time() - start
    print(f"[multi_reel] step {name} done rc={rc} elapsed={dt:.1f}s → log: {log_path}")

    if rc != 0 and required:
        raise SystemExit(f"[multi_reel] required step '{name}' failed (rc={rc}); see {log_path}")

    return rc


def _select_kimi_reels(manifest: dict, kimi_samples: int, strategy: str = "energy_variance") -> list[int]:
    """Select which reels to analyze with Kimi based on strategy.

    Strategies:
      - energy_variance: Pick reels with highest audio energy variance
      - first_n: Just take the first N reels
      - spread: Spread across chapters (every N-th chapter)

    Returns list of reel indices (1-based).
    """
    reels = manifest.get("reels") or []
    if not reels:
        return []

    if kimi_samples >= len(reels):
        return [r["index"] for r in reels]

    if strategy == "first_n":
        return [r["index"] for r in reels[:kimi_samples]]

    elif strategy == "spread":
        # Sample evenly across reels
        step = len(reels) / kimi_samples
        indices = []
        for i in range(kimi_samples):
            idx = int(i * step)
            indices.append(reels[idx]["index"])
        return indices

    elif strategy == "energy_variance":
        # Pick reels with highest audio energy variance (most dynamic content)
        # This reads peak_height_db from each reel's candidate_windows
        try:
            reel_variance: list[tuple[int, float]] = []
            for r in reels:
                cw_path = Path(r.get("candidate_windows_path", ""))
                if not cw_path.exists():
                    continue
                cw = json.loads(cw_path.read_text())
                windows = cw.get("windows") or []
                if not windows:
                    continue
                # Calculate variance from peak heights
                peaks = [float(w.get("peak_height_db", 0.0)) for w in windows]
                if len(peaks) >= 2:
                    import statistics
                    variance = statistics.variance(peaks)
                    reel_variance.append((r["index"], variance))
            # Sort by variance descending, take top kimi_samples
            reel_variance.sort(key=lambda x: x[1], reverse=True)
            selected_indices = [idx for idx, _ in reel_variance[:kimi_samples]]
            # If we got fewer than requested, pad with remaining reels
            if len(selected_indices) < kimi_samples:
                remaining = [r["index"] for r in reels if r["index"] not in selected_indices]
                selected_indices.extend(remaining[:kimi_samples - len(selected_indices)])
            return selected_indices[:kimi_samples]
        except Exception as e:
            print(f"[multi_reel] WARNING: energy_variance strategy failed: {e}, falling back to first_n", file=sys.stderr)
            return [r["index"] for r in reels[:kimi_samples]]

    else:
        return [r["index"] for r in reels[:kimi_samples]]


def main() -> int:
    ap = argparse.ArgumentParser(description="Multi-reel video-to-shorts pipeline.")
    ap.add_argument("--input", required=True, help="Video URL or local file path")
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--clips", type=int, default=3, help="Number of clips to produce")
    ap.add_argument("--duration", type=float, default=45.0, help="Target clip duration")
    ap.add_argument("--chapter-method", choices=["auto", "youtube", "audio", "fixed"],
                    default="auto", help="Chapter detection method")
    ap.add_argument("--max-reels", type=int, default=6, help="Maximum reels to build")
    ap.add_argument("--reel-duration", type=float, default=90.0, help="Reel duration target")
    ap.add_argument("--kimi-reel-samples", type=int, default=3,
                    help="Number of reels to analyze with Kimi (default: 3)")
    ap.add_argument("--thorough", action="store_true",
                    help="Analyze ALL reels with Kimi (higher cost)")
    ap.add_argument("--kimi-strategy", choices=["first_n", "spread", "energy_variance"],
                    default="first_n", help="Strategy for selecting Kimi reels")
    ap.add_argument("--style", default="karaoke_yellow")
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--max-download-duration", type=int, default=10800)
    ap.add_argument("--whisper-model", default="base")
    ap.add_argument("--whisper-lang", default=None)
    ap.add_argument("--whisper-device", default="cpu")
    ap.add_argument("--broll", action="store_true")
    ap.add_argument("--skip-kimi", action="store_true")
    ap.add_argument("--skip-llm", action="store_true")
    ap.add_argument("--brand-profile-json", default=None)
    args = ap.parse_args()

    brand_arg: list[str] = []
    if args.brand_profile_json:
        bp = Path(args.brand_profile_json)
        if bp.exists():
            brand_arg = ["--brand-profile-json", str(bp.resolve())]
            print(f"[multi_reel] brand-aware mode: {bp.name}")

    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    log_dir = out_dir / "logs"
    shorts_dir = out_dir / "shorts"
    shorts_dir.mkdir(parents=True, exist_ok=True)

    py = sys.executable
    t0 = time.time()

    # --- Step 1: Download ---
    _run_step(
        "01_download",
        [
            py, str(_SCRIPTS / "download_long.py"),
            "--input", args.input,
            "--output-dir", str(out_dir),
            "--max-duration", str(args.max_download_duration),
        ],
        log_dir,
    )
    source_path = out_dir / "source.mp4"
    source_meta_path = out_dir / "source_meta.json"

    # --- Step 2: Chapter Detection ---
    chapters_path = out_dir / "chapters.json"
    chapter_cmd = [
        py, str(_SCRIPTS / "detect_chapters.py"),
        "--video", str(source_path),
        "--output", str(chapters_path),
        "--method", args.chapter_method,
        "--max-chapters", str(args.max_reels),
    ]

    # Pass URL if available for YouTube chapter extraction
    if args.input.startswith("http"):
        chapter_cmd.extend(["--url", args.input])

    if source_meta_path.exists():
        chapter_cmd.extend(["--source-meta", str(source_meta_path)])

    _run_step("02_chapters", chapter_cmd, log_dir)

    # --- Step 3: Build Multi-Reel ---
    reels_manifest_path = out_dir / "reels_manifest.json"
    _run_step(
        "03_build_multi_reel",
        [
            py, str(_SCRIPTS / "build_multi_reel.py"),
            "--video", str(source_path),
            "--chapters", str(chapters_path),
            "--output-dir", str(out_dir),
            "--reel-duration", str(args.reel_duration),
            "--max-reels", str(args.max_reels),
        ],
        log_dir,
    )

    # Load manifest
    if not reels_manifest_path.exists():
        print("[multi_reel] ERROR: reels_manifest.json not created", file=sys.stderr)
        return 1

    manifest = json.loads(reels_manifest_path.read_text())
    reels = manifest.get("reels") or []
    if not reels:
        print("[multi_reel] ERROR: no reels produced", file=sys.stderr)
        return 1

    print(f"[multi_reel] manifest loaded: {len(reels)} reels")

    # --- Steps 4-5: Per-reel Tier-1 processing ---
    # Process each reel sequentially for scene detection and transcription
    for reel_info in reels:
        reel_idx = reel_info["index"]
        reel_path = Path(reel_info["reel_path"])
        reel_map_path = Path(reel_info["reel_map_path"])

        print(f"\n[multi_reel] === Processing reel {reel_idx} ===")

        # Scene boundaries
        scenes_path = out_dir / f"scenes_{reel_idx:02d}.json"
        _run_step(
            f"04_scenes_{reel_idx:02d}",
            [
                py, str(_SCRIPTS / "scene_boundaries.py"),
                "--video", str(reel_path),
                "--output", str(scenes_path),
            ],
            log_dir,
            required=False,
        )

        # Transcription
        transcript_path = out_dir / f"transcript_{reel_idx:02d}.json"
        _run_step(
            f"05_transcribe_{reel_idx:02d}",
            [
                py, str(_SCRIPTS / "transcribe_whisperx.py"),
                "--video", str(reel_path),
                "--output", str(transcript_path),
                "--model", args.whisper_model,
                "--device", args.whisper_device,
            ] + (["--language", args.whisper_lang] if args.whisper_lang else []),
            log_dir,
        )

    # --- Step 6: Intelligent Kimi Sampling ---
    kimi_reel_indices: list[int] = []
    if not args.skip_kimi:
        kimi_samples = len(reels) if args.thorough else args.kimi_reel_samples
        kimi_reel_indices = _select_kimi_reels(manifest, kimi_samples, args.kimi_strategy)
        print(f"[multi_reel] Kimi sampling: {kimi_reel_indices} (strategy={args.kimi_strategy})")

        for reel_idx in kimi_reel_indices:
            reel_info = next((r for r in reels if r["index"] == reel_idx), None)
            if not reel_info:
                continue

            reel_path = Path(reel_info["reel_path"])
            reel_map_path = Path(reel_info["reel_map_path"])

            kimi_path = out_dir / f"kimi_reel_{reel_idx:02d}.json"
            _run_step(
                f"06_kimi_{reel_idx:02d}",
                [
                    py, str(_SCRIPTS / "analyze_reel_kimi.py"),
                    "--reel", str(reel_path),
                    "--reel-map", str(reel_map_path),
                    "--output-dir", str(out_dir),
                ],
                log_dir,
                required=False,
            )

    # --- Step 7: LLM Scoring (for Kimi-sampled reels) ---
    llm_scores_by_reel: dict[int, Path] = {}
    if not args.skip_llm and kimi_reel_indices:
        for reel_idx in kimi_reel_indices:
            reel_info = next((r for r in reels if r["index"] == reel_idx), None)
            if not reel_info:
                continue

            transcript_path = out_dir / f"transcript_{reel_idx:02d}.json"
            candidates_path = Path(reel_info["candidate_windows_path"])
            reel_map_path = Path(reel_info["reel_map_path"])

            llm_path = out_dir / f"llm_scores_{reel_idx:02d}.json"
            _run_step(
                f"07_llm_{reel_idx:02d}",
                [
                    py, str(_SCRIPTS / "score_transcript_llm.py"),
                    "--transcript", str(transcript_path),
                    "--candidates", str(candidates_path),
                    "--output", str(llm_path),
                    "--reel-map", str(reel_map_path),
                ] + brand_arg,
                log_dir,
                required=False,
            )
            if llm_path.exists():
                llm_scores_by_reel[reel_idx] = llm_path

    # --- Step 8: Global Clip Selection ---
    # Use select_clips with --reels-manifest for multi-reel merging
    clips_path = out_dir / "clips.json"

    select_cmd = [
        py, str(_SCRIPTS / "select_clips.py"),
        "--reels-manifest", str(reels_manifest_path),
        "--output", str(clips_path),
        "--clips", str(args.clips),
        "--duration", str(args.duration),
    ]

    # Add all transcripts
    for reel_info in reels:
        select_cmd.extend(["--transcript", str(out_dir / f"transcript_{reel_info['index']:02d}.json")])

    # Add all scenes
    for reel_info in reels:
        scenes_path = out_dir / f"scenes_{reel_info['index']:02d}.json"
        if scenes_path.exists():
            select_cmd.extend(["--scenes", str(scenes_path)])

    # Add Kimi analyses
    for reel_idx in kimi_reel_indices:
        kimi_path = out_dir / f"kimi_reel_{reel_idx:02d}.json"
        if kimi_path.exists():
            select_cmd.extend(["--kimi-reel", str(kimi_path)])

    # Add LLM scores
    for reel_idx, llm_path in llm_scores_by_reel.items():
        select_cmd.extend(["--llm-scores", str(llm_path)])

    select_cmd += brand_arg

    _run_step("08_select_clips", select_cmd, log_dir)

    # --- Step 9: B-roll (optional) ---
    broll_manifest_path = out_dir / "broll_manifest.json"
    if args.broll:
        _run_step(
            "09_broll",
            [
                py, str(_SCRIPTS / "pexels_broll.py"),
                "--clips", str(clips_path),
                "--output-dir", str(out_dir),
            ] + brand_arg,
            log_dir,
            required=False,
        )

    # --- Step 10: Compose shorts ---
    clips_data = json.loads(clips_path.read_text())
    clips = clips_data.get("clips") or []

    broll_by_idx: dict[int, str] = {}
    if args.broll and broll_manifest_path.exists():
        try:
            bm = json.loads(broll_manifest_path.read_text())
            for e in bm.get("clips", []):
                if e.get("path") or e.get("absolute_path"):
                    broll_by_idx[int(e["index"])] = e.get("absolute_path") or str(out_dir / e["path"])
        except Exception:
            pass

    # Build source-time transcript for composition
    # Merge all reel transcripts with source timestamps
    source_transcript_path = out_dir / "transcript_source_time.json"
    try:
        merged_transcript: dict = {"words": [], "segments": []}
        for reel_info in reels:
            reel_idx = reel_info["index"]
            reel_map = json.loads(Path(reel_info["reel_map_path"]).read_text())
            transcript = json.loads(Path(out_dir / f"transcript_{reel_idx:02d}.json").read_text())

            segments = reel_map.get("segments") or []

            def reel_to_source(ts: float) -> float:
                for seg in segments:
                    rs = float(seg.get("reel_start", 0.0))
                    re_ = float(seg.get("reel_end", rs))
                    if rs <= ts <= re_ + 0.01:
                        return float(seg.get("source_start", 0.0)) + (ts - rs)
                return ts

            for w in transcript.get("words", []):
                w_copy = dict(w)
                w_copy["start"] = round(reel_to_source(float(w["start"])), 3)
                w_copy["end"] = round(reel_to_source(float(w["end"])), 3)
                merged_transcript["words"].append(w_copy)

            for s in transcript.get("segments", []):
                s_copy = dict(s)
                s_copy["start"] = round(reel_to_source(float(s["start"])), 3)
                s_copy["end"] = round(reel_to_source(float(s["end"])), 3)
                s_copy["words"] = [
                    {**w, "start": round(reel_to_source(float(w["start"])), 3),
                     "end": round(reel_to_source(float(w["end"])), 3)}
                    for w in s.get("words", [])
                ]
                merged_transcript["segments"].append(s_copy)

        # Sort by source time
        merged_transcript["words"].sort(key=lambda w: w["start"])
        merged_transcript["segments"].sort(key=lambda s: s["start"])

        source_transcript_path.write_text(json.dumps(merged_transcript, indent=2))
        print(f"[multi_reel] built merged source-time transcript: {source_transcript_path}")
    except Exception as e:
        print(f"[multi_reel] WARNING: could not build source transcript: {e}", file=sys.stderr)
        source_transcript_path = out_dir / "transcript_01.json"

    compose_work = out_dir / "compose_work"
    compose_work.mkdir(exist_ok=True)
    produced: list[str] = []

    for clip in clips:
        idx = clip.get("index", 1)
        final_path = shorts_dir / f"short_{idx:02d}.mp4"
        clip_json_file = compose_work / f"clip_{idx:02d}.json"
        clip_json_file.write_text(json.dumps(clip))

        compose_cmd = [
            py, str(_SCRIPTS / "compose_short.py"),
            "--source", str(source_path),
            "--transcript", str(source_transcript_path),
            "--clip-json-file", str(clip_json_file),
            "--output", str(final_path),
            "--work-dir", str(compose_work),
            "--style", args.style,
            "--width", str(args.width),
            "--height", str(args.height),
        ]
        if idx in broll_by_idx:
            compose_cmd += ["--broll", broll_by_idx[idx]]
        compose_cmd += brand_arg

        rc = _run_step(f"10_compose_{idx:02d}", compose_cmd, log_dir, required=False)
        if rc == 0 and final_path.exists():
            produced.append(str(final_path))

    # --- Step 11: Generate reports ---
    _run_step(
        "11_report",
        [
            py, str(_SCRIPTS / "generate_report.py"),
            "--clips", str(clips_path),
            "--output-dir", str(out_dir),
        ],
        log_dir,
        required=False,
    )

    total = time.time() - t0

    summary = {
        "input": args.input,
        "output_dir": str(out_dir),
        "shorts": produced,
        "clips_requested": args.clips,
        "clips_produced": len(produced),
        "total_elapsed_s": round(total, 1),
        "style": args.style,
        "multi_reel": True,
        "chapter_method": args.chapter_method,
        "num_reels": len(reels),
        "kimi_reel_indices": kimi_reel_indices,
        "thorough": args.thorough,
        "tier_config": {
            "kimi": not args.skip_kimi,
            "llm": not args.skip_llm,
            "broll": args.broll,
        },
        "reports": {
            "json": str(out_dir / "report.json") if (out_dir / "report.json").exists() else None,
            "markdown": str(out_dir / "report.md") if (out_dir / "report.md").exists() else None,
        },
    }
    (out_dir / "pipeline_summary.json").write_text(json.dumps(summary, indent=2))

    print("\n" + "=" * 60)
    print(f"[multi_reel] DONE in {total:.1f}s — produced {len(produced)}/{args.clips} shorts")
    print(f"[multi_reel] reels: {len(reels)}, kimi analyzed: {len(kimi_reel_indices)}")
    for p in produced:
        print(f"  ✓ {p}")
    print("=" * 60)

    return 0 if produced else 1


if __name__ == "__main__":
    sys.exit(main())