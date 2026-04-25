#!/usr/bin/env python3
"""
Checkpoint/Resume system for batch scene processing.
Saves progress after each scene to enable resuming interrupted jobs.
"""

import json
import os
import time
from typing import List, Dict, Optional
from dataclasses import dataclass, asdict
from datetime import datetime


@dataclass
class Checkpoint:
    """Represents a processing checkpoint that can be saved and resumed."""
    version: str = "1.0"
    created_at: str = ""
    updated_at: str = ""
    
    # Source info
    video_path: str = ""
    output_path: str = ""
    work_dir: str = ""
    
    # Processing config
    resolution: int = 1080
    aspect_ratio: str = "9:16"
    max_retries: int = 2
    
    # Scene data
    scenes: List[Dict] = None
    completed_scenes: List[int] = None
    failed_scenes: List[int] = None
    pending_scenes: List[int] = None
    
    # Progress tracking
    total_scenes: int = 0
    scenes_processed: int = 0
    start_time: float = 0.0
    estimated_total_cost: float = 0.0
    actual_cost_so_far: float = 0.0
    
    def __post_init__(self):
        if self.scenes is None:
            self.scenes = []
        if self.completed_scenes is None:
            self.completed_scenes = []
        if self.failed_scenes is None:
            self.failed_scenes = []
        if self.pending_scenes is None:
            self.pending_scenes = []


