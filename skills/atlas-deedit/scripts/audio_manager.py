#!/usr/bin/env python3
"""
Audio extraction, preservation, and reattachment for video de-editing.
Ensures audio continuity across scene splits and reassembly.
"""

import os
import sys
import subprocess
import tempfile
from typing import Optional, List, Tuple


def extract_audio(video_path: str, output_path: Optional[str] = None,
                  format: str = "aac") -> str:
    """
    Extract audio track from video file.
    
    Args:
        video_path: Path to input video
        output_path: Where to save audio (auto-generated if None)
        format: Audio format (aac, mp3, wav, flac)
    
    Returns:
        Path to extracted audio file
    """
    if not os.path.exists(video_path):
        raise FileNotFoundError(f"Video not found: {video_path}")
    
    if output_path is None:
        base = os.path.splitext(video_path)[0]
        output_path = f"{base}_audio.{format}"
    
    # Map formats to ffmpeg codecs
    codec_map = {
        "aac": "aac",
        "mp3": "libmp3lame",
        "wav": "pcm_s16le",
        "flac": "flac"
    }
    
    codec = codec_map.get(format, "aac")
    
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-vn",  # No video
        "-acodec", codec,
        "-q:a", "2" if format == "mp3" else "0",
        output_path
    ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if result.returncode == 0:
            print(f"✓ Audio extracted: {output_path}")
            return output_path
        else:
            print(f"✗ Audio extraction failed: {result.stderr}")
            return None
    except Exception as e:
        print(f"✗ Error extracting audio: {e}")
        return None


