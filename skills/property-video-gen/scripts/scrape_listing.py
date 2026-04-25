#!/usr/bin/env python3
"""
Property listing search, scrape, parse, and photo download.

Uses Firecrawl API directly for search and scraping. Parses Redfin listing
markdown and downloads all MLS photos via CDN URL probing.

Subcommands:
  search          Search Firecrawl for a property listing
  scrape          Scrape a listing URL via Firecrawl
  parse           Parse scraped Redfin markdown into structured data
  download-photos Discover and download Redfin MLS photos via CDN probing
  full            Parse markdown + download photos (legacy)
  extract-urls    Extract photo URLs from markdown (fallback)
  pipeline        End-to-end: search -> scrape -> parse -> download photos
"""

import argparse
import json
import os
import re
import sys
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed


# ---------------------------------------------------------------------------
# Firecrawl API helpers
# ---------------------------------------------------------------------------

def load_firecrawl_key():
    """Load FIRECRAWL_API_KEY from environment or .env.local files."""
    api_key = os.environ.get("FIRECRAWL_API_KEY", "")
    if api_key:
        return api_key

    for env_file in [".env.local", os.path.expanduser("~/.env.local")]:
        if os.path.exists(env_file):
            with open(env_file) as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("#") or "=" not in line:
                        continue
                    key, val = line.split("=", 1)
                    key = key.strip()
                    val = val.strip().strip('"').strip("'")
                    if key == "FIRECRAWL_API_KEY":
                        return val
    return ""


def firecrawl_request(endpoint, payload, api_key=None, timeout=120):
    """Make a request to the Firecrawl API.

    Args:
        endpoint: API path (e.g., "/v1/search" or "/v1/scrape")
        payload: JSON-serializable dict for POST body
        api_key: Firecrawl API key (loaded from env if not provided)
        timeout: Request timeout in seconds

    Returns:
        Parsed JSON response dict, or None on failure.
    """
    if not api_key:
        api_key = load_firecrawl_key()
    if not api_key:
        print("ERROR: No FIRECRAWL_API_KEY found. Set it in environment or .env.local",
              file=sys.stderr)
        return None

    url = f"https://api.firecrawl.dev{endpoint}"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            return result
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        print(f"ERROR: Firecrawl API returned {e.code}: {body[:500]}", file=sys.stderr)
        return None
    except Exception as e:
        print(f"ERROR: Firecrawl API call failed: {e}", file=sys.stderr)
        return None


def firecrawl_search(query, limit=5, api_key=None):
    """Search for listings using Firecrawl search API.

    Args:
        query: Search query (e.g., "286 Sagamore St site:redfin.com")
        limit: Max results to return

    Returns:
        List of result dicts with url, title, description, markdown.
    """
    print(f"  Searching Firecrawl: {query}")
    result = firecrawl_request("/v1/search", {
        "query": query,
        "limit": limit,
    }, api_key=api_key)

    if not result:
        return []

    if result.get("success") and "data" in result:
        results = result["data"]
        print(f"  Found {len(results)} results")
        for i, r in enumerate(results):
            print(f"    [{i+1}] {r.get('title', 'N/A')}")
            print(f"        {r.get('url', 'N/A')}")
        return results

    print(f"  WARNING: Unexpected search response format", file=sys.stderr)
    return []


def firecrawl_scrape(url, formats=None, api_key=None):
    """Scrape a URL using Firecrawl scrape API.

    Args:
        url: URL to scrape
        formats: List of formats (default: ["markdown"])

    Returns:
        Scraped content dict with markdown, metadata, etc.
    """
    if formats is None:
        formats = ["markdown"]

    print(f"  Scraping: {url}")
    payload = {"url": url, "formats": formats}
    result = firecrawl_request("/v1/scrape", payload, api_key=api_key)

    if not result:
        return None

    if result.get("success") and "data" in result:
        data = result["data"]
        md = data.get("markdown", "")
        print(f"  Scraped {len(md)} chars of markdown")
        return data

    print(f"  WARNING: Unexpected scrape response format", file=sys.stderr)
    return None


