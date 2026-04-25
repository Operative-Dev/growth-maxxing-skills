#!/usr/bin/env python3
"""
Scene templates and presets for common UGC video editing patterns.
Pre-built instruction sets for recurring content types.
"""

from typing import Dict, List, Optional


# Built-in templates for common UGC patterns
BUILT_IN_TEMPLATES = {
    "ugc-product-ad": {
        "name": "UGC Product Ad",
        "description": "Classic product showcase format with watermark removal and CTAs",
        "instructions": [
            "Remove all watermarks, usernames, and platform logos",
            "Add subtle product glow/highlight effect",
            "Clean up background distractions"
        ],
        "final_scene_instruction": "Add 'Link in Bio' or 'Shop Now' call-to-action overlay",
        "aspect_ratio": "9:16",
        "resolution": 1080
    },
    
    "testimonial-clean": {
        "name": "Testimonial Cleanup",
        "description": "Clean up user testimonial videos",
        "instructions": [
            "Remove background noise and clutter",
            "Enhance face lighting subtly",
            "Remove any text overlays or captions"
        ],
        "final_scene_instruction": "Add brand logo watermark bottom corner",
        "aspect_ratio": "9:16",
        "resolution": 1080
    },
    
    "before-after": {
        "name": "Before/After Reveal",
        "description": "Split-screen or sequential before/after format",
        "instructions": [
            "Label first segment as 'BEFORE' top left",
            "Label second segment as 'AFTER' top left",
            "Apply consistent color grading across both"
        ],
        "final_scene_instruction": "Add transformation summary text overlay",
        "aspect_ratio": "9:16",
        "resolution": 1080
    },
    
    "unboxing": {
        "name": "Product Unboxing",
        "description": "Unboxing video with premium feel",
        "instructions": [
            "Remove background, replace with clean neutral backdrop",
            "Add subtle shadow under product",
            "Enhance packaging colors"
        ],
        "final_scene_instruction": "Show final product with 'Unboxed' badge",
        "aspect_ratio": "9:16",
        "resolution": 1080
    },
    
    "tutorial-clean": {
        "name": "Tutorial/Demo Cleanup",
        "description": "Clean up screen recordings or tutorial videos",
        "instructions": [
            "Remove UI notifications and popups",
            "Highlight cursor or finger with glow effect",
            "Zoom in on important UI elements being clicked"
        ],
        "final_scene_instruction": "Add 'Subscribe' or 'Follow for more' CTA",
        "aspect_ratio": "16:9",
        "resolution": 1080
    },
    
    "viral-clone": {
        "name": "Viral Video Clone",
        "description": "Clone viral video format while removing original branding",
        "instructions": [
            "Remove all original watermarks and usernames",
            "Extract and catalog visual elements used",
            "Replace with placeholder spaces for your branding"
        ],
        "final_scene_instruction": "Structure maintained - add your branding elements",
        "aspect_ratio": "9:16",
        "resolution": 1080
    },
    
    "cinematic-b-roll": {
        "name": "Cinematic B-Roll",
        "description": "Transform raw footage into cinematic B-roll",
        "instructions": [
            "Apply cinematic color grade (teal/orange or moody)",
            "Add subtle film grain",
            "Smooth any shaky footage"
        ],
        "final_scene_instruction": "End on slow fade with text overlay",
        "aspect_ratio": "16:9",
        "resolution": 1080
    },
    
    "podcast-clip": {
        "name": "Podcast Clip Excerpt",
        "description": "Extract and enhance podcast moments",
        "instructions": [
            "Add dynamic waveform visualization",
            "Highlight speaker with subtle border glow",
            "Remove background distractions"
        ],
        "final_scene_instruction": "Add podcast title and episode info",
        "aspect_ratio": "1:1",
        "resolution": 1080
    },
    
    "reaction-video": {
        "name": "Reaction Video",
        "description": "Clean up reaction video format",
        "instructions": [
            "Ensure main video and reactor are both visible",
            "Remove background behind reactor",
            "Add subtle border between video sections"
        ],
        "final_scene_instruction": "Add 'Subscribe for reactions' end card",
        "aspect_ratio": "16:9",
        "resolution": 1080
    },
    
    "asmr-clean": {
        "name": "ASMR Cleanup",
        "description": "Optimize ASMR/satisfying content",
        "instructions": [
            "Remove any distracting background elements",
            "Enhance close-up focus on hands/objects",
            "Add subtle slow-motion to key moments"
        ],
        "final_scene_instruction": "End with product branding on clean background",
        "aspect_ratio": "9:16",
        "resolution": 1080
    }
}


