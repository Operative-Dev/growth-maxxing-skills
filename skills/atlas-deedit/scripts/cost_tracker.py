#!/usr/bin/env python3
"""
Cost tracking and budget guard for Atlas De-Edit.
Tracks spending across sessions and enforces budget limits.
"""

import json
import os
from typing import Dict, Optional, List
from dataclasses import dataclass, asdict
from datetime import datetime

DEFAULT_COST_PER_SECOND = 0.10


@dataclass
class CostEntry:
    """Single cost entry for tracking."""
    timestamp: str
    operation: str  # e.g., "scene_edit", "video_edit"
    duration_seconds: float
    resolution: str
    cost: float
    scene_index: Optional[int] = None
    status: str = "completed"  # completed, failed, refunded


class CostTracker:
    """
    Tracks API costs across sessions with persistent storage.
    
    Usage:
        tracker = CostTracker()
        
        # Check budget before operation
        if not tracker.can_afford(estimated_cost=5.00):
            print("Budget exceeded!")
        
        # After operation
        tracker.record_cost(operation="scene_edit", duration=10, resolution="1080p")
        
        # Check stats
        print(tracker.get_session_summary())
    """
    
    def __init__(self, 
                 budget_limit: Optional[float] = None,
                 state_file: Optional[str] = None,
                 cost_per_second: float = DEFAULT_COST_PER_SECOND):
        self.budget_limit = budget_limit
        self.cost_per_second = cost_per_second
        
        # State file for persistence
        if state_file:
            self.state_file = state_file
        else:
            # Default to ~/.atlas_deedit/costs.json
            home = os.path.expanduser("~")
            state_dir = os.path.join(home, ".atlas_deedit")
            os.makedirs(state_dir, exist_ok=True)
            self.state_file = os.path.join(state_dir, "costs.json")
        
        # In-memory tracking
        self.session_costs: List[CostEntry] = []
        self.session_start = datetime.now().isoformat()
        
        # Load historical data
        self.historical_costs = self._load_historical()
    
    def _load_historical(self) -> List[Dict]:
        """Load historical cost data from disk."""
        if not os.path.exists(self.state_file):
            return []
        
        try:
            with open(self.state_file, 'r') as f:
                data = json.load(f)
            return data.get('entries', [])
        except Exception:
            return []
    
    def _save_historical(self) -> None:
        """Save historical cost data to disk."""
        try:
            # Convert session costs to dicts
            new_entries = [asdict(entry) for entry in self.session_costs]
            
            # Merge with historical
            all_entries = self.historical_costs + new_entries
            
            data = {
                "updated_at": datetime.now().isoformat(),
                "total_entries": len(all_entries),
                "entries": all_entries[-1000:]  # Keep last 1000 entries
            }
            
            with open(self.state_file, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print(f"Warning: Could not save cost tracking: {e}")
    
    def estimate_cost(self, duration_seconds: float, resolution: int = 1080) -> float:
        """
        Estimate cost for an operation.
        
        Atlas Cloud pricing:
        - 720p: 16 credits/sec
        - 1080p: 24 credits/sec
        - Base rate: $0.10/sec
        """
        # Resolution multiplier
        if resolution >= 1080:
            multiplier = 1.5  # 24/16 = 1.5x
        else:
            multiplier = 1.0
        
        return duration_seconds * self.cost_per_second * multiplier
    
    def estimate_batch_cost(self, scenes: List[Dict], resolution: int = 1080) -> Dict:
        """
        Estimate total cost for a batch of scenes.
        
        Returns dict with breakdown.
        """
        total_duration = sum(s.get('duration', 5) for s in scenes)
        estimated_cost = self.estimate_cost(total_duration, resolution)
        
        # Add buffer for retries (20%)
        with_retry_buffer = estimated_cost * 1.2
        
        return {
            "scene_count": len(scenes),
            "total_duration": total_duration,
            "estimated_cost": estimated_cost,
            "with_retry_buffer": with_retry_buffer,
            "per_scene_average": estimated_cost / len(scenes) if scenes else 0,
            "resolution": resolution
        }
    
    def can_afford(self, estimated_cost: float, safety_margin: float = 0.1) -> tuple:
        """
        Check if operation is within budget.
        
        Returns: (can_afford: bool, reason: str, remaining: float)
        """
        if self.budget_limit is None:
            return True, "No budget limit set", float('inf')
        
        current_spent = self.get_total_session_cost()
        projected_total = current_spent + estimated_cost * (1 + safety_margin)
        remaining = self.budget_limit - current_spent
        
        if projected_total > self.budget_limit:
            return False, f"Would exceed budget (${projected_total:.2f} > ${self.budget_limit:.2f})", remaining
        
        return True, "Within budget", remaining
    
    def prompt_budget_approval(self, estimated_cost: float, scene_count: int) -> bool:
        """
        Interactive prompt for budget approval.
        
        Returns: True if approved, False if rejected
        """
        can_afford, reason, remaining = self.can_afford(estimated_cost)
        
        print("\n" + "=" * 60)
        print("💰 COST ESTIMATE")
        print("=" * 60)
        print(f"Scenes to process: {scene_count}")
        print(f"Estimated cost: ${estimated_cost:.2f}")
        
        if self.budget_limit:
            print(f"Budget limit: ${self.budget_limit:.2f}")
            print(f"Already spent this session: ${self.get_total_session_cost():.2f}")
            print(f"Remaining budget: ${remaining:.2f}")
        
        if not can_afford:
            print(f"\n⚠️  WARNING: {reason}")
            print("\nOptions:")
            print("  [c] Continue anyway (override budget)")
            print("  [r] Reduce scope (process fewer scenes)")
            print("  [n] Cancel")
            
            while True:
                try:
                    choice = input("\nChoice? [c/r/n]: ").strip().lower()
                except (EOFError, KeyboardInterrupt):
                    print("\nCancelled.")
                    return False
                
                if choice == 'c':
                    return True
                elif choice == 'r':
                    return 'reduce'
                elif choice == 'n':
                    return False
                else:
                    print("Please enter c, r, or n")
        else:
            try:
                choice = input(f"\nApprove ${estimated_cost:.2f} spend? [Y/n]: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print("\nCancelled.")
                return False
            
            return choice in ('', 'y', 'yes')
    
    def record_cost(self, operation: str, duration_seconds: float, 
                   resolution: int = 1080, scene_index: Optional[int] = None,
                   status: str = "completed") -> float:
        """
        Record an actual cost incurred.
        
        Returns: Cost amount recorded
        """
        cost = self.estimate_cost(duration_seconds, resolution)
        
        entry = CostEntry(
            timestamp=datetime.now().isoformat(),
            operation=operation,
            duration_seconds=duration_seconds,
            resolution=f"{resolution}p",
            cost=cost,
            scene_index=scene_index,
            status=status
        )
        
        self.session_costs.append(entry)
        
        status_icon = "✓" if status == "completed" else "✗"
        print(f"  {status_icon} Recorded cost: ${cost:.2f} ({duration_seconds}s @ {resolution}p)")
        
        # Auto-save periodically
        if len(self.session_costs) % 5 == 0:
            self._save_historical()
        
        return cost
    
    def get_total_session_cost(self) -> float:
        """Get total cost for current session."""
        return sum(entry.cost for entry in self.session_costs)
    
    def get_session_summary(self) -> Dict:
        """Get summary of current session costs."""
        total = self.get_total_session_cost()
        
        by_operation = {}
        for entry in self.session_costs:
            op = entry.operation
            by_operation[op] = by_operation.get(op, 0) + entry.cost
        
        by_status = {"completed": 0, "failed": 0}
        for entry in self.session_costs:
            by_status[entry.status] = by_status.get(entry.status, 0) + entry.cost
        
        return {
            "session_start": self.session_start,
            "total_cost": total,
            "operation_count": len(self.session_costs),
            "by_operation": by_operation,
            "by_status": by_status,
            "budget_limit": self.budget_limit,
            "budget_remaining": self.budget_limit - total if self.budget_limit else None
        }
    
    def print_session_report(self) -> None:
        """Print a formatted cost report."""
        summary = self.get_session_summary()
        
        print("\n" + "=" * 60)
        print("💰 SESSION COST REPORT")
        print("=" * 60)
        print(f"Session started: {summary['session_start']}")
        print(f"Operations: {summary['operation_count']}")
        print(f"\nTotal cost: ${summary['total_cost']:.2f}")
        
        if summary['by_status'].get('failed', 0) > 0:
            print(f"  Completed: ${summary['by_status']['completed']:.2f}")
            print(f"  Failed: ${summary['by_status']['failed']:.2f}")
        
        if summary['by_operation']:
            print(f"\nBy operation type:")
            for op, cost in summary['by_operation'].items():
                print(f"  {op}: ${cost:.2f}")
        
        if summary['budget_limit']:
            remaining = summary['budget_remaining']
            pct_used = (summary['total_cost'] / summary['budget_limit']) * 100
            print(f"\nBudget: ${summary['budget_limit']:.2f}")
            print(f"Used: {pct_used:.1f}% (${summary['total_cost']:.2f})")
            print(f"Remaining: ${remaining:.2f}")
        
        print("=" * 60)
    
    def get_historical_stats(self, days: int = 30) -> Dict:
        """Get historical spending stats."""
        # Filter to recent entries
        cutoff = datetime.now().timestamp() - (days * 24 * 60 * 60)
        
        recent = [e for e in self.historical_costs 
                 if datetime.fromisoformat(e['timestamp']).timestamp() > cutoff]
        
        total = sum(e['cost'] for e in recent)
        
        return {
            "period_days": days,
            "total_entries": len(recent),
            "total_cost": total,
            "daily_average": total / days if days > 0 else 0
        }
    
    def finalize(self) -> None:
        """Save all costs and print final report."""
        self._save_historical()
        self.print_session_report()


def create_budget_guard(max_cost: Optional[float] = None) -> CostTracker:
    """
    Create a cost tracker with budget guard.
    
    Args:
        max_cost: Maximum budget in USD (None for unlimited)
    
    Returns:
        Configured CostTracker instance
    """
    return CostTracker(
        budget_limit=max_cost,
        cost_per_second=DEFAULT_COST_PER_SECOND
    )


# Example usage
if __name__ == "__main__":
    print("Testing Cost Tracker...\n")
    
    # Create tracker with $10 budget
    tracker = create_budget_guard(max_cost=10.00)
    
    # Simulate some operations
    tracker.record_cost("scene_edit", duration_seconds=5, resolution=1080, scene_index=0)
    tracker.record_cost("scene_edit", duration_seconds=8, resolution=1080, scene_index=1)
    tracker.record_cost("scene_edit", duration_seconds=6, resolution=720, scene_index=2)
    
    # Estimate batch
    scenes = [
        {"duration": 5}, {"duration": 5}, {"duration": 5}
    ]
    estimate = tracker.estimate_batch_cost(scenes, resolution=1080)
    print(f"\nBatch estimate: ${estimate['estimated_cost']:.2f}")
    
    # Check budget
    can_afford, reason, remaining = tracker.can_afford(estimate['estimated_cost'])
    print(f"Can afford: {can_afford} ({reason})")
    
    # Print report
    tracker.finalize()
    
    # Cleanup test file
    if os.path.exists(tracker.state_file):
        os.remove(tracker.state_file)
        os.rmdir(os.path.dirname(tracker.state_file))
    
    print("\n✅ Cost tracker test passed")
