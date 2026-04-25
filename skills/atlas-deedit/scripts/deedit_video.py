#!/usr/bin/env python3
"""
Atlas De-Edit: Video editing using Wan 2.7 via Atlas Cloud API
De-edit workflow - remove/add elements, style transfer, object removal
"""

import argparse
import json
import os
import sys
import time
import requests
from typing import Optional

ATLASCLOUD_API_BASE = "https://api.atlascloud.ai"


def get_api_key() -> str:
    """Get Atlas Cloud API key from environment."""
    api_key = os.environ.get("ATLAS_API_KEY")
    if not api_key:
        print("Error: ATLAS_API_KEY environment variable not set")
        print("Get your key at: https://www.atlascloud.ai/console")
        sys.exit(1)
    return api_key


def _find_video_url(data):
    """Recursively find a video URL in Atlas API response data."""
    if isinstance(data, str) and data.startswith("http"):
        return data
    if isinstance(data, dict):
        for k in ["video_url", "url", "video", "output_url"]:
            v = data.get(k)
            if isinstance(v, str) and v.startswith("http"):
                return v
        for k in ["outputs", "output", "results", "data"]:
            v = data.get(k)
            if v:
                r = _find_video_url(v)
                if r:
                    return r
        for v in data.values():
            if isinstance(v, str) and v.startswith("http") and (".mp4" in v or "video" in v.lower()):
                return v
    if isinstance(data, list):
        for item in data:
            r = _find_video_url(item)
            if r:
                return r
    return None


def submit_video_edit(
    api_key: str,
    input_video_url: str,
    instruction: str,
    duration: int = 10,
    resolution: int = 1080,
    reference_image_url: Optional[str] = None,
    aspect_ratio: str = "9:16"
) -> tuple:
    """
    Submit a video editing job to Atlas Cloud Wan 2.7 video-edit endpoint.
    
    Returns: (prediction_id, poll_url) tuple
    """
    url = f"{ATLASCLOUD_API_BASE}/api/v1/model/generateVideo"
    
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    # Wan 2.7 video-edit model
    model_slug = "alibaba/wan-2.7/video-edit"
    
    # Use flat payload format matching the model schema
    payload = {
        "model": model_slug,
        "video": input_video_url,  # Single video URL
        "prompt": instruction,
        "resolution": f"{resolution}P",  # uppercase P
        "ratio": aspect_ratio,
    }
    
    # Duration: 0 means match input, positive value clips from start
    if duration:
        payload["duration"] = duration
    
    # Reference images for style/content guidance
    if reference_image_url:
        payload["images"] = [reference_image_url]
    
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=60)
        response.raise_for_status()
        data = response.json()
        
        # Parse response the Atlas way
        resp_data = data.get("data", {})
        prediction_id = resp_data.get("id")
        poll_url = resp_data.get("urls", {}).get("get") if isinstance(resp_data, dict) else None
        
        if not prediction_id:
            print(f"Error: No prediction ID in response: {data}")
            sys.exit(1)
        
        if not poll_url:
            print(f"Error: No poll URL in response: {data}")
            sys.exit(1)
        
        print(f"✓ Job submitted: {prediction_id}")
        print(f"  Poll URL: {poll_url}")
        return prediction_id, poll_url
        
    except requests.exceptions.RequestException as e:
        print(f"Error submitting job: {e}")
        if hasattr(e, 'response') and e.response is not None:
            print(f"Response: {e.response.text}")
        sys.exit(1)


def poll_for_result(
    api_key: str,
    poll_url: str,
    prediction_id: str,
    timeout: int = 1800,
    poll_interval: int = 5
) -> str:
    """
    Poll for job completion and return output URL.
    
    Returns: URL to the edited video
    """
    headers = {"Authorization": f"Bearer {api_key}"}
    
    start_time = time.time()
    
    print(f"⏳ Polling for result (timeout: {timeout}s)...")
    
    while time.time() - start_time < timeout:
        try:
            response = requests.get(poll_url, headers=headers, timeout=30)
            response.raise_for_status()
            data = response.json()
            
            # Parse response the Atlas way
            status_data = data.get("data", data)
            status = status_data.get("status", "").lower() if isinstance(status_data, dict) else ""
            
            if status in ("succeeded", "completed", "success", "done"):
                output_url = _find_video_url(status_data)
                if output_url:
                    print(f"✓ Edit complete!")
                    print(f"  Output URL: {output_url}")
                    return output_url
                else:
                    print("Error: Job completed but no output URL found")
                    print(f"  Response: {json.dumps(status_data)[:500]}")
                    sys.exit(1)
                    
            elif status in ("failed", "error", "cancelled"):
                error_msg = status_data.get("error", "Unknown error") if isinstance(status_data, dict) else "Unknown error"
                print(f"✗ Job failed: {error_msg}")
                sys.exit(1)
            
            # Still processing
            elapsed = int(time.time() - start_time)
            print(f"  Status: {status}... (elapsed: {elapsed}s)")
            time.sleep(poll_interval)
            
        except requests.exceptions.RequestException as e:
            print(f"Warning: Poll error: {e}")
            time.sleep(poll_interval)
    
    print(f"Error: Polling timeout after {timeout} seconds")
    print(f"Job ID: {prediction_id}")
    print(f"Check status manually at: {poll_url}")
    sys.exit(1)


