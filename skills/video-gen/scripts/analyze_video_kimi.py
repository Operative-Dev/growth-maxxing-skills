#!/usr/bin/env python3
"""
Analyze a video using Kimi K2.5 via Alibaba Coding API.
Sends the full video to Kimi for frame-by-frame breakdown, text overlay strategy,
and virality analysis. Uses OpenAI-compatible endpoint with video_url content type.
"""

import argparse
import base64
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import get_video_info, upload_to_supabase


ANALYSIS_PROMPT = """Analyze this video in detail for recreation as an AI-generated video. Provide your analysis in the following structured format:

## 1. FRAME-BY-FRAME BREAKDOWN

Break the video into key moments (roughly every 1-2 seconds). For each moment describe:
- Timestamp (approximate)
- What the subject is doing (exact body position, posture)
- What BOTH hands are doing specifically (right hand and left hand separately)
- Camera angle and any movement
- Notable objects in frame
- Any changes from the previous moment

## 2. SCENE COMPOSITION & CAMERA WORK

- Camera angle (wide, medium, close-up)
- Camera height (table level, chest height, eye level, etc.)
- Camera movement or stability throughout
- Framing and composition rules being used
- Depth of field / focus

## 3. TEXT OVERLAY STRATEGY

Suggest text overlays that would make this video engaging for social media. EXCLUDE any usernames, social platform handles, or platform-specific watermarks. Focus on:
- A main caption/hook text (the "POV:" or attention-grabbing text)
- Suggested position (top, center, bottom)
- Suggested timing (when to show/hide)
- Font style recommendations (bold, outline, size relative to frame)
- Any secondary text that would add humor or context
- Consider what makes text overlays go viral (relatability, humor, unexpected twist)

## 4. VIRAL TRAIT REPORT

NOTE: Before analyzing virality, search your knowledge for relevant cultural context, current social media trends, meme formats, and any real-world events or references that may inform why this video resonates. Ground your analysis in specific trend names, platform dynamics, and cultural moments rather than generic observations.

Analyze the viral DNA of this video. For each trait below, explain what it is, why it works, and provide an "Extractable Trait" — a reusable principle that can be applied to recreate this video or make similar content.

### Trait 1: [Cultural Moment / Trend Name]
What trend or cultural moment does this tap into? What broader context makes it timely? Name the specific trend, meme format, or cultural reference if identifiable.
**Extractable Trait:** [One-line reusable principle]

### Trait 2: [POV / Camera Psychology]
How does the camera perspective create immersion? What emotional effect does the framing have? Consider whether the viewer feels like a participant, observer, or voyeur.
**Extractable Trait:** [One-line reusable principle]

### Trait 3: [Hook Architecture]
How does the first 1-3 seconds grab attention? What information is immediately visible? What creates the "wait, what?" moment that stops the scroll?
**Extractable Trait:** [One-line reusable principle]

### Trait 4: [Aesthetic Contrast / Visual Tension]
What visual elements create tension or interest? Lighting, color temperature, setting contradictions? What is unexpected about the visual composition?
**Extractable Trait:** [One-line reusable principle]

### Trait 5: [Motion & Retention]
How does movement/pacing keep viewers watching? What makes the video have high completion rate? Is there a progression, escalation, or reveal that rewards staying?
**Extractable Trait:** [One-line reusable principle]

### Trait 6: [Niche Specificity + Broad Resonance]
What specific references hook a niche audience? What universal emotion makes it shareable beyond that niche? How does it balance insider knowledge with mainstream appeal?
**Extractable Trait:** [One-line reusable principle]

### Trait 7: [Power Dynamic / Humor Mechanic]
What social/power dynamic creates the humor or emotional tension? What subverts expectations? What role does status, competence, or social hierarchy play?
**Extractable Trait:** [One-line reusable principle]

### Viral Checklist Summary

| Trait | Implementation |
|-------|---------------|
| Format | [What content format is this — POV, skit, reaction, transformation, etc.] |
| Camera | [Angle, movement style, and perspective choice] |
| Lighting | [Type, mood, and how it serves the content] |
| Action | [Core action or behavior shown] |
| Foreground | [What dominates the visual frame] |
| Narrative | [Story arc or comedic structure in one line] |
| Duration | [Length and whether it feels complete or loops] |
| Hook | [The scroll-stopping element in one line] |

### Core Viral Insight
One sentence capturing the fundamental reason this video works — the single insight a creator would need to understand to replicate its success in a completely different context.

## 5. SUBJECT & MOTION DETAILS

- Subject description (clothing, hair, build, distinguishing features)
- Movement quality (smooth, deliberate, fast, casual)
- Gesture patterns and body language
- Facial expressions if visible

## 6. ENVIRONMENT & LIGHTING

- Setting description (room type, decor, objects)
- Lighting type and direction (warm, cool, overhead, ambient)
- Color palette
- Objects that anchor the scene (should persist throughout)

## 7. RECREATION PROMPTS SUGGESTION

Based on your analysis, suggest:
- A single flowing prompt (80-120 words) for recreating this as one continuous 15-second AI video
- Three separate 5-second segment prompts if the video has distinct activity phases
- The ideal negative prompt to prevent common AI video artifacts

Be extremely detailed and specific. This analysis will be used to generate AI video prompts."""


