# Frame Studio

A browser-based manual 2D animation workspace focused on hand-drawn frame-by-frame production. The web editor does not expose AI video-generation controls.

## Open the editor

The deployed frontend is published from `manual-studio/`. Draw directly in the browser, use onion-skin references to align poses, organise frames and layers, add soundtrack audio, set clip transitions, and export project files or video.

## Editor capabilities

- Pen, eraser, line, rectangle, ellipse, text, select and image-import tools.
- Frame timeline with add, duplicate, delete, frame holds and playback speed.
- Previous/next onion skin with adjustable opacity.
- Multi-layer drawing, visibility, opacity and layer management.
- Canvas presets for widescreen, square and portrait projects.
- Background colour, grid, zoom, brush size, colour and opacity controls.
- Undo/redo history, local browser autosave and project recovery.
- JSON project save/open, PNG frame export and browser WebM export.
- Clip transitions: cut, fade, dissolve, slide, wipe and zoom.
- Soundtrack import with waveform display and playback seeking.
- Responsive interface for desktop and mobile browsers.

## Open-source libraries

- [Konva.js](https://github.com/konvajs/konva) — interactive 2D canvas scene graph.
- [GSAP](https://github.com/greensock/GSAP) — UI and motion timing utilities.
- [WaveSurfer.js](https://github.com/katspaugh/wavesurfer.js) — audio waveform display.
- [FFmpeg](https://github.com/FFmpeg/FFmpeg) — video processing remains part of the backend/tooling stack. Browser export currently uses MediaRecorder WebM; MP4 transcoding is not yet exposed in this editor.

The FastAPI backend remains deployed separately for health/API compatibility. The manual editor works locally in the browser and does not require an AI API key.

## Deployment

Render Blueprint configuration is in `render.yaml`. The static frontend publishes `manual-studio/`; the FastAPI service continues to use the existing backend source package.

## License

MIT.
