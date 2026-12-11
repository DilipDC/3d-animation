"""Minimal single-owner OAuth 2.1 authorization server for the Frame Studio MCP endpoint.

Configure FRAME_STUDIO_OAUTH_USERNAME and FRAME_STUDIO_OAUTH_PASSWORD in Render.
All OAuth state is in memory; restart/redeploy requires clients to sign in again.
"""
from __future__ import annotations

import hashlib
import html
import os
import secrets
import time
from urllib.parse import parse_qs, urlencode, urlparse

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

router = APIRouter()
ISSUER = os.getenv("FRAME_STUDIO_OAUTH_ISSUER", "https://frame-studio-ai-control-api.onrender.com").rstrip("/")
RESOURCE = os.getenv("FRAME_STUDIO_OAUTH_RESOURCE", ISSUER)
USERNAME = os.getenv("FRAME_STUDIO_OAUTH_USERNAME", "")
PASSWORD = os.getenv("FRAME_STUDIO_OAUTH_PASSWORD", "")
ACCESS_TTL = 3600
REFRESH_TTL = 30 * 24 * 3600
clients: dict[str, dict] = {}
codes: dict[str, dict] = {}
access_tokens: dict[str, dict] = {}
refresh_tokens: dict[str, dict] = {}


def _oauth_error(error: str, description: str, status: int = 400):
    return JSONResponse(status_code=status, content={"error": error, "error_description": description},
                        headers={"Cache-Control": "no-store", "Pragma": "no-cache"})


def _clean_redirect(uri: str) -> bool:
    try:
        parsed = urlparse(uri)
        if parsed.scheme == "https" and parsed.netloc and not parsed.username and not parsed.password:
            return True
        return parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    except Exception:
        return False


def _pkce_ok(verifier: str, challenge: str, method: str) -> bool:
    if method != "S256" or not (43 <= len(verifier) <= 128):
        return False
    digest = hashlib.sha256(verifier.encode("ascii", "strict")).digest()
    import base64
    expected = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    return secrets.compare_digest(expected, challenge)


