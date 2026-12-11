# Dilip 2D Animation MCP

A GPU-free deterministic 2D animation MCP server. Upload transparent character sprites, pose/expression crops, props and backgrounds; an AI assistant controls scenes, keyframes, camera, captions, audio and FFmpeg MP4 rendering.

## Deploy
1. Push this repository to GitHub.
2. Render: New > Blueprint > choose this repository and `render.yaml`.
3. Set `MCP_API_KEY` in Render Environment to a long random secret (Blueprint generates one by default).
4. Connect your MCP client using Streamable HTTP URL `https://YOUR-SERVICE.onrender.com/mcp`, header `Authorization: Bearer YOUR_MCP_API_KEY`.
5. Health: `/health`; rendered MP4 downloads: `/renders/FILENAME.mp4`.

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
MCP bearer auth is enabled when MCP_API_KEY is set; /health remains public. Uploaded files and MP4s are stored under DATA_DIR. Render free containers are ephemeral. Rendering is synchronous and resource-limited. H.264 MP4 with AAC when audio is attached. MIT license.


## ChatGPT OAuth 2.1 setup (Auth0)
The MCP resource server supports OAuth access-token validation and the RFC 9728 protected-resource metadata endpoint. It does not issue identity tokens itself: use an established OAuth authorization server such as Auth0.

1. Create an Auth0 tenant and an API. Set the API Identifier (audience) to exactly `https://dilip-2d-animation-mcp.onrender.com` (or your actual service origin), enable RS256 signing, and create a native/public application for authorization-code + PKCE.
2. In the Auth0 application, allow the ChatGPT redirect URI shown by ChatGPT while creating the custom MCP app: `https://chatgpt.com/connector/oauth/{callback_id}`. Do not guess the callback ID; copy the exact URI displayed in ChatGPT.
3. Enable Authorization Code with PKCE (S256), refresh tokens / offline access, and grant the scopes `animation:read` and `animation:write`. Configure the API to include the requested resource/audience in access tokens. Auth0's discovery/JWKS endpoints must be reachable publicly.
4. In Render > Environment, set:
   - `MCP_RESOURCE_URL=https://dilip-2d-animation-mcp.onrender.com`
   - `MCP_OAUTH_ISSUER=https://YOUR_AUTH0_DOMAIN/` (keep the trailing slash)
   - `MCP_OAUTH_AUDIENCE=https://dilip-2d-animation-mcp.onrender.com`
   - `MCP_OAUTH_SCOPES=animation:read animation:write`
   Preserve the existing `MCP_API_KEY`; it remains accepted for compatible MCP clients. Never put secrets in GitHub.
5. Deploy the latest commit. Verify `GET /.well-known/oauth-protected-resource` returns resource + authorization_servers and an unauthenticated `/mcp` request returns 401 with a `WWW-Authenticate: Bearer resource_metadata=...` challenge.
6. In ChatGPT web (Business or Enterprise/Edu workspace with custom MCP apps enabled): Plugins/Apps > Add custom MCP server; URL `https://dilip-2d-animation-mcp.onrender.com/mcp`; choose OAuth; complete Auth0 login and consent; create/install the app and test its tools. ChatGPT custom MCP connections are web-only, not Android-app setup.

The server validates JWT signature via the provider JWKS, issuer, audience, expiry and required scopes on each HTTP request. Static `MCP_API_KEY` remains available for compatible clients; ChatGPT's custom MCP OAuth flow should use OAuth, not a pasted static API key. Do not enable the ChatGPT connection until Auth0 environment settings and the exact redirect URI are configured.
