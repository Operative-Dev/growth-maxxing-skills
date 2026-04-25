#!/usr/bin/env python3
"""
Reassemble extracted frames back into a video file
"""

import argparse
import os
import sys

try:
    import cv2
    import numpy as np
except ImportError:
    print("Error: opencv-python and numpy are required")
    print("Install: pip install opencv-python numpy")
    sys.exit(1)


def reassemble_video(
    frames_dir: str,
    output_path: str,
    fps: float = 24.0,
    pattern: str = "frame_%06d.png",
    audio_path: str = None,
    codec: str = "libx264"
) -> None:
    """
    Reassemble frames into video file.
    """
    if not os.path.exists(frames_dir):
        print(f"Error: Frames directory not found: {frames_dir}")
        sys.exit(1)
    
    # Get list of frames
    frames = sorted([
        f for f in os.listdir(frames_dir)
        if f.endswith(('.png', '.jpg', '.jpeg'))
    ])
    
    if not frames:
        print(f"Error: No frames found in {frames_dir}")
        sys.exit(1)
    
    print(f"Found {len(frames)} frames")
    
    # Read first frame to get dimensions
    first_frame_path = os.path.join(frames_dir, frames[0])
    first_frame = cv2.imread(first_frame_path)
    if first_frame is None:
        print(f"Error: Could not read frame: {first_frame_path}")
        sys.exit(1)
    
    height, width = first_frame.shape[:2]
    print(f"Frame dimensions: {width}x{height}")
    print(f"Output FPS: {fps}")
    print(f"Output duration: {len(frames) / fps:.2f}s")
    
    # Setup video writer
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    temp_video = output_path + ".temp.mp4"
    
    out = cv2.VideoWriter(temp_video, fourcc, fps, (width, height))
    if not out.isOpened():
        print("Error: Could not open video writer")
        sys.exit(1)
    
    print(f"\nWriting frames to video...")
    for i, frame_name in enumerate(frames):
        frame_path = os.path.join(frames_dir, frame_name)
        frame = cv2.imread(frame_path)
        if frame is None:
            print(f"Warning: Could not read frame {frame_name}, skipping")
            continue
        
        # Ensure correct dimensions
        if frame.shape[:2] != (height, width):
            frame = cv2.resize(frame, (width, height))
        
        out.write(frame)
        
        if (i + 1) % 50 == 0:
            print(f"  Processed {i + 1}/{len(frames)} frames...")
    
    out.release()
    print(f"✓ Video frames written: {temp_video}")
    
    # Add audio if provided
    if audio_path and os.path.exists(audio_path):
        print(f"\nAdding audio from: {audio_path}")
        try:
            import subprocess
            
            # Use ffmpeg to combine video and audio
            cmd = [
                "ffmpeg", "-y",
                "-i", temp_video,
                "-i", audio_path,
                "-c:v", "copy",
                "-c:a", "aac",
                "-shortest",
                output_path
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode == 0:
                os.remove(temp_video)
                print(f"✓ Final video with audio: {output_path}")
            else:
                print(f"Warning: ffmpeg failed, keeping video without audio")
                print(f"Error: {result.stderr}")
                os.rename(temp_video, output_path)
                
        except FileNotFoundError:
            print("Warning: ffmpeg not found, keeping video without audio")
            os.rename(temp_video, output_path)
    else:
        if audio_path:
            print(f"Warning: Audio file not found: {audio_path}")
        os.rename(temp_video, output_path)
    
    print(f"\n✓ Reassembly complete: {output_path}")
    file_size = os.path.getsize(output_path)
    print(f"  File size: {file_size / 1024 / 1024:.2f} MB")


def main():
    parser = argparse.ArgumentParser(
        description="Reassemble frames into video file",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Basic reassembly at 24 FPS
  %(prog)s -f frames/ -o output.mp4

  # With original audio
  %(prog)s -f frames/ -o output.mp4 --audio original_audio.aac

  # At 30 FPS
  %(prog)s -f frames/ -o output.mp4 --fps 30
        """
    )
    
    parser.add_argument(
        "-f", "--frames-dir",
        required=True,
        help="Directory containing frame images"
    )
    
    parser.add_argument(
        "-o", "--output",
        required=True,
        help="Output video file path"
    )
    
    parser.add_argument(
        "--fps",
        type=float,
        default=24.0,
        help="Output video FPS (default: 24)"
    )
    
    parser.add_argument(
        "--audio",
        help="Path to audio file to add to video"
    )
    
    parser.add_argument(
        "--pattern",
        default="frame_%06d.png",
        help="Frame filename pattern (default: frame_%06d.png)"
    )
    
    args = parser.parse_args()
    
    reassemble_video(
        frames_dir=args.frames_dir,
        output_path=args.output,
        fps=args.fps,
        pattern=args.pattern,
        audio_path=args.audio
    )


if __name__ == "__main__":
    main()