# ---------------------------------------------------------------------------
# Redfin markdown parser
# ---------------------------------------------------------------------------

def parse_redfin_markdown(text):
    """Extract property data from scraped Redfin listing markdown.

    Returns a dict with property fields. Missing fields are set to None.
    """
    data = {
        "address": None,
        "price": None,
        "beds": None,
        "baths": None,
        "sqft": None,
        "lot_size": None,
        "year_built": None,
        "property_type": None,
        "mls_number": None,
        "description": None,
        "listing_agent": None,
        "brokerage": None,
        "days_on_market": None,
        "price_per_sqft": None,
        "features": [],
        "hoa": None,
        "status": None,
        "source": "redfin",
    }

    # --- Address ---
    addr_m = re.search(
        r'(?:^|\n)#*\s*(\d+\s+[A-Za-z0-9 .]+(?:Rd|St|Ave|Dr|Ln|Ct|Blvd|Way|Pl|Cir|Ter|Trl|Loop|Run|Pass|Pike|Hwy)[^,\n]*,\s*[A-Za-z ]+,\s*[A-Z]{2}\s+\d{5})',
        text, re.IGNORECASE
    )
    if addr_m:
        data["address"] = addr_m.group(1).strip()
    else:
        addr_m2 = re.search(
            r'(\d+\s+\S+[^,\n]{2,40},\s*[A-Za-z ]+,\s*[A-Z]{2}\s+\d{5})',
            text
        )
        if addr_m2:
            data["address"] = addr_m2.group(1).strip()

    # --- Price ---
    price_m = re.search(r'\$[\d,]+(?:\.\d+)?(?=\s|$|\n|\|)', text)
    if price_m:
        data["price"] = price_m.group(0).strip()

    # --- Beds / Baths / Sqft ---
    beds_m = re.search(r'(\d+)\s*(?:Beds?|BD|Bedrooms?|beds?|bd)', text, re.IGNORECASE)
    if beds_m:
        data["beds"] = int(beds_m.group(1))

    baths_m = re.search(r'([\d.]+)\s*(?:Baths?|BA|Bathrooms?|baths?|ba)', text, re.IGNORECASE)
    if baths_m:
        data["baths"] = float(baths_m.group(1))
        if data["baths"] == int(data["baths"]):
            data["baths"] = int(data["baths"])

    sqft_m = re.search(r'([\d,]+)\s*(?:Sq\.?\s*Ft|SF|sqft|sq ft|square feet)', text, re.IGNORECASE)
    if sqft_m:
        data["sqft"] = int(sqft_m.group(1).replace(",", ""))

    # --- Lot Size ---
    lot_m = re.search(r'(?:Lot\s*(?:Size)?|Lot)\s*[:\-]?\s*([\d,.]+\s*(?:acres?|sq\.?\s*ft|sqft|SF))', text, re.IGNORECASE)
    if lot_m:
        data["lot_size"] = lot_m.group(1).strip()
    else:
        acres_m = re.search(r'([\d.]+)\s*[Aa]cres?', text)
        if acres_m:
            data["lot_size"] = f"{acres_m.group(1)} acres"

    # --- Year Built ---
    yb_m = re.search(r'(?:Year\s*Built|Built\s*in?|Yr\s*Built)\s*[:\-]?\s*(\d{4})', text, re.IGNORECASE)
    if yb_m:
        data["year_built"] = int(yb_m.group(1))

    # --- Property Type ---
    pt_m = re.search(r'(?:Property\s*Type|Home\s*Type|Style)\s*[:\-]?\s*([^\n|,]+)', text, re.IGNORECASE)
    if pt_m:
        data["property_type"] = pt_m.group(1).strip()
    else:
        for ptype in ["Single Family", "Condo", "Townhouse", "Multi-Family", "Mobile", "Land"]:
            if ptype.lower() in text.lower():
                data["property_type"] = ptype
                break

    # --- MLS Number ---
    mls_m = re.search(r'(?:MLS|MLS\s*#|MLS\s*Number|Listing\s*ID)\s*[:#]?\s*(\d+)', text, re.IGNORECASE)
    if mls_m:
        data["mls_number"] = mls_m.group(1)

    # --- Description ---
    desc_patterns = [
        r'(?:About\s+this\s+home|Description|About|Property\s+Description|Remarks)\s*[:\-]?\s*\n?((?:[^\n]|\n(?!\n))+)',
        r'(?:Welcome\s+to\s+[^\n]{20,300})',
    ]
    for pattern in desc_patterns:
        desc_m = re.search(pattern, text, re.IGNORECASE)
        if desc_m:
            desc = desc_m.group(1) if desc_m.lastindex else desc_m.group(0)
            data["description"] = desc.strip()[:1000]
            break

    # --- Listing Agent ---
    agent_m = re.search(r'(?:Listing\s*(?:by|Agent)|Listed\s*by|Agent)\s*[:\-]?\s*([A-Z][a-z]+\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s*$', text, re.MULTILINE)
    if agent_m:
        data["listing_agent"] = agent_m.group(1).strip()

    # --- Brokerage ---
    broker_m = re.search(r'(?:Brokerage|Courtesy\s+of|Listing\s+Courtesy)\s*[:\-]?\s*([^\n|]+)', text, re.IGNORECASE)
    if broker_m:
        data["brokerage"] = broker_m.group(1).strip()[:100]

    # --- Days on Market ---
    dom_m = re.search(r'(\d+)\s*(?:days?\s*on\s*(?:market|Redfin|Zillow)|DOM)', text, re.IGNORECASE)
    if dom_m:
        data["days_on_market"] = int(dom_m.group(1))

    # --- Price per sqft ---
    ppsf_m = re.search(r'\$(\d+)\s*/\s*(?:sq\.?\s*ft|SF|sqft)', text, re.IGNORECASE)
    if ppsf_m:
        data["price_per_sqft"] = int(ppsf_m.group(1))
    elif data["price"] and data["sqft"]:
        try:
            price_num = int(data["price"].replace("$", "").replace(",", ""))
            data["price_per_sqft"] = round(price_num / data["sqft"])
        except (ValueError, ZeroDivisionError):
            pass

    # --- HOA ---
    hoa_m = re.search(r'(?:HOA|HOA\s*(?:Dues|Fee))\s*[:\-]?\s*\$?([\d,]+(?:\.\d+)?(?:\s*/\s*(?:mo|month|yr|year))?)', text, re.IGNORECASE)
    if hoa_m:
        data["hoa"] = hoa_m.group(1).strip()

    # --- Status ---
    for status_word in ["Active", "Pending", "Sold", "Contingent", "Coming Soon"]:
        if re.search(rf'\b{status_word}\b', text, re.IGNORECASE):
            data["status"] = status_word
            break

    # --- Features ---
    features = []
    feature_patterns = [
        r'(?:garage|carport|fireplace|pool|deck|patio|fence|barn|workshop|basement|attic)',
    ]
    for fp in feature_patterns:
        for m in re.finditer(fp, text, re.IGNORECASE):
            feat = m.group(0).strip().title()
            if feat not in features:
                features.append(feat)
    data["features"] = features

    return data


