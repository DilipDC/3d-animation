import pytest
from fastapi.testclient import TestClient
import app as api


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(api, "API_KEY", "test-agent-key")
    monkeypatch.setattr(api, "ADMIN_KEY", "test-admin-key")
    monkeypatch.setattr(api, "BUILT_INS", [dict(item) for item in api.BUILT_INS])
    api.custom_characters.clear()
    api.admin_characters.clear()
    api.errors.clear()
    return TestClient(api.app)


def auth():
    return {"X-Agent-Key": "test-agent-key"}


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
