#!/bin/bash
source ~/.env.local
export ATLAS_API_KEY
cd /root/.openclaw/workspace
python3 ~/.openclaw/workspace/skills/meme-gen/scripts/generate_base_image.py \
  --batch-json meme-sunnystik-20260429-134058/batch_config.json