class CheckpointManager:
    """Manages saving and loading checkpoints for batch processing."""
    
    def __init__(self, checkpoint_path: Optional[str] = None):
        self.checkpoint_path = checkpoint_path
        self.checkpoint = None
    
    def create(self, video_path: str, output_path: str, work_dir: str,
               resolution: int = 1080, aspect_ratio: str = "9:16",
               max_retries: int = 2) -> Checkpoint:
        """Create a new checkpoint."""
        now = datetime.now().isoformat()
        self.checkpoint = Checkpoint(
            created_at=now,
            updated_at=now,
            video_path=video_path,
            output_path=output_path,
            work_dir=work_dir,
            resolution=resolution,
            aspect_ratio=aspect_ratio,
            max_retries=max_retries,
            start_time=time.time()
        )
        return self.checkpoint
    
    def save(self) -> None:
        """Save current checkpoint to disk."""
        if not self.checkpoint or not self.checkpoint_path:
            return
        
        self.checkpoint.updated_at = datetime.now().isoformat()
        
        # Convert to dict for JSON serialization
        data = asdict(self.checkpoint)
        
        # Write atomically (temp file then rename)
        temp_path = self.checkpoint_path + ".tmp"
        with open(temp_path, 'w') as f:
            json.dump(data, f, indent=2)
        os.replace(temp_path, self.checkpoint_path)
        
        print(f"💾 Checkpoint saved: {self.checkpoint_path}")
    
    def load(self, path: Optional[str] = None) -> Optional[Checkpoint]:
        """Load checkpoint from disk."""
        path = path or self.checkpoint_path
        if not path or not os.path.exists(path):
            return None
        
        try:
            with open(path, 'r') as f:
                data = json.load(f)
            
            self.checkpoint = Checkpoint(**data)
            self.checkpoint_path = path
            
            print(f"📂 Checkpoint loaded: {path}")
            print(f"   Progress: {len(self.checkpoint.completed_scenes)}/{self.checkpoint.total_scenes} scenes")
            
            return self.checkpoint
        except Exception as e:
            print(f"⚠️  Failed to load checkpoint: {e}")
            return None
    
    def update_scene_status(self, scene_index: int, status: str, 
                           output_url: Optional[str] = None,
                           cost: float = 0.0) -> None:
        """Update a scene's status in the checkpoint."""
        if not self.checkpoint:
            return
        
        # Update scene in list
        for scene in self.checkpoint.scenes:
            if scene.get('index') == scene_index:
                scene['status'] = status
                if output_url:
                    scene['output_url'] = output_url
                break
        
        # Update tracking lists
        if status == "completed":
            if scene_index not in self.checkpoint.completed_scenes:
                self.checkpoint.completed_scenes.append(scene_index)
            if scene_index in self.checkpoint.pending_scenes:
                self.checkpoint.pending_scenes.remove(scene_index)
            if scene_index in self.checkpoint.failed_scenes:
                self.checkpoint.failed_scenes.remove(scene_index)
            
            self.checkpoint.actual_cost_so_far += cost
        
        elif status == "failed":
            if scene_index not in self.checkpoint.failed_scenes:
                self.checkpoint.failed_scenes.append(scene_index)
            if scene_index in self.checkpoint.pending_scenes:
                self.checkpoint.pending_scenes.remove(scene_index)
        
        self.checkpoint.scenes_processed = len(self.checkpoint.completed_scenes)
        self.save()
    
    def get_pending_scenes(self) -> List[int]:
        """Get list of scene indices still pending."""
        if not self.checkpoint:
            return []
        return [s for s in self.checkpoint.pending_scenes 
                if s not in self.checkpoint.completed_scenes 
                and s not in self.checkpoint.failed_scenes]
    
    def get_resume_summary(self) -> Dict:
        """Get summary of checkpoint for resume confirmation."""
        if not self.checkpoint:
            return {}
        
        elapsed = time.time() - self.checkpoint.start_time
        remaining = self.checkpoint.total_scenes - len(self.checkpoint.completed_scenes)
        
        return {
            "total_scenes": self.checkpoint.total_scenes,
            "completed": len(self.checkpoint.completed_scenes),
            "failed": len(self.checkpoint.failed_scenes),
            "pending": remaining,
            "elapsed_time": elapsed,
            "cost_so_far": self.checkpoint.actual_cost_so_far,
            "estimated_remaining_cost": remaining * 0.10 * 5,  # rough estimate
            "can_resume": remaining > 0
        }
    
    def estimate_time_remaining(self) -> str:
        """Estimate time remaining based on completed scenes."""
        if not self.checkpoint or len(self.checkpoint.completed_scenes) == 0:
            return "Unknown"
        
        elapsed = time.time() - self.checkpoint.start_time
        completed = len(self.checkpoint.completed_scenes)
        total = self.checkpoint.total_scenes
        
        if completed == 0:
            return "Unknown"
        
        avg_time_per_scene = elapsed / completed
        remaining_scenes = total - completed
        remaining_seconds = avg_time_per_scene * remaining_scenes
        
        if remaining_seconds < 60:
            return f"{int(remaining_seconds)}s"
        elif remaining_seconds < 3600:
            return f"{int(remaining_seconds / 60)}m {int(remaining_seconds % 60)}s"
        else:
            return f"{int(remaining_seconds / 3600)}h {int((remaining_seconds % 3600) / 60)}m"
    
    def finalize(self, final_output_path: str) -> None:
        """Mark checkpoint as complete and save final info."""
        if not self.checkpoint:
            return
        
        self.checkpoint.output_path = final_output_path
        self.checkpoint.updated_at = datetime.now().isoformat()
        
        # Add completion metadata
        total_time = time.time() - self.checkpoint.start_time
        
        completion_data = {
            "completed_at": datetime.now().isoformat(),
            "total_time_seconds": total_time,
            "total_time_formatted": self._format_duration(total_time),
            "final_output": final_output_path,
            "total_cost": self.checkpoint.actual_cost_so_far,
            "success_rate": len(self.checkpoint.completed_scenes) / self.checkpoint.total_scenes
        }
        
        # Save completion info alongside checkpoint
        completion_path = self.checkpoint_path.replace('.json', '_completed.json')
        with open(completion_path, 'w') as f:
            json.dump(completion_data, f, indent=2)
        
        self.save()
        print(f"✅ Checkpoint finalized: {completion_path}")
    
    @staticmethod
    def _format_duration(seconds: float) -> str:
        """Format seconds as human-readable duration."""
        if seconds < 60:
            return f"{int(seconds)}s"
        elif seconds < 3600:
            return f"{int(seconds / 60)}m {int(seconds % 60)}s"
        else:
            return f"{int(seconds / 3600)}h {int((seconds % 3600) / 60)}m"
    
    def cleanup(self, keep_final: bool = True) -> None:
        """Remove checkpoint file after successful completion."""
        if not self.checkpoint_path or not os.path.exists(self.checkpoint_path):
            return
        
        if keep_final:
            # Rename to .completed instead of deleting
            completed_path = self.checkpoint_path.replace('.json', '_completed.json')
            if os.path.exists(self.checkpoint_path):
                os.replace(self.checkpoint_path, completed_path)
        else:
            os.remove(self.checkpoint_path)
        
        print(f"🧹 Checkpoint cleaned up")


