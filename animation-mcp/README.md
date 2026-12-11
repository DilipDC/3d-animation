# Dilip 2D Animation MCP

An open-source deterministic 2D scene renderer. It composes reusable transparent PNG layers, timed scenes and camera movement, then encodes MP4 with FFmpeg. It does not call per-second generative video APIs and does not require a GPU.

## Capabilities

- Official MCP Python SDK / FastMCP using Streamable HTTP at `/mcp` and local `stdio`.
- Project CRUD; aspect ratios `9:16`, `1:1`, `16:9`; FPS 1–30; project durations up to 90 seconds.
- Deterministic script beat segmentation, dialogue/caption scenes and comedy beat prompt.
- Register reusable PNG/JPEG/WebP character, prop and background images; crop by source-pixel rectangle.
- Place layered character cards and foreground image props; set scene backgrounds; use per-character keyframes for normalized position, scale, rotation and image-card/pose swaps; ease in/out, squash, bounce and follow-through movement.
- Static or keyframed camera pan/zoom/shake, speech balloons, sound-effect words and timed scene fades.
- Voiceover or soundtrack attachment (MP3/WAV/M4A/AAC) with configurable start offset and gain; H.264 MP4 with AAC audio when attached.
- Preview and final quality presets; render cache fingerprints include project JSON and uploaded asset/audio bytes.
- `GET /health` for Render readiness and `GET /renders/{filename}` to download a video generated on this live instance.

## Local setup

Install FFmpeg first, then:

```bash
cd animation-mcp
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
MCP_TRANSPORT=stdio python -m animation_mcp.server
```

For local Streamable HTTP mode:

```bash
HOST=0.0.0.0 PORT=10000 MCP_PUBLIC_HOST=localhost MCP_TRANSPORT=http python -m animation_mcp.server
```

Connect your MCP client to `http://localhost:10000/mcp`.

## Render deployment

The root `render.yaml` retains the existing Frame Studio API/editor and includes the MCP service entry. A separate single-service Blueprint at `render-animation-mcp.yaml` adopts only `dilip-animation-mcp`; it is configured for automatic sync on pushes to `feature/animation-mcp-renderer`. The Dockerfile installs FFmpeg and fonts; Render injects `PORT`, and the server binds to `0.0.0.0`.

Connect MCP clients to:

```text
https://dilip-animation-mcp.onrender.com/mcp
```

The health route is `https://dilip-animation-mcp.onrender.com/health`. Render generates `MCP_API_KEY` from the single-service Blueprint. Copy its value from the service's Environment page and configure your MCP client with the HTTP header `Authorization: Bearer <MCP_API_KEY>`. `/health` and generated `/renders/{filename}` download URLs remain public; the `/mcp` tool endpoint requires the key. For local use, leave `MCP_API_KEY` empty or set your own value. Video downloads are available at the `download_url` returned by `render_video` or `list_renders`.

**Storage limitation:** Render's free instance filesystem is ephemeral. Download URLs are only valid while the file remains on that instance; restarts, redeploys or instance replacement can remove the MP4 and uploaded assets. For permanent video delivery, configure a persistent disk or external object storage and update the storage adapter. The service intentionally does not create a database or object-storage bill automatically.

## End-to-end MCP workflow

1. Call `create_project(title="Quick comedy", prompt="A hero confidently enters, slips, then pretends it was planned", aspect_ratio="9:16", fps=24, duration=12)`.
2. Convert each image to base64 and call `register_image_asset(project_id, name, image_base64, asset_type="character")`. Transparent PNGs give the cleanest layered character results.
3. Use `plan_scenes_from_script(project_id, script, beat_seconds=2.5)` or add individual scenes with `add_scene`.
4. Place characters with `add_character_to_scene`; use `set_character_keyframes` to animate anticipation, the action, the held reaction and follow-through. A keyframe can set `asset_id` to another registered pose/expression card.
5. Add image props with `add_image_prop`, background art with `set_scene_background`, and captions/SFX with `add_prop`. Use `set_camera_keyframes` for a moving camera and `set_scene_transition(..., transition="fade", duration=0.35)` for a timed fade.
6. Optionally call `attach_audio(..., start_seconds=1.2, volume=0.85)` with base64 audio to align the soundtrack/voiceover start and gain. Render `quality="preview"`, revise, then render `quality="final"`. Fetch the result from its `download_url`.

Example keyframes JSON:

```json
[
  {"t": 0.0, "x": 0.70, "y": 0.78, "scale": 1.0, "rotation": 0},
  {"t": 0.25, "x": 0.70, "y": 0.82, "scale": 0.92, "rotation": -5, "easing": "ease_in"},
  {"t": 0.55, "x": 0.43, "y": 0.72, "scale": 1.12, "rotation": 8, "asset_id": "POSE_ASSET_ID", "easing": "ease_out"},
  {"t": 1.0, "x": 0.43, "y": 0.76, "scale": 1.0, "rotation": 0}
]
```

## Tests

```bash
cd animation-mcp
pip install -r requirements.txt pytest
pytest -q
```

GitHub Actions runs the tests on changes under `animation-mcp/`. The reference editor `manual-studio/` stays optional and is not needed to render a video.

## License

MIT (see repository root `LICENSE`).