def load_alibaba_config():
    """Load Alibaba Coding API credentials from env or .env.local."""
    api_key = os.environ.get("ALIBABA_CODING_API_KEY")
    base_url = os.environ.get("ALIBABA_CODING_BASE_URL")

    if not api_key or not base_url:
        # Search for .env.local
        search_dir = os.getcwd()
        for _ in range(5):
            env_file = os.path.join(search_dir, ".env.local")
            if os.path.exists(env_file):
                with open(env_file) as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("ALIBABA_CODING_API_KEY=") and not api_key:
                            api_key = line.split("=", 1)[1].strip().strip('"').strip("'")
                        elif line.startswith("ALIBABA_CODING_BASE_URL=") and not base_url:
                            base_url = line.split("=", 1)[1].strip().strip('"').strip("'")
            parent = os.path.dirname(search_dir)
            if parent == search_dir:
                break
            search_dir = parent

    if not api_key:
        print("ERROR: ALIBABA_CODING_API_KEY not found. Set env var or add to .env.local",
              file=sys.stderr)
        sys.exit(1)

    if not base_url:
        base_url = "https://coding-intl.dashscope.aliyuncs.com/apps/anthropic"

    return api_key, base_url


def derive_openai_url(anthropic_url):
    """Derive OpenAI-compatible URL from Anthropic-compatible URL."""
    # https://coding-intl.dashscope.aliyuncs.com/apps/anthropic
    # -> https://coding-intl.dashscope.aliyuncs.com/v1
    if "/apps/anthropic" in anthropic_url:
        return anthropic_url.replace("/apps/anthropic", "/v1")
    return anthropic_url


def _upload_to_cdn(file_path, timeout=60):
    """Upload a file to CDN and return a public URL.

    Priority order:
    1. Supabase Storage (24ms from Hetzner VPS, reliable from Alibaba Singapore)
    2. Catbox (fallback, unreliable from Alibaba Singapore — causes timeouts)

    Returns None if all uploads fail (caller should fall back to base64).
    """
    import requests

    # 1. Try Supabase first (preferred — fast and reliable globally)
    supabase_url = upload_to_supabase(file_path, bucket="media")
    if supabase_url:
        return supabase_url

    # 2. Fallback to catbox
    try:
        fname = os.path.basename(file_path)
        print(f"  Supabase unavailable, trying catbox CDN...")
        start = time.time()
        with open(file_path, "rb") as f:
            resp = requests.post(
                "https://litterbox.catbox.moe/resources/internals/api.php",
                files={"fileToUpload": (fname, f)},
                data={"reqtype": "fileupload", "time": "24h"},
                timeout=timeout,
            )
        elapsed = time.time() - start
        if resp.status_code == 200 and resp.text.startswith("http"):
            url = resp.text.strip()
            print(f"  Uploaded to catbox in {elapsed:.1f}s: {url}")
            return url
        else:
            print(f"  Catbox upload failed: {resp.status_code} {resp.text[:200]}")
            return None
    except Exception as e:
        print(f"  Catbox upload failed: {e}")
        return None


