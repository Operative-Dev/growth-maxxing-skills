# GrowthMaxxing Skills

AI video generation and social media automation skills for the GrowthMaxxing platform.

## Architecture

Skills are consumed by OpenClaw agents to execute video generation, analysis, and posting workflows.

## Skills

### Video Generation
| Skill | Description |
|-------|-------------|
| [video-api](skills/video-api/SKILL.md) | Core video generation and job management API |
| [video-clone](skills/video-clone/SKILL.md) | Clone/recreate social media videos |
| [video-gen](skills/video-gen/SKILL.md) | Generate AI video from reference video |
| [video-to-shorts](skills/video-to-shorts/SKILL.md) | Turn long videos into TikTok/Reels shorts |
| [shorts-pipeline](skills/shorts-pipeline/SKILL.md) | Short-form clip extraction from long videos |
| [montage-gen](skills/montage-gen/SKILL.md) | Recreate montage videos segment-by-segment |
| [meal-montage-gen](skills/meal-montage-gen/SKILL.md) | "What I Eat in a Day" montage recreation |
| [meal-video-gen](skills/meal-video-gen/SKILL.md) | Healthy meal montage videos (Nano Banana Pro) |
| [sedeo-2.0-video-clone](skills/sedeo-2.0-video-clone/SKILL.md) | Clone videos using Sedeo 2.0 or WAN 2.7 |
| [meme-gen](skills/meme-gen/SKILL.md) | Generate original meme videos |
| [property-video-gen](skills/property-video-gen/SKILL.md) | Property showcase montage videos |
| [green-screen-video-gen](skills/green-screen-video-gen/SKILL.md) | Green screen meme compositing |
| [slideshow-api](skills/slideshow-api/SKILL.md) | AI slideshow generation with GPT-Image-2 |
| [atlas-deedit](skills/atlas-deedit/SKILL.md) | De-edit videos using Atlas Cloud API |
| [gpt-image-ugc-influencer](skills/gpt-image-ugc-influencer/SKILL.md) | Generate UGC influencer images |

### APIs
| Skill | Description |
|-------|-------------|
| [video-api](skills/video-api/SKILL.md) | Core video generation and job management API |
| [deedit-api](skills/deedit-api/SKILL.md) | Remove text, watermarks, objects from videos |
| [render-api](skills/render-api/SKILL.md) | Overlay compositing (text, images, GIFs) |
| [brand-api](skills/brand-api/SKILL.md) | Brand profile management |
| [discovery-api](skills/discovery-api/SKILL.md) | Trending TikTok content discovery |
| [onboarding-api](skills/onboarding-api/SKILL.md) | Automated client onboarding |
| [atlas-cloud-api](skills/atlas-cloud-api/SKILL.md) | Direct Atlas Cloud API |
| [video-analysis](skills/video-analysis/SKILL.md) | AI video analysis and storyboards |
| [agentmail](skills/agentmail/SKILL.md) | Email automation |

### Updated 2026-04-26
All skills updated with Video API hardening:
- Rate limiting (heavy: 60/min, light: 300/min)
- Request IDs on all responses
- Standardized pagination
- New `/api/v1/usage` and `/api/v1/limits` endpoints
- Structured error envelopes
