#!/usr/bin/env python3
"""
Manual scene boundary editor.
Review and adjust auto-detected scene boundaries before processing.
"""

import os
import sys
import json

try:
    import cv2
    import numpy as np
except ImportError:
    print("Error: opencv-python required")
    print("Install: pip install opencv-python")
    sys.exit(1)


class SceneBoundaryEditor:
    """
    Interactive editor for adjusting scene cut points.
    
    Usage:
        editor = SceneBoundaryEditor("video.mp4")
        
        # Auto-detect first
        editor.auto_detect()
        
        # Review and adjust
        editor.review_boundaries()
        
        # Save final boundaries
        editor.save_boundaries("scene_cuts.json")
    """
    
    def __init__(self, video_path: str):
        self.video_path = video_path
        self.cap = cv2.VideoCapture(video_path)
        
        if not self.cap.isOpened():
            raise ValueError(f"Cannot open video: {video_path}")
        
        self.fps = self.cap.get(cv2.CAP_PROP_FPS)
        self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.duration = self.total_frames / self.fps
        
        self.boundaries = []  # List of frame numbers where scenes cut
        self.preview_frames = {}  # Cache of frame images
        
        print(f"Loaded: {video_path}")
        print(f"Duration: {self.duration:.2f}s, FPS: {self.fps:.2f}, Frames: {self.total_frames}")
    
    def auto_detect(self, threshold: float = 30.0, min_scene_duration: float = 2.0) -> List[int]:
        """Auto-detect scene boundaries using histogram comparison."""
        print(f"\n🔍 Auto-detecting scenes (threshold={threshold})...")
        
        boundaries = []
        prev_hist = None
        min_frames = int(min_scene_duration * self.fps)
        last_cut = 0
        
        frame_num = 0
        while True:
            ret, frame = self.cap.read()
            if not ret:
                break
            
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            hist = cv2.calcHist([gray], [0], None, [256], [0, 256])
            
            if prev_hist is not None:
                diff = cv2.compareHist(prev_hist, hist, cv2.HISTCMP_CHISQR)
                
                if diff > threshold and (frame_num - last_cut) >= min_frames:
                    boundaries.append(frame_num)
                    last_cut = frame_num
            
            prev_hist = hist
            frame_num += 1
            
            if frame_num % 500 == 0:
                print(f"  Analyzed {frame_num}/{self.total_frames} frames...")
        
        self.boundaries = boundaries
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        
        print(f"✓ Detected {len(boundaries)} scene boundaries")
        return boundaries
    
    def get_frame_at(self, frame_num: int) -> np.ndarray:
        """Get frame image at specific frame number."""
        if frame_num in self.preview_frames:
            return self.preview_frames[frame_num]
        
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
        ret, frame = self.cap.read()
        
        if not ret:
            return None
        
        # Add timestamp overlay
        timestamp = frame_num / self.fps
        text = f"Frame {frame_num} | {timestamp:.2f}s"
        cv2.putText(frame, text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX,
                   0.7, (0, 255, 0), 2)
        
        # Resize for display if needed
        h, w = frame.shape[:2]
        if h > 480:
            scale = 480 / h
            frame = cv2.resize(frame, (int(w * scale), int(h * scale)))
        
        self.preview_frames[frame_num] = frame
        return frame
    
    def display_boundary_preview(self, boundary_index: int) -> None:
        """Display preview of a scene boundary (before/after frames)."""
        if boundary_index >= len(self.boundaries):
            print("Invalid boundary index")
            return
        
        cut_frame = self.boundaries[boundary_index]
        
        # Get frames around cut point
        before_frame = max(0, cut_frame - 5)
        after_frame = min(self.total_frames - 1, cut_frame + 5)
        
        before = self.get_frame_at(before_frame)
        after = self.get_frame_at(after_frame)
        
        if before is None or after is None:
            print("Could not load frames")
            return
        
        # Create side-by-side comparison
        h = max(before.shape[0], after.shape[0])
        w = before.shape[1] + after.shape[1] + 20  # Gap between
        
        comparison = np.zeros((h, w, 3), dtype=np.uint8)
        comparison[:before.shape[0], :before.shape[1]] = before
        comparison[:after.shape[0], before.shape[1] + 20:before.shape[1] + 20 + after.shape[1]] = after
        
        # Add labels
        cv2.putText(comparison, "BEFORE CUT", (10, h - 20),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        cv2.putText(comparison, "AFTER CUT", (before.shape[1] + 30, h - 20),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        
        # Display
        window_name = f"Boundary {boundary_index + 1}/{len(self.boundaries)} | Frame {cut_frame}"
        cv2.imshow(window_name, comparison)
        
        print(f"\n📍 Boundary {boundary_index + 1}: Frame {cut_frame} ({cut_frame/self.fps:.2f}s)")
        print("Keys: [n]ext | [p]revious | [j]ump | [a]dd | [d]elete | [←/→] nudge | [s]ave | [q]uit")
        
        return window_name
    
    def interactive_edit(self) -> List[int]:
        """
        Launch interactive editor for scene boundaries.
        
        Returns:
            Final list of boundary frame numbers
        """
        if not self.boundaries:
            print("No boundaries to edit. Run auto_detect() first.")
            return []
        
        print("\n🎬 Scene Boundary Editor")
        print("=" * 60)
        
        current_idx = 0
        window_name = None
        
        while True:
            # Show current boundary
            window_name = self.display_boundary_preview(current_idx)
            
            # Wait for key
            key = cv2.waitKey(0) & 0xFF
            
            if key == ord('q'):
                print("\nQuitting without saving...")
                break
            
            elif key == ord('n'):
                # Next boundary
                current_idx = (current_idx + 1) % len(self.boundaries)
            
            elif key == ord('p'):
                # Previous boundary
                current_idx = (current_idx - 1) % len(self.boundaries)
            
            elif key == ord('j'):
                # Jump to specific frame
                cv2.destroyAllWindows()
                try:
                    target = input("\nEnter frame number to jump to: ").strip()
                    target_frame = int(target)
                    
                    # Find closest boundary
                    closest_idx = min(range(len(self.boundaries)),
                                    key=lambda i: abs(self.boundaries[i] - target_frame))
                    current_idx = closest_idx
                    print(f"Jumped to boundary {current_idx + 1} (frame {self.boundaries[current_idx]})")
                except ValueError:
                    print("Invalid frame number")
            
            elif key == ord('a'):
                # Add new boundary
                cv2.destroyAllWindows()
                try:
                    target = input("\nEnter frame number for new boundary: ").strip()
                    new_frame = int(target)
                    
                    if 0 <= new_frame <= self.total_frames:
                        self.boundaries.append(new_frame)
                        self.boundaries.sort()
                        current_idx = self.boundaries.index(new_frame)
                        print(f"✓ Added boundary at frame {new_frame}")
                    else:
                        print(f"Frame out of range (0-{self.total_frames})")
                except ValueError:
                    print("Invalid frame number")
            
            elif key == ord('d'):
                # Delete current boundary
                if len(self.boundaries) > 1:
                    removed = self.boundaries.pop(current_idx)
                    current_idx = min(current_idx, len(self.boundaries) - 1)
                    print(f"✓ Deleted boundary at frame {removed}")
                else:
                    print("⚠️ Cannot delete last boundary")
            
            elif key == 81:  # Left arrow
                # Nudge boundary back 1 frame
                if self.boundaries[current_idx] > 0:
                    self.boundaries[current_idx] -= 1
                    self.preview_frames.clear()  # Clear cache
            
            elif key == 83:  # Right arrow
                # Nudge boundary forward 1 frame
                if self.boundaries[current_idx] < self.total_frames - 1:
                    self.boundaries[current_idx] += 1
                    self.preview_frames.clear()
            
            elif key == ord('s'):
                # Save and quit
                print("\n✓ Saved boundaries:")
                for i, frame in enumerate(self.boundaries):
                    print(f"  {i+1}. Frame {frame} ({frame/self.fps:.2f}s)")
                break
            
            cv2.destroyAllWindows()
        
        cv2.destroyAllWindows()
        return self.boundaries
    
    def list_boundaries(self) -> None:
        """Print all current boundaries."""
        print(f"\n📍 Scene Boundaries ({len(self.boundaries)} total):")
        print("-" * 40)
        
        prev_frame = 0
        for i, frame in enumerate(self.boundaries):
            duration = (frame - prev_frame) / self.fps
            print(f"{i+1:2d}. Frame {frame:6d} ({frame/self.fps:6.2f}s) | Scene {i+1} duration: {duration:.2f}s")
            prev_frame = frame
        
        # Last scene
        last_duration = (self.total_frames - prev_frame) / self.fps
        print(f"    End  {self.total_frames:6d} | Scene {len(self.boundaries)+1} duration: {last_duration:.2f}s")
    
    def save_boundaries(self, output_path: str) -> None:
        """Save boundaries to JSON file."""
        data = {
            "video_path": self.video_path,
            "fps": self.fps,
            "total_frames": self.total_frames,
            "duration": self.duration,
            "boundaries": self.boundaries,
            "scene_count": len(self.boundaries) + 1
        }
        
        with open(output_path, 'w') as f:
            json.dump(data, f, indent=2)
        
        print(f"✓ Saved boundaries to: {output_path}")
    
    def load_boundaries(self, input_path: str) -> None:
        """Load boundaries from JSON file."""
        with open(input_path, 'r') as f:
            data = json.load(f)
        
        self.boundaries = data.get("boundaries", [])
        print(f"✓ Loaded {len(self.boundaries)} boundaries from: {input_path}")
    
    def get_scene_ranges(self) -> List[tuple]:
        """
        Get list of (start_frame, end_frame) tuples for each scene.
        
        Returns:
            List of (start, end) frame number tuples
        """
        ranges = []
        prev_frame = 0
        
        for boundary in self.boundaries:
            ranges.append((prev_frame, boundary))
            prev_frame = boundary
        
        # Last scene
        ranges.append((prev_frame, self.total_frames))
        
        return ranges
    
    def close(self) -> None:
        """Release video capture."""
        self.cap.release()
        cv2.destroyAllWindows()


def quick_edit_mode(video_path: str) -> List[int]:
    """
    Quick mode: auto-detect, show summary, offer to save.
    Non-interactive - useful for automation.
    
    Returns:
        List of boundary frame numbers
    """
    editor = SceneBoundaryEditor(video_path)
    
    # Auto detect
    editor.auto_detect()
    
    # Show summary
    editor.list_boundaries()
    
    # Ask if user wants to edit
    try:
        choice = input("\nEdit boundaries interactively? [y/N]: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        choice = 'n'
    
    if choice == 'y':
        boundaries = editor.interactive_edit()
    else:
        boundaries = editor.boundaries
    
    # Save
    default_path = os.path.splitext(video_path)[0] + "_boundaries.json"
    try:
        save_path = input(f"\nSave boundaries to [{default_path}]: ").strip()
        save_path = save_path or default_path
    except (EOFError, KeyboardInterrupt):
        save_path = default_path
    
    editor.save_boundaries(save_path)
    editor.close()
    
    return boundaries


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Edit scene boundaries for video")
    parser.add_argument("video", help="Path to video file")
    parser.add_argument("--auto", action="store_true", help="Auto-detect only, no interactive edit")
    parser.add_argument("--load", help="Load boundaries from JSON file instead of auto-detect")
    parser.add_argument("--threshold", type=float, default=30.0, help="Detection threshold")
    parser.add_argument("--min-duration", type=float, default=2.0, help="Minimum scene duration")
    parser.add_argument("-o", "--output", help="Output JSON file path")
    
    args = parser.parse_args()
    
    if not os.path.exists(args.video):
        print(f"Error: Video not found: {args.video}")
        sys.exit(1)
    
    editor = SceneBoundaryEditor(args.video)
    
    # Load or detect
    if args.load:
        editor.load_boundaries(args.load)
    else:
        editor.auto_detect(threshold=args.threshold, min_scene_duration=args.min_duration)
    
    # Show summary
    editor.list_boundaries()
    
    # Interactive edit or auto mode
    if not args.auto:
        try:
            choice = input("\nEdit boundaries interactively? [y/N]: ").strip().lower()
            if choice == 'y':
                editor.interactive_edit()
        except (EOFError, KeyboardInterrupt):
            pass
    
    # Save
    output_path = args.output or os.path.splitext(args.video)[0] + "_boundaries.json"
    editor.save_boundaries(output_path)
    editor.close()
    
    print(f"\n✓ Done: {output_path}")
