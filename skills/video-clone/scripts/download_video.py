#!/usr/bin/env python3
"""
Download a video from a social media URL (TikTok, Instagram, YouTube) or
validate a local file path.

Download chain (tries in order):
  1. yt-dlp — works for YouTube, TikTok, many platforms
  2. browser-use — headless Chromium extracts CDN URL from page source
     (primary fallback for Instagram Reels which block yt-dlp without login)
  3. Firecrawl hint — writes a JSON hint for Claude to try AgentCash scrape

Outputs download_result.json with video_path, platform, title, description,
author, hashtags, duration, resolution, has_audio.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time

# Import shared utilities from video-gen skill
VIDEO_GEN_SCRIPTS = os.path.join(
    os.path.expanduser("~"), ".claude", "skills", "video-gen", "scripts"
)
sys.path.insert(0, VIDEO_GEN_SCRIPTS)
from utils import get_video_info


# ---------------------------------------------------------------------------
# Platform detection
# ---------------------------------------------------------------------------

PLATFORM_PATTERNS = {
    "tiktok": [r"tiktok\.com", r"vm\.tiktok\.com"],
    "instagram": [r"instagram\.com", r"instagr\.am"],
    "youtube": [r"youtube\.com", r"youtu\.be", r"youtube\.com/shorts"],
    "twitter": [r"twitter\.com", r"x\.com"],
    "facebook": [r"facebook\.com", r"fb\.watch"],
}


def detect_platform(url):
    """Return platform name or 'other'."""
    url_lower = url.lower()
    for platform, patterns in PLATFORM_PATTERNS.items():
        for pat in patterns:
            if re.search(pat, url_lower):
                return platform
    return "other"


def _is_url(s):
    """Check if string looks like a URL."""
    return s.startswith("http://") or s.startswith("https://")


# ---------------------------------------------------------------------------
# yt-dlp download
# ---------------------------------------------------------------------------

def _download_ytdlp(url, output_dir, max_duration=300):
    """Download via yt-dlp. Returns (video_path, info_dict) or raises."""
    output_template = os.path.join(output_dir, "reference.%(ext)s")
    cmd = [
        "yt-dlp",
        "-f", "bestvideo[height<=1080]+bestaudio/best[height<=1080]",
        "--merge-output-format", "mp4",
        "--write-info-json",
        "--no-playlist",
        "--max-filesize", "200m",
        "-o", output_template,
    ]

    # Use impersonation if curl_cffi is available (bypasses bot detection)
    try:
        import curl_cffi  # noqa: F401
        cmd.extend(["--impersonate", "Chrome"])
    except ImportError:
        pass

    # YouTube auth: cookies file + remote JS challenge solver + PO tokens
    # (bgutil-pot service on port 4416 auto-detected by yt-dlp plugin)
    cookies_path = os.environ.get("YTDLP_COOKIES", "/opt/video-api/cookies.txt")
    if os.path.isfile(cookies_path):
        cmd.extend(["--cookies", cookies_path])
    if "youtube.com" in url or "youtu.be" in url:
        cmd.extend(["--remote-components", "ejs:github"])

    cmd.append(url)

    if max_duration:
        cmd.extend(["--match-filter", f"duration<={max_duration}"])

    print(f"[download] yt-dlp: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=180)

    if result.returncode != 0:
        raise RuntimeError(f"yt-dlp failed (rc={result.returncode}):\n{result.stderr[-1000:]}")

    # Find the downloaded mp4
    video_path = os.path.join(output_dir, "reference.mp4")
    if not os.path.isfile(video_path):
        # Try finding any video file yt-dlp created
        for f in os.listdir(output_dir):
            if f.startswith("reference.") and f.endswith((".mp4", ".mkv", ".webm")):
                video_path = os.path.join(output_dir, f)
                break

    if not os.path.isfile(video_path):
        raise RuntimeError("yt-dlp completed but no video file found")

    # Parse info JSON
    info = {}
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


# ---------------------------------------------------------------------------
# browser-use fallback (headless Chromium → extract CDN video URL)
# ---------------------------------------------------------------------------

def _check_browser_use():
    """Check if browser-use CLI is available."""
    try:
        result = subprocess.run(
            ["browser-use", "--help"],
            capture_output=True, text=True, timeout=10
        )
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _browser_use_download(url, output_dir, platform="instagram"):
    """Use browser-use headless Chromium to extract video CDN URL and download.

    Works by:
    1. Opening the URL in headless Chromium via browser-use
    2. Extracting the direct CDN video URL from the page's embedded JSON
    3. Downloading the video with curl

    Supports: Instagram Reels, TikTok (embedded video_versions / playAddr).
    """
    video_path = os.path.join(output_dir, "reference.mp4")
    meta_info = {}

    print(f"[download] browser-use fallback for {platform}...")

    # Step 1: Open the URL in headless browser
    try:
        result = subprocess.run(
            ["browser-use", "open", url],
            capture_output=True, text=True, timeout=600
        )
        if result.returncode != 0:
            raise RuntimeError(f"browser-use open failed: {result.stderr}")
        print("[download] browser-use: page loaded")
    except FileNotFoundError:
        raise RuntimeError("browser-use not installed (pip install browser-use && browser-use install)")
    except subprocess.TimeoutExpired:
        raise RuntimeError("browser-use open timed out after 600s")

    # Give the page a moment to finish rendering / loading JS
    time.sleep(2)

    # Step 2: Extract video CDN URL based on platform
    cdn_url = None

    if platform == "instagram":
        cdn_url, meta_info = _extract_instagram_video(url)
    elif platform == "tiktok":
        cdn_url, meta_info = _extract_tiktok_video(url)
    else:
        cdn_url, meta_info = _extract_generic_video(url)

    if not cdn_url:
        # Close browser session
        subprocess.run(["browser-use", "close"], capture_output=True, timeout=10)
        raise RuntimeError(f"browser-use: could not extract video URL from {platform} page")

    print(f"[download] browser-use: found CDN URL ({len(cdn_url)} chars)")

    # Step 3: Download the video
    dl_cmd = ["curl", "-L", "-o", video_path, cdn_url]
    print(f"[download] curl: downloading video...")
    dl_result = subprocess.run(dl_cmd, capture_output=True, text=True, timeout=120)

    # Close browser session
    subprocess.run(["browser-use", "close"], capture_output=True, timeout=10)

    if dl_result.returncode != 0:
        raise RuntimeError(f"curl download failed: {dl_result.stderr[-500:]}")

    if not os.path.isfile(video_path) or os.path.getsize(video_path) < 1000:
        raise RuntimeError("Downloaded file is missing or too small (likely not a video)")

    print(f"[download] browser-use: saved to {video_path}")
    return video_path, meta_info


def _browser_eval(js_code):
    """Run JavaScript in browser-use and return the result string."""
    try:
        result = subprocess.run(
            ["browser-use", "eval", js_code],
            capture_output=True, text=True, timeout=15
        )
        output = result.stdout.strip()
        # browser-use eval prints "result: <value>"
        if output.startswith("result: "):
            val = output[8:]
            if val == "None" or val == "null" or val == "undefined":
                return None
            return val
        return output if output else None
    except (subprocess.TimeoutExpired, Exception):
        return None


def _extract_instagram_video(url):
    """Extract video URL from Instagram page via embedded JSON.

    Instagram embeds video_versions[] in a script tag containing GraphQL
    data, even when showing the login wall. We find the first .mp4 URL
    from video_versions and decode escaped slashes.
    """
    meta_info = {}

    # Extract metadata from the visible page
    author = _browser_eval(
        "var el=document.querySelector('header a, span[class*=\"username\"]');"
        "el?el.textContent.trim():null"
    )
    if author:
        meta_info["author"] = author

    # Find video_versions in the page HTML and extract the first URL
    # Strategy: locate 'video_versions' then grab the first 'url' field
    js_extract = r"""
    var h=document.documentElement.innerHTML;
    var vi=h.indexOf('video_versions');
    if(vi<0){null}else{
      var chunk=h.substring(vi,vi+2000);
      var m=chunk.match(/url":"([^"]+)"/);
      m?m[1].replace(/\\\//g,'/'):null
    }
    """
    cdn_url = _browser_eval(js_extract.strip())

    if not cdn_url:
        # Fallback: search for scontent CDN .mp4 URLs directly
        js_fallback = r"""
        var h=document.documentElement.innerHTML;
        var i=h.indexOf('.mp4');
        if(i<0){null}else{
          var start=h.lastIndexOf('https',i);
          if(start<0||i-start>600){null}else{
            var raw=h.substring(start,i+4);
            var end=h.indexOf('"',i+4);
            if(end>0&&end<i+800){raw=h.substring(start,end)}
            raw.replace(/\\\//g,'/').replace(/&amp;/g,'&').replace(/\\u0026/g,'&')
          }
        }
        """
        cdn_url = _browser_eval(js_fallback.strip())

    if cdn_url:
        # Clean up escaped characters
        cdn_url = cdn_url.replace("\\/", "/").replace("&amp;", "&")
        cdn_url = cdn_url.replace("\\u0026", "&").replace("%25", "%")

    # Try to get description from page
    desc = _browser_eval(
        "var el=document.querySelector('h1, [class*=\"Caption\"], "
        "[class*=\"caption\"]');el?el.textContent.trim().substring(0,500):null"
    )
    if desc:
        meta_info["description"] = desc

    # Try to get title from page state
    title = _browser_eval("document.title")
    if title:
        meta_info["title"] = title

    return cdn_url, meta_info


def _extract_tiktok_video(url):
    """Extract video URL from TikTok page."""
    meta_info = {}

    # TikTok embeds video URLs in __UNIVERSAL_DATA_FOR_REHYDRATION__ or
    # in playAddr / downloadAddr fields in the page JSON
    js_extract = r"""
    var h=document.documentElement.innerHTML;
    var patterns=['playAddr":"','downloadAddr":"','play_addr":{"url_list":["'];
    var url=null;
    for(var p of patterns){
      var i=h.indexOf(p);
      if(i>=0){
        var s=i+p.length;
        var e=h.indexOf('"',s);
        if(e>s){url=h.substring(s,e).replace(/\\\//g,'/').replace(/\\u002F/g,'/');break}
      }
    }
    url
    """
    cdn_url = _browser_eval(js_extract.strip())

    if cdn_url:
        cdn_url = cdn_url.replace("\\/", "/").replace("\\u002F", "/")
        cdn_url = cdn_url.replace("&amp;", "&").replace("\\u0026", "&")

    title = _browser_eval("document.title")
    if title:
        meta_info["title"] = title

    return cdn_url, meta_info


def _extract_generic_video(url):
    """Try to extract a video URL from any page via common patterns."""
    meta_info = {}

    # Look for og:video meta tag first
    js_og = (
        "var m=document.querySelector('meta[property=\"og:video\"],"
        "meta[property=\"og:video:url\"],"
        "meta[property=\"og:video:secure_url\"]');"
        "m?m.getAttribute('content'):null"
    )
    cdn_url = _browser_eval(js_og)

    if not cdn_url:
        # Look for any video element with a direct src
        cdn_url = _browser_eval(
            "var v=document.querySelector('video[src]');"
            "v&&!v.src.startsWith('blob:')?v.src:null"
        )

    if not cdn_url:
        # Look for .mp4 URLs in source elements
        cdn_url = _browser_eval(
            "var s=document.querySelector('video source[src]');"
            "s?s.getAttribute('src'):null"
        )

    if not cdn_url:
        # Search page HTML for .mp4 CDN URLs
        js_search = r"""
        var h=document.documentElement.innerHTML;
        var m=h.match(/https?:[^"'\s]*\.mp4[^"'\s]*/);
        m?m[0].replace(/\\\//g,'/').replace(/&amp;/g,'&'):null
        """
        cdn_url = _browser_eval(js_search.strip())

    title = _browser_eval("document.title")
    if title:
        meta_info["title"] = title

    return cdn_url, meta_info


# ---------------------------------------------------------------------------
# Firecrawl fallback hint (last resort — for Claude to act on)
# ---------------------------------------------------------------------------

def _write_firecrawl_hint(url, output_dir):
    """Write a hint file so Claude knows to try Firecrawl scrape."""
    hint = {
        "status": "all_downloaders_failed",
        "url": url,
        "hint": (
            "Both yt-dlp and browser-use failed. Use AgentCash Firecrawl "
            "scrape to find the embedded video URL, then download directly."
        ),
        "firecrawl_endpoint": "https://stableenrich.dev",
        "action": "scrape_url_for_video_links",
    }
    hint_path = os.path.join(output_dir, "firecrawl_hint.json")
    with open(hint_path, "w") as f:
        json.dump(hint, f, indent=2)
    print(f"[download] Firecrawl hint written to {hint_path}")
    return hint_path


# ---------------------------------------------------------------------------
# Local file handling
# ---------------------------------------------------------------------------

def _handle_local_file(file_path, output_dir):
    """Copy or symlink a local file to output dir."""
    file_path = os.path.abspath(file_path)
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"Local file not found: {file_path}")

    ext = os.path.splitext(file_path)[1] or ".mp4"
    dest = os.path.join(output_dir, f"reference{ext}")

    if os.path.abspath(file_path) == os.path.abspath(dest):
        return dest

    shutil.copy2(file_path, dest)
    print(f"[download] Copied local file to {dest}")
    return dest


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def download_video(input_source, output_dir, max_duration=300):
    """Download or validate video. Returns result dict.

    Download chain: local file → yt-dlp → browser-use → firecrawl hint.
    """
    os.makedirs(output_dir, exist_ok=True)

    is_url = _is_url(input_source)
    platform = detect_platform(input_source) if is_url else "local"
    video_path = None
    meta_info = {}
    download_method = None

    if not is_url:
        # Local file
        video_path = _handle_local_file(input_source, output_dir)
        download_method = "local"
    else:
        # Try yt-dlp first
        ytdlp_error = None
        try:
            video_path, meta_info = _download_ytdlp(input_source, output_dir, max_duration)
            download_method = "yt-dlp"
            print(f"[download] yt-dlp success: {video_path}")
        except Exception as e:
            ytdlp_error = str(e)
            print(f"[download] yt-dlp failed: {e}", file=sys.stderr)

        # If yt-dlp failed, try browser-use
        if video_path is None and _check_browser_use():
            try:
                video_path, meta_info = _browser_use_download(
                    input_source, output_dir, platform
                )
                download_method = "browser-use"
                print(f"[download] browser-use success: {video_path}")
            except Exception as e:
                print(f"[download] browser-use failed: {e}", file=sys.stderr)

        # If both failed, write firecrawl hint
        if video_path is None:
            _write_firecrawl_hint(input_source, output_dir)
            return {
                "success": False,
                "error": ytdlp_error or "all download methods failed",
                "platform": platform,
                "url": input_source,
                "firecrawl_hint": os.path.join(output_dir, "firecrawl_hint.json"),
            }

    # Get video technical info
    vinfo = get_video_info(video_path)

    # Duration check
    if max_duration and vinfo.get("duration", 0) > max_duration:
        return {
            "success": False,
            "error": f"Video duration {vinfo['duration']:.1f}s exceeds max {max_duration}s",
            "video_path": video_path,
            "platform": platform,
        }

    # Detect audio presence
    has_audio = _has_audio_stream(video_path)

    result = {
        "success": True,
        "video_path": os.path.abspath(video_path),
        "platform": platform,
        "download_method": download_method,
        "title": meta_info.get("title", ""),
        "description": meta_info.get("description", ""),
        "author": meta_info.get("author", ""),
        "hashtags": meta_info.get("hashtags", []),
        "duration": vinfo.get("duration", 0),
        "width": vinfo.get("width", 0),
        "height": vinfo.get("height", 0),
        "fps": vinfo.get("fps", 0),
        "resolution": f"{vinfo.get('width', 0)}x{vinfo.get('height', 0)}",
        "has_audio": has_audio,
    }

    print(f"[download] {platform} video via {download_method}: {result['duration']:.1f}s "
          f"{result['resolution']} audio={has_audio}")
    return result


def _has_audio_stream(video_path):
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


def main():
    parser = argparse.ArgumentParser(description="Download video from URL or validate local file")
    parser.add_argument("--input", required=True, help="URL or local file path")
    parser.add_argument("--output-dir", required=True, help="Output directory")
    parser.add_argument("--max-duration", type=int, default=300,
                        help="Max video duration in seconds (default: 300)")
    args = parser.parse_args()

    result = download_video(args.input, args.output_dir, args.max_duration)

    # Write result JSON
    result_path = os.path.join(args.output_dir, "download_result.json")
    with open(result_path, "w") as f:
        json.dump(result, f, indent=2)
    print(f"[download] Result written to {result_path}")

    if not result.get("success"):
        sys.exit(1)


if __name__ == "__main__":
    main()
