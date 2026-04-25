#!/usr/bin/env python3
"""
Build overlay config for property showcase videos.

Default: clean data-only overlays (address, price, beds/baths/sqft).
Optional: --hook flag generates a creative attention-grabbing hook via Qwen LLM.

Usage:
    # Data-only (default):
    python3 build_property_overlays.py \
        --property-data property_data.json \
        --output overlay_config.json

    # With LLM-generated hook:
    python3 build_property_overlays.py \
        --property-data property_data.json \
        --output overlay_config.json \
        --hook

    # With custom hook text:
    python3 build_property_overlays.py \
        --property-data property_data.json \
        --output overlay_config.json \
        --hook-text "sf dream under 2m"
"""

import argparse
import json
import os
import random
import sys
import urllib.request
import urllib.error


def load_api_config():
    """Load the Bailian API key and base URL from environment or .env.local."""
    api_key = os.environ.get("ALIBABA_CODING_API_KEY", "")
    base_url = os.environ.get("ALIBABA_CODING_BASE_URL", "")

    for env_file in [".env.local", os.path.expanduser("~/.env.local")]:
        if os.path.exists(env_file) and (not api_key or not base_url):
            with open(env_file) as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("#") or "=" not in line:
                        continue
                    key, val = line.split("=", 1)
                    key = key.strip()
                    val = val.strip().strip('"').strip("'")
                    if key == "ALIBABA_CODING_API_KEY" and not api_key:
                        api_key = val
                    elif key == "ALIBABA_CODING_BASE_URL" and not base_url:
                        base_url = val

    if not base_url or "anthropic" in base_url:
        base_url = "https://coding-intl.dashscope.aliyuncs.com/v1"

    return api_key, base_url


