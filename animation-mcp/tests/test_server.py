import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from starlette.testclient import TestClient
from animation_mcp.server import mcp


def test_health_route_and_mcp_routes():
    app = mcp.streamable_http_app()
    paths = {route.path for route in app.routes if hasattr(route, "path")}
    assert "/health" in paths
    assert "/mcp" in paths
    assert "/renders/{filename:str}" in paths

    with TestClient(app, base_url="https://dilip-animation-mcp.onrender.com") as client:
        response = client.get("/health")
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ok"
        assert isinstance(payload["ffmpeg_available"], bool)


def test_download_route_rejects_invalid_filename():
    app = mcp.streamable_http_app()
    with TestClient(app, base_url="https://dilip-animation-mcp.onrender.com") as client:
        response = client.get("/renders/../../etc/passwd")
        assert response.status_code in (400, 404)