def detect_region_from_markdown(text):
    """Try to detect Redfin region code from CDN image URLs in markdown."""
    region_m = re.search(r'ssl\.cdn-redfin\.com/photo/(\d+)/', text)
    if region_m:
        return int(region_m.group(1))
    return None


# ---------------------------------------------------------------------------
# CDN photo discovery and download
# ---------------------------------------------------------------------------

def probe_url(url, timeout=10):
    """Send a HEAD request to check if a URL exists (returns 200)."""
    req = urllib.request.Request(url, method="HEAD")
    req.add_header("User-Agent", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)")
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
        return resp.status == 200
    except (urllib.error.HTTPError, urllib.error.URLError, OSError):
        return False


def download_file(url, output_path, timeout=30):
    """Download a file from URL to output_path. Returns True on success."""
    req = urllib.request.Request(url)
    req.add_header("User-Agent", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)")
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
        data = resp.read()
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(data)
        size_kb = len(data) / 1024
        print(f"  Downloaded: {os.path.basename(output_path)} ({size_kb:.0f} KB)")
        return True
    except Exception as e:
        print(f"  Failed to download {url}: {e}", file=sys.stderr)
        return False


def discover_redfin_photos(mls_number, region=627, max_photos=50):
    """Probe Redfin CDN to find all MLS photos.

    Redfin CDN URL patterns:
    - Big photo (main): /photo/{region}/bigphoto/{suffix}/{mls}_{version}.jpg
    - Medium photos:    /photo/{region}/mbphotov3/{suffix}/genMid.{mls}_{index}_{version}.jpg

    Returns list of dicts: [{"index": int, "url": str, "type": "big"|"medium"}, ...]
    """
    mls = str(mls_number)
    suffix = mls[-3:] if len(mls) >= 3 else mls

    photos = []
    base_cdn = "https://ssl.cdn-redfin.com/photo"

    print(f"  Probing Redfin CDN for MLS #{mls} (region={region})...")
    latest_version = None

    def check_version(v):
        url = f"{base_cdn}/{region}/bigphoto/{suffix}/{mls}_{v}.jpg"
        if probe_url(url):
            return v
        return None

    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(check_version, v): v for v in range(30)}
        for future in as_completed(futures):
            result = future.result()
            if result is not None:
                if latest_version is None or result > latest_version:
                    latest_version = result

    if latest_version is None:
        print(f"  WARNING: No bigphoto found for MLS #{mls}. Trying version 0...",
              file=sys.stderr)
        latest_version = 0

    print(f"  Latest version: {latest_version}")

    big_url = f"{base_cdn}/{region}/bigphoto/{suffix}/{mls}_{latest_version}.jpg"
    if probe_url(big_url):
        photos.append({"index": 0, "url": big_url, "type": "big"})
        print(f"  Found main photo (bigphoto)")

    print(f"  Probing medium photos (genMid)...")

    def check_medium(idx):
        url = f"{base_cdn}/{region}/mbphotov3/{suffix}/genMid.{mls}_{idx}_{latest_version}.jpg"
        if probe_url(url):
            return {"index": idx, "url": url, "type": "medium"}
        return None

    found_medium = []
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(check_medium, i): i for i in range(1, max_photos + 1)}
        for future in as_completed(futures):
            result = future.result()
            if result is not None:
                found_medium.append(result)

    found_medium.sort(key=lambda x: x["index"])
    photos.extend(found_medium)

    print(f"  Found {len(photos)} total photos ({1 if photos else 0} big + {len(found_medium)} medium)")

    if not found_medium and latest_version > 0:
        print(f"  Trying alternative versions for medium photos...")
        for alt_v in range(latest_version + 1):
            if alt_v == latest_version:
                continue
            test_url = f"{base_cdn}/{region}/mbphotov3/{suffix}/genMid.{mls}_1_{alt_v}.jpg"
            if probe_url(test_url):
                print(f"  Found medium photos at version {alt_v}")
                with ThreadPoolExecutor(max_workers=10) as executor:
                    futures = {}
                    for i in range(1, max_photos + 1):
                        url = f"{base_cdn}/{region}/mbphotov3/{suffix}/genMid.{mls}_{i}_{alt_v}.jpg"
                        futures[executor.submit(probe_url, url)] = (i, url)
                    for future in as_completed(futures):
                        idx, url = futures[future]
                        if future.result():
                            photos.append({"index": idx, "url": url, "type": "medium"})
                photos.sort(key=lambda x: x["index"])
                print(f"  Total photos now: {len(photos)}")
                break

    return photos