def analyze_video(video_path, output_dir):
    """Send video to Kimi K2.5 for comprehensive analysis."""
    import requests

    api_key, base_url = load_alibaba_config()
    openai_url = derive_openai_url(base_url)

    info = get_video_info(video_path)
    file_size_mb = os.path.getsize(video_path) / 1024 / 1024

    print(f"{'='*60}")
    print(f"KIMI K2.5 VIDEO ANALYSIS")
    print(f"{'='*60}")
    print(f"  Video: {video_path}")
    print(f"  Size: {file_size_mb:.1f} MB")
    print(f"  Duration: {info['duration']:.1f}s | {info['width']}x{info['height']} | {info['fps']}fps")
    print(f"  API: {openai_url}")

    if file_size_mb > 95:
        print("  WARNING: Video is very large (>95MB). Consider trimming or compressing.",
              file=sys.stderr)

    ext = os.path.splitext(video_path)[1].lstrip(".")
    if ext == "":
        ext = "mp4"

    # Upload to CDN first, then pass URL to Kimi.
    # Priority: Supabase (fast, reliable globally) > Catbox (fallback) > base64 (last resort).
    # Alibaba Singapore times out fetching from Catbox, so Supabase is strongly preferred.
    video_url = _upload_to_cdn(video_path)

    # Always prepare base64 as fallback for the Anthropic format path
    video_b64 = None

    if video_url:
        print(f"  Using CDN URL: {video_url}")
        video_content = {
            "type": "video_url",
            "video_url": {"url": video_url}
        }
    else:
        # Fallback to base64 inline if all CDN uploads fail
        print(f"  All CDN uploads failed, falling back to base64 inline...")
        print(f"  Encoding video to base64...")
        with open(video_path, "rb") as f:
            video_data = f.read()
        video_b64 = base64.b64encode(video_data).decode("utf-8")
        print(f"  Encoded: {len(video_b64) // 1024} KB base64")
        video_content = {
            "type": "video_url",
            "video_url": {"url": f"data:video/{ext};base64,{video_b64}"}
        }

    # Build the request - OpenAI-compatible format with video_url
    endpoint = f"{openai_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": "claude-code",
    }

    payload = {
        "model": "kimi-k2.5",
        "messages": [
            {
                "role": "user",
                "content": [
                    video_content,
                    {
                        "type": "text",
                        "text": ANALYSIS_PROMPT
                    }
                ]
            }
        ],
        "max_tokens": 16384,
        "temperature": 0.6,
    }

    print(f"  Sending to Kimi K2.5 (this may take 1-3 minutes)...")
    start = time.time()

    try:
        response = requests.post(
            endpoint,
            headers=headers,
            json=payload,
            timeout=300,  # 5 minute timeout for video analysis
        )
    except requests.exceptions.Timeout:
        print("  ERROR: Request timed out after 5 minutes", file=sys.stderr)
        sys.exit(1)
    except requests.exceptions.ConnectionError as e:
        print(f"  ERROR: Connection failed: {e}", file=sys.stderr)
        sys.exit(1)

    elapsed = time.time() - start
    print(f"  Response received in {elapsed:.0f}s (status: {response.status_code})")

    if response.status_code != 200:
        print(f"  ERROR: API returned status {response.status_code}", file=sys.stderr)
        print(f"  Response: {response.text[:1000]}", file=sys.stderr)

        # If Anthropic-compatible format needed, try that as fallback
        if response.status_code in (400, 404, 422):
            print(f"\n  Trying Anthropic-compatible format as fallback...")
            # Encode to base64 if not already done (CDN path skips encoding)
            if video_b64 is None:
                print(f"  Encoding video to base64 for Anthropic format...")
                with open(video_path, "rb") as f:
                    video_b64 = base64.b64encode(f.read()).decode("utf-8")
                print(f"  Encoded: {len(video_b64) // 1024} KB base64")
            return analyze_video_anthropic_format(
                video_path, video_b64, ext, api_key, base_url, output_dir, info
            )
        sys.exit(1)

    result = response.json()
    analysis_text = result.get("choices", [{}])[0].get("message", {}).get("content", "")

    if not analysis_text:
        print(f"  ERROR: Empty response from Kimi. Full response: {json.dumps(result)[:500]}",
              file=sys.stderr)
        sys.exit(1)

    # Save analysis
    os.makedirs(output_dir, exist_ok=True)
    analysis_path = os.path.join(output_dir, "kimi_analysis.md")
    with open(analysis_path, "w") as f:
        f.write(analysis_text)

    # Also save as JSON with metadata
    analysis_json_path = os.path.join(output_dir, "kimi_analysis.json")
    analysis_data = {
        "model": "kimi-k2.5",
        "video_path": os.path.abspath(video_path),
        "video_duration": info["duration"],
        "video_resolution": f"{info['width']}x{info['height']}",
        "analysis_time_s": round(elapsed, 1),
        "analysis": analysis_text,
        "usage": result.get("usage", {}),
    }
    with open(analysis_json_path, "w") as f:
        json.dump(analysis_data, f, indent=2)

    word_count = len(analysis_text.split())
    print(f"  Analysis: {word_count} words")
    print(f"  Saved: {analysis_path}")
    print(f"  Saved: {analysis_json_path}")

    if result.get("usage"):
        usage = result["usage"]
        print(f"  Tokens: {usage.get('prompt_tokens', '?')} in / {usage.get('completion_tokens', '?')} out")

    print(json.dumps(analysis_data))
    return analysis_data