def call_chat_completion(api_key, base_url, model, messages, max_tokens=512):
    """Call OpenAI-compatible chat completions endpoint."""
    url = f"{base_url.rstrip('/')}/chat/completions"

    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.9,
    }

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            return result["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        print(f"ERROR: Chat API returned {e.code}: {body[:500]}", file=sys.stderr)
        return None
    except Exception as e:
        print(f"ERROR: Chat API call failed: {e}", file=sys.stderr)
        return None


def generate_property_hook(property_data, model="qwen3.5-plus"):
    """Generate a creative hook for a property video using Qwen LLM.

    Returns hook text string, or None on failure.
    """
    api_key, base_url = load_api_config()
    if not api_key:
        print("WARNING: No ALIBABA_CODING_API_KEY found, skipping hook generation",
              file=sys.stderr)
        return None

    address = property_data.get("address", "unknown")
    price = property_data.get("price", "?")
    beds = property_data.get("beds", "?")
    baths = property_data.get("baths", "?")
    sqft = property_data.get("sqft", "?")
    desc = property_data.get("description", "")[:200]
    prop_type = property_data.get("property_type", "home")
    features = property_data.get("features", [])
    status = property_data.get("status", "")

    # Randomize angle for variety
    angles = [
        "focus on the lifestyle — who lives here, what mornings look like",
        "focus on the deal — make it sound like a steal or rare find",
        "focus on the flex — luxury, envy, dream home energy",
        "focus on the location — neighborhood, city, vibe of the area",
        "focus on the transformation — what this home could become",
        "focus on the emotional hook — home is where the heart is, new chapter",
        "focus on the curiosity gap — make viewers NEED to see inside",
        "focus on the specific standout feature — kitchen, view, yard, etc",
    ]
    chosen_angle = random.choice(angles)

    prompt = f"""You write viral TikTok real estate captions. Generate ONE punchy hook for a property showcase video.

Property details:
- Address: {address}
- Price: {price}
- Type: {prop_type}
- {beds} beds, {baths} baths, {sqft} sqft
- Features: {', '.join(features) if features else 'N/A'}
- Status: {status}
- Description: {desc}

Creative direction: {chosen_angle}

Generate ONLY the hook text (no JSON, no quotes, no explanation).

RULES:
- Max 35 characters, all lowercase, no period
- Must make someone STOP scrolling
- Be specific to THIS property — not generic
- NEVER use: "dream home", "must see", "won't last", "tour this", "check out"
- Think more like: "sf for under 2m exists", "3 beds with that view?", "the kitchen that sold me", "starter home or forever home"
- One line only"""

    print(f"  Generating hook via {model}...")
    print(f"  Angle: {chosen_angle}")

    response = call_chat_completion(api_key, base_url, model, [
        {"role": "user", "content": prompt}
    ])

    if not response:
        return None

    # Clean up response
    hook = response.strip().strip('"').strip("'").lower().rstrip(".")
    # Truncate if too long
    if len(hook) > 40:
        hook = hook[:37] + "..."

    print(f"  Hook: \"{hook}\"")
    return hook


def format_address_overlay(address):
    """Format address into two lines: street / city, state zip."""
    if not address:
        return "Property Tour"

    # Split on comma — typically "123 Main St, City, ST 12345"
    parts = [p.strip() for p in address.split(",")]
    if len(parts) >= 3:
        street = parts[0]
        city_state_zip = ", ".join(parts[1:])
        return f"{street}\\n{city_state_zip}"
    elif len(parts) == 2:
        return f"{parts[0]}\\n{parts[1]}"
    else:
        return address


def format_price(price):
    """Format price for display."""
    if not price:
        return None
    # Already formatted like "$1,200,000"
    if price.startswith("$"):
        return price
    return f"${price}"


def format_stats(data):
    """Format beds/baths/sqft stats line."""
    parts = []
    if data.get("beds") is not None:
        parts.append(f"{data['beds']} BD")
    if data.get("baths") is not None:
        parts.append(f"{data['baths']} BA")
    if data.get("sqft") is not None:
        parts.append(f"{data['sqft']:,} SF")
    return " | ".join(parts) if parts else None


def build_overlay_config(property_data, style="modern", hook_text=None,
                         duration_per_image=1.5, num_photos=None):
    """Build overlay config for property video.

    Args:
        property_data: Dict with address, price, beds, baths, sqft, etc.
        style: "modern", "classic", or "minimal"
        hook_text: Optional hook text (from LLM or user)
        duration_per_image: Seconds per photo (for calculating total duration)
        num_photos: Number of photos (for calculating total duration)
    """
    overlays = []

    # Calculate approximate video duration
    total_duration = 999  # Use 999 as "entire video" shorthand
    if num_photos and duration_per_image:
        total_duration = num_photos * duration_per_image

    # Style configs
    styles = {
        "modern": {"addr_size": 44, "price_size": 56, "stats_size": 36, "hook_size": 42},
        "classic": {"addr_size": 42, "price_size": 48, "stats_size": 34, "hook_size": 40},
        "minimal": {"addr_size": 40, "price_size": 52, "stats_size": 0, "hook_size": 38},
    }
    s = styles.get(style, styles["modern"])

    # Hook (optional) — at very top if present, pushes address down
    if hook_text:
        overlays.append({
            "text": hook_text,
            "font_size": s["hook_size"],
            "position": "center_top",
            "start": 0,
            "end": total_duration,
        })
        # Address goes slightly lower when hook is present
        addr_position = "center"
        addr_start = 0
        addr_end = 4  # Flash address briefly
    else:
        addr_position = "center_top"
        addr_start = 0
        addr_end = total_duration

    # Address
    address_text = format_address_overlay(property_data.get("address"))
    overlays.append({
        "text": address_text,
        "font_size": s["addr_size"],
        "position": addr_position,
        "start": addr_start,
        "end": addr_end,
    })

    # Price — always at bottom, always visible
    price_text = format_price(property_data.get("price"))
    if price_text:
        overlays.append({
            "text": price_text,
            "font_size": s["price_size"],
            "position": "center_bottom",
            "start": 0,
            "end": total_duration,
        })

    # Stats — flash briefly at start (not for minimal style)
    if s["stats_size"] > 0:
        stats_text = format_stats(property_data)
        if stats_text:
            overlays.append({
                "text": stats_text,
                "font_size": s["stats_size"],
                "position": "center",
                "start": 0,
                "end": 3,
            })

        # Classic style: also show lot size and year built
        if style == "classic":
            extra_parts = []
            if property_data.get("lot_size"):
                extra_parts.append(f"Lot: {property_data['lot_size']}")
            if property_data.get("year_built"):
                extra_parts.append(f"Built: {property_data['year_built']}")
            if extra_parts:
                overlays.append({
                    "text": " | ".join(extra_parts),
                    "font_size": s["stats_size"] - 2,
                    "position": "center",
                    "start": 3,
                    "end": 6,
                })

    return {
        "overlays": overlays,
        "_metadata": {
            "style": style,
            "has_hook": hook_text is not None,
            "hook_text": hook_text,
            "address": property_data.get("address"),
            "price": property_data.get("price"),
        }
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Build overlay config for property showcase videos"
    )
    parser.add_argument("--property-data", required=True,
                        help="Path to property_data.json")
    parser.add_argument("--output", required=True,
                        help="Output overlay_config.json path")
    parser.add_argument("--style", default="modern",
                        choices=["modern", "classic", "minimal"],
                        help="Overlay style (default: modern)")
    parser.add_argument("--hook", action="store_true",
                        help="Generate a creative hook via LLM")
    parser.add_argument("--hook-text", default=None,
                        help="Use this exact hook text (skip LLM)")
    parser.add_argument("--duration-per-image", type=float, default=1.5,
                        help="Seconds per photo (default: 1.5)")
    parser.add_argument("--num-photos", type=int, default=None,
                        help="Number of photos (for duration calculation)")
    parser.add_argument("--model", default="qwen3.5-plus",
                        help="LLM model for hook generation (default: qwen3.5-plus)")

    args = parser.parse_args()

    # Load property data
    with open(args.property_data) as f:
        property_data = json.load(f)

    print(f"Property: {property_data.get('address', 'N/A')}")
    print(f"Price: {property_data.get('price', 'N/A')}")
    print(f"Style: {args.style}")

    # Auto-detect num_photos from property data
    num_photos = args.num_photos
    if num_photos is None:
        num_photos = property_data.get("photo_count", 20)

    # Generate hook if requested
    hook_text = args.hook_text
    if args.hook and not hook_text:
        hook_text = generate_property_hook(property_data, model=args.model)
        if not hook_text:
            print("  Hook generation failed, proceeding without hook", file=sys.stderr)

    # Build config
    config = build_overlay_config(
        property_data,
        style=args.style,
        hook_text=hook_text,
        duration_per_image=args.duration_per_image,
        num_photos=num_photos,
    )

    # Write output
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, "w") as f:
        json.dump(config, f, indent=2)

    # Summary
    print(f"\nOverlay config written to {args.output}")
    print(f"  Overlays: {len(config['overlays'])}")
    print(f"  Hook: {'\"' + hook_text + '\"' if hook_text else 'none'}")
    for ov in config["overlays"]:
        print(f"  [{ov['position']}] \"{ov['text']}\" (size={ov['font_size']}, {ov['start']}-{ov['end']}s)")

    print(f"\n{json.dumps(config, indent=2)}")