def download_result(output_url: str, output_path: str) -> None:
    """Download the edited video to local file."""
    print(f"⬇ Downloading to {output_path}...")
    
    # Ensure output directory exists
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    
    try:
        response = requests.get(output_url, stream=True, timeout=120)
        response.raise_for_status()
        
        with open(output_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
        
        file_size = os.path.getsize(output_path)
        print(f"✓ Downloaded: {output_path} ({file_size / 1024 / 1024:.2f} MB)")
        
    except requests.exceptions.RequestException as e:
        print(f"Error downloading result: {e}")
        print(f"You can manually download from: {output_url}")
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(
        description="De-edit videos using Atlas Cloud Wan 2.7",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Remove text overlays from a video
  %(prog)s -i "https://.../video.mp4" -p "Remove all text and captions" -o clean.mp4

  # Transform style with reference image
  %(prog)s -i "https://.../video.mp4" -p "Apply this anime style" -r "style.jpg" -o anime.mp4

  # Change time of day
  %(prog)s -i "https://.../video.mp4" -p "Change to golden hour sunset" -d 8 -o sunset.mp4
        """
    )
    
    parser.add_argument(
        "-i", "--input-video",
        required=True,
        help="URL to input video (must be accessible URL, local files use upload_media.py first)"
    )
    
    parser.add_argument(
        "-p", "--instruction", "--prompt",
        required=True,
        help="Natural language editing instruction (e.g., 'Remove the watermark')"
    )
    
    parser.add_argument(
        "-o", "--output",
        required=True,
        help="Output file path for edited video"
    )
    
    parser.add_argument(
        "-r", "--reference-image",
        help="Optional reference image URL for style/element guidance"
    )
    
    parser.add_argument(
        "-d", "--duration",
        type=int,
        default=10,
        choices=range(2, 11),
        metavar="[2-10]",
        help="Output video duration in seconds (default: 10, max: 10)"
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
        help="Aspect ratio (default: 9:16 for mobile)"
    )
    
    parser.add_argument(
        "--timeout",
        type=int,
        default=1800,
        help="Polling timeout in seconds (default: 1800)"
    )
    
    parser.add_argument(
        "--poll-interval",
        type=int,
        default=5,
        help="Seconds between status checks (default: 5)"
    )
    
    parser.add_argument(
        "--no-download",
        action="store_true",
        help="Skip downloading, just print output URL"
    )
    
    args = parser.parse_args()
    
    # Get API key
    api_key = get_api_key()
    
    print("=" * 50)
    print("Atlas De-Edit: Video Editing via Wan 2.7")
    print("=" * 50)
    print(f"Input: {args.input_video}")
    print(f"Instruction: {args.instruction}")
    print(f"Duration: {args.duration}s @ {args.resolution}p")
    print("=" * 50)
    
    # Submit job
    prediction_id, poll_url = submit_video_edit(
        api_key=api_key,
        input_video_url=args.input_video,
        instruction=args.instruction,
        duration=args.duration,
        resolution=args.resolution,
        reference_image_url=args.reference_image,
        aspect_ratio=args.aspect_ratio
    )
    
    # Poll for result
    output_url = poll_for_result(
        api_key=api_key,
        poll_url=poll_url,
        prediction_id=prediction_id,
        timeout=args.timeout,
        poll_interval=args.poll_interval
    )
    
    # Download or print URL
    if args.no_download:
        print(f"\nOutput URL (no download requested):")
        print(output_url)
    else:
        download_result(output_url, args.output)
        print(f"\n✓ De-edit complete: {args.output}")


if __name__ == "__main__":
    main()