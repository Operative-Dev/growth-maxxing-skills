#!/usr/bin/env python3
"""Download a long video (up to 3 hours by default) for the video-to-shorts pipeline.

Download strategy (tries in order):
  1. yt-dlp with --impersonate Chrome (uses curl_cffi to bypass bot detection)
  2. yt-dlp without impersonation (plain download)
  3. Full download_video() chain from video-clone skill (browser-use, firecrawl)

The impersonation approach is PRIMARY because the VPS has curl_cffi installed
and --impersonate Chrome bypasses YouTube's bot detection entirely, making
browser-use cookie extraction unnecessary in most cases.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

# Reuse the video-clone downloader as a fallback.
_SKILLS_ROOT = Path.home() / ".claude" / "skills"
sys.path.insert(0, str(_SKILLS_ROOT / "video-clone" / "scripts"))

# Also need get_video_info from video-gen
_VIDEO_GEN_SCRIPTS = _SKILLS_ROOT / "video-gen" / "scripts"
sys.path.insert(0, str(_VIDEO_GEN_SCRIPTS))

try:
    from download_video import download_video  # type: ignore
except ImportError as e:
    # Not fatal — we have our own yt-dlp logic; download_video is just a fallback.
    download_video = None  # type: ignore
    print(f"[download_long] WARNING: could not import download_video: {e}", file=sys.stderr)

try:
    from utils import get_video_info  # type: ignore
except ImportError:
    get_video_info = None  # type: ignore


# ---------------------------------------------------------------------------
# yt-dlp download with impersonation as primary approach
# ---------------------------------------------------------------------------

def _ytdlp_download(url: str, output_dir: str, max_duration: int,
                    impersonate: bool = True) -> tuple[str, dict]:
    """Download via yt-dlp. Returns (video_path, info_dict) or raises.

    Args:
        url: Video URL.
        output_dir: Directory to write files to.
        max_duration: Max video duration in seconds.
        impersonate: If True, add --impersonate Chrome (requires curl_cffi).
    """
    output_template = os.path.join(output_dir, "reference.%(ext)s")
    cmd = [
        "yt-dlp",
        "-f", "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
        "--merge-output-format", "mp4",
        "--write-info-json",
        "--no-playlist",
        "--max-filesize", "500m",
        "-o", output_template,
    ]

    if impersonate:
        cmd.extend(["--impersonate", "Chrome"])

    # YouTube auth: cookies file + remote JS challenge solver + PO tokens
    cookies_path = os.environ.get("YTDLP_COOKIES", "/opt/video-api/cookies.txt")
    if os.path.isfile(cookies_path):
        cmd.extend(["--cookies", cookies_path])
    if "youtube.com" in url or "youtu.be" in url:
        cmd.extend(["--remote-components", "ejs:github"])

    # TikTok: use ScrapeCreators API instead of yt-dlp (bypasses IP blocking)
    if "tiktok.com" in url.lower():
        scrape_key = os.environ.get("SCRAPECREATORS_API_KEY", "").strip()
        if scrape_key:
            script_path = "/opt/video-api/scripts/download_tiktok_scrapecreators.py"
            if os.path.exists(script_path):
                print(f"[download_long] Downloading TikTok via ScrapeCreators API")
                output_path = os.path.join(output_dir, "reference.mp4")
                result = subprocess.run(
                    [sys.executable or "python3", script_path, url, output_path],
                    capture_output=True, text=True, timeout=300
                )
                if result.returncode == 0 and os.path.isfile(output_path) and os.path.getsize(output_path) > 1000:
                    print(f"[download_long] ScrapeCreators download succeeded: {output_path}")
                    return output_path, {}
                else:
                    print(f"[download_long] ScrapeCreators download failed, falling back to yt-dlp: {result.stderr[-500:]}", file=sys.stderr)
            else:
                print(f"[download_long] ScrapeCreators script not found, falling back to yt-dlp", file=sys.stderr)
        else:
            print("[download_long] SCRAPECREATORS_API_KEY not set, falling back to yt-dlp for TikTok", file=sys.stderr)

    if max_duration and max_duration > 0:
        cmd.extend(["--match-filter", f"duration<={max_duration}"])

    cmd.append(url)

    label = "yt-dlp+impersonate" if impersonate else "yt-dlp"
    print(f"[download_long] {label}: {' '.join(cmd)}")

    # Use a generous timeout — long videos can take a while to download.
    # 600s = 10 minutes, which should handle most 30-min videos.
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)

    if result.returncode != 0:
        raise RuntimeError(
            f"{label} failed (rc={result.returncode}):\n{result.stderr[-1500:]}"
        )

    # Find the downloaded video file - MUST have video stream
    video_path = os.path.join(output_dir, "reference.mp4")
    if not os.path.isfile(video_path) or not _has_video_stream(video_path):
        candidates = []
        for f in os.listdir(output_dir):
            if f.startswith("reference.") and f.endswith((".mp4", ".mkv", ".webm")):
                candidate_path = os.path.join(output_dir, f)
                if _has_video_stream(candidate_path):
                    candidates.append(candidate_path)
        
        if candidates:
            mp4_candidates = [c for c in candidates if c.endswith('.mp4')]
            if mp4_candidates:
                video_path = mp4_candidates[0]
            else:
                video_path = max(candidates, key=lambda p: os.path.getsize(p))
        else:
            video_path = None

    if not video_path:
        raise RuntimeError(f"{label} completed but no valid video file found (no video stream)")

    # Validate the downloaded file is a proper video
    validation = _validate_video_file(video_path)
    if not validation["valid"]:
        error_details = []
        if not validation["has_video"]:
            error_details.append("no video stream")
        if not validation["has_audio"]:
            error_details.append("no audio stream")
        if validation["width"] == 0 or validation["height"] == 0:
            error_details.append("invalid dimensions")
        raise RuntimeError(
            f"{label} downloaded file is not a valid video: {', '.join(error_details)}. "
            f"Path: {video_path}"
        )

    print(f"[download_long] Validated video: {validation['width']}x{validation['height']}, "
          f"duration={validation['duration']:.1f}s, has_audio={validation['has_audio']}")

    # Parse info JSON
    info: dict = {}
    info_json_path = os.path.join(output_dir, "reference.info.json")
    if os.path.isfile(info_json_path):
        with open(info_json_path) as f:
            raw = json.load(f)
        info = {
            "title": raw.get("title", ""),
            "description": raw.get("description", ""),
            "author": raw.get("uploader", raw.get("channel", "")),
            "hashtags": raw.get("tags", []),
            "platform_id": raw.get("id", ""),
            "webpage_url": raw.get("webpage_url", url),
        }

    return video_path, info


def _has_audio_stream(video_path: str) -> bool:
    """Check if video file has an audio stream."""
    cmd = [
        "ffprobe", "-v", "quiet", "-select_streams", "a",
        "-show_entries", "stream=codec_type",
        "-of", "csv=p=0", video_path,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        return "audio" in result.stdout
    except (subprocess.TimeoutExpired, Exception):
        return False


def _has_video_stream(video_path: str) -> bool:
    """Check if video file has a video stream."""
    cmd = [
        "ffprobe", "-v", "quiet", "-select_streams", "v",
        "-show_entries", "stream=codec_type",
        "-of", "csv=p=0", video_path,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        return "video" in result.stdout
    except (subprocess.TimeoutExpired, Exception):
        return False


def _validate_video_file(video_path: str) -> dict:
    """Validate that a file is a proper video with both video and audio streams."""
    result = {
        "has_video": False,
        "has_audio": False,
        "width": 0,
        "height": 0,
        "duration": 0.0,
        "valid": False,
    }
    
    # Check video stream with dimensions
    cmd_video = [
        "ffprobe", "-v", "quiet", "-select_streams", "v:0",
        "-show_entries", "stream=codec_type,width,height",
        "-of", "csv=p=0", video_path,
    ]
    try:
        video_out = subprocess.run(cmd_video, capture_output=True, text=True, timeout=15)
        if "video" in video_out.stdout:
            result["has_video"] = True
            lines = video_out.stdout.strip().split('\n')
            for line in lines:
                parts = line.split(',')
                if len(parts) >= 3 and parts[0] == "video":
                    try:
                        result["width"] = int(parts[1])
                        result["height"] = int(parts[2])
                    except ValueError:
                        pass
    except Exception:
        pass
    
    # Check audio stream
    result["has_audio"] = _has_audio_stream(video_path)
    
    # Get duration
    result["duration"] = _get_duration(video_path)
    
    result["valid"] = (
        result["has_video"] and 
        result["has_audio"] and 
        result["width"] > 0 and 
        result["height"] > 0
    )
    
    return result


def _get_duration(video_path: str) -> float:
    """Get video duration in seconds via ffprobe."""
    cmd = [
        "ffprobe", "-v", "quiet",
        "-show_entries", "format=duration",
        "-of", "csv=p=0", video_path,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        return float(result.stdout.strip())
    except Exception:
        return 0.0


def _get_resolution(video_path: str) -> str:
    """Get video resolution as WxH via ffprobe."""
    cmd = [
        "ffprobe", "-v", "quiet",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "csv=p=0", video_path,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        parts = result.stdout.strip().split(",")
        if len(parts) == 2:
            return f"{parts[0]}x{parts[1]}"
    except Exception:
        pass
    return "0x0"


# ---------------------------------------------------------------------------
# Main download logic
# ---------------------------------------------------------------------------

def download_long(input_source: str, output_dir: str, max_duration: int = 1800) -> dict:
    """Download a long video with impersonation as primary strategy.

    Download chain:
      1. yt-dlp + --impersonate Chrome  (primary — bypasses bot detection)
      2. yt-dlp without impersonation   (in case curl_cffi is missing)
      3. download_video() full chain     (browser-use + firecrawl fallback)

    Returns a result dict with video_path, duration, resolution, etc.
    """
    os.makedirs(output_dir, exist_ok=True)
    is_url = input_source.startswith("http://") or input_source.startswith("https://")

    if not is_url:
        # Local file — delegate to download_video if available, else just copy
        if download_video is not None:
            return download_video(
                input_source=input_source,
                output_dir=output_dir,
                max_duration=max_duration,
            )
        # Minimal local file handling
        import shutil
        src = os.path.abspath(input_source)
        if not os.path.isfile(src):
            raise FileNotFoundError(f"Local file not found: {src}")
        dest = os.path.join(output_dir, "reference.mp4")
        shutil.copy2(src, dest)
        return {
            "success": True,
            "video_path": dest,
            "download_method": "local",
            "duration": _get_duration(dest),
            "resolution": _get_resolution(dest),
            "has_audio": _has_audio_stream(dest),
        }

    video_path = None
    meta_info: dict = {}
    download_method = None
    last_error = None

    # --- Strategy 1: yt-dlp with --impersonate Chrome ---
    try:
        video_path, meta_info = _ytdlp_download(
            input_source, output_dir, max_duration, impersonate=True
        )
        download_method = "yt-dlp+impersonate"
        print(f"[download_long] SUCCESS via impersonation: {video_path}")
    except Exception as e:
        last_error = str(e)
        print(f"[download_long] yt-dlp+impersonate failed: {e}", file=sys.stderr)

    # --- Strategy 2: yt-dlp without impersonation ---
    if video_path is None:
        # Clean up any partial files from strategy 1
        for f in os.listdir(output_dir):
            if f.startswith("reference."):
                try:
                    os.remove(os.path.join(output_dir, f))
                except OSError:
                    pass
        try:
            video_path, meta_info = _ytdlp_download(
                input_source, output_dir, max_duration, impersonate=False
            )
            download_method = "yt-dlp"
            print(f"[download_long] SUCCESS via plain yt-dlp: {video_path}")
        except Exception as e:
            last_error = str(e)
            print(f"[download_long] plain yt-dlp failed: {e}", file=sys.stderr)

    # --- Strategy 3: Full download_video() chain (browser-use + firecrawl) ---
    if video_path is None and download_video is not None:
        print("[download_long] falling back to full download_video() chain...")
        try:
            result = download_video(
                input_source=input_source,
                output_dir=output_dir,
                max_duration=max_duration,
            )
            if result.get("success") and result.get("video_path"):
                video_path = result["video_path"]
                download_method = result.get("download_method", "download_video")
                meta_info = {
                    "title": result.get("title", ""),
                    "description": result.get("description", ""),
                    "author": result.get("author", ""),
                }
                print(f"[download_long] SUCCESS via download_video: {video_path}")
            else:
                last_error = result.get("error", "download_video returned failure")
                print(f"[download_long] download_video failed: {last_error}",
                      file=sys.stderr)
        except Exception as e:
            last_error = str(e)
            print(f"[download_long] download_video exception: {e}", file=sys.stderr)

    if video_path is None:
        raise RuntimeError(
            f"All download strategies failed for {input_source}. "
            f"Last error: {last_error}"
        )

    # Build result with video info
    duration = _get_duration(video_path)
    resolution = _get_resolution(video_path)
    has_audio = _has_audio_stream(video_path)

    # Also try get_video_info for richer metadata if available
    if get_video_info is not None:
        try:
            vinfo = get_video_info(video_path)
            duration = vinfo.get("duration", duration)
            w = vinfo.get("width", 0)
            h = vinfo.get("height", 0)
            if w and h:
                resolution = f"{w}x{h}"
        except Exception:
            pass

    return {
        "success": True,
        "video_path": os.path.abspath(video_path),
        "download_method": download_method,
        "title": meta_info.get("title", ""),
        "description": meta_info.get("description", ""),
        "author": meta_info.get("author", ""),
        "hashtags": meta_info.get("hashtags", []),
        "duration": duration,
        "resolution": resolution,
        "has_audio": has_audio,
    }


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description="Download a long video for shorts pipeline.")
    ap.add_argument("--input", required=True, help="Video URL or local file path")
    ap.add_argument("--output-dir", required=True, help="Directory to write source.mp4 + metadata")
    ap.add_argument(
        "--max-duration",
        type=int,
        default=10800,
        help="Max duration in seconds (default: 10800 = 3 hours, 0 = unlimited)",
    )
    args = ap.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"[download_long] input={args.input}")
    print(f"[download_long] output_dir={out_dir}")
    print(f"[download_long] max_duration={args.max_duration}s")

    try:
        result = download_long(
            input_source=args.input,
            output_dir=str(out_dir),
            max_duration=args.max_duration,
        )
    except Exception as e:
        print(f"[download_long] FAILED: {e}", file=sys.stderr)
        return 1

    if not result.get("success"):
        print(f"[download_long] FAILED: {result.get('error', 'unknown')}", file=sys.stderr)
        return 1

    # Normalize the output file to source.mp4 so downstream steps have a
    # stable path.
    video_path = Path(result["video_path"])
    target = out_dir / "source.mp4"
    if video_path.resolve() != target.resolve():
        try:
            if target.exists():
                target.unlink()
            os.link(video_path, target)
        except OSError:
            import shutil
            shutil.copy2(video_path, target)

    metadata = {
        "source": args.input,
        "video_path": str(target),
        "duration": result.get("duration"),
        "resolution": result.get("resolution"),
        "has_audio": result.get("has_audio"),
        "method": result.get("download_method"),
    }
    meta_path = out_dir / "source_meta.json"
    meta_path.write_text(json.dumps(metadata, indent=2))

    print(f"[download_long] OK duration={metadata['duration']}s "
          f"res={metadata['resolution']} has_audio={metadata['has_audio']}")
    print(f"[download_long] method={metadata['method']}")
    print(f"[download_long] wrote {target}")
    print(f"[download_long] wrote {meta_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
