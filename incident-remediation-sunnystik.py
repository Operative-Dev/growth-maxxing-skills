#!/usr/bin/env python3
"""
Incident Remediation: SunnyStik Off-Brand Content Cleanup
===========================================================

This script:
1. Deletes the 5 off-brand bulk_submit jobs from ugc_slideshow_jobs
2. Updates the stuck slideshow_creations records to 'failed' status
3. Fixes the state file to remove off-brand topics
4. Reports on affected records

Off-brand topics to purge:
- "The Culture of Snowboarding: More Than a Sport"
- "From Beginner to Backcountry in One Winter"
- "3 Gear Mistakes That Ruin Your Ride"
- "The Best Backcountry Lines This Season"
- "5 Snowboard Tricks That Look Impossible"
"""

import json
import os
from pathlib import Path

import requests

# Load environment from .env.local
env_path = Path.home() / ".env.local"
if env_path.exists():
    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key, value)

# Config
SUPABASE_URL = "https://nrxjxekqwjzzbswqgnxq.supabase.co"
SUPABASE_SERVICE_ROLE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
STATE_DIR = Path("/tmp/daily-slideshow-state")

OFF_BRAND_TOPICS = [
    "The Culture of Snowboarding: More Than a Sport",
    "From Beginner to Backcountry in One Winter",
    "3 Gear Mistakes That Ruin Your Ride",
    "The Best Backcountry Lines This Season",
    "5 Snowboard Tricks That Look Impossible",
]


def get_supabase_headers():
    return {
        "apikey": SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
        "Content-Type": "application/json",
    }


def fetch_offbrand_jobs(client_slug: str):
    """Fetch the off-brand bulk_submit jobs for a client."""
    url = f"{SUPABASE_URL}/rest/v1/ugc_slideshow_jobs"
    headers = get_supabase_headers()
    
    # Fetch all bulk_submit jobs for this client
    params = {
        "select": "id,topic,status,metadata,created_at",
        "metadata->>client_id": f"eq.{client_slug}",
        "metadata->>source": "eq.bulk_submit",
    }
    
    resp = requests.get(url, headers=headers, params=params, timeout=30)
    resp.raise_for_status()
    jobs = resp.json()
    
    # Filter to only the off-brand topics
    offbrand_jobs = [j for j in jobs if j.get("topic") in OFF_BRAND_TOPICS]
    return offbrand_jobs


def fetch_stuck_creations(client_slug: str):
    """Fetch stuck slideshow_creations records."""
    url = f"{SUPABASE_URL}/rest/v1/slideshow_creations"
    headers = get_supabase_headers()
    
    params = {
        "select": "id,brand_slug,idea_text,status,metadata,created_at",
        "brand_slug": f"eq.{client_slug}",
        "status": "eq.generating",
    }
    
    resp = requests.get(url, headers=headers, params=params, timeout=30)
    resp.raise_for_status()
    creations = resp.json()
    
    # Filter to only the off-brand topics
    stuck_creations = [c for c in creations if c.get("idea_text") in OFF_BRAND_TOPICS]
    return stuck_creations


def delete_job(job_id: str):
    """Delete a job from ugc_slideshow_jobs."""
    url = f"{SUPABASE_URL}/rest/v1/ugc_slideshow_jobs"
    headers = get_supabase_headers()
    
    params = {"id": f"eq.{job_id}"}
    resp = requests.delete(url, headers=headers, params=params, timeout=30)
    resp.raise_for_status()
    return True


def update_creation_status(creation_id: str, status: str = "failed"):
    """Update a slideshow_creations record status."""
    url = f"{SUPABASE_URL}/rest/v1/slideshow_creations"
    headers = get_supabase_headers()
    
    params = {"id": f"eq.{creation_id}"}
    payload = {"status": status}
    
    resp = requests.patch(url, headers=headers, params=params, json=payload, timeout=30)
    resp.raise_for_status()
    return True


