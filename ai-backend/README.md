# Frame Studio AI Control API + MCP

Model-neutral, authenticated agent interface for the open-source Frame Studio project.

## Run
`pip install -r requirements.txt`
`uvicorn app:app --host 0.0.0.0 --port 8000`

## MCP connection
- Endpoint: `https://YOUR-AI-CONTROL-SERVICE/mcp`
- Transport: MCP Streamable HTTP JSON-RPC POST
- Protocol versions: `2025-03-26` and `2024-11-05`
- Authentication: OAuth 2.1 authorization-code flow with PKCE S256, dynamic client registration, bearer access tokens and rotating refresh tokens. The MCP endpoint accepts OAuth Bearer tokens only; the legacy X-Agent-Key header is not accepted by /mcp.
- Set `FRAME_STUDIO_OAUTH_USERNAME` and `FRAME_STUDIO_OAUTH_PASSWORD` as private Render environment variables before connecting ChatGPT. Use a unique strong password. Optional: set `FRAME_STUDIO_OAUTH_ISSUER` and `FRAME_STUDIO_OAUTH_RESOURCE` only if using a different public service URL.
- OAuth sign-in uses a single owner account configured through those environment variables. Tokens, authorization codes and dynamic client registrations are stored in memory and are cleared by a service restart; users must sign in again after a restart.
- The REST API remains protected by `FRAME_STUDIO_AGENT_KEY`; never put either server secret in browser JavaScript, HTML, source control, prompts, or client-visible config.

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


## ChatGPT OAuth setup
1. In Render, open the Frame Studio AI Control API service and add private environment variables `FRAME_STUDIO_OAUTH_USERNAME` and `FRAME_STUDIO_OAUTH_PASSWORD`. Choose a unique owner username and a long random password; do not reuse the agent key.
2. Deploy the service.
3. In ChatGPT's Add custom MCP server screen, set the URL to `https://frame-studio-ai-control-api.onrender.com/mcp` and choose OAuth authentication.
4. Create and install the plugin. On first tool use, ChatGPT should open the Frame Studio sign-in page. Sign in with the owner credentials configured in Render and approve access.
5. Verify the OAuth discovery URLs: `/.well-known/oauth-protected-resource` and `/.well-known/oauth-authorization-server`.

OAuth implementation notes: public-client DCR only; authorization code + PKCE S256; resource-bound opaque bearer tokens; refresh token rotation; exact registered redirect URI matching; short-lived authorization codes; no client secret. OAuth state is currently in-memory, so use a persistent store before horizontal scaling or requiring sessions to survive deploys.
