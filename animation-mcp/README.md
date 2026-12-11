# Dilip 2D Animation MCP

An open-source deterministic 2D scene renderer. It uses reusable transparent PNG layers, timed scenes, camera movement and FFmpeg rather than per-second generative video APIs or a GPU.

## Capabilities
- MCP Streamable HTTP endpoint at `/mcp`; local stdio mode.
- Create/read/update projects and timed scene beats.
- Register reusable PNG/JPEG/WebP characters, props and backgrounds, with source-pixel crop rectangles.
- Place characters with eased movement, bounce and squash scaling; add caption/dialogue and comic props.
- Camera pan, zoom and shake; attach voiceover/music.
- Preview and final MP4 render (H.264; AAC when audio attached), deterministic content cache.
- Temporary raw frame data is stored in a temporary directory and automatically removed; generated project/assets/MP4 files live under `ANIMATION_MCP_DATA_DIR` (ephemeral on Render unless a persistent disk/object store is attached).

## Local use
```bash
cd animation-mcp
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
MCP_TRANSPORT=stdio python -m animation_mcp.server
```
For HTTP: `python -m animation_mcp.server http`, then connect your MCP client to `http://localhost:10000/mcp`.

## Render
The repo root Render Blueprint adds a separate `dilip-animation-mcp` web service; it does not alter the existing Frame Studio services. Docker installs FFmpeg and Python dependencies. Connect to `https://dilip-animation-mcp.onrender.com/mcp`.

Free instances can sleep and local files may disappear on restart/redeploy. Exported videos are returned as local server paths for the current instance; copy them to external object storage before relying on persistent download links. This service deliberately avoids database/object-store setup and GPU usage by default.

## MCP workflow
1. `create_project(title, prompt, aspect_ratio="9:16", fps=24, duration=20)`.
2. Read a character image and base64-encode it, then call `register_image_asset`.
3. Call `add_scene` for each story beat; use `add_character_to_scene` and `add_prop`.
4. Set camera with `set_scene_camera`; upload audio using `attach_audio`.
5. Call `render_video(quality="preview")`; refine timing/staging; call `render_video(quality="final")`.

Tools return paths, timing and metadata. All inputs are validated; image/audio uploads have size caps.

## License
MIT (repository license).