class TemplateManager:
    """
    Manage scene templates for batch processing.
    
    Usage:
        manager = TemplateManager()
        
        # List available templates
        manager.list_templates()
        
        # Apply template
        template = manager.get_template("ugc-product-ad")
        instructions = manager.apply_to_scenes(template, scene_count=3)
    """
    
    def __init__(self, custom_templates: Optional[Dict] = None):
        self.templates = BUILT_IN_TEMPLATES.copy()
        
        if custom_templates:
            self.templates.update(custom_templates)
    
    def list_templates(self) -> None:
        """Print all available templates."""
        print("\n" + "=" * 60)
        print("📋 AVAILABLE TEMPLATES")
        print("=" * 60)
        
        for key, template in self.templates.items():
            print(f"\n{key}")
            print(f"  Name: {template['name']}")
            print(f"  Desc: {template['description']}")
            print(f"  Ratio: {template['aspect_ratio']}, Res: {template['resolution']}p")
            print(f"  Instructions: {len(template['instructions'])}")
    
    def get_template(self, name: str) -> Optional[Dict]:
        """Get a template by name."""
        return self.templates.get(name)
    
    def apply_to_scenes(self, template_name: str, scene_count: int,
                       custom_final_instruction: Optional[str] = None) -> List[str]:
        """
        Apply a template to N scenes.
        
        Returns list of instructions for each scene.
        """
        template = self.get_template(template_name)
        if not template:
            raise ValueError(f"Template not found: {template_name}")
        
        base_instructions = template['instructions']
        final_instruction = custom_final_instruction or template.get('final_scene_instruction', '')
        
        # Cycle through base instructions for each scene
        instructions = []
        for i in range(scene_count):
            # Pick instruction based on position
            if i < len(base_instructions):
                instruction = base_instructions[i]
            else:
                # Cycle back through for extra scenes
                instruction = base_instructions[i % len(base_instructions)]
            
            # Add final instruction to last scene
            if i == scene_count - 1 and final_instruction:
                instruction += f". {final_instruction}"
            
            instructions.append(instruction)
        
        return instructions
    
    def get_template_config(self, template_name: str) -> Dict:
        """Get template configuration (aspect ratio, resolution, etc)."""
        template = self.get_template(template_name)
        if not template:
            return {}
        
        return {
            "aspect_ratio": template.get("aspect_ratio", "9:16"),
            "resolution": template.get("resolution", 1080),
            "name": template.get("name", template_name)
        }
    
    def add_custom_template(self, name: str, template: Dict) -> None:
        """Add a custom template."""
        required_keys = ['name', 'description', 'instructions']
        for key in required_keys:
            if key not in template:
                raise ValueError(f"Template missing required key: {key}")
        
        self.templates[name] = template
        print(f"✅ Added custom template: {name}")
    
    def preview_application(self, template_name: str, scene_count: int) -> None:
        """Preview how a template would be applied to N scenes."""
        try:
            instructions = self.apply_to_scenes(template_name, scene_count)
            config = self.get_template_config(template_name)
        except ValueError as e:
            print(f"❌ {e}")
            return
        
        print("\n" + "=" * 60)
        print(f"🔮 PREVIEW: {config['name']}")
        print("=" * 60)
        print(f"Scenes: {scene_count}")
        print(f"Output: {config['resolution']}p, {config['aspect_ratio']}")
        print("\nInstruction mapping:")
        
        for i, instruction in enumerate(instructions):
            marker = " 🎯 FINAL" if i == scene_count - 1 else ""
            print(f"\n  Scene {i}:{marker}")
            print(f"    {instruction[:60]}{'...' if len(instruction) > 60 else ''}")
        
        print("\n" + "=" * 60)


def load_custom_templates_from_file(path: str) -> Dict:
    """Load custom templates from JSON file."""
    import json
    
    with open(path, 'r') as f:
        return json.load(f)


# CLI interface
if __name__ == "__main__":
    import sys
    
    manager = TemplateManager()
    
    if len(sys.argv) < 2:
        manager.list_templates()
        print("\nUsage:")
        print("  python scene_templates.py list")
        print("  python scene_templates.py preview <template_name> <scene_count>")
        print("\nExample:")
        print("  python scene_templates.py preview ugc-product-ad 3")
        sys.exit(0)
    
    command = sys.argv[1]
    
    if command == "list":
        manager.list_templates()
    
    elif command == "preview" and len(sys.argv) >= 4:
        template_name = sys.argv[2]
        scene_count = int(sys.argv[3])
        manager.preview_application(template_name, scene_count)
    
    else:
        print("Unknown command. Use 'list' or 'preview <template> <count>'")
