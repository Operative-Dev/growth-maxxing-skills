#!/usr/bin/env python3
"""
Video analysis using Kimi 2.5 API for pre-edit intelligence.
Analyzes video content and generates editing recommendations before processing.
"""

import argparse
import json
import os
import sys
import base64
from typing import List, Dict, Optional
from dataclasses import dataclass

try:
    import cv2
    import numpy as np
    from openai import OpenAI
except ImportError:
    print("Error: Required packages not installed")
    print("Install: pip install opencv-python numpy openai")
    sys.exit(1)


@dataclass
class VideoAnalysis:
    """Structured analysis results from Kimi."""
    scene_boundaries: List[Dict]  # Suggested cut points with reasoning
    detected_elements: Dict  # Text, objects, watermarks detected
    edit_recommendations: List[Dict]  # Specific edit instructions per scene
    suggested_template: str  # Which template to use
    style_analysis: Dict  # Current style + suggested transformations
    quality_issues: List[str]  # Shaky, blurry, poor lighting, etc.
    audio_notes: str  # Music, speech, noise analysis
    cost_estimate_notes: str  # Complexity assessment


class VideoAnalyzer:
    """
    Analyze videos using Kimi 2.5 vision capabilities.
    
    Usage:
        analyzer = VideoAnalyzer(api_key="...")
        
        # Analyze video
        analysis = analyzer.analyze_video("input.mp4", sample_frames=8)
        
        # Generate batch processing config
        config = analyzer.generate_batch_config(analysis)
        analyzer.save_config(config, "edit_plan.json")
    """
    
    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None):
        """
        Initialize analyzer.
        
        Args:
            api_key: Moonshot API key (or from MOONSHOT_API_KEY env var)
            base_url: API base URL (defaults to Moonshot)
        """
        self.api_key = api_key or os.environ.get("MOONSHOT_API_KEY")
        if not self.api_key:
            print("Error: MOONSHOT_API_KEY not provided")
            print("Get your key at: https://platform.moonshot.cn/")
            sys.exit(1)
        
        self.base_url = base_url or os.environ.get("MOONSHOT_BASE_URL", "https://api.moonshot.cn/v1")
        
        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url
        )
        
        self.model = os.environ.get("MOONSHOT_MODEL", "kimi-k2-5")  # Vision-capable model, override via env var
    
    def extract_keyframes(self, video_path: str, num_frames: int = 8) -> List[Dict]:
        """
        Extract representative frames from video for analysis.
        
        Returns:
            List of dicts with frame data and timestamp info
        """
        print(f"\n🎬 Extracting {num_frames} keyframes from: {video_path}")
        
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise ValueError(f"Cannot open video: {video_path}")
        
        fps = cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        duration = total_frames / fps if fps > 0 else 0
        
        # Calculate frame positions (evenly distributed)
        positions = [int(i * total_frames / num_frames) for i in range(num_frames)]
        
        frames = []
        for i, frame_num in enumerate(positions):
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
            ret, frame = cap.read()
            
            if not ret:
                continue
            
            # Resize for API (max 1080p recommended)
            h, w = frame.shape[:2]
            if h > 1080:
                scale = 1080 / h
                frame = cv2.resize(frame, (int(w * scale), 1080))
            
            # Encode to JPEG
            _, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
            base64_image = base64.b64encode(buffer).decode('utf-8')
            
            timestamp = frame_num / fps
            frames.append({
                "index": i,
                "frame_num": frame_num,
                "timestamp": timestamp,
                "timestamp_formatted": self._format_time(timestamp),
                "base64_image": base64_image,
                "width": frame.shape[1],
                "height": frame.shape[0]
            })
            
            print(f"  Frame {i+1}/{num_frames}: {self._format_time(timestamp)}")
        
        cap.release()
        
        print(f"✓ Extracted {len(frames)} frames")
        return frames
    
    def _format_time(self, seconds: float) -> str:
        """Format seconds as MM:SS.ms"""
        mins = int(seconds // 60)
        secs = int(seconds % 60)
        ms = int((seconds % 1) * 100)
        return f"{mins:02d}:{secs:02d}.{ms:02d}"
    
    def analyze_frames(self, frames: List[Dict], 
                      analysis_depth: str = "standard") -> Dict:
        """
        Send frames to Kimi 2.5 for analysis.
        
        Args:
            frames: List of frame dicts from extract_keyframes()
            analysis_depth: "quick", "standard", or "deep"
        
        Returns:
            Parsed analysis result
        """
        print(f"\n🧠 Sending to Kimi 2.5 for analysis ({analysis_depth})...")
        
        # Build content array with images and prompt
        content = []
        
        # Add all frames as images
        for frame in frames:
            content.append({
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/jpeg;base64,{frame['base64_image']}"
                }
            })
        
        # Add analysis prompt
        prompt = self._build_analysis_prompt(analysis_depth, len(frames))
        content.append({
            "type": "text",
            "text": prompt
        })
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{
                    "role": "user",
                    "content": content
                }],
                temperature=0.3,  # Lower for consistent analysis
                response_format={"type": "json_object"}  # Request JSON output
            )
            
            result_text = response.choices[0].message.content
            
            # Parse JSON response
            try:
                analysis = json.loads(result_text)
                print("✓ Analysis complete")
                return analysis
            except json.JSONDecodeError:
                # If not valid JSON, wrap in structure
                return {
                    "raw_analysis": result_text,
                    "parse_error": "Response was not valid JSON"
                }
                
        except Exception as e:
            print(f"✗ Analysis failed: {e}")
            return {"error": str(e)}
    
    def _build_analysis_prompt(self, depth: str, frame_count: int) -> str:
        """Build the analysis prompt based on depth level."""
        
        base_prompt = f"""You are a video editing AI assistant. Analyze these {frame_count} frames from a video and provide structured editing recommendations.

The frames are evenly distributed across the video timeline. For each frame, note the timestamp.

Provide your analysis in this exact JSON format:

{{
  "video_type": "product_ad|testimonial|tutorial|unboxing|vlog|other",
  "content_summary": "Brief description of what the video shows",
  
  "detected_elements": {{
    "watermarks": ["TikTok", "username handles", etc],
    "text_overlays": ["text at 0:05 says 'SALE'", etc],
    "objects": ["product being held", "background items", etc],
    "people": ["speaker visible", "hands showing product", etc],
    "branding": ["original brand logos to remove", etc]
  }},
  
  "scene_breakdown": [
    {{
      "scene_number": 1,
      "timestamp_start": "0:00",
      "timestamp_end": "0:05",
      "description": "What happens in this scene",
      "edit_priority": "high|medium|low",
      "suggested_edits": ["Remove watermark top right", "Stabilize shaky camera"],
      "content_type": "intro|product_shot|demo|testimonial|outro"
    }}
  ],
  
  "suggested_template": "ugc-product-ad|testimonial-clean|tutorial-clean|unboxing|viral-clone|none",
  
  "style_analysis": {{
    "current_style": "raw_phone_footage|professional|casual|other",
    "suggested_transform": "cinematic|polished_ugc|professional|anime",
    "lighting_quality": "good|needs_brightening|too_dark|uneven",
    "color_notes": "color cast detected|needs_saturation|good"
  }},
  
  "quality_issues": [
    "shaky_footage: moderate",
    "blurry_segments: 0:10-0:15",
    "poor_lighting: scene 2"
  ],
  
  "edit_recommendations": [
    {{
      "priority": 1,
      "scene": "Scene 1 (0:00-0:05)",
      "instruction": "Specific edit instruction for Atlas Cloud API",
      "reasoning": "Why this edit should be made"
    }}
  ],
  
  "cost_estimate": {{
    "complexity": "low|medium|high",
    "estimated_scenes": 3,
    "notes": "Simple cleanup vs major transformations"
  }}
}}

Analysis instructions:"""

        if depth == "quick":
            return base_prompt + """
- Quick scan: Just identify obvious issues (watermarks, major text)
- Recommend 1-3 simple edits
- Suggest one template type"""

        elif depth == "deep":
            return base_prompt + """
- Deep analysis: Examine every frame for subtle issues
- Identify all text, watermarks, even small ones
- Suggest specific camera movements to stabilize
- Note color temperature issues per scene
- Recommend style transfer specifics
- Estimate complexity per scene
- Suggest audio enhancements if applicable"""

        else:  # standard
            return base_prompt + """
- Standard analysis: Balance thoroughness with speed
- Identify all major watermarks and text overlays
- Suggest scene cuts based on content changes
- Note any quality issues (shake, blur, lighting)
- Recommend appropriate template
- Provide 1 edit instruction per scene"""
    
    def analyze_video(self, video_path: str, 
                     sample_frames: int = 8,
                     analysis_depth: str = "standard") -> Dict:
        """
        Complete video analysis pipeline.
        
        Args:
            video_path: Path to video file
            sample_frames: Number of frames to extract (default: 8)
            analysis_depth: "quick", "standard", or "deep"
        
        Returns:
            Full analysis results
        """
        print("=" * 60)
        print("🎬 Kimi 2.5 Video Analysis")
        print("=" * 60)
        
        # Extract frames
        frames = self.extract_keyframes(video_path, sample_frames)
        
        if not frames:
            return {"error": "No frames could be extracted"}
        
        # Analyze with Kimi
        analysis = self.analyze_frames(frames, analysis_depth)
        
        # Add metadata
        analysis["_meta"] = {
            "video_path": video_path,
            "frames_analyzed": len(frames),
            "analysis_depth": analysis_depth,
            "model": self.model
        }
        
        return analysis
    
    def generate_batch_config(self, analysis: Dict) -> Dict:
        """
        Convert analysis into batch processing configuration.
        
        Returns:
            Config dict ready for batch_process_scenes.py
        """
        config = {
            "source_video": analysis.get("_meta", {}).get("video_path", ""),
            "analysis_summary": analysis.get("content_summary", ""),
            "use_template": analysis.get("suggested_template", "none"),
            "estimated_scenes": analysis.get("cost_estimate", {}).get("estimated_scenes", 3),
            "complexity": analysis.get("cost_estimate", {}).get("complexity", "medium"),
            
            # Scene-specific instructions
            "scene_instructions": [],
            
            # Overall recommendations
            "global_edits": [],
            
            # Scene boundaries suggested by AI (if available)
            "suggested_boundaries": []
        }
        
        # Extract scene instructions
        scene_breakdown = analysis.get("scene_breakdown", [])
        for scene in scene_breakdown:
            suggested_edits = scene.get("suggested_edits", [])
            if suggested_edits:
                # Combine multiple edits into one instruction
                instruction = ". ".join(suggested_edits)
                config["scene_instructions"].append({
                    "scene_number": scene.get("scene_number"),
                    "timestamp": f"{scene.get('timestamp_start')} - {scene.get('timestamp_end')}",
                    "instruction": instruction,
                    "priority": scene.get("edit_priority", "medium"),
                    "content_type": scene.get("content_type", "unknown")
                })
        
        # Extract edit recommendations as simple list
        recommendations = analysis.get("edit_recommendations", [])
        config["instructions_simple"] = [
            r.get("instruction", "") for r in sorted(recommendations, key=lambda x: x.get("priority", 99))
        ]
        
        # Quality-based global edits
        quality = analysis.get("quality_issues", [])
        if any("shaky" in q.lower() for q in quality):
            config["global_edits"].append("Stabilize shaky footage")
        if any("blur" in q.lower() for q in quality):
            config["global_edits"].append("De-blur and enhance clarity")
        if any("lighting" in q.lower() for q in quality):
            config["global_edits"].append("Fix lighting issues")
        
        # Style transformation
        style = analysis.get("style_analysis", {})
        if style.get("suggested_transform"):
            config["global_edits"].append(f"Apply {style['suggested_transform']} style transformation")
        
        return config
    
    def save_config(self, config: Dict, output_path: str) -> None:
        """Save configuration to JSON file."""
        with open(output_path, 'w') as f:
            json.dump(config, f, indent=2)
        print(f"\n💾 Config saved: {output_path}")
    
    def print_analysis_summary(self, analysis: Dict) -> None:
        """Print a human-readable summary of analysis."""
        print("\n" + "=" * 60)
        print("📊 ANALYSIS SUMMARY")
        print("=" * 60)
        
        print(f"\n📝 Content: {analysis.get('content_summary', 'N/A')}")
        print(f"🏷️  Type: {analysis.get('video_type', 'unknown')}")
        
        # Detected elements
        elements = analysis.get("detected_elements", {})
        if elements:
            print(f"\n👁️  DETECTED ELEMENTS:")
            for category, items in elements.items():
                if items:
                    print(f"  • {category}: {', '.join(items[:3])}{'...' if len(items) > 3 else ''}")
        
        # Scene breakdown
        scenes = analysis.get("scene_breakdown", [])
        if scenes:
            print(f"\n🎬 SCENES ({len(scenes)}):")
            for scene in scenes[:5]:  # Show first 5
                priority_emoji = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(
                    scene.get("edit_priority", ""), "⚪"
                )
                print(f"  {priority_emoji} Scene {scene.get('scene_number')}: {scene.get('timestamp_start')}-{scene.get('timestamp_end')}")
                edits = scene.get("suggested_edits", [])
                if edits:
                    print(f"     → {edits[0]}{'...' if len(edits) > 1 else ''}")
        
        # Template suggestion
        template = analysis.get("suggested_template", "none")
        if template != "none":
            print(f"\n🎯 SUGGESTED TEMPLATE: {template}")
        
        # Quality issues
        quality = analysis.get("quality_issues", [])
        if quality:
            print(f"\n⚠️  QUALITY ISSUES:")
            for issue in quality[:3]:
                print(f"  • {issue}")
        
        # Edit recommendations
        recs = analysis.get("edit_recommendations", [])
        if recs:
            print(f"\n✏️  TOP EDIT RECOMMENDATIONS:")
            for rec in sorted(recs, key=lambda x: x.get("priority", 99))[:5]:
                print(f"  {rec.get('priority')}. {rec.get('scene', 'Unknown')}")
                print(f"     → {rec.get('instruction', 'N/A')[:60]}{'...' if len(rec.get('instruction', '')) > 60 else ''}")
        
        # Cost estimate
        cost = analysis.get("cost_estimate", {})
        if cost:
            print(f"\n💰 ESTIMATED COMPLEXITY: {cost.get('complexity', 'unknown').upper()}")
            print(f"   Suggested scenes: {cost.get('estimated_scenes', '?')}")
        
        print("=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description="Analyze video using Kimi 2.5 for pre-edit intelligence",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Standard analysis (8 frames)
  %(prog)s video.mp4 -o analysis.json

  # Quick scan (4 frames)
  %(prog)s video.mp4 --depth quick --frames 4 -o quick_analysis.json

  # Deep analysis (12 frames)
  %(prog)s video.mp4 --depth deep --frames 12 -o deep_analysis.json

  # Generate batch config from analysis
  %(prog)s video.mp4 -o analysis.json --generate-config
        """
    )
    
    parser.add_argument("video", help="Video file to analyze")
    parser.add_argument("-o", "--output", help="Output JSON file for analysis results")
    parser.add_argument("--frames", type=int, default=8, 
                       help="Number of frames to sample (default: 8)")
    parser.add_argument("--depth", choices=["quick", "standard", "deep"], 
                       default="standard",
                       help="Analysis depth (default: standard)")
    parser.add_argument("--generate-config", action="store_true",
                       help="Also generate batch processing config file")
    parser.add_argument("--api-key", help="Moonshot API key (or set MOONSHOT_API_KEY env var)")
    
    args = parser.parse_args()
    
    if not os.path.exists(args.video):
        print(f"Error: Video not found: {args.video}")
        sys.exit(1)
    
    # Initialize analyzer
    analyzer = VideoAnalyzer(api_key=args.api_key)
    
    # Run analysis
    analysis = analyzer.analyze_video(
        args.video,
        sample_frames=args.frames,
        analysis_depth=args.depth
    )
    
    if "error" in analysis:
        print(f"\n✗ Analysis failed: {analysis['error']}")
        sys.exit(1)
    
    # Print summary
    analyzer.print_analysis_summary(analysis)
    
    # Save analysis
    if args.output:
        with open(args.output, 'w') as f:
            json.dump(analysis, f, indent=2)
        print(f"\n💾 Full analysis saved: {args.output}")
    
    # Generate batch config
    if args.generate_config:
        config = analyzer.generate_batch_config(analysis)
        config_path = args.output.replace('.json', '_config.json') if args.output else 'batch_config.json'
        analyzer.save_config(config, config_path)
        
        print(f"\n🚀 Ready to process with:")
        print(f"   python scripts/batch_process_scenes.py \\")
        print(f"     -v '{args.video}' \\")
        print(f"     -o 'output.mp4' \\")
        if config.get('use_template') and config['use_template'] != 'none':
            print(f"     --template {config['use_template']} \\")
        print(f"     --instructions-file {config_path}")


if __name__ == "__main__":
    main()
