import pytest
from fastapi.testclient import TestClient
import app as api
import oauth_auth as oauth


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(api, "API_KEY", "test-agent-key")
    monkeypatch.setattr(api, "ADMIN_KEY", "test-admin-key")
    monkeypatch.setattr(api, "BUILT_INS", [dict(item) for item in api.BUILT_INS])
    api.custom_characters.clear()
    api.admin_characters.clear()
    api.errors.clear()
    oauth.access_tokens.clear()
    oauth.refresh_tokens.clear()
    oauth.codes.clear()
    oauth.clients.clear()
    oauth.access_tokens["test-oauth-token"] = {"client_id": "test-client", "resource": oauth.RESOURCE, "scope": "frame_studio", "expires": 4_000_000_000}
    return TestClient(api.app)


def auth():
    return {"X-Agent-Key": "test-agent-key"}


def mcp_auth():
    return {"Authorization": "Bearer test-oauth-token"}


def test_root_head_and_health(client):
    assert client.head("/").status_code == 200
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["version"] == api.APP_VERSION
    assert health.json()["storage"] == "ephemeral-memory"


def test_character_registry_requires_agent_auth(client):
    assert client.get("/v1/characters").status_code == 401
    response = client.get("/v1/characters", headers=auth())
    assert response.status_code == 200
    assert response.json()["count"] == len(api.BUILT_INS)


def test_user_can_add_and_remove_only_user_characters(client):
    added = client.post("/v1/characters", headers=auth(), json={"name": "Test character"})
    assert added.status_code == 201
    cid = added.json()["character"]["id"]
    assert client.delete(f"/v1/characters/{cid}", headers=auth()).status_code == 200
    protected = client.delete("/v1/characters/core-girlfriend", headers=auth())
    assert protected.status_code == 403
    assert protected.json()["error"]["code"] == "PROTECTED_CHARACTER"


def test_character_animation_requires_auth_and_valid_motion(client):
    cid = "core-girlfriend"
    assert client.post(f"/v1/characters/{cid}/animate", json={"motion": "dance"}).status_code == 401
    response = client.post(f"/v1/characters/{cid}/animate", headers=auth(), json={"motion": "dance", "duration_ms": 1200})
    assert response.status_code == 200
    assert response.json()["plan"]["motion"] == "dance"
    assert len(response.json()["plan"]["keyframes"]) == 3


def test_invalid_custom_part_and_expression_are_rejected(client):
    bad_part = client.post(
        "/v1/characters/core-girlfriend/animate",
        headers=auth(),
        json={"motion": "custom", "part_transforms": {"wing": {"rotation": 30}}},
    )
    assert bad_part.status_code == 422
    bad_expression = client.post(
        "/v1/characters/core-girlfriend/animate",
        headers=auth(),
        json={"motion": "dance", "expression": "not-an-expression"},
    )
    assert bad_expression.status_code == 422


def test_part_transform_validation(client):
    assert client.post(
        "/v1/characters/core-girlfriend/parts/head/transform",
        json={"rotation": 20},
    ).status_code == 401
    invalid = client.post(
        "/v1/characters/core-girlfriend/parts/unknown/transform",
        headers=auth(),
        json={"rotation": 20},
    )
    assert invalid.status_code == 422
    valid = client.post(
        "/v1/characters/core-girlfriend/parts/head/transform",
        headers=auth(),
        json={"rotation": 20, "x": 2},
    )
    assert valid.status_code == 200


def test_diagnostics_are_protected_and_requests_have_ids(client):
    denied = client.get("/v1/diagnostics")
    assert denied.status_code == 401
    assert denied.headers.get("X-Request-ID")
    allowed = client.get("/v1/diagnostics", headers=auth())
    assert allowed.status_code == 200


def mcp(payload, headers=None):
    return payload