def _base_metadata():
    return {
        "issuer": ISSUER,
        "authorization_endpoint": ISSUER + "/oauth/authorize",
        "token_endpoint": ISSUER + "/oauth/token",
        "registration_endpoint": ISSUER + "/oauth/register",
        "response_types_supported": ["code"],
        "response_modes_supported": ["query"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
        "scopes_supported": ["frame_studio", "offline_access"],
        "authorization_response_iss_parameter_supported": True,
    }


@router.get("/.well-known/oauth-protected-resource")
def protected_resource_metadata():
    return {
        "resource": RESOURCE,
        "authorization_servers": [ISSUER],
        "scopes_supported": ["frame_studio", "offline_access"],
        "bearer_methods_supported": ["header"],
    }


@router.get("/.well-known/oauth-authorization-server")
def authorization_server_metadata():
    return _base_metadata()

@router.get("/.well-known/openid-configuration")
def openid_configuration_metadata():
    # Compatibility fallback used by OAuth clients that probe OIDC discovery.
    return _base_metadata()


@router.post("/oauth/register")
async def register_client(request: Request):
    data = await request.json()
    redirects = data.get("redirect_uris")
    if not isinstance(redirects, list) or not redirects or any(not isinstance(u, str) or not _clean_redirect(u) for u in redirects):
        return _oauth_error("invalid_client_metadata", "Provide valid HTTPS or loopback redirect_uris.")
    if data.get("token_endpoint_auth_method", "none") != "none":
        return _oauth_error("invalid_client_metadata", "Only public clients using token_endpoint_auth_method=none are supported.")
    if any(g not in {"authorization_code", "refresh_token"} for g in data.get("grant_types", ["authorization_code", "refresh_token"])):
        return _oauth_error("invalid_client_metadata", "Unsupported grant type.")
    cid = "fs_" + secrets.token_urlsafe(24)
    clients[cid] = {"redirect_uris": redirects, "name": str(data.get("client_name", "MCP client"))[:100]}
    return JSONResponse({
        "client_id": cid, "client_name": clients[cid]["name"], "redirect_uris": redirects,
        "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
        "token_endpoint_auth_method": "none",
    }, status_code=201, headers={"Cache-Control": "no-store"})


@router.get("/oauth/authorize", response_class=HTMLResponse)
async def authorize_page(request: Request):
    q = request.query_params
    client = clients.get(q.get("client_id", ""))
    redirect_uri = q.get("redirect_uri", "")
    if not client or redirect_uri not in client["redirect_uris"]:
        return HTMLResponse("Invalid OAuth client or redirect URI.", status_code=400)
    if q.get("response_type") != "code" or q.get("resource") != RESOURCE:
        return HTMLResponse("Unsupported OAuth request or resource.", status_code=400)
    if q.get("code_challenge_method") != "S256" or not q.get("code_challenge"):
        return HTMLResponse("PKCE S256 is required.", status_code=400)
    hidden = "".join(f'<input type="hidden" name="{html.escape(k)}" value="{html.escape(v)}">'
                     for k, v in q.items() if k in {"client_id", "redirect_uri", "response_type", "scope", "state", "code_challenge", "code_challenge_method", "resource"})
    page = f"""<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><title>Frame Studio sign in</title></head>
<body style="font:16px system-ui;max-width:440px;margin:10vh auto;padding:24px;background:#111;color:#eee">
<h2>Connect Frame Studio</h2><p>Sign in to authorize this MCP client to use your Frame Studio tools.</p>
<form method="post" action="/oauth/authorize">{hidden}
<label>Username<br><input name="username" autocomplete="username" required style="width:100%;padding:12px;margin:8px 0"></label><br>
<label>Password<br><input type="password" name="password" autocomplete="current-password" required style="width:100%;padding:12px;margin:8px 0"></label><br>
<button style="padding:12px 20px;margin-top:12px">Sign in and authorize</button></form>
<p style="color:#999;font-size:12px">Only grant access if you initiated this connection in ChatGPT.</p></body></html>"""
    return HTMLResponse(page, headers={"Cache-Control": "no-store"})


@router.post("/oauth/authorize")
async def authorize_submit(request: Request):
    form = parse_qs((await request.body()).decode("utf-8"), keep_blank_values=True)
    get = lambda key: form.get(key, [""])[0]
    client = clients.get(get("client_id"))
    redirect_uri = get("redirect_uri")
    if not client or redirect_uri not in client["redirect_uris"]:
        return HTMLResponse("Invalid OAuth client.", status_code=400)
    if not USERNAME or not PASSWORD:
        return HTMLResponse("OAuth owner login is not configured on this service.", status_code=503)
    if not (secrets.compare_digest(get("username"), USERNAME) and secrets.compare_digest(get("password"), PASSWORD)):
        return HTMLResponse("Incorrect username or password. Go back and try again.", status_code=401)
    state = get("state")
    if not state or get("response_type") != "code" or get("resource") != RESOURCE or get("code_challenge_method") != "S256":
        return HTMLResponse("Invalid or incomplete OAuth request.", status_code=400)
    code = secrets.token_urlsafe(32)
    codes[code] = {
        "client_id": get("client_id"), "redirect_uri": redirect_uri, "challenge": get("code_challenge"),
        "scope": get("scope") or "frame_studio", "resource": get("resource"), "expires": time.time() + 300,
    }
    return RedirectResponse(redirect_uri + ("&" if "?" in redirect_uri else "?") + urlencode({"code": code, "state": state, "iss": ISSUER}), status_code=302)


@router.post("/oauth/token")
async def token(request: Request):
    form = parse_qs((await request.body()).decode("utf-8"), keep_blank_values=True)
    get = lambda key: form.get(key, [""])[0]
    grant = get("grant_type")
    if get("resource") != RESOURCE:
        return _oauth_error("invalid_target", "The resource parameter must identify this Frame Studio MCP server.")
    if grant == "authorization_code":
        code = codes.pop(get("code"), None)
        if not code or code["expires"] < time.time():
            return _oauth_error("invalid_grant", "Authorization code is invalid or expired.")
        if code["client_id"] != get("client_id") or code["redirect_uri"] != get("redirect_uri"):
            return _oauth_error("invalid_grant", "Client or redirect URI mismatch.")
        try:
            valid_pkce = _pkce_ok(get("code_verifier"), code["challenge"], "S256")
        except (UnicodeError, ValueError):
            valid_pkce = False
        if not valid_pkce:
            return _oauth_error("invalid_grant", "PKCE verification failed.")
        scope = code["scope"]
    elif grant == "refresh_token":
        old = refresh_tokens.pop(get("refresh_token"), None)
        if not old or old["expires"] < time.time() or old["client_id"] != get("client_id"):
            return _oauth_error("invalid_grant", "Refresh token is invalid or expired.")
        scope = old["scope"]
    else:
        return _oauth_error("unsupported_grant_type", "Use authorization_code or refresh_token.")
    if not set(scope.split()).issubset({"frame_studio", "offline_access"}):
        return _oauth_error("invalid_scope", "Unsupported scope.")
    now = time.time()
    at = secrets.token_urlsafe(40)
    rt = secrets.token_urlsafe(48)
    access_tokens[at] = {"client_id": get("client_id"), "resource": RESOURCE, "scope": scope, "expires": now + ACCESS_TTL}
    refresh_tokens[rt] = {"client_id": get("client_id"), "scope": scope, "expires": now + REFRESH_TTL}
    return JSONResponse({
        "access_token": at, "token_type": "Bearer", "expires_in": ACCESS_TTL,
        "refresh_token": rt, "scope": scope,
    }, headers={"Cache-Control": "no-store", "Pragma": "no-cache"})


def require_mcp_oauth(authorization: str | None):
    challenge = f'Bearer resource_metadata="{ISSUER}/.well-known/oauth-protected-resource", scope="frame_studio"'
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="OAuth bearer token required", headers={"WWW-Authenticate": challenge})
    token_value = authorization[7:].strip()
    record = access_tokens.get(token_value)
    if not record or record["expires"] < time.time() or record["resource"] != RESOURCE or "frame_studio" not in record["scope"].split():
        access_tokens.pop(token_value, None)
        raise HTTPException(status_code=401, detail="OAuth token is invalid or expired", headers={"WWW-Authenticate": challenge})
