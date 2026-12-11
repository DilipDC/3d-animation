#!/usr/bin/env python3
"""Patch the bundled Frame Studio API with a standard MCP initialize handshake."""
# Rebuild the tracked base64 package from this source when this script changes.
# Always start from the protected pre-repair archive branch before patching.
# ZIP integrity is checked by the recovery workflow before extraction.
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: patch_mcp_transport.py path/to/app/main.py")

path = Path(sys.argv[1])
source = path.read_text(encoding="utf-8")


def replace_once(old: str, new: str, label: str) -> None:
    global source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one match, found {count}")
    source = source.replace(old, new, 1)


replace_once(
    """def verify_agent(token: str | None):
    expected = os.getenv("AGENT_API_TOKEN")
    if expected and token != expected:
        raise HTTPException(status_code=401, detail="Invalid agent token")""",
    """def verify_agent(token: str | None):
    expected = os.getenv("AGENT_API_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="MCP agent authentication is not configured")
    if not token or token != expected:
        raise HTTPException(status_code=401, detail="Invalid agent token")""",
    "fail-closed MCP authentication",
)

replace_once(
    """    verify_agent(x_agent_token)
    if body.method == "tools/list":""",
    """    verify_agent(x_agent_token)
    if body.method == "initialize":
        protocol_version = body.params.get("protocolVersion", "2025-03-26")
        if protocol_version not in {"2025-03-26", "2024-11-05"}:
            return JSONResponse(
                {"jsonrpc": "2.0", "id": body.id,
                 "error": {"code": -32602, "message": "Unsupported MCP protocol version"}},
                status_code=400,
            )
        return {
            "jsonrpc": "2.0",
            "id": body.id,
            "result": {
                "protocolVersion": protocol_version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "Frame Studio", "version": "2.0.1"},
            },
        }
    if body.method == "notifications/initialized":
        from fastapi.responses import Response
        return Response(status_code=202)
    if body.method == "ping":
        return {"jsonrpc": "2.0", "id": body.id, "result": {}}
    if body.method == "tools/list":""",
    "MCP initialize and notification methods",
)

old_result = '    return {"jsonrpc":"2.0","id":body.id,"result":result}'
new_result = '''    if isinstance(result, dict) and isinstance(result.get("content"), list):
        mcp_result = result
    else:
        import json
        mcp_result = {
            "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, default=str)}],
            "structuredContent": result,
        }
    return {"jsonrpc":"2.0","id":body.id,"result":mcp_result}'''
replace_once(old_result, new_result, "MCP tools/call result envelope")

path.write_text(source, encoding="utf-8")
print(f"Patched MCP transport in {path}")

# Re-run archive integrity diagnostics after workflow repair.

# Retry after deleting stale chunks before backup restoration.
