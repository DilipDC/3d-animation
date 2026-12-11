# Dilip 2D Animation MCP

A GPU-free deterministic 2D animation MCP server. Upload transparent character sprites, pose/expression crops, props and backgrounds; an AI assistant controls scenes, keyframes, camera, captions, audio and FFmpeg MP4 rendering.

## Deploy
1. Push this repository to GitHub.
2. Render: New > Blueprint > choose this repository and `render.yaml`.
3. Connect your MCP client using Streamable HTTP URL `https://YOUR-SERVICE.onrender.com/mcp`.
4. Health: `/health`; rendered MP4 downloads: `/renders/FILENAME.mp4`.

**No-login mode:** this server accepts MCP requests without OAuth, API keys, usernames or passwords. In ChatGPT's custom MCP connection, choose **No authentication**. Anyone who discovers the public endpoint can create projects, upload assets, render videos and access render URLs. Do not upload private or sensitive files. Use a private deployment or add authentication before sharing the endpoint publicly.

Docker installs FFmpeg. Render free disk is ephemeral and instances can sleep; use a persistent disk or object storage for durable assets. This server is optimized for short clips (45s max, 720p/1280px, up to 30fps), not long renders. No GPU, diffusion API, or manual browser editor required.

## Local
Python 3.11+, FFmpeg 6+:
```sh
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m animation_mcp --transport stdio
```
HTTP mode: `python -m animation_mcp --transport http` (0.0.0.0:$PORT, /mcp and /health).

## MCP workflow
1. `create_project(name,prompt,aspect_ratio="9:16",fps=24,duration=12)`
2. `upload_asset(project_id,name,asset_type,image_base64,crop_json)` for character/pose/expression/background/prop/layer images. Crop JSON is source-pixel rectangle: `{"left":0,"top":0,"right":500,"bottom":700}`.
3. `register_character(project_id,name,base_asset_id,variants_json)`; variants JSON maps pose names to uploaded asset IDs.
4. `register_background(project_id,name,asset_id)`; `create_scene(project_id,name,duration,background_id)`.
5. `place_character`, `set_character_keyframes`, `set_camera_keyframes`, `add_background_layer`, `add_prop`, `add_caption`, `set_transition`, optional `attach_audio`.
6. `render_video(project_id,quality="preview"|"final")`, then download returned URL.

Use your uploaded turnaround sheets as source boards: crop individual poses and expressions into transparent PNGs before registering them. A turnaround sheet is not automatically a rigged character; the engine moves image layers and swaps supplied pose cards. Best results come from clean cutouts, consistent scale/anchors, anticipation, held reactions, follow-through, reaction close-ups and captions timed to dialogue.

## Tools, resources and prompt
Tools cover projects, uploads/crops, characters, backgrounds, scenes, placements, character/camera keyframes, parallax layers, props, captions, transitions, audio and render delivery. Resource `animation://capabilities`; prompt `short_animation_prompt`.

## Limits
No authentication is enabled; MCP tools and render downloads are public. Uploaded files and MP4s are stored under DATA_DIR. Render free containers are ephemeral. Rendering is synchronous and resource-limited. H.264 MP4 with AAC when audio is attached. MIT license.


