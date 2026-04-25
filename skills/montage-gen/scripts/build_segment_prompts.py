#!/usr/bin/env python3
"""
Structure prompt templates for montage segment generation.

Combines Kimi analysis data, segment manifest, client context, and user notes
into a template JSON that Claude fills in with actual prompts. Does NOT call
any LLM — it prepares the structured data for Claude to complete.
"""

import argparse
import json
import os
import sys


def build_segment_prompts(manifest_path, kimi_analysis_path=None,
                          client_context_path=None, user_notes=None,
                          output_path=None, generate_duration=5):
    """Build prompt templates from segment manifest and analysis data.

    Args:
        manifest_path: Path to segment_manifest.json
        kimi_analysis_path: Path to kimi_analysis.json (optional but recommended)
        client_context_path: Path to client_context.json (optional)
        user_notes: User customization notes string (optional)
        output_path: Where to write prompts_template.json
        generate_duration: WAN generation duration per segment in seconds (default: 5)

    Returns:
        Dict with template data on success, None on failure
    """
    # Load manifest
    with open(manifest_path) as f:
        manifest = json.load(f)

    print(f"{'='*60}")
    print(f"BUILD SEGMENT PROMPT TEMPLATES")
    print(f"{'='*60}")
    print(f"  Segments: {manifest['segment_count']}")
    print(f"  Generate duration: {generate_duration}s per segment")

    # Load Kimi analysis if provided
    kimi_data = None
    kimi_text = None
    if kimi_analysis_path and os.path.exists(kimi_analysis_path):
        with open(kimi_analysis_path) as f:
            kimi_data = json.load(f)
        kimi_text = kimi_data.get("analysis", "")
        print(f"  Kimi analysis: {len(kimi_text)} chars")
    else:
        print(f"  Kimi analysis: not provided")

    # Load client context if provided
    client_context = None
    if client_context_path and os.path.exists(client_context_path):
        with open(client_context_path) as f:
            client_context = json.load(f)
        print(f"  Client: {client_context.get('brand_name', 'unnamed')}")
    else:
        print(f"  Client context: not provided")

    if user_notes:
        print(f"  User notes: {user_notes[:100]}{'...' if len(user_notes) > 100 else ''}")

    # Extract relevant sections from Kimi analysis
    kimi_sections = _parse_kimi_sections(kimi_text) if kimi_text else {}

    # Build template for each segment
    templates = []
    for seg in manifest["segments"]:
        idx = seg["index"]

        # Determine the conditioning frame path
        frame_key = "cleaned_frame" if seg.get("cleaned_frame") else "reference_frame"
        frame_path = seg.get(frame_key)

        template = {
            "index": idx,
            "segment_id": f"seg_{idx+1:02d}",
            "start": seg["start"],
            "end": seg["end"],
            "duration": seg["duration"],
            "trim_duration": seg["duration"],
            "generate_duration": generate_duration,
            "reference_frame": seg.get("reference_frame"),
            "cleaned_frame": seg.get("cleaned_frame"),
            "conditioning_frame": frame_path,
            # Context for prompt writing
            "kimi_context": _get_segment_kimi_context(
                idx, seg["start"], seg["end"], kimi_sections
            ),
            "client_context": _format_client_context(client_context) if client_context else None,
            "user_notes": user_notes,
            # Prompt template (Claude fills these in)
            "prompt": "",
            "prompt_template": (
                "Static overhead shot, [angle] degrees, locked camera, no zoom or pan. "
                "[Food description + user customization] on [plate/surface]. "
                "[Lighting]. Subtle steam rising, slight glistening on fresh ingredients. "
                "Shallow depth of field, iPhone photography aesthetic. "
                "No hands, no people, no text, no watermarks."
            ),
        }

        templates.append(template)

    # Build the output structure
    negative_prompt = (
        "camera movement, zoom, camera pan, close-up, camera shift, "
        "morphing, object warping, sudden jerky movement, frozen pose, motion blur, "
        "hands, people, fingers, face, "
        "text, words, letters, logos, watermarks, subtitles, captions, phantom text, random characters, "
        "unrealistic physics, floating objects, sprouting foam, exploding liquids, unnatural liquid motion, "
        "low quality, worst quality, blurry, defects, overexposed, underexposed"
    )

    output = {
        "source_video": manifest["source_video"],
        "segment_count": manifest["segment_count"],
        "total_duration": manifest["duration"],
        "generate_duration": generate_duration,
        "negative_prompt": negative_prompt,
        "client_context": client_context,
        "user_notes": user_notes,
        "kimi_summary": kimi_sections.get("environment_lighting", ""),
        "segments": templates,
    }

    # Write output
    if not output_path:
        output_path = os.path.join(
            os.path.dirname(manifest_path), "prompts_template.json"
        )

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(output, f, indent=2)

    print(f"\n  Templates written: {len(templates)}")
    print(f"  Output: {output_path}")
    print(f"  Negative prompt: {len(negative_prompt)} chars")
    if client_context:
        print(f"  Brand: {client_context.get('brand_name', 'N/A')}")
        print(f"  Tone: {client_context.get('tone', 'N/A')}")
    print(f"\n{'='*60}")
    print(f"NEXT: Claude reviews frames + templates, fills in 'prompt' field for each segment")
    print(f"{'='*60}")

    print(json.dumps(output))
    return output


