#!/usr/bin/env python3
"""
Classify a reference video into a Sedeo 2.0 generation mode.

Sedeo 2.0 supports multiple generation modes -- this classifier determines
which mode produces the best results based on available inputs and video
characteristics.

Capabilities (from Sedeo 2.0 docs):
  Text-to-video              -- Text prompt only (supports web_search on sedeo-2.0)
  Image-to-video (first)     -- First frame image + optional prompt
  Image-to-video (first+last)-- First + last frame images (great for chaining)
  Multimodal ref (image)     -- Up to 9 reference images + optional prompt
  Multimodal ref (video)     -- Up to 3 reference videos + optional prompt
  Multimodal ref (combined)  -- Images + videos + audio combinations
  Video editing              -- Edit existing videos using reference inputs
  Video extension            -- Extend existing videos using reference inputs
  Audio generation           -- Synchronized audio (on by default, always mono)
  Web search                 -- Enhance T2V with web search (sedeo-2.0 only)

Model selection:
  atlascloud/sedeo-2.0      -- Full model, 4-15s, all features
  atlascloud/sedeo-2.0-fast -- Faster, 4-12s, no web_search
"""

import argparse
import json
import os
import sys

VIDEO_GEN_SCRIPTS = os.path.join(
    os.path.expanduser("~"), ".claude", "skills", "video-gen", "scripts"
)
sys.path.insert(0, VIDEO_GEN_SCRIPTS)
from utils import get_video_info, detect_scene_changes


MODES = [
    "TEXT_TO_VIDEO",
    "IMAGE_TO_VIDEO",
    "FIRST_LAST_FRAME",
    "REFERENCE_VIDEO",
    "MULTIMODAL_IMAGE",
    "MULTIMODAL_VIDEO",
    "MULTIMODAL_COMBINED",
    "VIDEO_EDIT",
    "VIDEO_EXTEND",
]

MODEL_FULL = "bytedance/seedance-2.0/reference-to-video"
MODEL_FAST = "bytedance/seedance-2.0-fast/reference-to-video"

# Exact pixel dimensions from Sedeo 2.0 docs
RESOLUTION_MAP = {
    ("720p", "16:9"): (1280, 720),
    ("720p", "4:3"): (1112, 834),
    ("720p", "1:1"): (960, 960),
    ("720p", "3:4"): (834, 1112),
    ("720p", "9:16"): (720, 1280),
    ("720p", "21:9"): (1470, 630),
    ("480p", "16:9"): (864, 496),
    ("480p", "4:3"): (752, 560),
    ("480p", "1:1"): (640, 640),
    ("480p", "3:4"): (560, 752),
    ("480p", "9:16"): (496, 864),
    ("480p", "21:9"): (992, 432),
}

KIMI_MODE_HINTS = {
    "REFERENCE_VIDEO": [
        "replicat", "same motion", "identical movement", "mirror",
        "copy the movement", "same choreography", "continuous",
        "flowing", "single shot", "one-shot", "unbroken",
    ],
    "FIRST_LAST_FRAME": [
        "transition", "transform", "morph", "before and after",
        "start and end", "A to B",
    ],
    "MULTIMODAL_IMAGE": [
        "multiple angles", "different views", "various shots",
        "consistent character", "same person different",
    ],
    "MULTIMODAL_COMBINED": [
        "dance", "choreography with music", "musical",
        "lip sync", "audio driven",
    ],
}


def _init_scores():
    return {m: 0 for m in MODES}


def _score_available_inputs(has_video, has_first_frame, has_reference_images,
                            num_reference_images, has_audio):
    scores = _init_scores()

    if has_video:
        scores["REFERENCE_VIDEO"] += 5
        scores["MULTIMODAL_VIDEO"] += 4
        scores["VIDEO_EDIT"] += 3
        scores["VIDEO_EXTEND"] += 3

    if has_first_frame:
        scores["IMAGE_TO_VIDEO"] += 4
        scores["FIRST_LAST_FRAME"] += 3

    if has_reference_images and num_reference_images >= 2:
        scores["MULTIMODAL_IMAGE"] += 4

    if has_audio and (has_video or has_first_frame or has_reference_images):
        scores["MULTIMODAL_COMBINED"] += 4

    if not has_video and not has_first_frame and not has_reference_images:
        scores["TEXT_TO_VIDEO"] += 5

    return scores


def _score_video_duration(duration):
    scores = _init_scores()
    if duration <= 0:
        return scores

    if duration <= 15:
        # Short enough for single Sedeo generation
        scores["REFERENCE_VIDEO"] += 3
        scores["IMAGE_TO_VIDEO"] += 2
    elif duration <= 30:
        scores["FIRST_LAST_FRAME"] += 3
        scores["IMAGE_TO_VIDEO"] += 1
    else:
        scores["FIRST_LAST_FRAME"] += 4
        scores["MULTIMODAL_IMAGE"] += 1

    return scores


