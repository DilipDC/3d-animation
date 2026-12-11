# Frame Studio AI Control API + MCP

Model-neutral, authenticated agent interface for the open-source Frame Studio project.

## Run
`pip install -r requirements.txt`
`uvicorn app:app --host 0.0.0.0 --port 8000`

## MCP connection
- Endpoint: `https://YOUR-AI-CONTROL-SERVICE/mcp`
- Transport: MCP Streamable HTTP JSON-RPC POST
- Protocol versions: `2025-03-26` and `2024-11-05`
- Authentication: send `X-Agent-Key` from a trusted MCP host/connector secret store.
- Never place `FRAME_STUDIO_AGENT_KEY` or `FRAME_STUDIO_ADMIN_KEY` in browser JavaScript, HTML, source control, prompts, or client-visible config.

The MCP server implements `initialize`, `notifications/initialized`, `ping`, `tools/list`, and `tools/call`. It exposes these least-privilege tools:
- `frame_studio_list_characters`
- `frame_studio_add_character`
- `frame_studio_remove_character` (user-added characters only)
- `frame_studio_animate_character` (editable rig keyframes)
- `frame_studio_set_expression`
- `frame_studio_transform_part`
- `frame_studio_diagnostics`

The privileged admin routes are intentionally not exposed through the general MCP tool catalog. Built-in character deletion/modification remains restricted to a separate admin secret.

## REST API
- `GET /health`, `GET /v1/capabilities`, `GET /v1/characters`
- `POST /v1/characters`, `DELETE /v1/characters/{id}`
- `POST /v1/admin/characters`, `DELETE /v1/admin/characters/{id}`
- `POST /v1/characters/{id}/animate`
- `POST /v1/characters/{id}/expression`
- `POST /v1/characters/{id}/parts/{part}/transform`
- `POST /v1/agent/execute`, `GET /v1/diagnostics`

## Current boundary (important)
This service exposes character and rig-planning tools; it does not yet remotely operate the browser editor's canvas, layers, frame timeline, audio tracks, or WebM export. Motion endpoints return editable keyframe plans; a browser-side editor bridge is still required to apply them and export a rendered movie. Do not advertise those editor operations as available until that bridge is implemented and tested.

## Storage
The included character registry and diagnostics are in-memory and reset on service restart or when scaled to another instance. Connect durable database/object storage before relying on server-side storage for permanent character assets.

## AI model
No LLM provider is bundled or called. Connect a chosen AI model/agent to these MCP tools. This keeps model-provider credentials outside the editor and avoids claiming an AI model is configured when it is not.


## Live browser editor bridge
Open the editor and choose AI Link, then Start secure pairing. Enter the six-digit code in your authenticated MCP client using frame_studio_pair_editor. The browser privately receives a random session token; the MCP client never receives that token.

Use frame_studio_editor_command with the same pairing code. The browser polls the relay and applies allow-listed operations to the active project. Read outcomes with frame_studio_editor_results.

Supported browser actions: inspect status, add or duplicate a frame, set background/project name/FPS/transition/hold, add text, draw a stroke, insert an image data URL, export WebM, and export project JSON. The pairing code expires after five minutes. The browser must remain open for commands and video export. WebM export downloads in the browser; the API does not store or host the rendered video.

The bridge does not expose arbitrary JavaScript execution, filesystem access, browser cookies, service environment variables, or third-party plugin credentials. Relay queues and results are in-memory and are lost on service restart.
