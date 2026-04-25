#!/usr/bin/env python3
"""
Batch process video scenes with individual editing instructions.
Split video -> Edit scenes in parallel -> Reassemble final video.

Features:
- Checkpoint/Resume support
- Cost tracking and budget guard
- Audio preservation
- Scene templates
"""

import argparse
import json
import os
import sys
import time
import subprocess
from typing import List, Dict, Optional
from dataclasses import dataclass

try:
    import cv2
    import numpy as np
    import requests
except ImportError:
    print("Error: Required packages not installed")
    print("Install: pip install opencv-python numpy requests")
    sys.exit(1)

# Import local modules
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checkpoint_manager import CheckpointManager, prompt_resume_checkpoint
from cost_tracker import CostTracker, create_budget_guard
from audio_manager import AudioPipeline
from scene_templates import TemplateManager

ATLASCLOUD_API_BASE = "https://api.atlascloud.ai"


@dataclass
class Scene:
    index: int
    start_frame: int
    end_frame: int
    start_time: float
    end_time: float
    instruction: str
    output_path: Optional[str] = None
    status: str = "pending"  # pending, processing, completed, failed, retrying
    prediction_id: Optional[str] = None
    retry_count: int = 0
    max_retries: int = 2
    preview_frame: Optional[str] = None  # Path to preview image


def get_api_key() -> str:
    """Get Atlas Cloud API key from environment."""
    api_key = os.environ.get("ATLASCLOUD_API_KEY")
    if not api_key:
        print("Error: ATLASCLOUD_API_KEY environment variable not set")
        sys.exit(1)
    return api_key


def detect_scenes(video_path: str, threshold: float = 30.0, min_scene_duration: float = 2.0) -> List[Scene]:
    """
    Detect scene changes in video using frame histogram comparison.
    
    Returns: List of Scene objects with timing information
    """
    print(f"Analyzing video for scene changes: {video_path}")
    
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"Error: Could not open video: {video_path}")
        sys.exit(1)
    
    fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    
    print(f"  FPS: {fps:.2f}, Total frames: {total_frames}")
    print(f"  Detection threshold: {threshold}")
    print(f"  Min scene duration: {min_scene_duration}s")
    
    scenes = []
    prev_hist = None
    scene_start_frame = 0
    scene_index = 0
    min_frames_between_scenes = int(min_scene_duration * fps)
    
    frame_count = 0
    last_scene_cut = 0
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        # Calculate histogram
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        hist = cv2.calcHist([gray], [0], None, [256], [0, 256])
        
        if prev_hist is not None:
            # Compare histograms
            diff = cv2.compareHist(prev_hist, hist, cv2.HISTCMP_CHISQR)
            
            # Check if scene change detected and meets minimum duration
            if diff > threshold and (frame_count - last_scene_cut) >= min_frames_between_scenes:
                scene_end_frame = frame_count
                
                scene = Scene(
                    index=scene_index,
                    start_frame=scene_start_frame,
                    end_frame=scene_end_frame,
                    start_time=scene_start_frame / fps,
                    end_time=scene_end_frame / fps,
                    instruction=""  # To be filled later
                )
                scenes.append(scene)
                
                scene_index += 1
                scene_start_frame = frame_count
                last_scene_cut = frame_count
        
        prev_hist = hist
        frame_count += 1
        
        if frame_count % 500 == 0:
            print(f"  Analyzed {frame_count}/{total_frames} frames...")
    
    cap.release()
    
    # Add final scene
    if scene_start_frame < total_frames:
        scene = Scene(
            index=scene_index,
            start_frame=scene_start_frame,
            end_frame=total_frames,
            start_time=scene_start_frame / fps,
            end_time=total_frames / fps,
            instruction=""
        )
        scenes.append(scene)
    
    print(f"\n✓ Detected {len(scenes)} scenes:")
    for scene in scenes:
        duration = scene.end_time - scene.start_time
        print(f"  Scene {scene.index}: {scene.start_time:.2f}s - {scene.end_time:.2f}s ({duration:.2f}s)")
    
    return scenes


