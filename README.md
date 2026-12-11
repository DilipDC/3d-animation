# Dilip 3D Animation / Frame Studio

This repository contains the Frame Studio browser editor and its API, plus an independent deterministic 2D animation MCP renderer.

## Existing Frame Studio (preserved)
- `manual-studio/`: browser-based 2D drawing and timeline editor; includes image/character tools and an optional secure agent bridge. It remains optional and is not required for programmatic generation.
- `ai-backend/`: authenticated Frame Studio agent/OAuth bridge (existing service remains intact).
- `render.yaml`: retains the existing Frame Studio API and static editor services and adds a third, independent `dilip-animation-mcp` container service.
- Existing CI workflows and source archives are retained.

## New: animation-mcp
See [animation-mcp/README.md](animation-mcp/README.md). It provides a standalone FastMCP Streamable HTTP server and local stdio mode, deterministic image-layer composition, timed scenes, character/camera keyframes, transitions, audio muxing, and H.264 MP4 output via FFmpeg. No GPU or video-diffusion API is needed.

## Render MCP endpoint
After merging the feature branch and syncing the Blueprint, connect an MCP client to:
`https://dilip-animation-mcp.onrender.com/mcp`

Render generates `MCP_API_KEY`; copy it from the service Environment page and configure the MCP client with `Authorization: Bearer <MCP_API_KEY>`. The `/health` and `/renders/` endpoints remain public. The Render service is configured for Singapore, Docker, and free plan. FFmpeg is installed in the image. Free instances may sleep; local Render filesystem files are ephemeral, so do not treat local render paths as permanent public download URLs. Add external object storage or a persistent disk when durable video delivery is required.

## License
MIT.