def fix_state_file(client_slug: str):
    """Remove off-brand topics from the state file."""
    state_file = STATE_DIR / f"{client_slug}.json"
    if not state_file.exists():
        print(f"  State file not found: {state_file}")
        return False
    
    state = json.loads(state_file.read_text())
    original_topics = state.get("recent_topics", [])
    
    # Filter out off-brand topics
    cleaned_topics = [t for t in original_topics if t not in OFF_BRAND_TOPICS]
    
    # Also check if last_topic is off-brand
    if state.get("last_topic") in OFF_BRAND_TOPICS:
        # Find the first on-brand topic to use as last_topic
        onbrand = [t for t in cleaned_topics if t not in OFF_BRAND_TOPICS]
        if onbrand:
            state["last_topic"] = onbrand[0]
        else:
            state["last_topic"] = None
    
    state["recent_topics"] = cleaned_topics
    
    # Write back
    state_file.write_text(json.dumps(state, indent=2))
    
    removed_count = len(original_topics) - len(cleaned_topics)
    print(f"  Removed {removed_count} off-brand topics from state file")
    print(f"  Topics remaining: {len(cleaned_topics)}")
    return True


def main():
    client_slug = "sunnystik"
    
    print("=" * 70)
    print("SunnyStik Off-Brand Content Cleanup")
    print("=" * 70)
    
    if not SUPABASE_SERVICE_ROLE_KEY:
        print("ERROR: SUPABASE_SERVICE_ROLE_KEY not set")
        return 1
    
    # Step 1: Fetch off-brand jobs
    print(f"\n[1/4] Fetching off-brand bulk_submit jobs for {client_slug}...")
    offbrand_jobs = fetch_offbrand_jobs(client_slug)
    print(f"  Found {len(offbrand_jobs)} off-brand jobs to delete:")
    for job in offbrand_jobs:
        print(f"    - {job['topic'][:60]}... (ID: {job['id']})")
    
    # Step 2: Fetch stuck creations
    print(f"\n[2/4] Fetching stuck slideshow_creations for {client_slug}...")
    stuck_creations = fetch_stuck_creations(client_slug)
    print(f"  Found {len(stuck_creations)} stuck creations to mark as failed:")
    for creation in stuck_creations:
        print(f"    - {creation['idea_text'][:60]}... (ID: {creation['id']})")
    
    # Step 3: Delete jobs
    print(f"\n[3/4] Deleting off-brand jobs...")
    deleted_count = 0
    for job in offbrand_jobs:
        try:
            delete_job(job["id"])
            print(f"  ✓ Deleted job: {job['id']}")
            deleted_count += 1
        except Exception as e:
            print(f"  ✗ Failed to delete job {job['id']}: {e}")
    print(f"  Deleted {deleted_count}/{len(offbrand_jobs)} jobs")
    
    # Step 4: Update stuck creations
    print(f"\n[4/4] Marking stuck creations as failed...")
    updated_count = 0
    for creation in stuck_creations:
        try:
            update_creation_status(creation["id"], "failed")
            print(f"  ✓ Updated creation: {creation['id']}")
            updated_count += 1
        except Exception as e:
            print(f"  ✗ Failed to update creation {creation['id']}: {e}")
    print(f"  Updated {updated_count}/{len(stuck_creations)} creations")
    
    # Step 5: Fix state file
    print(f"\n[5/4] Fixing state file...")
    fix_state_file(client_slug)
    
    print("\n" + "=" * 70)
    print("Cleanup Complete!")
    print("=" * 70)
    print(f"Summary:")
    print(f"  - Deleted {deleted_count} off-brand jobs from ugc_slideshow_jobs")
    print(f"  - Updated {updated_count} stuck creations to 'failed' status")
    print(f"  - Cleaned state file to remove off-brand topic contamination")
    print(f"\nNext steps:")
    print(f"  - Apply the patched daily-slideshow-planner.py to prevent recurrence")
    print(f"  - Run daily-slideshow-planner.py to generate fresh on-brand content")
    
    return 0


if __name__ == "__main__":
    exit(main())