def analyze_video_anthropic_format(video_path, video_b64, ext, api_key, base_url, output_dir, info):
    """Fallback: try Anthropic Messages API format."""
    import requests

    # Anthropic-compatible endpoint
    endpoint = f"{base_url}/v1/messages"
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
        "User-Agent": "claude-code",
    }

    media_type = f"video/{ext}" if ext != "mp4" else "video/mp4"

    payload = {
        "model": "kimi-k2.5",
        "max_tokens": 16384,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "video",
                        "source": {
                            "type": "base64",
                            "media_type": media_type,
                            "data": video_b64,
                        }
                    },
                    {
                        "type": "text",
                        "text": ANALYSIS_PROMPT
                    }
                ]
            }
        ],
    }

    print(f"  Sending via Anthropic format to {endpoint}...")
    start = time.time()

    try:
        response = requests.post(endpoint, headers=headers, json=payload, timeout=300)
    except requests.exceptions.Timeout:
        print("  ERROR: Request timed out", file=sys.stderr)
        sys.exit(1)

    elapsed = time.time() - start
    print(f"  Response received in {elapsed:.0f}s (status: {response.status_code})")

    if response.status_code != 200:
        print(f"  ERROR: Anthropic format also failed (status {response.status_code})",
              file=sys.stderr)
        print(f"  Response: {response.text[:1000]}", file=sys.stderr)
        sys.exit(1)

    result = response.json()

    # Anthropic format returns content as array of blocks
    content_blocks = result.get("content", [])
    analysis_text = ""
    for block in content_blocks:
        if block.get("type") == "text":
            analysis_text += block.get("text", "")

    if not analysis_text:
        print(f"  ERROR: Empty response. Full: {json.dumps(result)[:500]}", file=sys.stderr)
        sys.exit(1)

    # Save analysis
    os.makedirs(output_dir, exist_ok=True)
    analysis_path = os.path.join(output_dir, "kimi_analysis.md")
    with open(analysis_path, "w") as f:
        f.write(analysis_text)

    analysis_json_path = os.path.join(output_dir, "kimi_analysis.json")
    analysis_data = {
        "model": "kimi-k2.5",
        "api_format": "anthropic",
        "video_path": os.path.abspath(video_path),
        "video_duration": info["duration"],
        "video_resolution": f"{info['width']}x{info['height']}",
        "analysis_time_s": round(elapsed, 1),
        "analysis": analysis_text,
        "usage": result.get("usage", {}),
    }
    with open(analysis_json_path, "w") as f:
        json.dump(analysis_data, f, indent=2)

    word_count = len(analysis_text.split())
    print(f"  Analysis: {word_count} words")
    print(f"  Saved: {analysis_path}")
    print(f"  Saved: {analysis_json_path}")

    print(json.dumps(analysis_data))
    return analysis_data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Analyze video with Kimi K2.5 via Alibaba Coding API"
    )
    parser.add_argument("video_path", help="Path to the video file")
    parser.add_argument("output_dir", help="Directory to save analysis results")
    args = parser.parse_args()

    if not os.path.exists(args.video_path):
        print(f"ERROR: Video not found: {args.video_path}", file=sys.stderr)
        sys.exit(1)

    analyze_video(args.video_path, args.output_dir)