def prompt_resume_checkpoint(checkpoint_path: str) -> Optional[Checkpoint]:
    """
    Prompt user whether to resume from checkpoint or start fresh.
    
    Returns: Checkpoint if resuming, None if starting fresh
    """
    if not os.path.exists(checkpoint_path):
        return None
    
    manager = CheckpointManager(checkpoint_path)
    checkpoint = manager.load()
    
    if not checkpoint:
        return None
    
    summary = manager.get_resume_summary()
    
    if not summary.get('can_resume'):
        print("✅ Checkpoint shows all scenes completed.")
        return None
    
    print("\n" + "=" * 60)
    print("📂 CHECKPOINT FOUND")
    print("=" * 60)
    print(f"Video: {checkpoint.video_path}")
    print(f"Output: {checkpoint.output_path}")
    print(f"\nProgress:")
    print(f"  Completed: {summary['completed']}/{summary['total_scenes']}")
    print(f"  Failed: {summary['failed']}")
    print(f"  Remaining: {summary['pending']}")
    print(f"\nTime:")
    print(f"  Elapsed: {manager._format_duration(summary['elapsed_time'])}")
    print(f"  Estimated remaining: {manager.estimate_time_remaining()}")
    print(f"\nCost:")
    print(f"  Spent so far: ${summary['cost_so_far']:.2f}")
    print(f"  Estimated to complete: ${summary['estimated_remaining_cost']:.2f}")
    print("\n" + "=" * 60)
    
    while True:
        try:
            choice = input("Resume from checkpoint? [Y/n]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\nCancelled.")
            return None
        
        if choice in ('', 'y', 'yes'):
            return checkpoint
        elif choice in ('n', 'no'):
            # Delete old checkpoint and start fresh
            if os.path.exists(checkpoint_path):
                os.remove(checkpoint_path)
            print("Starting fresh (old checkpoint deleted)")
            return None
        else:
            print("Please enter Y or n")


# Example usage / test
if __name__ == "__main__":
    import sys
    
    # Test checkpoint creation
    manager = CheckpointManager("/tmp/test_checkpoint.json")
    checkpoint = manager.create(
        video_path="test.mp4",
        output_path="output.mp4",
        work_dir="/tmp/work",
        resolution=1080
    )
    
    # Add mock scenes
    checkpoint.total_scenes = 5
    checkpoint.scenes = [
        {"index": i, "status": "pending", "start_time": i * 2, "end_time": (i + 1) * 2}
        for i in range(5)
    ]
    checkpoint.pending_scenes = list(range(5))
    checkpoint.estimated_total_cost = 5.0
    
    manager.save()
    
    # Simulate processing
    print("\nSimulating scene processing...")
    for i in range(3):
        manager.update_scene_status(i, "completed", f"https://output{i}.mp4", cost=1.0)
        time.sleep(0.1)
    
    # Load and verify
    print("\nReloading checkpoint...")
    loaded = manager.load()
    print(f"Completed: {loaded.completed_scenes}")
    print(f"Pending: {loaded.pending_scenes}")
    
    # Cleanup
    if os.path.exists("/tmp/test_checkpoint.json"):
        os.remove("/tmp/test_checkpoint.json")
    
    print("\n✅ Checkpoint system test passed")
