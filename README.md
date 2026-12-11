# Animation projects

This repository holds the animation projects and tooling.

## Frame Studio — 2D animation workspace

A local-first, browser-based 2D frame-by-frame animation studio with a code-first AI agent bridge. It is MIT licensed, unbranded, and adds no watermark to the UI or exported frames.

The source archive is stored as small Base64 text parts in the repository so the original 3D project archive can remain unchanged. Reconstruct it with:

```bash
cat frame-studio.zip.b64.part* | base64 -d > frame-studio.zip
unzip frame-studio.zip
```

The standalone source ZIP can also be downloaded from the project handoff.

### Included
- Pressure-aware canvas drawing, smoothing, pen/pencil/marker/eraser/fill/select/hand/shape/text tools.
- Per-frame layers, opacity, blend modes, ordering, visibility, locking and merge.
- Timeline playback, 1–60 FPS, frame holds, onion skinning, grid and basic scene grouping.
- Image and video rotoscope references; audio file and microphone capture.
- IndexedDB autosave, JSON project import/export, PNG sequence ZIP, GIF and WebM export.
- `window.AnimationAgentBridge`, FastAPI agent endpoints, WebSocket event channel and JSON-RPC-style tools.
- Offline procedural SVG/JSON fallbacks and optional Ollama/OpenAI-compatible provider support.

### Quick start
Reconstruct the source ZIP as above, then follow `frame-studio/README.md`.

- API: `pip install -r frame-studio/backend/requirements.txt`, then `uvicorn app.main:app --app-dir frame-studio/backend --reload`
- Frontend: `cd frame-studio/frontend && npm install && npm run dev`

This is an extensible working starter, not yet a complete feature-parity replacement for FlipaClip. See `frame-studio/docs/FEATURES.md` for implemented features and known gaps.

## 3D Animation

The original [3D animation archive](dilip-3d-animation.zip) is retained unchanged.

## License

Frame Studio is released under the MIT License; see `LICENSE`.