def generate_scene_previews(video_path: str, scenes: List[Scene], preview_dir: str, max_previews: int = 4) -> None:
    """
    Generate preview images for each detected scene.
    Extracts frames from start, 1/3, 2/3, and end of each scene.
    """
    print(f"\nGenerating scene previews...")
    os.makedirs(preview_dir, exist_ok=True)
    
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"Warning: Could not open video for preview generation")
        return
    
    fps = cap.get(cv2.CAP_PROP_FPS)
    
    for scene in scenes:
        scene_preview_dir = os.path.join(preview_dir, f"scene_{scene.index:03d}")
        os.makedirs(scene_preview_dir, exist_ok=True)
        
        # Calculate frame positions to sample
        total_scene_frames = scene.end_frame - scene.start_frame
        sample_positions = [
            scene.start_frame,  # Start
            scene.start_frame + total_scene_frames // 3,  # 1/3
            scene.start_frame + 2 * total_scene_frames // 3,  # 2/3
            scene.end_frame - 1  # End
        ]
        
        preview_paths = []
        for i, frame_num in enumerate(sample_positions[:max_previews]):
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
            ret, frame = cap.read()
            
            if ret:
                # Add timestamp overlay
                timestamp = frame_num / fps
                text = f"Scene {scene.index} | {timestamp:.2f}s"
                cv2.putText(frame, text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 
                           0.7, (0, 255, 0), 2)
                
                preview_path = os.path.join(scene_preview_dir, f"frame_{i}.jpg")
                cv2.imwrite(preview_path, frame)
                preview_paths.append(preview_path)
        
        scene.preview_frame = preview_paths[0] if preview_paths else None
        print(f"  Scene {scene.index}: {len(preview_paths)} preview frames -> {scene_preview_dir}")
    
    cap.release()
    print(f"✓ Previews saved to: {preview_dir}")
    print(f"\n  View previews with:")
    print(f"    ls {preview_dir}/scene_*/")


def prompt_user_confirmation(scenes: List[Scene], preview_dir: str) -> bool:
    """
    Show scene summary and ask user for confirmation before processing.
    """
    print("\n" + "=" * 60)
    print("SCENE PREVIEW SUMMARY")
    print("=" * 60)
    
    print(f"\nTotal scenes detected: {len(scenes)}")
    print(f"Preview directory: {preview_dir}")
    
    print("\nScene breakdown:")
    print("-" * 60)
    print(f"{'Scene':<8} {'Start':<10} {'End':<10} {'Duration':<10} {'Instruction Preview'}")
    print("-" * 60)
    
    for scene in scenes:
        duration = scene.end_time - scene.start_time
        inst_preview = scene.instruction[:40] + "..." if len(scene.instruction) > 40 else scene.instruction
        print(f"{scene.index:<8} {scene.start_time:<10.2f} {scene.end_time:<10.2f} {duration:<10.2f} {inst_preview}")
    
    print("-" * 60)
    
    # Calculate estimated cost
    total_duration = sum(s.end_time - s.start_time for s in scenes)
    estimated_cost = total_duration * 0.10  # $0.10/second
    
    print(f"\nEstimated processing time: ~{len(scenes) * 45}s ({len(scenes)} scenes × ~45s each)")
    print(f"Estimated cost: ${estimated_cost:.2f} ({total_duration:.1f}s @ $0.10/s)")
    
    print("\nOptions:")
    print("  [Y] Continue with processing")
    print("  [n] Cancel and exit")
    print("  [r] Regenerate with different detection threshold")
    print("  [e] Edit instructions (requires --instructions-file)")
    
    while True:
        try:
            choice = input("\nProceed? [Y/n/r/e]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\n\nCancelled.")
            return False
        
        if choice in ('', 'y', 'yes'):
            return True
        elif choice in ('n', 'no'):
            print("\nCancelled.")
            return False
        elif choice == 'r':
            return 'regenerate'
        elif choice == 'e':
            return 'edit'
        else:
            print("Invalid choice. Please enter Y, n, r, or e.")


def split_video_into_scenes(video_path: str, scenes: List[Scene], output_dir: str) -> List[str]:
    """
    Split video into individual scene files.
    
    Returns: List of scene file paths
    """
    print(f"\nSplitting video into {len(scenes)} scenes...")
    os.makedirs(output_dir, exist_ok=True)
    
    scene_files = []
    
    for scene in scenes:
        output_path = os.path.join(output_dir, f"scene_{scene.index:03d}.mp4")
        
        # Use ffmpeg to extract scene
        cmd = [
            "ffmpeg", "-y",
            "-i", video_path,
            "-ss", str(scene.start_time),
            "-to", str(scene.end_time),
            "-c", "copy",
            output_path
        ]
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            if result.returncode == 0:
                scene_files.append(output_path)
                print(f"  Scene {scene.index}: {output_path}")
            else:
                print(f"  Warning: Failed to extract scene {scene.index}")
        except Exception as e:
            print(f"  Error extracting scene {scene.index}: {e}")
    
    print(f"✓ Split into {len(scene_files)} scene files")
    return scene_files