def download_photos(photos, output_dir):
    """Download all discovered photos to output_dir."""
    os.makedirs(output_dir, exist_ok=True)
    downloaded = []

    print(f"\n  Downloading {len(photos)} photos to {output_dir}...")

    for photo in photos:
        idx = photo["index"]
        filename = f"photo_{idx:02d}.jpg"
        output_path = os.path.join(output_dir, filename)

        if download_file(photo["url"], output_path):
            photo["path"] = os.path.join("photos", filename)
            photo["abs_path"] = os.path.abspath(output_path)
            downloaded.append(photo)
        else:
            print(f"  SKIP: Failed to download photo {idx}", file=sys.stderr)

    print(f"  Successfully downloaded {len(downloaded)}/{len(photos)} photos")
    return downloaded


def extract_photo_urls_from_markdown(text):
    """Extract photo URLs directly from scraped markdown (fallback)."""
    urls = []
    for m in re.finditer(r'!\[[^\]]*\]\((https?://[^)]+\.(?:jpg|jpeg|png|webp))\)', text, re.IGNORECASE):
        urls.append(m.group(1))

    for m in re.finditer(r'(https?://[^\s"\'<>]+\.(?:jpg|jpeg|png|webp))', text, re.IGNORECASE):
        url = m.group(1)
        if url not in urls:
            urls.append(url)

    seen = set()
    unique = []
    for url in urls:
        if url not in seen:
            seen.add(url)
            unique.append(url)

    return unique


