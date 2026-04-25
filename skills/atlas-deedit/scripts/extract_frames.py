#!/usr/bin/env python3
"""
Extract frames from video for frame-level processing workflows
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


def extract_frames(
    video_path: str,
    output_dir: str,
    fps: float = None,
    max_frames: int = None,
    start_time: float = 0,
    end_time: float = None
) -> list:
    """
    Extract frames from video file.
    
    Returns: List of extracted frame file paths
    """
    if not os.path.exists(video_path):
        print(f"Error: Video not found: {video_path}")
        sys.exit(1)
    
    # Create output directory
    os.makedirs(output_dir, exist_ok=True)
    
    # Open video
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"Error: Could not open video: {video_path}")
        sys.exit(1)
    
    video_fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    duration = total_frames / video_fps if video_fps > 0 else 0
    
    print(f"Video info:")
    print(f"  FPS: {video_fps}")
    print(f"  Total frames: {total_frames}")
    print(f"  Duration: {duration:.2f}s")
    print(f"  Resolution: {int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))}x{int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))}")
    
    # Determine frame extraction rate
    if fps is None:
        extract_every = 1  # Extract all frames
        target_fps = video_fps
    else:
        extract_every = max(1, int(video_fps / fps))
        target_fps = video_fps / extract_every
    
    # Time-based range
    start_frame = int(start_time * video_fps) if start_time > 0 else 0
    end_frame = int(end_time * video_fps) if end_time else total_frames
    
    # Seek to start
    cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
    
    frame_count = 0
    extracted_count = 0
    saved_paths = []
    
    print(f"\nExtracting frames to: {output_dir}")
    print(f"  Target FPS: {target_fps:.2f} (extract every {extract_every} frames)")
    print(f"  Frame range: {start_frame} - {end_frame}")
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        current_frame = int(cap.get(cv2.CAP_PROP_POS_FRAMES)) - 1
        
        # Check end time
        if current_frame > end_frame:
            break
        
        # Check if we should extract this frame
        if (current_frame - start_frame) % extract_every == 0:
            frame_path = os.path.join(
                output_dir,
                f"frame_{extracted_count:06d}.png"
            )
            cv2.imwrite(frame_path, frame)
            saved_paths.append(frame_path)
            extracted_count += 1
            
            if extracted_count % 50 == 0:
                print(f"  Extracted {extracted_count} frames...")
        
        frame_count += 1
        
        # Check max frames limit
        if max_frames and extracted_count >= max_frames:
            print(f"  Reached max frames limit: {max_frames}")
            break
    
    cap.release()
    
    print(f"\n✓ Extraction complete: {extracted_count} frames saved")
    return saved_paths


def main():
    parser = argparse.ArgumentParser(
        description="Extract frames from video for frame-level processing",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Extract all frames at original FPS
  %(prog)s -v input.mp4 -o frames/

  # Extract at 12 FPS (half speed for 24fps video)
  %(prog)s -v input.mp4 -o frames/ --fps 12

  # Extract first 100 frames only
  %(prog)s -v input.mp4 -o frames/ --max-frames 100

  # Extract 5-second segment starting at 10s
  %(prog)s -v input.mp4 -o frames/ --start 10 --end 15
        """
    )
    
    parser.add_argument(
        "-v", "--video",
        required=True,
        help="Input video file path"
    )
    
    parser.add_argument(
        "-o", "--output-dir",
        required=True,
        help="Output directory for extracted frames"
    )
    
    parser.add_argument(
        "--fps",
        type=float,
        help="Target extraction FPS (default: original video FPS)"
    )
    
    parser.add_argument(
        "--max-frames",
        type=int,
        help="Maximum number of frames to extract"
    )
    
    parser.add_argument(
        "--start",
        type=float,
        default=0,
        help="Start time in seconds (default: 0)"
    )
    
    parser.add_argument(
        "--end",
        type=float,
        help="End time in seconds (default: video end)"
    )
    
    args = parser.parse_args()
    
    extract_frames(
        video_path=args.video,
        output_dir=args.output_dir,
        fps=args.fps,
        max_frames=args.max_frames,
        start_time=args.start,
        end_time=args.end
    )


if __name__ == "__main__":
    main()
