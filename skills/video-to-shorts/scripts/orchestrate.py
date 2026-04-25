#!/usr/bin/env python3
"""Orchestrate the full video-to-shorts pipeline.

Runs all 9 steps sequentially. Each step is a subprocess call to the
matching script in this directory (so they remain independently testable
and swappable). Logs per-step stdout/stderr to <output_dir>/logs/.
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
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"{name}.log"
    print(f"\n{'=' * 60}\n[orchestrate] STEP: {name}\n{'=' * 60}")
    print(f"[orchestrate] cmd: {' '.join(cmd[:10])}{'...' if len(cmd) > 10 else ''}")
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
    print(f"[orchestrate] step {name} done rc={rc} elapsed={dt:.1f}s → log: {log_path}")
    if rc != 0 and required:
        raise SystemExit(f"[orchestrate] required step '{name}' failed (rc={rc}); see {log_path}")
    return rc


def main() -> int:
    ap = argparse.ArgumentParser(description="Full video-to-shorts pipeline.")
    ap.add_argument("--input", required=True, help="Video URL or local file path")
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--clips", type=int, default=3,
                    help="Number of clips (default: 3, overridden by --auto-clips)")
    ap.add_argument("--auto-clips", action="store_true",
                    help="Let Kimi decide the optimal number of clips")
    ap.add_argument("--duration", type=float, default=45.0, help="Target clip duration (15-90)")
    ap.add_argument("--reel-duration", type=float, default=300.0,
                    help="Highlight reel length for transcript coverage (default: 300s = 5 min)")
    ap.add_argument("--multi-reel", action="store_true",
                    help="Enable multi-reel pipeline for long videos (> 1 hour)")
    ap.add_argument("--chapter-method", choices=["auto", "youtube", "audio", "fixed"],
                    default="auto", help="Chapter detection method (default: auto)")
    ap.add_argument("--max-reels", type=int, default=6,
                    help="Maximum reels to build in multi-reel mode (default: 6)")
    ap.add_argument("--kimi-reel-samples", type=int, default=3,
                    help="Reels to analyze with Kimi in multi-reel mode (default: 3)")
    ap.add_argument("--thorough", action="store_true",
                    help="Analyze all reels with Kimi (higher cost)")
    ap.add_argument("--style", default="karaoke_yellow")
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--max-download-duration", type=int, default=10800,
                    help="Max download duration in seconds (default: 10800 = 3 hours, 0 = unlimited)")
    ap.add_argument("--whisper-model", default="base")
    ap.add_argument("--whisper-lang", default=None)
    ap.add_argument("--whisper-device", default="cpu")
    ap.add_argument("--broll", action="store_true", help="Enable Pexels B-roll step")
    ap.add_argument("--skip-kimi", action="store_true")
    ap.add_argument("--skip-llm", action="store_true")
    ap.add_argument(
        "--brand-profile-json",
        default=None,
        help=(
            "Path to a brand profile JSON. Threaded into "
            "score_transcript_llm, select_clips, compose_short, and pexels_broll."
        ),
    )
    args = ap.parse_args()

    # If --multi-reel is set, delegate to orchestrate_multi_reel.py
    if args.multi_reel:
        print("[orchestrate] multi-reel mode enabled, delegating to orchestrate_multi_reel.py")
        multi_reel_cmd = [
            sys.executable, str(_SCRIPTS / "orchestrate_multi_reel.py"),
            "--input", args.input,
            "--output-dir", args.output_dir,
            "--clips", str(args.clips),
            "--duration", str(args.duration),
            "--reel-duration", str(args.reel_duration),
            "--chapter-method", args.chapter_method,
            "--max-reels", str(args.max_reels),
            "--kimi-reel-samples", str(args.kimi_reel_samples),
            "--style", args.style,
            "--width", str(args.width),
            "--height", str(args.height),
            "--max-download-duration", str(args.max_download_duration),
            "--whisper-model", args.whisper_model,
            "--whisper-device", args.whisper_device,
        ]
        if args.thorough:
            multi_reel_cmd.append("--thorough")
        if args.auto_clips:
            multi_reel_cmd.append("--auto-clips")
        if args.broll:
            multi_reel_cmd.append("--broll")
        if args.skip_kimi:
            multi_reel_cmd.append("--skip-kimi")
        if args.skip_llm:
            multi_reel_cmd.append("--skip-llm")
        if args.whisper_lang:
            multi_reel_cmd.extend(["--whisper-lang", args.whisper_lang])
        if args.brand_profile_json:
            multi_reel_cmd.extend(["--brand-profile-json", args.brand_profile_json])
        
        # Run multi-reel orchestrator
        log_dir = Path(args.output_dir) / "logs"
        return _run_step("multi_reel", multi_reel_cmd, log_dir)

    brand_arg: list[str] = []
    if args.brand_profile_json:
        bp = Path(args.brand_profile_json)
        if bp.exists():
            brand_arg = ["--brand-profile-json", str(bp.resolve())]
            print(f"[orchestrate] brand-aware mode: {bp.name}")
        else:
            print(f"[orchestrate] brand profile not found: {bp}", file=sys.stderr)

    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    log_dir = out_dir / "logs"
    shorts_dir = out_dir / "shorts"
    shorts_dir.mkdir(parents=True, exist_ok=True)

    py = sys.executable
    t0 = time.time()

    # Step 1: Download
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

    # Step 2: Build highlight reel (audio energy)
    _run_step(
        "02_highlight_reel",
        [
            py, str(_SCRIPTS / "highlight_reel_audio.py"),
            "--video", str(source_path),
            "--output-dir", str(out_dir),
            "--target-duration", str(args.reel_duration),
        ],
        log_dir,
    )
    reel_path = out_dir / "highlight_reel.mp4"
    reel_map = out_dir / "reel_map.json"
    candidate_windows = out_dir / "candidate_windows.json"

    # Step 3: Scene boundaries on the reel
    scenes_path = out_dir / "scenes.json"
    _run_step(
        "03_scenes",
        [
            py, str(_SCRIPTS / "scene_boundaries.py"),
            "--video", str(reel_path),
            "--output", str(scenes_path),
        ],
        log_dir,
        required=False,
    )

    # Step 4: Transcribe reel with WhisperX
    transcript_path = out_dir / "transcript.json"
    _run_step(
        "04_transcribe",
        [
            py, str(_SCRIPTS / "transcribe_whisperx.py"),
            "--video", str(reel_path),
            "--output", str(transcript_path),
            "--model", args.whisper_model,
            "--device", args.whisper_device,
        ] + (["--language", args.whisper_lang] if args.whisper_lang else []),
        log_dir,
    )

    # Step 5: Kimi reel analysis (optional)
    kimi_path = out_dir / "kimi_reel.json"
    if not args.skip_kimi:
        rc = _run_step(
            "05_kimi_reel",
            [
                py, str(_SCRIPTS / "analyze_reel_kimi.py"),
                "--reel", str(reel_path),
                "--reel-map", str(reel_map),
                "--output-dir", str(out_dir),
            ],
            log_dir,
            required=False,
        )
        if rc != 0:
            print("[orchestrate] kimi step failed; continuing without it")
            kimi_path = None  # type: ignore
    else:
        print("[orchestrate] --skip-kimi set, skipping tier-2")
        kimi_path = None  # type: ignore

    # Remap transcript from reel-time to source-time BEFORE scoring/selection.
    # The candidate windows are in source-time; transcript.json has reel-time
    # timestamps. Build a source-time version so scoring can match windows.
    source_transcript_path = out_dir / "transcript_source_time.json"
    try:
        t = json.loads(transcript_path.read_text())
        rm = json.loads(reel_map.read_text())
        segments = rm.get("segments") or []

        def reel_to_source(ts: float) -> float:
            for seg in segments:
                rs = float(seg.get("reel_start", 0.0))
                re_ = float(seg.get("reel_end", rs))
                if rs <= ts <= re_ + 0.01:
                    return float(seg.get("source_start", 0.0)) + (ts - rs)
            return ts

        for w in t.get("words", []):
            w["start"] = round(reel_to_source(float(w["start"])), 3)
            w["end"] = round(reel_to_source(float(w["end"])), 3)
        for s in t.get("segments", []):
            s["start"] = round(reel_to_source(float(s["start"])), 3)
            s["end"] = round(reel_to_source(float(s["end"])), 3)
            for w in s.get("words", []):
                w["start"] = round(reel_to_source(float(w["start"])), 3)
                w["end"] = round(reel_to_source(float(w["end"])), 3)
        source_transcript_path.write_text(json.dumps(t, indent=2))
        print(f"[orchestrate] remapped transcript to source time: {source_transcript_path}")
    except Exception as e:
        print(f"[orchestrate] could not remap transcript to source time: {e}", file=sys.stderr)
        source_transcript_path = transcript_path  # degraded fallback

    # Step 6: LLM rubric scoring (optional)
    # Use reel-time transcript since we convert candidate windows to reel time.
    llm_path = out_dir / "llm_scores.json"
    if not args.skip_llm:
        rc = _run_step(
            "06_llm_scores",
            [
                py, str(_SCRIPTS / "score_transcript_llm.py"),
                "--transcript", str(transcript_path),
                "--candidates", str(candidate_windows),
                "--output", str(llm_path),
                "--reel-map", str(reel_map),
            ] + brand_arg,
            log_dir,
            required=False,
        )
        if rc != 0:
            llm_path = None  # type: ignore
    else:
        print("[orchestrate] --skip-llm set, skipping tier-3")
        llm_path = None  # type: ignore

    # Step 7: Select top-N clips
    clips_path = out_dir / "clips.json"
    select_cmd = [
        py, str(_SCRIPTS / "select_clips.py"),
        "--candidates", str(candidate_windows),
        "--reel-map", str(reel_map),
        "--output", str(clips_path),
        "--clips", str(args.clips),
        "--duration", str(args.duration),
        "--transcript", str(source_transcript_path),
    ]
    if scenes_path.exists():
        select_cmd += ["--scenes", str(scenes_path)]
    if kimi_path and Path(kimi_path).exists():
        select_cmd += ["--kimi-reel", str(kimi_path)]
    if llm_path and Path(llm_path).exists():
        select_cmd += ["--llm-scores", str(llm_path)]
    if args.auto_clips:
        select_cmd.append("--auto-clips")
    select_cmd += brand_arg
    _run_step("07_select_clips", select_cmd, log_dir)

    # Step 8: B-roll (optional)
    broll_manifest_path = out_dir / "broll_manifest.json"
    if args.broll:
        _run_step(
            "08_broll",
            [
                py, str(_SCRIPTS / "pexels_broll.py"),
                "--clips", str(clips_path),
                "--output-dir", str(out_dir),
            ] + brand_arg,
            log_dir,
            required=False,
        )

    # Step 9: Compose each short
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
        rc = _run_step(f"09_compose_short_{idx:02d}", compose_cmd, log_dir, required=False)
        if rc == 0 and final_path.exists():
            produced.append(str(final_path))

    # Step 10: Generate metadata reports
    _run_step(
        "10_generate_report",
        [
            py, str(_SCRIPTS / "generate_report.py"),
            "--clips", str(clips_path),
            "--llm-scores", str(llm_path) if llm_path and Path(llm_path).exists() else "",
            "--kimi-reel", str(kimi_path) if kimi_path and Path(kimi_path).exists() else "",
            "--output-dir", str(out_dir),
        ],
        log_dir,
        required=False,  # Best-effort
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
        "tier_config": {
            "kimi": not args.skip_kimi,
            "llm": not args.skip_llm,
            "broll": args.broll,
        },
        "reports": {
            "json": str(out_dir / "report.json") if (out_dir / "report.json").exists() else None,
            "markdown": str(out_dir / "report.md") if (out_dir / "report.md").exists() else None,
        },
        "auto_clips": args.auto_clips,
    }
    (out_dir / "pipeline_summary.json").write_text(json.dumps(summary, indent=2))

    print("\n" + "=" * 60)
    print(f"[orchestrate] DONE in {total:.1f}s — produced {len(produced)}/{args.clips} shorts")
    for p in produced:
        print(f"  ✓ {p}")
    print("=" * 60)
    return 0 if produced else 1


if __name__ == "__main__":
    sys.exit(main())
