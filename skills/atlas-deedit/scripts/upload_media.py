#!/usr/bin/env python3
"""
Upload media files to Atlas Cloud for use with video editing API
"""

import argparse
import os
import sys
import requests

ATLASCLOUD_API_BASE = "https://api.atlascloud.ai"


def get_api_key() -> str:
    """Get Atlas Cloud API key from environment."""
    api_key = os.environ.get("ATLAS_API_KEY")
    if not api_key:
        print("Error: ATLAS_API_KEY environment variable not set")
        sys.exit(1)
    return api_key


def upload_file(file_path: str, api_key: str) -> str:
    """
    Upload a local file to Atlas Cloud storage.
    Falls back to Supabase upload if Atlas endpoint fails.
    
    Returns: Public URL to the uploaded file
    """
    if not os.path.exists(file_path):
        print(f"Error: File not found: {file_path}")
        sys.exit(1)
    
    file_size = os.path.getsize(file_path)
    if file_size > 100 * 1024 * 1024:  # 100MB limit
        print(f"Warning: File size is {file_size / 1024 / 1024:.1f} MB")
        print("Large files may timeout. Consider splitting video into segments.")
    
    url = f"{ATLASCLOUD_API_BASE}/api/v1/media/upload/"
    headers = {"Authorization": f"Bearer {api_key}"}
    
    print(f"Uploading: {file_path} ({file_size / 1024 / 1024:.2f} MB)...")
    
    try:
        with open(file_path, 'rb') as f:
            files = {'file': (os.path.basename(file_path), f)}
            response = requests.post(url, headers=headers, files=files, timeout=120)
        
        response.raise_for_status()
        data = response.json()
        
        uploaded_url = data.get("data", {}).get("url")
        if not uploaded_url:
            print(f"Error: No URL in upload response: {data}")
            sys.exit(1)
        
        print(f"✓ Upload complete")
        print(f"  URL: {uploaded_url}")
        return uploaded_url
        
    except requests.exceptions.RequestException as e:
        print(f"Atlas upload failed: {e}")
        if hasattr(e.response, 'text'):
            print(f"Response: {e.response.text}")
        
        # Fall back to Supabase upload
        print("Falling back to Supabase upload...")
        try:
            sys.path.insert(0, os.path.expanduser("~/.openclaw/workspace/skills/video-gen/scripts"))
            from utils import upload_to_supabase
            uploaded_url = upload_to_supabase(file_path, "media")
            print(f"✓ Upload complete (via Supabase)")
            print(f"  URL: {uploaded_url}")
            return uploaded_url
        except Exception as fallback_error:
            print(f"Supabase fallback also failed: {fallback_error}")
            sys.exit(1)


def main():
    parser = argparse.ArgumentParser(
        description="Upload media files to Atlas Cloud storage"
    )
    
    parser.add_argument(
        "-f", "--file",
        required=True,
        help="Path to local video/image file to upload"
    )
    
    args = parser.parse_args()
    
    api_key = get_api_key()
    uploaded_url = upload_file(args.file, api_key)
    
    # Print just the URL for easy piping to other commands
    print(f"\n{uploaded_url}")


if __name__ == "__main__":
    main()