def get_audio_duration(audio_path: str) -> float:
    """Get duration of audio file in seconds using ffprobe."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        audio_path
    ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            return float(result.stdout.strip())
    except:
        pass
    
    return 0.0


def extract_audio_segment(audio_path: str, start_time: float, end_time: float,
                         output_path: str) -> bool:
    """
    Extract a segment of audio by time range.
    
    Args:
        audio_path: Path to source audio
        start_time: Start time in seconds
        end_time: End time in seconds
        output_path: Where to save segment
    
    Returns:
        True if successful
    """
    duration = end_time - start_time
    
    cmd = [
        "ffmpeg", "-y",
        "-i", audio_path,
        "-ss", str(start_time),
        "-t", str(duration),
        "-c", "copy",  # Copy without re-encoding
        output_path
    ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode == 0:
            return True
        else:
            print(f"Warning: Audio segment extraction failed: {result.stderr}")
            return False
    except Exception as e:
        print(f"Warning: Error extracting audio segment: {e}")
        return False


def split_audio_by_scenes(audio_path: str, scene_ranges: List[Tuple[float, float]],
                         output_dir: str) -> List[str]:
    """
    Split audio into segments matching video scenes.
    
    Args:
        audio_path: Path to full audio file
        scene_ranges: List of (start_time, end_time) tuples for each scene
        output_dir: Directory to save segments
    
    Returns:
        List of paths to audio segments
    """
    os.makedirs(output_dir, exist_ok=True)
    
    segments = []
    for i, (start, end) in enumerate(scene_ranges):
        segment_path = os.path.join(output_dir, f"scene_{i:03d}_audio.aac")
        
        if extract_audio_segment(audio_path, start, end, segment_path):
            segments.append(segment_path)
        else:
            segments.append(None)
    
    print(f"✓ Audio split into {len([s for s in segments if s])} segments")
    return segments


def merge_video_audio(video_path: str, audio_path: str, 
                     output_path: str, sync_offset: float = 0) -> bool:
    """
    Merge video file with audio file.
    
    Args:
        video_path: Path to video (may have no audio)
        audio_path: Path to audio file
        output_path: Where to save combined file
        sync_offset: Audio delay in seconds (positive = delay audio)
    
    Returns:
        True if successful
    """
    # Build filter for sync offset if needed
    if sync_offset != 0:
        audio_filter = f"adelay={int(sync_offset * 1000)}|{int(sync_offset * 1000)}"
        cmd = [
            "ffmpeg", "-y",
            "-i", video_path,
            "-i", audio_path,
            "-c:v", "copy",
            "-af", audio_filter,
            "-c:a", "aac",
            "-shortest",
            output_path
        ]
    else:
        cmd = [
            "ffmpeg", "-y",
            "-i", video_path,
            "-i", audio_path,
            "-c:v", "copy",
            "-c:a", "aac",
            "-map", "0:v:0",  # Video from first input
            "-map", "1:a:0",  # Audio from second input
            "-shortest",
            output_path
        ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if result.returncode == 0:
            print(f"✓ Audio merged: {output_path}")
            return True
        else:
            print(f"✗ Audio merge failed: {result.stderr}")
            return False
    except Exception as e:
        print(f"✗ Error merging audio: {e}")
        return False


def concatenate_audio_segments(segment_paths: List[str], output_path: str) -> bool:
    """
    Concatenate multiple audio segments into one file.
    
    Args:
        segment_paths: List of audio file paths (None entries skipped)
        output_path: Where to save combined audio
    
    Returns:
        True if successful
    """
    # Filter out None entries
    valid_paths = [p for p in segment_paths if p and os.path.exists(p)]
    
    if not valid_paths:
        print("✗ No valid audio segments to concatenate")
        return False
    
    if len(valid_paths) == 1:
        # Just copy the single file
        import shutil
        shutil.copy(valid_paths[0], output_path)
        return True
    
    # Create concat list file
    concat_list = output_path + ".concat_list.txt"
    with open(concat_list, 'w') as f:
        for path in valid_paths:
            escaped = path.replace("'", "'\\''")
            f.write(f"file '{escaped}'\n")
    
    cmd = [
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", concat_list,
        "-c", "copy",
        output_path
    ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        os.remove(concat_list)
        
        if result.returncode == 0:
            print(f"✓ Audio segments concatenated: {output_path}")
            return True
        else:
            print(f"✗ Audio concatenation failed: {result.stderr}")
            return False
    except Exception as e:
        print(f"✗ Error concatenating audio: {e}")
        return False


class AudioPipeline:
    """
    High-level audio management for scene-based video processing.
    
    Usage:
        pipeline = AudioPipeline("input.mp4", work_dir="/tmp/audio")
        
        # Extract and split
        pipeline.extract_and_split_scenes(scene_ranges=[(0, 5), (5, 10)])
        
        # Later, after processing scenes...
        pipeline.reassemble_final_video(
            scene_video_paths=["scene_0.mp4", "scene_1.mp4"],
            output_path="final.mp4"
        )
    """
    
    def __init__(self, source_video: str, work_dir: str = "/tmp/audio_work"):
        self.source_video = source_video
        self.work_dir = work_dir
        self.full_audio_path = None
        self.audio_segments = []
        self.scene_ranges = []
        
        os.makedirs(work_dir, exist_ok=True)
    
    def has_audio(self) -> bool:
        """Check if source video has an audio track."""
        cmd = [
            "ffprobe", "-v", "error",
            "-show_streams",
            "-select_streams", "a",  # Audio streams only
            "-show_entries", "stream=codec_type",
            "-of", "csv=p=0",
            self.source_video
        ]
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            return "audio" in result.stdout.lower()
        except:
            return False
    
    def extract_and_split_scenes(self, scene_ranges: List[Tuple[float, float]]) -> List[str]:
        """
        Extract full audio and split into scene segments.
        
        Returns:
            List of audio segment paths
        """
        self.scene_ranges = scene_ranges
        
        if not self.has_audio():
            print("ℹ️  Source video has no audio track")
            return []
        
        print("\n🎵 Audio Pipeline: Extracting and splitting...")
        
        # Extract full audio
        self.full_audio_path = os.path.join(self.work_dir, "full_audio.aac")
        if not extract_audio(self.source_video, self.full_audio_path, "aac"):
            return []
        
        # Split into segments
        segments_dir = os.path.join(self.work_dir, "segments")
        self.audio_segments = split_audio_by_scenes(
            self.full_audio_path, scene_ranges, segments_dir
        )
        
        return self.audio_segments
    
    def reassemble_final_video(self, scene_video_paths: List[str], 
                                output_path: str) -> bool:
        """
        Combine processed scene videos with corresponding audio segments.
        
        Args:
            scene_video_paths: List of processed video files (in order)
            output_path: Final output path
        
        Returns:
            True if successful
        """
        if not self.audio_segments or not any(self.audio_segments):
            print("ℹ️  No audio to reattach, copying video only")
            import shutil
            
            # Concatenate videos only
            if len(scene_video_paths) == 1:
                shutil.copy(scene_video_paths[0], output_path)
            else:
                # Use ffmpeg concat
                concat_list = os.path.join(self.work_dir, "video_concat_list.txt")
                with open(concat_list, 'w') as f:
                    for path in scene_video_paths:
                        escaped = path.replace("'", "'\\''")
                        f.write(f"file '{escaped}'\n")
                
                cmd = [
                    "ffmpeg", "-y",
                    "-f", "concat",
                    "-safe", "0",
                    "-i", concat_list,
                    "-c", "copy",
                    output_path
                ]
                subprocess.run(cmd, capture_output=True, timeout=120)
                os.remove(concat_list)
            
            return True
        
        print("\n🎵 Audio Pipeline: Reassembling with audio...")
        
        # Match audio segments to scene videos
        valid_pairs = []
        for i, video_path in enumerate(scene_video_paths):
            if i < len(self.audio_segments) and self.audio_segments[i]:
                valid_pairs.append((video_path, self.audio_segments[i]))
        
        if not valid_pairs:
            print("✗ No valid video/audio pairs")
            return False
        
        # Merge each scene with its audio
        merged_scenes = []
        merged_dir = os.path.join(self.work_dir, "merged_scenes")
        os.makedirs(merged_dir, exist_ok=True)
        
        for i, (video_path, audio_path) in enumerate(valid_pairs):
            merged_path = os.path.join(merged_dir, f"scene_{i:03d}_merged.mp4")
            if merge_video_audio(video_path, audio_path, merged_path):
                merged_scenes.append(merged_path)
        
        if not merged_scenes:
            print("✗ Failed to merge any scenes with audio")
            return False
        
        # Concatenate all merged scenes
        if len(merged_scenes) == 1:
            import shutil
            shutil.copy(merged_scenes[0], output_path)
            success = True
        else:
            success = self._concatenate_videos(merged_scenes, output_path)
        
        if success:
            print(f"✓ Final video with audio: {output_path}")
        
        return success
    
    def _concatenate_videos(self, video_paths: List[str], output_path: str) -> bool:
        """Concatenate multiple videos using ffmpeg."""
        concat_list = os.path.join(self.work_dir, "final_concat_list.txt")
        with open(concat_list, 'w') as f:
            for path in video_paths:
                escaped = path.replace("'", "'\\''")
                f.write(f"file '{escaped}'\n")
        
        cmd = [
            "ffmpeg", "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", concat_list,
            "-c", "copy",
            output_path
        ]
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            os.remove(concat_list)
            return result.returncode == 0
        except Exception as e:
            print(f"✗ Concatenation error: {e}")
            return False
    
    def cleanup(self) -> None:
        """Remove temporary audio files."""
        import shutil
        if os.path.exists(self.work_dir):
            shutil.rmtree(self.work_dir)
            print(f"🧹 Audio pipeline cleaned up: {self.work_dir}")


def test_audio_pipeline():
    """Test the audio pipeline functionality."""
    print("Testing Audio Pipeline...\n")
    
    # Note: This requires a test video file
    # For unit testing without video, just verify imports
    
    print("✅ Audio pipeline imports successfully")
    print("\nAvailable functions:")
    print("  - extract_audio()")
    print("  - split_audio_by_scenes()")
    print("  - merge_video_audio()")
    print("  - concatenate_audio_segments()")
    print("  - AudioPipeline class")


if __name__ == "__main__":
    test_audio_pipeline()
