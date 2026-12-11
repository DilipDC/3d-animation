import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from starlette.testclient import TestClient
from animation_mcp.server import mcp


def test_health_route_mcp_route_and_download_validation():
    app = mcp.streamable_http_app()
    paths = {route.path for route in app.routes if hasattr(route, "path")}
    assert "/health" in paths
    assert "/mcp" in paths
    assert "/renders/{filename:str}" in paths

    # A FastMCP session manager is intentionally single-use, so exercise
    # every HTTP route in one application lifespan.
    with TestClient(app, base_url="https://dilip-animation-mcp.onrender.com") as client:
        health = client.get("/health")
        assert health.status_code == 200
        payload = health.json()
        assert payload["status"] == "ok"
        assert isinstance(payload["ffmpeg_available"], bool)

        invalid = client.get("/renders/../../etc/passwd")
        assert invalid.status_code in (400, 404)