def _score_scene_changes(num_scenes, duration):
    scores = _init_scores()
    if duration <= 0:
        return scores

    cuts_per_sec = num_scenes / duration if duration > 0 else 0

    if cuts_per_sec > 0.5:
        scores["IMAGE_TO_VIDEO"] += 3
        scores["MULTIMODAL_IMAGE"] += 2
    elif cuts_per_sec < 0.1 and num_scenes <= 1:
        scores["REFERENCE_VIDEO"] += 3
    else:
        scores["FIRST_LAST_FRAME"] += 2

    return scores


def _score_kimi_keywords(kimi_text):
    scores = _init_scores()
    if not kimi_text:
        return scores

    text_lower = kimi_text.lower()
    for mode, keywords in KIMI_MODE_HINTS.items():
        for kw in keywords:
            if kw in text_lower:
                scores[mode] += 3
                break

    return scores


def _score_user_mods(user_mods):
    scores = _init_scores()
    if not user_mods:
        return scores

    mode_req = user_mods.get("mode", "").upper()
    if mode_req in MODES:
        scores[mode_req] += 10

    if user_mods.get("edit_video"):
        scores["VIDEO_EDIT"] += 5

    if user_mods.get("extend_video"):
        scores["VIDEO_EXTEND"] += 5

    if user_mods.get("reference_images"):
        scores["MULTIMODAL_IMAGE"] += 3

    if user_mods.get("web_search"):
        scores["TEXT_TO_VIDEO"] += 3

    duration_req = user_mods.get("duration")
    if duration_req:
        try:
            d = float(duration_req)
            if d > 15:
                scores["FIRST_LAST_FRAME"] += 2
        except (ValueError, TypeError):
            pass

    return scores


def _merge_scores(*score_dicts):
    merged = _init_scores()
    for sd in score_dicts:
        for k, v in sd.items():
            if k in merged:
                merged[k] += v
    return merged


def _select_model(duration, user_mods, mode):
    """Choose between sedeo-2.0 and sedeo-2.0-fast."""
    model = MODEL_FAST
    reason = "fast model (default)"

    if user_mods and user_mods.get("full"):
        model = MODEL_FULL
        reason = "user requested full model"
    elif mode == "TEXT_TO_VIDEO" and user_mods and user_mods.get("web_search"):
        model = MODEL_FULL
        reason = "web_search requires full model"
    elif duration > 12:
        model = MODEL_FULL
        reason = "duration >12s requires full model"

    return model, reason


def _build_segments(mode, duration, scene_changes, max_segment_duration=15):
    """Build segment definitions for generation."""
    if duration <= max_segment_duration:
        return [{
            "index": 0,
            "start": 0,
            "end": min(duration, max_segment_duration),
            "duration": min(duration, max_segment_duration),
            "mode": mode,
        }]

    if scene_changes and len(scene_changes) >= 2:
        cuts = [0] + [sc["timestamp"] for sc in scene_changes] + [duration]
        segments = []
        idx = 0
        for i in range(len(cuts) - 1):
            start = cuts[i]
            end = cuts[i + 1]
            seg_dur = end - start
            if seg_dur < 1:
                continue
            while seg_dur > max_segment_duration:
                segments.append({
                    "index": idx,
                    "start": round(start, 2),
                    "end": round(start + max_segment_duration, 2),
                    "duration": max_segment_duration,
                    "mode": "FIRST_LAST_FRAME" if mode != "TEXT_TO_VIDEO" else mode,
                })
                start += max_segment_duration
                seg_dur -= max_segment_duration
                idx += 1
            if seg_dur >= 4:
                segments.append({
                    "index": idx,
                    "start": round(start, 2),
                    "end": round(start + seg_dur, 2),
                    "duration": round(seg_dur, 2),
                    "mode": "FIRST_LAST_FRAME" if mode != "TEXT_TO_VIDEO" else mode,
                })
                idx += 1
        return segments

    segments = []
    t = 0
    idx = 0
    seg_dur = min(max_segment_duration, 10)
    while t < duration:
        end = min(t + seg_dur, duration)
        actual_dur = end - t
        if actual_dur < 4 and segments:
            segments[-1]["end"] = round(end, 2)
            segments[-1]["duration"] = round(end - segments[-1]["start"], 2)
        else:
            segments.append({
                "index": idx,
                "start": round(t, 2),
                "end": round(end, 2),
                "duration": round(actual_dur, 2),
                "mode": "FIRST_LAST_FRAME" if idx > 0 and mode != "TEXT_TO_VIDEO" else mode,
            })
            idx += 1
        t = end
    return segments


