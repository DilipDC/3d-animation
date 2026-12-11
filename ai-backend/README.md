# Frame Studio AI Control API

Backend-only, model-neutral agent interface. This service does not modify the editor HTML, canvas, tools, or visual design.

## Run
`pip install -r requirements.txt`
`uvicorn app:app --host 0.0.0.0 --port 8000`

## Security
Set `FRAME_STUDIO_AGENT_KEY` for agent commands and user-character changes.
Set `FRAME_STUDIO_ADMIN_KEY` for privileged changes to the protected built-in cast.
Send keys in `X-Agent-Key` and `X-Admin-Key`. Never expose the admin key in browser code.

## API
- `GET /health`, `GET /v1/capabilities`, `GET /v1/characters`
- `POST /v1/characters`, `DELETE /v1/characters/{id}`
- `POST /v1/admin/characters`, `DELETE /v1/admin/characters/{id}`
- `POST /v1/characters/{id}/animate`
- `POST /v1/characters/{id}/expression`
- `POST /v1/characters/{id}/parts/{part}/transform`
- `POST /v1/agent/execute`, `GET /v1/diagnostics`
- Interactive OpenAPI docs at `/docs`

## Character protection
The initial core cast is protected from ordinary user deletion. User-added characters are separately classified as `kind=user` and can be removed by an authenticated agent. Only the privileged admin key can add/remove built-in cast members.

## Motion model
Animation endpoints return editable keyframe plans for walk, run, jump, dance, wave, talk, blink, shake, nod, turn and idle. The client/agent must apply the returned keyframes to its existing rig; this backend does not render or alter the canvas.

## Important deployment limitation
The included in-memory registry and diagnostics reset when the service restarts or scales to another instance. Connect durable Postgres/object storage before using this as permanent shared character storage. No LLM provider is bundled or called: connect your chosen AI model/agent to these documented tools. This keeps provider keys out of the editor and avoids pretending an AI model is configured when it is not.
