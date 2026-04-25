#!/usr/bin/env python3
"""
Search and browse the green screen meme template catalog (304 clips from CreatorSet).
Supports keyword search, random selection, detailed info with ffprobe, and paginated listing.
All output is JSON for machine readability.
"""

import argparse
import csv
import json
import os
import random
import subprocess
import sys


# Resolve data paths: check common locations
def _find_data_dir():
    for base in [
        os.path.join(os.path.expanduser("~"), "video-test"),
        os.path.join(os.path.expanduser("~"), "Projects", "video-test"),
        ".",
    ]:
        if os.path.isfile(os.path.join(base, "greenscreen_catalog.csv")):
            return base
    return "."

_DATA_DIR = _find_data_dir()
DEFAULT_CATALOG = os.environ.get("GREENSCREEN_CATALOG", os.path.join(_DATA_DIR, "greenscreen_catalog.csv"))
DEFAULT_CLIPS_DIR = os.environ.get("GREENSCREEN_CLIPS_DIR", os.path.join(_DATA_DIR, "greenscreen_clips"))


def load_catalog(catalog_path):
    """Load the CSV catalog into a list of dicts."""
    if not os.path.exists(catalog_path):
        print(f"ERROR: Catalog not found: {catalog_path}", file=sys.stderr)
        sys.exit(1)

    entries = []
    with open(catalog_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("download_status") == "ok" and row.get("local_filename"):
                entries.append(row)
    return entries


def get_clip_path(entry, clips_dir):
    """Resolve the full path to a clip file."""
    return os.path.join(clips_dir, entry["local_filename"])


def get_ffprobe_info(clip_path):
    """Get video metadata via ffprobe."""
    if not os.path.exists(clip_path):
        return None

    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration,size",
        "-show_entries", "stream=width,height,r_frame_rate,codec_type,codec_name",
        "-of", "json", clip_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return None

    data = json.loads(result.stdout)
    duration = float(data.get("format", {}).get("duration", 0))
    size_bytes = int(data.get("format", {}).get("size", 0))

    width = height = fps = 0
    codec = ""
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video":
            width = int(stream.get("width", 0))
            height = int(stream.get("height", 0))
            codec = stream.get("codec_name", "")
            fps_str = stream.get("r_frame_rate", "0/1")
            if "/" in fps_str:
                num, den = fps_str.split("/")
                fps = float(num) / float(den) if float(den) > 0 else 0
            else:
                fps = float(fps_str)
            break

    has_audio = any(s.get("codec_type") == "audio" for s in data.get("streams", []))

    return {
        "duration": round(duration, 2),
        "width": width,
        "height": height,
        "fps": round(fps, 2),
        "codec": codec,
        "size_mb": round(size_bytes / 1024 / 1024, 2),
        "has_audio": has_audio,
        "orientation": "portrait" if height > width else "landscape" if width > height else "square",
    }


def entry_to_result(entry, clips_dir, include_probe=False):
    """Convert a catalog entry to a result dict."""
    clip_path = get_clip_path(entry, clips_dir)
    result = {
        "filename": entry["local_filename"],
        "title": entry.get("title", ""),
        "description": entry.get("description", "")[:200],
        "path": clip_path,
        "exists": os.path.exists(clip_path),
        "family_friendly": entry.get("family_friendly", ""),
    }
    if include_probe and result["exists"]:
        probe = get_ffprobe_info(clip_path)
        if probe:
            result["probe"] = probe
    return result


def cmd_search(args, catalog, clips_dir):
    """Search clips by keyword (AND logic across title + description)."""
    query = args.query.lower()
    keywords = query.split()
    limit = args.limit

    matches = []
    for entry in catalog:
        searchable = (entry.get("title", "") + " " + entry.get("description", "")).lower()
        if all(kw in searchable for kw in keywords):
            matches.append(entry_to_result(entry, clips_dir))

    results = matches[:limit]
    output = {
        "query": args.query,
        "total_matches": len(matches),
        "showing": len(results),
        "results": results,
    }
    print(json.dumps(output, indent=2))


def cmd_random(args, catalog, clips_dir):
    """Select random clips from the catalog."""
    count = min(args.count, len(catalog))
    seed = args.seed

    rng = random.Random(seed)
    selected = rng.sample(catalog, count)

    results = [entry_to_result(e, clips_dir) for e in selected]
    output = {
        "count": len(results),
        "seed": seed,
        "results": results,
    }
    print(json.dumps(output, indent=2))


def cmd_info(args, catalog, clips_dir):
    """Get detailed info about a specific clip, optionally with ffprobe metadata."""
    filename = args.filename
    probe = args.probe

    # Find by exact filename or partial match
    match = None
    for entry in catalog:
        if entry["local_filename"] == filename:
            match = entry
            break

    if not match:
        # Try partial match
        filename_lower = filename.lower()
        for entry in catalog:
            if filename_lower in entry["local_filename"].lower():
                match = entry
                break

    if not match:
        print(json.dumps({"error": f"Clip not found: {filename}", "suggestion": "Try 'search' to find clips by keyword"}))
        sys.exit(1)

    result = entry_to_result(match, clips_dir, include_probe=probe)
    # Add full description for info command
    result["description"] = match.get("description", "")
    result["page_url"] = match.get("page_url", "")
    result["publication_date"] = match.get("publication_date", "")

    print(json.dumps(result, indent=2))


def cmd_list(args, catalog, clips_dir):
    """Paginated listing of all clips."""
    page = args.page
    per_page = args.per_page
    total = len(catalog)
    total_pages = (total + per_page - 1) // per_page

    start = (page - 1) * per_page
    end = min(start + per_page, total)
    page_entries = catalog[start:end]

    results = [entry_to_result(e, clips_dir) for e in page_entries]
    output = {
        "page": page,
        "per_page": per_page,
        "total_clips": total,
        "total_pages": total_pages,
        "showing": f"{start + 1}-{end}",
        "results": results,
    }
    print(json.dumps(output, indent=2))


def main():
    parser = argparse.ArgumentParser(
        description="Search and browse the green screen meme template catalog"
    )
    parser.add_argument("--catalog", default=DEFAULT_CATALOG,
                        help=f"Path to catalog CSV (default: {DEFAULT_CATALOG})")
    parser.add_argument("--clips-dir", default=DEFAULT_CLIPS_DIR,
                        help=f"Path to clips directory (default: {DEFAULT_CLIPS_DIR})")

    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # search
    sp_search = subparsers.add_parser("search", help="Search clips by keyword")
    sp_search.add_argument("query", help="Search keywords (AND logic)")
    sp_search.add_argument("--limit", type=int, default=10, help="Max results (default: 10)")

    # random
    sp_random = subparsers.add_parser("random", help="Select random clips")
    sp_random.add_argument("--count", type=int, default=3, help="Number of clips (default: 3)")
    sp_random.add_argument("--seed", type=int, default=None, help="Random seed for reproducibility")

    # info
    sp_info = subparsers.add_parser("info", help="Detailed info about a specific clip")
    sp_info.add_argument("filename", help="Clip filename (exact or partial match)")
    sp_info.add_argument("--probe", action="store_true", help="Include ffprobe metadata")

    # list
    sp_list = subparsers.add_parser("list", help="Paginated listing of all clips")
    sp_list.add_argument("--page", type=int, default=1, help="Page number (default: 1)")
    sp_list.add_argument("--per-page", type=int, default=20, help="Results per page (default: 20)")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    catalog = load_catalog(args.catalog)

    if args.command == "search":
        cmd_search(args, catalog, args.clips_dir)
    elif args.command == "random":
        cmd_random(args, catalog, args.clips_dir)
    elif args.command == "info":
        cmd_info(args, catalog, args.clips_dir)
    elif args.command == "list":
        cmd_list(args, catalog, args.clips_dir)


if __name__ == "__main__":
    main()
