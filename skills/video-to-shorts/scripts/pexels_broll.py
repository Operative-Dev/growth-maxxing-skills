#!/usr/bin/env python3
"""Fetch B-roll video clips from Pexels for each selected short.

For each clip in clips.json, extracts 2–3 keywords from the text preview
(stop-word filtered, noun-biased), searches Pexels video API, and downloads
the top vertical-friendly match. Emits broll_manifest.json.

Requires:
  PEXELS_API_KEY env var (free tier: 200 req/hr, 20k/month)

Output:
  <output_dir>/broll/clip_01_<slug>.mp4
  <output_dir>/broll_manifest.json = { "clips": [{"index": 1, "query": "...", "path": "...", "pexels_id": ...}] }
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


PEXELS_SEARCH_URL = "https://api.pexels.com/videos/search"
DEFAULT_STOPWORDS_PATH = Path.home() / ".claude" / "skills" / "video-to-shorts" / "config" / "pexels_stopwords.txt"


def _load_stopwords(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {line.strip().lower() for line in path.read_text().splitlines() if line.strip()}


_WORD_RE = re.compile(r"[A-Za-z']+")


def _extract_keywords(
    text: str,
    stopwords: set[str],
    max_words: int = 3,
    theme_keywords: list[str] | None = None,
    banned: set[str] | None = None,
) -> list[str]:
    """Pull 1-3 search keywords from the clip text preview.

    Brand hooks:
      * ``theme_keywords`` — prepended to the result; always leads the Pexels
        query so brand-aligned footage outranks clip-level matches.
      * ``banned`` — dropped from the final list (case-insensitive).
    """
    banned = banned or set()
    result: list[str] = []
    seen: set[str] = set()

    # Theme keywords first (these represent the brand's visual identity and
    # should dominate the search query).
    for t in theme_keywords or []:
        t = str(t).strip().lower()
        if not t or t in banned:
            continue
        if t in seen:
            continue
        result.append(t)
        seen.add(t)

    words = _WORD_RE.findall((text or "").lower())
    for w in words:
        if len(result) >= max_words:
            break
        if len(w) < 4:
            continue
        if w in stopwords:
            continue
        if w in banned:
            continue
        if w in seen:
            continue
        result.append(w)
        seen.add(w)

    return result[:max_words]


def _pexels_search(query: str, api_key: str, per_page: int = 15, orientation: str = "portrait") -> dict:
    params = {
        "query": query,
        "per_page": per_page,
        "orientation": orientation,
        "size": "medium",
    }
    url = f"{PEXELS_SEARCH_URL}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"Authorization": api_key})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _pick_best_video(pexels_resp: dict, prefer_vertical: bool = True) -> tuple[str, int] | None:
    videos = pexels_resp.get("videos") or []
    if not videos:
        return None
    # Score each video by portrait-friendliness and file availability
    best_score = -1.0
    best_url = None
    best_id = None
    for v in videos:
        vid_id = v.get("id")
        width = float(v.get("width") or 0)
        height = float(v.get("height") or 0)
        aspect = height / width if width > 0 else 0
        vertical_bonus = 1.0 if aspect >= 1.0 else 0.2
        if not prefer_vertical:
            vertical_bonus = 1.0
        # Prefer mid-resolution HD files (~720p-1080p)
        files = v.get("video_files") or []
        best_file_url = None
        best_file_score = -1
        for f in files:
            fw = int(f.get("width") or 0)
            fq = (f.get("quality") or "").lower()
            if fq not in ("hd", "sd"):
                continue
            score = 1000 - abs(fw - 1080)
            if score > best_file_score:
                best_file_score = score
                best_file_url = f.get("link")
        if not best_file_url:
            continue
        total = vertical_bonus * 100 + (best_file_score / 10.0)
        if total > best_score:
            best_score = total
            best_url = best_file_url
            best_id = vid_id
    if best_url is None:
        return None
    return best_url, int(best_id or 0)


def _download_file(url: str, dest: Path) -> bool:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "video-to-shorts/1.0"})
        with urllib.request.urlopen(req, timeout=90) as r, open(dest, "wb") as out:
            while True:
                chunk = r.read(65536)
                if not chunk:
                    break
                out.write(chunk)
        return True
    except (urllib.error.URLError, OSError) as e:
        print(f"[broll] download failed: {e}", file=sys.stderr)
        if dest.exists():
            try:
                dest.unlink()
            except OSError:
                pass
        return False


def _slugify(text: str, max_len: int = 24) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_").lower()
    return s[:max_len] or "broll"


def main() -> int:
    ap = argparse.ArgumentParser(description="Fetch Pexels B-roll for selected clips.")
    ap.add_argument("--clips", required=True, help="clips.json from select_clips.py")
    ap.add_argument("--output-dir", required=True, help="Where to write broll/ + manifest")
    ap.add_argument("--stopwords", default=str(DEFAULT_STOPWORDS_PATH))
    ap.add_argument("--orientation", default="portrait", choices=["portrait", "landscape", "square"])
    ap.add_argument("--max-keywords", type=int, default=3)
    ap.add_argument(
        "--brand-profile-json",
        default=None,
        help="Optional brand profile for theme keyword prepending + banned filter.",
    )
    args = ap.parse_args()

    theme_keywords: list[str] = []
    banned: set[str] = set()
    if args.brand_profile_json:
        bp = Path(args.brand_profile_json)
        if bp.exists():
            try:
                profile = json.loads(bp.read_text())
                theme_keywords = [
                    str(t).strip()
                    for t in (profile.get("broll_theme_keywords") or [])
                    if str(t).strip()
                ]
                banned = {
                    str(t).lower().strip()
                    for t in (profile.get("banned_topics") or [])
                    if str(t).strip()
                }
                if theme_keywords or banned:
                    print(
                        f"[broll] brand-aware: theme={theme_keywords} "
                        f"banned={len(banned)}"
                    )
            except json.JSONDecodeError as e:
                print(f"[broll] brand profile parse failed: {e}", file=sys.stderr)

    api_key = os.getenv("PEXELS_API_KEY", "").strip()
    if not api_key:
        print("[broll] PEXELS_API_KEY not set — skipping B-roll step", file=sys.stderr)
        Path(args.output_dir).mkdir(parents=True, exist_ok=True)
        manifest = {"clips": [], "skipped": True, "reason": "no api key"}
        Path(args.output_dir, "broll_manifest.json").write_text(json.dumps(manifest, indent=2))
        return 0

    clips_data = json.loads(Path(args.clips).read_text())
    clips = clips_data.get("clips") or []
    if not clips:
        print("[broll] no clips in input", file=sys.stderr)
        return 0

    stopwords = _load_stopwords(Path(args.stopwords))
    out_dir = Path(args.output_dir)
    broll_dir = out_dir / "broll"
    broll_dir.mkdir(parents=True, exist_ok=True)

    manifest: list[dict] = []
    for clip in clips:
        idx = clip.get("index") or len(manifest) + 1
        text = clip.get("text_preview") or ""
        keywords = _extract_keywords(
            text,
            stopwords,
            args.max_keywords,
            theme_keywords=theme_keywords,
            banned=banned,
        )
        if not keywords:
            # Fall back to LLM reason if available
            reason = (clip.get("llm_breakdown") or {}).get("reason") or ""
            keywords = _extract_keywords(
                reason,
                stopwords,
                args.max_keywords,
                theme_keywords=theme_keywords,
                banned=banned,
            )
        if not keywords:
            print(f"[broll] clip {idx}: no keywords, skipping")
            manifest.append({"index": idx, "query": None, "path": None, "skipped": True})
            continue

        query = " ".join(keywords)
        print(f"[broll] clip {idx}: query='{query}'")
        try:
            resp = _pexels_search(query, api_key, orientation=args.orientation)
        except Exception as e:
            print(f"[broll] clip {idx}: search failed: {e}", file=sys.stderr)
            manifest.append({"index": idx, "query": query, "path": None, "error": str(e)})
            continue

        pick = _pick_best_video(resp, prefer_vertical=(args.orientation == "portrait"))
        if not pick:
            print(f"[broll] clip {idx}: no suitable video found for '{query}'")
            manifest.append({"index": idx, "query": query, "path": None, "reason": "no match"})
            continue

        url, vid_id = pick
        slug = _slugify(query)
        dest = broll_dir / f"clip_{idx:02d}_{slug}.mp4"
        print(f"[broll] clip {idx}: downloading pexels id={vid_id} → {dest.name}")
        if not _download_file(url, dest):
            manifest.append({"index": idx, "query": query, "path": None, "pexels_id": vid_id, "error": "download failed"})
            continue

        manifest.append({
            "index": idx,
            "query": query,
            "keywords": keywords,
            "pexels_id": vid_id,
            "path": str(dest.relative_to(out_dir)),
            "absolute_path": str(dest),
        })

    manifest_path = out_dir / "broll_manifest.json"
    manifest_path.write_text(json.dumps({"clips": manifest}, indent=2))
    hits = sum(1 for m in manifest if m.get("path"))
    print(f"[broll] downloaded {hits}/{len(clips)} clips")
    print(f"[broll] wrote {manifest_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