def test_mcp_initialize_and_tool_catalog_require_oauth(client):
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}
    assert client.post("/mcp", json=init).status_code == 401
    assert client.post("/mcp", json=init, headers={"X-Agent-Key": "test-agent-key"}).status_code == 401
    response = client.post("/mcp", json=init, headers=mcp_auth())
    assert response.status_code == 200
    assert response.json()["result"]["protocolVersion"] == "2025-03-26"
    listed = client.post("/mcp", headers=mcp_auth(), json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert listed.status_code == 200
    names = {tool["name"] for tool in listed.json()["result"]["tools"]}
    assert "frame_studio_animate_character" in names
    assert "frame_studio_diagnostics" in names
    assert not any("admin" in name for name in names)


def test_mcp_tools_call_character_and_motion(client):
    headers = mcp_auth()
    added = client.post("/mcp", headers=headers, json={
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "frame_studio_add_character", "arguments": {"name": "MCP Test"}}
    })
    assert added.status_code == 200
    payload = added.json()["result"]["structuredContent"]
    cid = payload["character"]["id"]
    animated = client.post("/mcp", headers=headers, json={
        "jsonrpc": "2.0", "id": 4, "method": "tools/call",
        "params": {"name": "frame_studio_animate_character", "arguments": {"character_id": cid, "motion": "dance", "duration_ms": 1800}}
    })
    assert animated.status_code == 200
    result = animated.json()["result"]["structuredContent"]
    assert result["plan"]["motion"] == "dance"
    assert len(result["plan"]["keyframes"]) == 3


def test_mcp_does_not_expose_privileged_admin_mutations(client):
    response = client.post("/mcp", headers=mcp_auth(), json={
        "jsonrpc": "2.0", "id": 5, "method": "tools/call",
        "params": {"name": "admin_remove_builtin", "arguments": {"character_id": "core-girlfriend"}}
    })
    assert response.status_code == 200
    assert response.json()["error"]["code"] == -32602
    assert client.get("/v1/characters", headers=auth()).json()["characters"][0]["id"] == "core-girlfriend"


def test_browser_pairing_and_live_command_relay(client):
    created = client.post("/v1/editor/pairing", json={})
    assert created.status_code == 200
    code = created.json()["pairing_code"]
    assert len(code) == 6
    assert client.get(f"/v1/editor/pairing/{code}").json()["paired"] is False
    paired = client.post("/mcp", headers=mcp_auth(), json={
        "jsonrpc": "2.0", "id": 10, "method": "tools/call",
        "params": {"name": "frame_studio_pair_editor", "arguments": {"pairing_code": code}}
    })
    assert paired.status_code == 200
    assert paired.json()["result"]["structuredContent"]["paired"] is True
    token = client.get(f"/v1/editor/pairing/{code}").json()["session_token"]
    headers = {"X-Editor-Session": token}
    queued = client.post("/mcp", headers=mcp_auth(), json={
        "jsonrpc": "2.0", "id": 11, "method": "tools/call",
        "params": {"name": "frame_studio_editor_command", "arguments": {"pairing_code": code, "action": "add_frame"}}
    })
    assert queued.status_code == 200
    assert queued.json()["result"]["structuredContent"]["queued"] is True
    commands = client.get("/v1/editor/commands", headers=headers)
    assert commands.json()["commands"][0]["action"] == "add_frame"
    assert client.post("/v1/editor/results", headers=headers, json={"id": "test", "ok": True}).status_code == 200
    results = client.post("/mcp", headers=mcp_auth(), json={
        "jsonrpc": "2.0", "id": 12, "method": "tools/call",
        "params": {"name": "frame_studio_editor_results", "arguments": {"pairing_code": code}}
    })
    assert results.json()["result"]["structuredContent"]["results"][-1]["result"]["ok"] is True


def test_editor_commands_require_private_session(client):
    assert client.get("/v1/editor/commands").status_code == 401
    assert client.post("/v1/editor/results", json={"ok": True}).status_code == 401