def upload_scene(scene_path: str, api_key: str) -> Optional[str]:
    """Upload a scene file to Atlas Cloud."""
    url = f"{ATLASCLOUD_API_BASE}/api/v1/media/upload/"
    headers = {"Authorization": f"Bearer {api_key}"}
    
    try:
        with open(scene_path, 'rb') as f:
            files = {'file': (os.path.basename(scene_path), f)}
            response = requests.post(url, headers=headers, files=files, timeout=120)
        
        response.raise_for_status()
        data = response.json()
        return data.get("data", {}).get("url")
    except Exception as e:
        print(f"    Error uploading: {e}")
        return None


def submit_scene_edit(scene: Scene, scene_url: str, api_key: str, 
                      resolution: int = 1080, aspect_ratio: str = "9:16") -> Optional[str]:
    """Submit a scene for editing."""
    url = f"{ATLASCLOUD_API_BASE}/api/v1/model/predict/"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    duration = min(10, max(2, int(scene.end_time - scene.start_time)))
    
    payload = {
        "model": "wan-2.7-videoedit",
        "inputs": {
            "input_video_urls": [scene_url],
            "prompt": scene.instruction,
            "duration_seconds": duration,
            "resolution": f"{resolution}p" if resolution else "720p",
            "aspect_ratio": aspect_ratio
        }
    }
    
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        response.raise_for_status()
        data = response.json()
        return data.get("data", {}).get("id")
    except Exception as e:
        print(f"    Error submitting scene {scene.index}: {e}")
        return None


def poll_scene_status(scene: Scene, api_key: str, timeout: int = 1800) -> bool:
    """Poll for scene edit completion."""
    url = f"{ATLASCLOUD_API_BASE}/api/v1/model/prediction/{scene.prediction_id}"
    headers = {"Authorization": f"Bearer {api_key}"}
    
    start_time = time.time()
    
    while time.time() - start_time < timeout:
        try:
            response = requests.get(url, headers=headers, timeout=10)
            response.raise_for_status()
            data = response.json()
            
            status_data = data.get("data", {})
            status = status_data.get("status")
            
            if status == "completed" or status == "succeeded":
                outputs = status_data.get("outputs", [])
                if outputs:
                    scene.output_path = outputs[0]
                    scene.status = "completed"
                    return True
            elif status == "failed":
                error = status_data.get("error", "Unknown error")
                print(f"      Scene {scene.index} failed: {error}")
                
                # Handle retry logic
                if scene.retry_count < scene.max_retries:
                    scene.retry_count += 1
                    scene.status = "retrying"
                    print(f"      ↻ Retrying scene {scene.index} (attempt {scene.retry_count}/{scene.max_retries})...")
                    return False  # Signal to retry
                else:
                    scene.status = "failed"
                    print(f"      ✗ Max retries exceeded for scene {scene.index}")
                    return False
            
            time.sleep(5)
            
        except Exception as e:
            print(f"      Warning: Poll error for scene {scene.index}: {e}")
            time.sleep(5)
    
    # Timeout handling with retry
    if scene.retry_count < scene.max_retries:
        scene.retry_count += 1
        scene.status = "retrying"
        print(f"      ↻ Timeout - retrying scene {scene.index} (attempt {scene.retry_count}/{scene.max_retries})...")
        return False
    
    scene.status = "timeout"
    print(f"      ✗ Timeout - max retries exceeded for scene {scene.index}")
    return False