# ---------------------------------------------------------------------------
# Pipeline: end-to-end search -> scrape -> parse -> download
# ---------------------------------------------------------------------------

def run_pipeline(query, output_dir, region=None, max_photos=50, api_key=None):
    """Full pipeline: search Firecrawl -> scrape Redfin -> parse -> download photos.

    Args:
        query: Property address or MLS number
        output_dir: Directory for all output files
        region: Redfin region code (auto-detected if not provided)
        max_photos: Max photos to probe
        api_key: Firecrawl API key

    Returns:
        Dict with property_data, photos, and paths on success; None on failure.
    """
    os.makedirs(output_dir, exist_ok=True)

    # Step 1: Search for listing on Redfin
    print(f"\n{'='*60}")
    print(f"STEP 1: Search for listing")
    print(f"{'='*60}")

    search_query = f"{query} site:redfin.com"
    results = firecrawl_search(search_query, limit=5, api_key=api_key)

    if not results:
        # Fallback: try without site restriction
        print("  No Redfin results, trying broader search...")
        results = firecrawl_search(query, limit=5, api_key=api_key)

    if not results:
        print("ERROR: No search results found", file=sys.stderr)
        return None

    # Find best Redfin URL
    listing_url = None
    for r in results:
        url = r.get("url", "")
        if "redfin.com" in url and "/home/" in url:
            listing_url = url
            break

    if not listing_url:
        # Fall back to first result with redfin.com
        for r in results:
            url = r.get("url", "")
            if "redfin.com" in url:
                listing_url = url
                break

    if not listing_url:
        # Use first result regardless
        listing_url = results[0].get("url", "")
        print(f"  WARNING: No Redfin listing found, using: {listing_url}", file=sys.stderr)

    print(f"  Selected listing URL: {listing_url}")

    # Step 2: Scrape the listing page
    print(f"\n{'='*60}")
    print(f"STEP 2: Scrape listing page")
    print(f"{'='*60}")

    scraped = firecrawl_scrape(listing_url, api_key=api_key)
    if not scraped:
        print("ERROR: Failed to scrape listing page", file=sys.stderr)
        return None

    markdown = scraped.get("markdown", "")

    # Save raw markdown
    md_path = os.path.join(output_dir, "listing_raw.md")
    with open(md_path, "w") as f:
        f.write(markdown)
    print(f"  Saved raw markdown to {md_path}")

    # Step 3: Parse property data
    print(f"\n{'='*60}")
    print(f"STEP 3: Parse property data")
    print(f"{'='*60}")

    data = parse_redfin_markdown(markdown)
    data["source_url"] = listing_url

    # Print extracted data
    for key in ["address", "price", "beds", "baths", "sqft", "mls_number", "status"]:
        val = data.get(key)
        if val is not None:
            print(f"  {key}: {val}")

    # Step 4: Detect region and download photos
    print(f"\n{'='*60}")
    print(f"STEP 4: Download photos")
    print(f"{'='*60}")

    # Auto-detect region from CDN URLs in markdown
    if region is None:
        region = detect_region_from_markdown(markdown)
        if region:
            print(f"  Auto-detected region: {region}")
        else:
            # Try to detect from the URL path
            region_from_url = re.search(r'redfin\.com/(\w{2})/', listing_url, re.IGNORECASE)
            if region_from_url:
                print(f"  Could not auto-detect CDN region, defaulting to 627")
            region = region or 627

    # Get MLS number
    mls = data.get("mls_number")
    if not mls:
        print("  WARNING: MLS number not found in parsed data", file=sys.stderr)
        # Try to extract from URL
        mls_from_url = re.search(r'/(\d{5,10})(?:\?|$|/)', listing_url)
        if mls_from_url:
            mls = mls_from_url.group(1)
            print(f"  Extracted MLS from URL: {mls}")
            data["mls_number"] = mls

    if mls:
        photos = discover_redfin_photos(mls, region=region, max_photos=max_photos)

        if photos:
            photo_dir = os.path.join(output_dir, "photos")
            downloaded = download_photos(photos, photo_dir)
            data["photos"] = downloaded
            data["photo_count"] = len(downloaded)
        else:
            print("  CDN probing found no photos, trying URL extraction from markdown...")
            urls = extract_photo_urls_from_markdown(markdown)
            if urls:
                photo_dir = os.path.join(output_dir, "photos")
                os.makedirs(photo_dir, exist_ok=True)
                downloaded = []
                for i, url in enumerate(urls):
                    filename = f"photo_{i:02d}.jpg"
                    output_path = os.path.join(photo_dir, filename)
                    if download_file(url, output_path):
                        downloaded.append({
                            "index": i, "url": url,
                            "path": os.path.join("photos", filename),
                            "abs_path": os.path.abspath(output_path),
                            "type": "extracted"
                        })
                data["photos"] = downloaded
                data["photo_count"] = len(downloaded)
            else:
                data["photos"] = []
                data["photo_count"] = 0
                print("  WARNING: No photos found", file=sys.stderr)
    else:
        # No MLS — try URL extraction
        print("  No MLS number, extracting photo URLs from markdown...")
        urls = extract_photo_urls_from_markdown(markdown)
        photo_dir = os.path.join(output_dir, "photos")
        os.makedirs(photo_dir, exist_ok=True)
        downloaded = []
        for i, url in enumerate(urls):
            filename = f"photo_{i:02d}.jpg"
            output_path = os.path.join(photo_dir, filename)
            if download_file(url, output_path):
                downloaded.append({
                    "index": i, "url": url,
                    "path": os.path.join("photos", filename),
                    "abs_path": os.path.abspath(output_path),
                    "type": "extracted"
                })
        data["photos"] = downloaded
        data["photo_count"] = len(downloaded)

    # Write property data
    output_json = os.path.join(output_dir, "property_data.json")
    with open(output_json, "w") as f:
        json.dump(data, f, indent=2)

    # Summary
    print(f"\n{'='*60}")
    print(f"PIPELINE COMPLETE")
    print(f"{'='*60}")
    print(f"  Address:  {data.get('address', 'N/A')}")
    print(f"  Price:    {data.get('price', 'N/A')}")
    print(f"  Details:  {data.get('beds', '?')} BD | {data.get('baths', '?')} BA | {data.get('sqft', '?')} SF")
    print(f"  MLS#:     {data.get('mls_number', 'N/A')}")
    print(f"  Photos:   {data.get('photo_count', 0)} downloaded")
    print(f"  Output:   {output_dir}/")
    print(f"    property_data.json")
    print(f"    listing_raw.md")
    if data.get("photo_count", 0) > 0:
        print(f"    photos/ ({data['photo_count']} files)")

    return data


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Property listing search, scrape, parse, and photo download"
    )
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # --- search ---
    search_cmd = subparsers.add_parser("search",
                                        help="Search for a listing via Firecrawl")
    search_cmd.add_argument("--query", required=True,
                             help="Search query (address, MLS#, etc.)")
    search_cmd.add_argument("--limit", type=int, default=5,
                             help="Max results (default: 5)")
    search_cmd.add_argument("--site", default="redfin.com",
                             help="Site filter (default: redfin.com, empty for none)")

    # --- scrape ---
    scrape_cmd = subparsers.add_parser("scrape",
                                        help="Scrape a listing URL via Firecrawl")
    scrape_cmd.add_argument("--url", required=True,
                             help="Listing URL to scrape")
    scrape_cmd.add_argument("--output", default=None,
                             help="Output markdown file path (default: stdout)")

    # --- parse ---
    parse_cmd = subparsers.add_parser("parse", help="Parse Redfin scraped markdown")
    parse_cmd.add_argument("--input", required=True,
                            help="Path to scraped markdown file (or - for stdin)")
    parse_cmd.add_argument("--source-url", default=None,
                            help="Original Redfin listing URL")
    parse_cmd.add_argument("--output", default=None,
                            help="Output JSON path (default: stdout)")

    # --- download-photos ---
    dl_cmd = subparsers.add_parser("download-photos",
                                    help="Discover and download Redfin MLS photos")
    dl_cmd.add_argument("--mls", required=True, help="MLS number")
    dl_cmd.add_argument("--region", type=int, default=627,
                         help="Redfin region code (default: 627)")
    dl_cmd.add_argument("--output-dir", required=True,
                         help="Directory to save photos")
    dl_cmd.add_argument("--max-photos", type=int, default=50,
                         help="Max photo indices to probe (default: 50)")

    # --- full (legacy) ---
    full_cmd = subparsers.add_parser("full",
                                      help="Parse markdown + download photos")
    full_cmd.add_argument("--input", required=True,
                           help="Path to scraped markdown file")
    full_cmd.add_argument("--source-url", default=None,
                           help="Original Redfin listing URL")
    full_cmd.add_argument("--mls", default=None,
                           help="MLS number (auto-detected if not provided)")
    full_cmd.add_argument("--region", type=int, default=627,
                           help="Redfin region code (default: 627)")
    full_cmd.add_argument("--output-dir", required=True,
                           help="Output directory")
    full_cmd.add_argument("--max-photos", type=int, default=50,
                           help="Max photo indices to probe (default: 50)")

    # --- extract-urls ---
    extract_cmd = subparsers.add_parser("extract-urls",
                                         help="Extract photo URLs from markdown")
    extract_cmd.add_argument("--input", required=True,
                              help="Path to scraped markdown file")
    extract_cmd.add_argument("--output-dir", default=None,
                              help="Directory to download photos to (optional)")

    # --- pipeline (NEW: end-to-end) ---
    pipe_cmd = subparsers.add_parser("pipeline",
                                      help="End-to-end: search -> scrape -> parse -> download")
    pipe_cmd.add_argument("--query", required=True,
                           help="Property address or MLS number")
    pipe_cmd.add_argument("--output-dir", required=True,
                           help="Output directory for all files")
    pipe_cmd.add_argument("--region", type=int, default=None,
                           help="Redfin region code (auto-detected if not set)")
    pipe_cmd.add_argument("--max-photos", type=int, default=50,
                           help="Max photo indices to probe (default: 50)")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    if args.command == "search":
        query = args.query
        if args.site:
            query = f"{query} site:{args.site}"
        results = firecrawl_search(query, limit=args.limit)
        print(json.dumps(results, indent=2))

    elif args.command == "scrape":
        data = firecrawl_scrape(args.url)
        if not data:
            sys.exit(1)
        markdown = data.get("markdown", "")
        if args.output:
            os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
            with open(args.output, "w") as f:
                f.write(markdown)
            print(f"Scraped markdown written to {args.output} ({len(markdown)} chars)")
        else:
            print(markdown)

    elif args.command == "parse":
        if args.input == "-":
            text = sys.stdin.read()
        else:
            with open(args.input) as f:
                text = f.read()

        data = parse_redfin_markdown(text)
        if args.source_url:
            data["source_url"] = args.source_url

        if args.output:
            os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
            with open(args.output, "w") as f:
                json.dump(data, f, indent=2)
            print(f"Property data written to {args.output}")
        else:
            print(json.dumps(data, indent=2))

    elif args.command == "download-photos":
        photos = discover_redfin_photos(args.mls, region=args.region,
                                         max_photos=args.max_photos)
        if not photos:
            print("ERROR: No photos found", file=sys.stderr)
            sys.exit(1)

        photo_dir = os.path.join(args.output_dir, "photos")
        downloaded = download_photos(photos, photo_dir)

        result = {"photos": downloaded, "photo_count": len(downloaded)}
        print(json.dumps(result, indent=2))

    elif args.command == "full":
        with open(args.input) as f:
            text = f.read()

        data = parse_redfin_markdown(text)
        if args.source_url:
            data["source_url"] = args.source_url

        mls = args.mls or data.get("mls_number")
        if not mls:
            print("ERROR: MLS number not found and not provided via --mls",
                  file=sys.stderr)
            sys.exit(1)

        data["mls_number"] = mls

        photos = discover_redfin_photos(mls, region=args.region,
                                         max_photos=args.max_photos)

        if photos:
            photo_dir = os.path.join(args.output_dir, "photos")
            downloaded = download_photos(photos, photo_dir)
            data["photos"] = downloaded
            data["photo_count"] = len(downloaded)
        else:
            print("  No CDN photos found, trying URL extraction from markdown...")
            urls = extract_photo_urls_from_markdown(text)
            if urls:
                photo_dir = os.path.join(args.output_dir, "photos")
                os.makedirs(photo_dir, exist_ok=True)
                downloaded = []
                for i, url in enumerate(urls):
                    filename = f"photo_{i:02d}.jpg"
                    output_path = os.path.join(photo_dir, filename)
                    if download_file(url, output_path):
                        downloaded.append({
                            "index": i, "url": url,
                            "path": os.path.join("photos", filename),
                            "abs_path": os.path.abspath(output_path),
                            "type": "extracted"
                        })
                data["photos"] = downloaded
                data["photo_count"] = len(downloaded)
            else:
                data["photos"] = []
                data["photo_count"] = 0

        output_json = os.path.join(args.output_dir, "property_data.json")
        os.makedirs(args.output_dir, exist_ok=True)
        with open(output_json, "w") as f:
            json.dump(data, f, indent=2)
        print(f"\nProperty data written to {output_json}")
        print(json.dumps(data, indent=2))

    elif args.command == "extract-urls":
        with open(args.input) as f:
            text = f.read()

        urls = extract_photo_urls_from_markdown(text)
        print(f"Found {len(urls)} photo URLs:")
        for i, url in enumerate(urls):
            print(f"  [{i}] {url}")

        if args.output_dir and urls:
            photo_dir = os.path.join(args.output_dir, "photos")
            os.makedirs(photo_dir, exist_ok=True)
            for i, url in enumerate(urls):
                filename = f"photo_{i:02d}.jpg"
                output_path = os.path.join(photo_dir, filename)
                download_file(url, output_path)

    elif args.command == "pipeline":
        result = run_pipeline(
            query=args.query,
            output_dir=args.output_dir,
            region=args.region,
            max_photos=args.max_photos,
        )
        if not result:
            sys.exit(1)


if __name__ == "__main__":
    main()