def _parse_kimi_sections(kimi_text):
    """Parse Kimi analysis text into named sections.

    Returns dict mapping section name -> section text.
    """
    sections = {}
    current_section = None
    current_lines = []

    for line in kimi_text.split("\n"):
        # Detect section headers (## 1. FRAME-BY-FRAME, ## 2. SCENE COMPOSITION, etc.)
        if line.startswith("## "):
            if current_section:
                sections[current_section] = "\n".join(current_lines).strip()
            # Normalize section name
            header = line.lstrip("#").strip()
            if "FRAME" in header.upper():
                current_section = "frame_breakdown"
            elif "CAMERA" in header.upper() or "SCENE COMPOSITION" in header.upper():
                current_section = "camera_scene"
            elif "TEXT" in header.upper() and "OVERLAY" in header.upper():
                current_section = "text_overlay"
            elif "VIRAL" in header.upper():
                current_section = "viral_traits"
            elif "SUBJECT" in header.upper() or "MOTION" in header.upper():
                current_section = "subject_motion"
            elif "ENVIRONMENT" in header.upper() or "LIGHTING" in header.upper():
                current_section = "environment_lighting"
            elif "RECREATION" in header.upper() or "PROMPT" in header.upper():
                current_section = "recreation_prompts"
            else:
                current_section = header.lower().replace(" ", "_")[:30]
            current_lines = []
        elif current_section:
            current_lines.append(line)

    if current_section:
        sections[current_section] = "\n".join(current_lines).strip()

    return sections


def _get_segment_kimi_context(index, start, end, kimi_sections):
    """Extract relevant Kimi context for a specific segment based on timing.

    Returns a dict with relevant excerpts from Kimi's analysis.
    """
    context = {}

    # Get frame breakdown lines that fall within this segment's time range
    frame_breakdown = kimi_sections.get("frame_breakdown", "")
    if frame_breakdown:
        relevant_lines = []
        for line in frame_breakdown.split("\n"):
            # Look for timestamp references like "0.5s", "1-2s", etc.
            line_lower = line.lower()
            if any(f"{t}" in line_lower for t in
                   [f"{start:.0f}s", f"{start:.1f}s", f"timestamp", f"moment"]):
                relevant_lines.append(line)
            elif not relevant_lines and index == 0 and ("first" in line_lower or "opening" in line_lower):
                relevant_lines.append(line)
        context["frame_notes"] = "\n".join(relevant_lines) if relevant_lines else ""

    # Camera and scene info (applies to all segments)
    context["camera_scene"] = kimi_sections.get("camera_scene", "")

    # Lighting info (applies to all segments)
    context["environment_lighting"] = kimi_sections.get("environment_lighting", "")

    # Recreation prompt suggestions
    context["recreation_prompts"] = kimi_sections.get("recreation_prompts", "")

    return context


def _format_client_context(client_context):
    """Format client context into a string suitable for prompt guidance."""
    if not client_context:
        return None

    parts = []
    if client_context.get("brand_name"):
        parts.append(f"Brand: {client_context['brand_name']}")
    if client_context.get("tone"):
        parts.append(f"Tone: {client_context['tone']}")
    if client_context.get("audience"):
        parts.append(f"Audience: {client_context['audience']}")
    if client_context.get("visual_style"):
        parts.append(f"Style: {client_context['visual_style']}")
    if client_context.get("product_names"):
        parts.append(f"Products: {', '.join(client_context['product_names'])}")
    if client_context.get("avoid"):
        parts.append(f"Avoid: {', '.join(client_context['avoid'])}")

    return " | ".join(parts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Build prompt templates for montage segment generation"
    )
    parser.add_argument("--manifest", required=True,
                        help="Path to segment_manifest.json")
    parser.add_argument("--kimi-analysis", default=None,
                        help="Path to kimi_analysis.json")
    parser.add_argument("--client-context", default=None,
                        help="Path to client_context.json")
    parser.add_argument("--user-notes", default=None,
                        help="User customization notes (e.g. 'Replace turkey with tempeh')")
    parser.add_argument("--output", default=None,
                        help="Output path for prompts_template.json")
    parser.add_argument("--generate-duration", type=int, default=5,
                        help="WAN generation duration per segment in seconds (default: 5)")
    args = parser.parse_args()

    if not os.path.exists(args.manifest):
        print(f"ERROR: Manifest not found: {args.manifest}", file=sys.stderr)
        sys.exit(1)

    result = build_segment_prompts(
        args.manifest,
        kimi_analysis_path=args.kimi_analysis,
        client_context_path=args.client_context,
        user_notes=args.user_notes,
        output_path=args.output,
        generate_duration=args.generate_duration,
    )
    if result is None:
        sys.exit(1)