def _build_content_plan(mode, segments, has_video, has_first_frame,
                        has_reference_images, has_audio):
    """Build a content plan describing what to pass for each segment."""
    plan = []
    for seg in segments:
        step = {
            "segment": seg["index"],
            "mode": seg["mode"],
            "content": ["text prompt"],
        }

        if seg["index"] == 0:
            if has_first_frame:
                step["content"].append("first_frame (conditioning image)")
            if has_video and seg["mode"] in ("REFERENCE_VIDEO", "MULTIMODAL_VIDEO", "MULTIMODAL_COMBINED"):
                step["content"].append("reference_video (original)")
            if has_reference_images and seg["mode"] in ("MULTIMODAL_IMAGE", "MULTIMODAL_COMBINED"):
                step["content"].append("reference_images")
            if has_audio and seg["mode"] == "MULTIMODAL_COMBINED":
                step["content"].append("reference_audio")
        else:
            step["content"].append("first_frame (last frame from previous segment via outputs[1])")
            if seg["mode"] == "FIRST_LAST_FRAME":
                step["content"].append(
                    "last_frame (extracted from reference at segment end time)"
                )

        plan.append(step)
    return plan


def _estimate_total_cost(segments, resolution, ratio, model):
    """Estimate total generation cost across all segments."""
    w, h = RESOLUTION_MAP.get((resolution, ratio), (720, 1280))

    # "with video input" rates (reference-to-video mode)
    # Token formula: (width * height * 24 * duration) / 1024
    if model == MODEL_FAST:
        price_per_m = 4.7826  # Sedeo 2.0 Fast with video input
    else:
        price_per_m = 6.087   # Sedeo 2.0 with video input

    total_cost = 0
    for seg in segments:
        tokens = (w * h * 24 * seg["duration"]) / 1024
        total_cost += (tokens / 1_000_000) * price_per_m

    return round(total_cost, 4)