def download_scene(scene: Scene, output_dir: str) -> Optional[str]:
    """Download edited scene to local file."""
    if not scene.output_path:
        return None
    
    local_path = os.path.join(output_dir, f"scene_{scene.index:03d}_edited.mp4")
    
    try:
        response = requests.get(scene.output_path, stream=True, timeout=120)
        response.raise_for_status()
        
        with open(local_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
        
        return local_path
    except Exception as e:
        print(f"    Error downloading scene {scene.index}: {e}")
        return None


def concatenate_scenes(scene_files: List[str], output_path: str) -> bool:
    """Concatenate multiple scene files into final video."""
    print(f"\nConcatenating {len(scene_files)} scenes...")
    
    # Create concat list file for ffmpeg
    concat_list = os.path.join(os.path.dirname(output_path), "concat_list.txt")
    
    with open(concat_list, 'w') as f:
        for scene_file in scene_files:
            # Escape single quotes in path
            escaped_path = scene_file.replace("'", "'\\''")
            f.write(f"file '{escaped_path}'\n")
    
    # Use ffmpeg concat demuxer
    cmd = [
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", concat_list,
        "-c", "copy",
        output_path
    ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        os.remove(concat_list)
        
        if result.returncode == 0:
            print(f"✓ Final video created: {output_path}")
            file_size = os.path.getsize(output_path)
            print(f"  File size: {file_size / 1024 / 1024:.2f} MB")
            return True
        else:
            print(f"✗ Concatenation failed: {result.stderr}")
            return False
    except Exception as e:
        print(f"✗ Error concatenating: {e}")
        return False


def process_video_batch(
    video_path: str,
    instructions: List[str],
    output_path: str,
    detect_scenes_flag: bool = True,
    resolution: int = 1080,
    aspect_ratio: str = "9:16",
    work_dir: str = "/tmp/atlas_deedit_batch",
    preview: bool = True,
    max_retries: int = 2,
    scene_threshold: float = 30.0,
    min_scene_duration: float = 2.0,
    checkpoint_path: Optional[str] = None,
    cost_tracker: Optional[CostTracker] = None,
    preserve_audio: bool = False,
    template_name: Optional[str] = None,
    boundaries_file: Optional[str] = None
) -> bool:
    """
    Process video in scenes with individual instructions.
    
    Args:
        video_path: Input video file
        instructions: List of editing instructions (one per scene)
        output_path: Final output video path
        detect_scenes_flag: Auto-detect scenes or use instruction count
        resolution: Output resolution
        aspect_ratio: Output aspect ratio
        work_dir: Working directory for temp files
        preview: Show scene previews and ask for confirmation
        max_retries: Max retry attempts per failed scene
        scene_threshold: Scene detection threshold
        min_scene_duration: Minimum seconds per scene
        checkpoint_path: Path to save/load checkpoint for resume
        cost_tracker: CostTracker instance for budget management
        preserve_audio: Extract and reattach audio after processing
        template_name: Scene template to use (applies instructions automatically)
        boundaries_file: Pre-defined scene boundaries JSON file
    """
    print("=" * 60)
    print("Atlas De-Edit: Batch Scene Processing")
    print("=" * 60)
    
    # Initialize checkpoint manager
    checkpoint_manager = None
    if checkpoint_path:
        checkpoint_manager = CheckpointManager(checkpoint_path)
        checkpoint_manager.create(
            video_path=video_path,
            output_path=output_path,
            work_dir=work_dir,
            resolution=resolution,
            aspect_ratio=aspect_ratio,
            max_retries=max_retries
        )
    
    # Step 1: Detect or define scenes
    if boundaries_file and os.path.exists(boundaries_file):
        # Load pre-defined boundaries
        print(f"\n📂 Loading scene boundaries from: {boundaries_file}")
        with open(boundaries_file) as f:
            boundaries_data = json.load(f)
        
        fps = boundaries_data.get('fps', 30)
        boundaries = boundaries_data.get('boundaries', [])
        
        scenes = []
        prev_frame = 0
        for i, boundary in enumerate(boundaries):
            scenes.append(Scene(
                index=i,
                start_frame=prev_frame,
                end_frame=boundary,
                start_time=prev_frame / fps,
                end_time=boundary / fps,
                instruction="",
                max_retries=max_retries
            ))
            prev_frame = boundary
        
        # Add final scene
        total_frames = boundaries_data.get('total_frames', prev_frame + 100)
        scenes.append(Scene(
            index=len(boundaries),
            start_frame=prev_frame,
            end_frame=total_frames,
            start_time=prev_frame / fps,
            end_time=total_frames / fps,
            instruction="",
            max_retries=max_retries
        ))
        
        print(f"✓ Loaded {len(scenes)} scenes from boundaries file")
        
    elif detect_scenes_flag:
        scenes = detect_scenes(video_path, threshold=scene_threshold, 
                              min_scene_duration=min_scene_duration)
    else:
        # Divide video into N equal parts based on instruction count
        cap = cv2.VideoCapture(video_path)
        fps = cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        duration = total_frames / fps
        cap.release()
        
        num_scenes = len(instructions) if instructions else 1
        scene_duration = duration / num_scenes
        
        scenes = []
        for i in range(num_scenes):
            start_time = i * scene_duration
            end_time = min((i + 1) * scene_duration, duration)
            scenes.append(Scene(
                index=i,
                start_frame=int(start_time * fps),
                end_frame=int(end_time * fps),
                start_time=start_time,
                end_time=end_time,
                instruction="",
                max_retries=max_retries
            ))
    
    # Set max retries for all scenes
    for scene in scenes:
        scene.max_retries = max_retries
    
    # Update checkpoint with scene count
    if checkpoint_manager:
        checkpoint_manager.checkpoint.total_scenes = len(scenes)
        checkpoint_manager.checkpoint.scenes = [
            {
                "index": s.index,
                "start_time": s.start_time,
                "end_time": s.end_time,
                "status": "pending"
            }
            for s in scenes
        ]
        checkpoint_manager.checkpoint.pending_scenes = list(range(len(scenes)))
        
        # Estimate cost
        total_duration = sum(s.end_time - s.start_time for s in scenes)
        if cost_tracker:
            estimate = cost_tracker.estimate_batch_cost(
                [{"duration": s.end_time - s.start_time} for s in scenes],
                resolution
            )
            checkpoint_manager.checkpoint.estimated_total_cost = estimate['estimated_cost']
        else:
            checkpoint_manager.checkpoint.estimated_total_cost = total_duration * 0.10
        
        checkpoint_manager.save()
    
    # Step 2: Apply template or assign instructions
    if template_name:
        template_manager = TemplateManager()
        instructions = template_manager.apply_to_scenes(template_name, len(scenes))
        print(f"\n✓ Applied template '{template_name}' to {len(scenes)} scenes")
    
    if not instructions:
        print("Error: No instructions available (provide -i, --template, or --instructions-file)")
        return False
    
    if len(instructions) != len(scenes):
        print(f"\nWarning: {len(instructions)} instructions for {len(scenes)} scenes (will cycle)")
    
    for i, scene in enumerate(scenes):
        scene.instruction = instructions[i % len(instructions)]
        # Update checkpoint
        if checkpoint_manager:
            checkpoint_manager.checkpoint.scenes[i]['instruction'] = scene.instruction
    
    if checkpoint_manager:
        checkpoint_manager.save()
    
    # Initialize cost tracker if not provided
    if cost_tracker is None:
        cost_tracker = CostTracker()
    
    # Budget check
    total_duration = sum(s.end_time - s.start_time for s in scenes)
    estimated_cost = cost_tracker.estimate_batch_cost(
        [{"duration": s.end_time - s.start_time} for s in scenes],
        resolution
    )
    
    can_afford, reason, remaining = cost_tracker.can_afford(estimated_cost['estimated_cost'])
    if not can_afford and not preview:
        print(f"\n💰 Budget exceeded: {reason}")
        return False
    
    # Initialize audio pipeline if needed
    audio_pipeline = None
    if preserve_audio:
        audio_pipeline = AudioPipeline(video_path, work_dir=os.path.join(work_dir, "audio"))
        print(f"\n🎵 Audio preservation enabled")
    
    # Step 2.5: Generate previews and confirm
    if preview:
        preview_dir = os.path.join(work_dir, "previews")
        generate_scene_previews(video_path, scenes, preview_dir)
        
        # Cost budget approval
        approved = cost_tracker.prompt_budget_approval(
            estimated_cost['estimated_cost'],
            len(scenes)
        )
        
        if approved == 'reduce':
            print("\nPlease reduce the number of scenes and re-run.")
            return False
        elif not approved:
            return False
        
        confirmation_result = prompt_user_confirmation(scenes, preview_dir)
        
        if confirmation_result == False:
            return False
        elif confirmation_result == 'regenerate':
            print("\nRegenerating with adjusted threshold...")
            new_threshold = float(input("Enter new scene detection threshold (current: {:.1f}): ".format(scene_threshold)))
            return process_video_batch(
                video_path, instructions, output_path,
                detect_scenes_flag, resolution, aspect_ratio, work_dir,
                preview, max_retries, new_threshold, min_scene_duration,
                checkpoint_path, cost_tracker, preserve_audio, template_name, boundaries_file
            )
        elif confirmation_result == 'edit':
            print("\nPlease update your instructions file and re-run.")
            return False
        # If True, continue with processing
    
    # Step 2.6: Extract and split audio if preserving
    audio_segments = None
    if audio_pipeline:
        scene_ranges = [(s.start_time, s.end_time) for s in scenes]
        audio_segments = audio_pipeline.extract_and_split_scenes(scene_ranges)
    
    # Step 3: Split video
    raw_scenes_dir = os.path.join(work_dir, "raw_scenes")
    scene_files = split_video_into_scenes(video_path, scenes, raw_scenes_dir)
    
    if len(scene_files) != len(scenes):
        print(f"\n✗ Failed to split all scenes")
        return False
    
    # Step 4: Upload and submit edits (with retry loop)
    print(f"\nUploading and submitting {len(scenes)} scenes...")
    
    # Track which scenes need processing
    scenes_to_process = list(range(len(scenes)))
    
    while scenes_to_process:
        current_batch = scenes_to_process[:]
        scenes_to_process = []
        
        for i in current_batch:
            scene = scenes[i]
            
            # Skip if already completed
            if scene.status == "completed":
                continue
            
            print(f"\n  Scene {scene.index} [{scene.status}]:")
            
            # Upload if not done
            if scene.status in ("pending", "retrying"):
                print(f"    Uploading...")
                scene_url = upload_scene(scene_files[i], api_key)
                
                if not scene_url:
                    if scene.retry_count < scene.max_retries:
                        scene.retry_count += 1
                        print(f"    ↻ Upload failed, will retry ({scene.retry_count}/{scene.max_retries})")
                        scenes_to_process.append(i)
                    else:
                        scene.status = "failed"
                        print(f"    ✗ Max upload retries exceeded")
                    continue
                
                scene.status = "uploaded"
            else:
                # Already uploaded, need to re-get URL or use existing
                scene_url = None  # Will need to re-upload on retry
            
            # Submit edit
            print(f"    Submitting edit...")
            prediction_id = submit_scene_edit(scene, scene_url or "", api_key, resolution, aspect_ratio)
            
            if prediction_id:
                scene.prediction_id = prediction_id
                scene.status = "processing"
                print(f"    Submitted: {prediction_id}")
            else:
                if scene.retry_count < scene.max_retries:
                    scene.retry_count += 1
                    print(f"    ↻ Submit failed, will retry ({scene.retry_count}/{scene.max_retries})")
                    scene.status = "retrying"
                    scenes_to_process.append(i)
                else:
                    scene.status = "failed"
                    print(f"    ✗ Max submit retries exceeded")
        
        # Step 5: Poll for completion with retry support
        if any(scene.status == "processing" for scene in scenes):
            print(f"\nWaiting for edits to complete...")
            
            processing_scenes = [i for i in range(len(scenes)) if scenes[i].status == "processing"]
            
            for i in processing_scenes:
                scene = scenes[i]
                print(f"  Polling scene {scene.index}...")
                
                success = poll_scene_status(scene, api_key)
                
                if not success and scene.status == "retrying":
                    # Needs retry - add back to queue
                    scenes_to_process.append(i)
                # If failed (max retries exceeded), it stays failed
    
    # Summary
    completed_scenes = [s for s in scenes if s.status == "completed"]
    failed_scenes = [s for s in scenes if s.status in ("failed", "timeout")]
    
    print(f"\n{'=' * 60}")
    print(f"PROCESSING SUMMARY")
    print(f"{'=' * 60}")
    print(f"  Total scenes: {len(scenes)}")
    print(f"  Completed: {len(completed_scenes)}")
    print(f"  Failed: {len(failed_scenes)}")
    
    if failed_scenes:
        print(f"\n  Failed scenes:")
    # Record costs for completed scenes
    if cost_tracker:
        for scene in completed_scenes:
            duration = scene.end_time - scene.start_time
            cost_tracker.record_cost(
                operation="scene_edit",
                duration_seconds=duration,
                resolution=resolution,
                scene_index=scene.index,
                status="completed"
            )
        
        # Update checkpoint with costs
        if checkpoint_manager:
            checkpoint_manager.checkpoint.actual_cost_so_far = cost_tracker.get_total_session_cost()
            checkpoint_manager.save()
    
    # Update checkpoint with completed scenes
    if checkpoint_manager:
        for scene in completed_scenes:
            checkpoint_manager.checkpoint.completed_scenes.append(scene.index)
            if scene.index in checkpoint_manager.checkpoint.pending_scenes:
                checkpoint_manager.checkpoint.pending_scenes.remove(scene.index)
        checkpoint_manager.save()
    
    if len(completed_scenes) == 0:
        print("\n✗ No scenes completed successfully")
        if checkpoint_manager:
            checkpoint_manager.save()  # Save failure state
        return False
    
    # Step 6: Download edited scenes
    print(f"\nDownloading edited scenes...")
    edited_scenes_dir = os.path.join(work_dir, "edited_scenes")
    os.makedirs(edited_scenes_dir, exist_ok=True)
    
    edited_files = []
    for scene in completed_scenes:
        local_path = download_scene(scene, edited_scenes_dir)
        if local_path:
            edited_files.append(local_path)
            print(f"  Downloaded scene {scene.index}: {local_path}")
            
            # Update checkpoint
            if checkpoint_manager:
                checkpoint_manager.update_scene_status(
                    scene.index, "downloaded",
                    cost=cost_tracker.estimate_cost(scene.end_time - scene.start_time, resolution) if cost_tracker else 0
                )
    
    # Step 7: Reassemble final video (with audio if preserving)
    # Sort by scene index
    edited_files.sort(key=lambda x: int(os.path.basename(x).split('_')[1]))
    
    final_output_path = output_path
    
    if audio_pipeline and audio_segments:
        # Use audio pipeline to reassemble with audio
        temp_output = output_path + ".noaudio.mp4"
        video_success = concatenate_scenes(edited_files, temp_output)
        
        if video_success:
            # Merge with original audio
            success = audio_pipeline.reassemble_final_video(edited_files, output_path)
            if not success:
                # Fallback: use video without audio
                print("⚠️ Audio reassembly failed, using video only")
                os.replace(temp_output, output_path)
                success = True
        else:
            success = False
    else:
        success = concatenate_scenes(edited_files, output_path)
    
    if success:
        print(f"\n{'=' * 60}")
        print(f"✓ Batch processing complete: {final_output_path}")
        print(f"{'=' * 60}")
        
        # Final cost report
        if cost_tracker:
            cost_tracker.finalize()
        
        # Finalize checkpoint
        if checkpoint_manager:
            checkpoint_manager.finalize(final_output_path)
            if checkpoint_manager.checkpoint.pending_scenes:
                print(f"\n⚠️  Note: {len(checkpoint_manager.checkpoint.pending_scenes)} scenes still pending")
    else:
        if checkpoint_manager:
            checkpoint_manager.save()  # Save state for resume
    
    return success


def main():
    parser = argparse.ArgumentParser(
        description="Batch process video scenes with individual editing instructions",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Interactive mode with scene preview and confirmation
  %(prog)s -v input.mp4 -o output.mp4 \
    -i "Remove text from this scene" \
    -i "Change background to sunset" \
    -i "Apply anime style"

  # Skip preview, process immediately (for automation)
  %(prog)s -v input.mp4 -o output.mp4 \
    -i "Remove watermark" -i "Stabilize" --no-preview

  # More retries for unreliable networks
  %(prog)s -v input.mp4 -o output.mp4 -i "Edit" --max-retries 5

  # Use scene detection with instruction file
  %(prog)s -v input.mp4 -o output.mp4 --instructions-file scenes.json

  # Adjust scene detection sensitivity
  %(prog)s -v input.mp4 -o output.mp4 -i "Edit" --scene-threshold 50

  # Force equal scene splits (no auto-detection)
  %(prog)s -v input.mp4 -o output.mp4 \
    -i "Remove watermark" \
    -i "Stabilize shaky footage" \
    --no-detect
        """
    )
    
    parser.add_argument(
        "-v", "--video",
        required=True,
        help="Input video file path"
    )
    
    parser.add_argument(
        "-o", "--output",
        required=True,
        help="Output video file path"
    )
    
    parser.add_argument(
        "-i", "--instruction",
        action="append",
        dest="instructions",
        help="Editing instruction (can be used multiple times, one per scene)"
    )
    
    parser.add_argument(
        "--instructions-file",
        help="JSON file with scene instructions: [{\"scene\": 0, \"instruction\": \"...\"}]"
    )
    
    parser.add_argument(
        "--no-detect",
        action="store_true",
        help="Disable auto scene detection, split video into equal parts by instruction count"
    )
    
    parser.add_argument(
        "--resolution",
        type=int,
        default=1080,
        choices=[720, 1080],
        help="Output resolution (default: 1080p)"
    )
    
    parser.add_argument(
        "--aspect-ratio",
        default="9:16",
        choices=["16:9", "9:16", "1:1", "4:3", "3:4"],
        help="Aspect ratio (default: 9:16)"
    )
    
    parser.add_argument(
        "--work-dir",
        default="/tmp/atlas_deedit_batch",
        help="Working directory for temp files"
    )
    
    parser.add_argument(
        "--scene-threshold",
        type=float,
        default=30.0,
        help="Scene detection threshold (higher = fewer scenes, default: 30)"
    )
    
    parser.add_argument(
        "--min-scene-duration",
        type=float,
        default=2.0,
        help="Minimum scene duration in seconds (default: 2)"
    )
    
    parser.add_argument(
        "--max-retries",
        type=int,
        default=2,
        help="Maximum retry attempts per scene (default: 2)"
    )
    
    parser.add_argument(
        "--no-preview",
        action="store_true",
        help="Skip preview/confirmation prompt and process immediately"
    )
    
    parser.add_argument(
        "--checkpoint",
        help="Checkpoint file path for resume support (default: auto in work-dir)"
    )
    
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume from existing checkpoint if found"
    )
    
    parser.add_argument(
        "--max-cost",
        type=float,
        help="Maximum budget in USD (will prompt if exceeded)"
    )
    
    parser.add_argument(
        "--preserve-audio",
        action="store_true",
        help="Extract and reattach audio after processing"
    )
    
    parser.add_argument(
        "--template",
        help="Use scene template (e.g., 'ugc-product-ad', 'testimonial-clean')"
    )
    
    parser.add_argument(
        "--template-file",
        help="Load custom templates from JSON file"
    )
    
    parser.add_argument(
        "--boundaries-file",
        help="Use pre-defined scene boundaries from JSON (skip auto-detect)"
    )
    
    args = parser.parse_args()
    
    # Handle templates
    instructions = []
    template_config = {}
    
    if args.template:
        # Load custom templates if file provided
        custom_templates = None
        if args.template_file:
            from scene_templates import load_custom_templates_from_file
            custom_templates = load_custom_templates_from_file(args.template_file)
        
        template_manager = TemplateManager(custom_templates)
        template = template_manager.get_template(args.template)
        
        if not template:
            print(f"Error: Template not found: {args.template}")
            print("Available templates:")
            template_manager.list_templates()
            sys.exit(1)
        
        template_config = template_manager.get_template_config(args.template)
        print(f"✓ Using template: {template['name']}")
        print(f"  {template['description']}")
        
        # Template instructions will be applied after scene detection
        # when we know the scene count
    
    # Load instructions from file/args if not using template
    elif args.instructions_file:
        with open(args.instructions_file) as f:
            data = json.load(f)
            if isinstance(data, list):
                instructions = [item.get("instruction", "") for item in data]
            elif isinstance(data, dict) and "instructions" in data:
                instructions = data["instructions"]
    
    if args.instructions:
        instructions.extend(args.instructions)
    
    if not args.template and not instructions:
        print("Error: No instructions provided. Use -i, --instructions-file, or --template")
        sys.exit(1)
    
    # Handle checkpoint resume
    checkpoint_path = args.checkpoint
    if not checkpoint_path and args.resume:
        checkpoint_path = os.path.join(args.work_dir, "checkpoint.json")
    
    if args.resume and checkpoint_path and os.path.exists(checkpoint_path):
        checkpoint = prompt_resume_checkpoint(checkpoint_path)
        if checkpoint:
            print(f"\n📂 Resuming from checkpoint: {checkpoint_path}")
            # TODO: Implement full resume logic in process_video_batch
    
    # Initialize cost tracker if budget set
    cost_tracker = None
    if args.max_cost:
        cost_tracker = create_budget_guard(max_cost=args.max_cost)
        print(f"\n💰 Budget guard: ${args.max_cost:.2f} limit")
    
    # Show loaded instructions
    if instructions:
        print(f"Loaded {len(instructions)} instructions:")
        for i, inst in enumerate(instructions):
            print(f"  {i}: {inst[:60]}{'...' if len(inst) > 60 else ''}")
    
    # Process
    success = process_video_batch(
        video_path=args.video,
        instructions=instructions,
        output_path=args.output,
        detect_scenes_flag=not args.no_detect,
        resolution=template_config.get('resolution', args.resolution),
        aspect_ratio=template_config.get('aspect_ratio', args.aspect_ratio),
        work_dir=args.work_dir,
        preview=not args.no_preview,
        max_retries=args.max_retries,
        scene_threshold=args.scene_threshold,
        min_scene_duration=args.min_scene_duration,
        checkpoint_path=checkpoint_path,
        cost_tracker=cost_tracker,
        preserve_audio=args.preserve_audio,
        template_name=args.template,
        boundaries_file=args.boundaries_file
    )
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