def classify_sedeo_mode(kimi_analysis_path, video_path, output_path,
                        has_reference_images=False, num_reference_images=0,
                        has_audio=False, user_mods=None,
                        resolution="720p", ratio="adaptive"):
    """Classify video into Sedeo 2.0 generation mode and output strategy JSON."""

    kimi_text = ""
    if kimi_analysis_path:
        if kimi_analysis_path.endswith(".json") and os.path.isfile(kimi_analysis_path):
            with open(kimi_analysis_path) as f:
                kimi_data = json.load(f)
            kimi_text = kimi_data.get("analysis", kimi_data.get("text", ""))
            md_path = kimi_data.get("markdown_path")
            if md_path and os.path.isfile(md_path):
                with open(md_path) as f:
                    kimi_text = f.read()
        elif os.path.isfile(kimi_analysis_path):
            with open(kimi_analysis_path) as f:
                kimi_text = f.read()

    has_video = video_path and os.path.isfile(video_path)
    vinfo = get_video_info(video_path) if has_video else {"duration": 0}
    duration = vinfo.get("duration", 0)

    scene_changes = detect_scene_changes(video_path) if has_video else []
    num_scenes = len(scene_changes)

    has_first_frame = True

    if isinstance(user_mods, str):
        try:
            user_mods = json.loads(user_mods)
        except json.JSONDecodeError:
            user_mods = {"content": user_mods}

    print(f"[classify-sedeo] Duration: {duration:.1f}s, Scenes: {num_scenes}, "
          f"Has video: {has_video}, Ref images: {num_reference_images}, "
          f"Has audio: {has_audio}")

    s_inputs = _score_available_inputs(has_video, has_first_frame,
                                       has_reference_images, num_reference_images,
                                       has_audio)
    s_duration = _score_video_duration(duration)
    s_scenes = _score_scene_changes(num_scenes, duration)
    s_kimi = _score_kimi_keywords(kimi_text)
    s_user = _score_user_mods(user_mods)

    total = _merge_scores(s_inputs, s_duration, s_scenes, s_kimi, s_user)

    best_mode = max(MODES, key=lambda m: total[m])
    best_score = total[best_mode]
    total_points = sum(total.values()) or 1
    confidence = round(best_score / total_points, 2)

    model, model_reason = _select_model(duration, user_mods, best_mode)

    max_seg = 12 if model == MODEL_FAST else 15
    segments = _build_segments(best_mode, duration, scene_changes, max_seg)

    content_plan = _build_content_plan(best_mode, segments, has_video,
                                       has_first_frame, has_reference_images,
                                       has_audio)

    # For cost estimation, resolve adaptive ratio
    cost_ratio = ratio
    if ratio == "adaptive":
        # Guess from video aspect ratio, default to 9:16
        if has_video and vinfo.get("width") and vinfo.get("height"):
            ar = vinfo["width"] / vinfo["height"]
            if ar > 1.5:
                cost_ratio = "16:9"
            elif ar > 1.1:
                cost_ratio = "4:3"
            elif ar > 0.9:
                cost_ratio = "1:1"
            elif ar > 0.6:
                cost_ratio = "9:16"
            else:
                cost_ratio = "9:16"
        else:
            cost_ratio = "9:16"

    total_cost = _estimate_total_cost(segments, resolution, cost_ratio, model)

    reasoning_parts = []
    if s_inputs[best_mode] > 0:
        reasoning_parts.append(f"available inputs favor {best_mode}")
    if s_duration[best_mode] > 0:
        reasoning_parts.append(f"duration ({duration:.1f}s) supports {best_mode}")
    if s_scenes[best_mode] > 0:
        reasoning_parts.append(f"{num_scenes} scene changes lean toward {best_mode}")
    if s_kimi[best_mode] > 0:
        reasoning_parts.append(f"Kimi keywords match {best_mode}")
    if s_user[best_mode] > 0:
        reasoning_parts.append(f"user preferences point to {best_mode}")

    # Sedeo capabilities summary for Claude's prompt writing
    sedeo_capabilities = {
        "can_pass_reference_video": has_video and duration <= 15,
        "can_use_first_last_frame": True,
        "can_use_multimodal": True,
        "max_reference_images": 9,
        "max_reference_videos": 3,
        "max_reference_audio": 3,
        "audio_requires_media": True,
        "audio_always_mono": True,
        "web_search_available": model == MODEL_FULL and best_mode == "TEXT_TO_VIDEO",
        "duration_auto_available": True,
        "adaptive_ratio_available": True,
    }

    result = {
        "mode": best_mode,
        "model": model,
        "model_reason": model_reason,
        "confidence": confidence,
        "reasoning": "; ".join(reasoning_parts) if reasoning_parts else f"default: {best_mode}",
        "scores": total,
        "score_breakdown": {
            "inputs": s_inputs,
            "duration": s_duration,
            "scenes": s_scenes,
            "kimi": s_kimi,
            "user": s_user,
        },
        "video_info": {
            "duration": duration,
            "width": vinfo.get("width", 0),
            "height": vinfo.get("height", 0),
            "fps": vinfo.get("fps", 0),
            "scene_changes": num_scenes,
        },
        "segments": segments,
        "segment_count": len(segments),
        "content_plan": content_plan,
        "resolution": resolution,
        "ratio": ratio,
        "estimated_cost_usd": total_cost,
        "estimated_time_min": f"{len(segments) * 3}-{len(segments) * 6}",
        "user_mods": user_mods,
        "sedeo_capabilities": sedeo_capabilities,
    }

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(result, f, indent=2)

    print(f"[classify-sedeo] Mode: {best_mode} (confidence={confidence:.0%})")
    print(f"[classify-sedeo] Model: {model} ({model_reason})")
    print(f"[classify-sedeo] Segments: {len(segments)}, Cost: ~${total_cost:.4f}")
    print(f"[classify-sedeo] Written to {output_path}")

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Classify video into Sedeo 2.0 generation mode"
    )
    parser.add_argument("--kimi-analysis", required=True,
                        help="Path to kimi_analysis.json or .md")
    parser.add_argument("--video", required=True,
                        help="Path to reference video")
    parser.add_argument("--output", required=True,
                        help="Output sedeo_strategy.json path")
    parser.add_argument("--has-reference-images", action="store_true",
                        help="Reference images are available")
    parser.add_argument("--num-reference-images", type=int, default=0,
                        help="Number of reference images available")
    parser.add_argument("--has-audio", action="store_true",
                        help="Reference audio is available")
    parser.add_argument("--user-mods", default=None,
                        help="User modifications as JSON string")
    parser.add_argument("--resolution", default="720p",
                        choices=["480p", "720p"],
                        help="Target resolution (default: 720p)")
    parser.add_argument("--ratio", default="adaptive",
                        choices=["16:9", "4:3", "1:1", "3:4", "9:16",
                                 "21:9", "adaptive"],
                        help="Target aspect ratio (default: adaptive)")
    args = parser.parse_args()

    classify_sedeo_mode(
        kimi_analysis_path=args.kimi_analysis,
        video_path=args.video,
        output_path=args.output,
        has_reference_images=args.has_reference_images,
        num_reference_images=args.num_reference_images,
        has_audio=args.has_audio,
        user_mods=args.user_mods,
        resolution=args.resolution,
        ratio=args.ratio,
    )
