from __future__ import annotations
import base64, json, os, re, shutil, uuid
from pathlib import Path
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from .engine import root, load_project, save_project, validate_project, render

PUBLIC_HOST = os.getenv("MCP_PUBLIC_HOST", "dilip-animation-mcp.onrender.com")
TRANSPORT_SECURITY = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=[PUBLIC_HOST, f"{PUBLIC_HOST}:*", "localhost:*", "127.0.0.1:*"],
    allowed_origins=[f"https://{PUBLIC_HOST}", "http://localhost:*", "http://127.0.0.1:*"],
)
mcp=FastMCP("Dilip 2D Animation Engine", json_response=True, stateless_http=True, transport_security=TRANSPORT_SECURITY)
ID_RE=re.compile(r"^[a-zA-Z0-9_-]{1,64}$")

def _safe_id(value: str):
    if not ID_RE.fullmatch(value): raise ValueError("IDs may contain letters, numbers, underscore and hyphen only")
    return value

def _asset_dir(pid: str) -> Path:
    p=root()/"assets"/pid; p.mkdir(parents=True,exist_ok=True); return p

@mcp.custom_route("/health", methods=["GET"])
async def health(request: Request) -> Response:
    """Unauthenticated, side-effect-free readiness probe for Render."""
    return JSONResponse({"status":"ok","ffmpeg_available":bool(shutil.which("ffmpeg")),"transport":"streamable-http"})

@mcp.custom_route("/renders/{filename:str}", methods=["GET"])
async def download_render(request: Request) -> Response:
    """Serve only an MP4 basename in the generated renders directory."""
    filename=request.path_params.get("filename","")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}\.mp4",filename):
        return JSONResponse({"error":"invalid render filename"},status_code=400)
    path=(root()/"renders"/filename).resolve()
    renders=(root()/"renders").resolve()
    if renders not in path.parents or not path.is_file():
        return JSONResponse({"error":"render not found on this instance"},status_code=404)
    return FileResponse(path,media_type="video/mp4",filename=filename)

@mcp.tool()
def create_project(title: str, prompt: str="", aspect_ratio: str="9:16", fps: int=24, duration: float=10.0, background: str="#182334") -> dict:
    """Create a deterministic 2D animation project. Portrait 9:16 is ideal for Shorts/Reels."""
    pid=uuid.uuid4().hex[:12]
    project={"id":pid,"title":title,"prompt":prompt,"aspect_ratio":aspect_ratio,"fps":fps,"duration":duration,"background":background,"scenes":[{"id":"scene-1","start":0.0,"duration":duration,"caption":prompt,"characters":[],"props":[],"camera":{}}],"assets":[]}
    validate_project(project); path=save_project(project)
    return {"project_id":pid,"project_path":str(path),"project":project}

@mcp.tool()
def get_project(project_id: str) -> dict:
    """Read the complete project including scenes, characters, asset IDs and timing."""
    return load_project(_safe_id(project_id))

@mcp.tool()
def update_project(project_id: str, title: str="", duration: float=0, fps: int=0, aspect_ratio: str="") -> dict:
    """Update project settings without discarding existing scenes or assets."""
    p=load_project(_safe_id(project_id))
    if title: p["title"]=title
    if duration: p["duration"]=duration
    if fps: p["fps"]=fps
    if aspect_ratio: p["aspect_ratio"]=aspect_ratio
    validate_project(p); save_project(p); return p

@mcp.tool()
def add_scene(project_id: str, scene_id: str, start: float, duration: float, caption: str="", dialogue: str="", background_asset: str="", camera_json: str="{}") -> dict:
    """Add a timed scene beat. Camera JSON accepts x, y, zoom and shake."""
    p=load_project(_safe_id(project_id))
    if any(s["id"]==scene_id for s in p["scenes"]): raise ValueError("Scene ID already exists")
    scene={"id":_safe_id(scene_id),"start":start,"duration":duration,"caption":caption,"dialogue":dialogue,"characters":[],"props":[],"camera":json.loads(camera_json)}
    if background_asset: scene["background_asset"]=background_asset
    p["scenes"].append(scene); p["scenes"].sort(key=lambda s:s["start"]); validate_project(p); save_project(p); return scene

@mcp.tool()
def register_image_asset(project_id: str, name: str, image_base64: str, asset_type: str="character", crop_json: str="{}") -> dict:
    """Upload a PNG/JPEG/WebP reference image as a reusable character, prop or background asset. Optional crop JSON: x,y,width,height in source pixels."""
    p=load_project(_safe_id(project_id))
    raw=base64.b64decode(image_base64,validate=True)
    if len(raw)>8*1024*1024: raise ValueError("Image upload limit is 8 MB")
    from PIL import Image
    import io
    im=Image.open(io.BytesIO(raw)).convert("RGBA")
    crop=json.loads(crop_json)
    if crop:
        x=int(crop["x"]); y=int(crop["y"]); w=int(crop["width"]); h=int(crop["height"])
        if min(x,y,w,h)<0 or w<1 or h<1 or x+w>im.width or y+h>im.height: raise ValueError("Crop rectangle is outside the source image")
        im=im.crop((x,y,x+w,y+h))
    im.thumbnail((1600,1600),Image.Resampling.LANCZOS)
    aid=uuid.uuid4().hex[:12]; folder=_asset_dir(p["id"]); filename=f"{aid}.png"; im.save(folder/filename,optimize=True)
    meta={"id":aid,"name":name,"type":asset_type,"file":filename,"width":im.width,"height":im.height}
    p["assets"].append(meta); save_project(p); return meta

@mcp.tool()
def add_character_to_scene(project_id: str, scene_id: str, asset_id: str, x: float=0.5, y: float=0.75, scale: float=1.0, motion_json: str="{}") -> dict:
    """Place a registered image/character in a scene with simple easing, squash, bounce and movement."""
    p=load_project(_safe_id(project_id))
    scene=next((s for s in p["scenes"] if s["id"]==scene_id),None)
    if not scene: raise ValueError("Scene not found")
    if not any(a["id"]==asset_id for a in p["assets"]): raise ValueError("Asset not found")
    if not 0<=x<=1 or not 0<=y<=1 or not .1<=scale<=3: raise ValueError("Position must be 0..1 and scale 0.1..3")
    item={"asset_id":asset_id,"x":x,"y":y,"scale":scale,"motion":json.loads(motion_json)}
    scene["characters"].append(item); save_project(p); return item

@mcp.tool()
def add_prop(project_id: str, scene_id: str, text: str, x: float=.5, y: float=.5, color: str="#fff2b3") -> dict:
    """Add a speech balloon, sound effect word or graphic prop."""
    p=load_project(_safe_id(project_id)); scene=next((s for s in p["scenes"] if s["id"]==scene_id),None)
    if not scene: raise ValueError("Scene not found")
    prop={"text":text,"x":x,"y":y,"color":color}; scene["props"].append(prop); save_project(p); return prop

@mcp.tool()
def set_scene_camera(project_id: str, scene_id: str, x: float=0, y: float=0, zoom: float=1, shake: float=0) -> dict:
    """Set pan/zoom/shake. Shake is measured in pixels; zoom is clamped to a safe range at render."""
    p=load_project(_safe_id(project_id)); scene=next((s for s in p["scenes"] if s["id"]==scene_id),None)
    if not scene: raise ValueError("Scene not found")
    scene["camera"]={"x":x,"y":y,"zoom":zoom,"shake":shake}; save_project(p); return scene["camera"]

@mcp.tool()
def attach_audio(project_id: str, filename: str, audio_base64: str) -> dict:
    """Attach an audio file (MP3, WAV, M4A or AAC) to the project for soundtrack/voiceover muxing."""
    p=load_project(_safe_id(project_id)); raw=base64.b64decode(audio_base64,validate=True)
    if len(raw)>20*1024*1024: raise ValueError("Audio upload limit is 20 MB")
    ext=Path(filename).suffix.lower()
    if ext not in {".mp3",".wav",".m4a",".aac"}: raise ValueError("Unsupported audio type")
    safe=f"audio{ext}"; (_asset_dir(p["id"])/safe).write_bytes(raw); p["audio_file"]=safe; save_project(p)
    return {"project_id":p["id"],"audio_file":safe,"bytes":len(raw)}

@mcp.tool()
def render_video(project_id: str, quality: str="preview") -> dict:
    """Render H.264/AAC MP4 and return a path plus an instance-local download URL. Files disappear when Render replaces the instance unless durable storage is configured."""
    result=render(_safe_id(project_id),quality)
    result["download_path"]="/renders/"+Path(result["output_path"]).name
    result["download_url"]=os.getenv("PUBLIC_BASE_URL","https://dilip-animation-mcp.onrender.com")+result["download_path"]
    return result

@mcp.tool()
def list_renders() -> list[dict]:
    """List generated MP4 outputs currently present on this server instance."""
    folder=root()/"renders"
    if not folder.exists(): return []
    base=os.getenv("PUBLIC_BASE_URL","https://dilip-animation-mcp.onrender.com")
    return [{"name":p.name,"path":str(p),"download_url":base+"/renders/"+p.name,"bytes":p.stat().st_size} for p in sorted(folder.glob("*.mp4"))]

@mcp.resource("animation://engine/guide")
def engine_guide() -> str:
    return "Deterministic 2D renderer: create project -> register transparent character PNGs -> add/sequence scenes -> place characters/props -> configure camera -> attach voiceover -> render preview then final. Shorts: 9:16, 24fps, 15-45 seconds. Render output is ephemeral unless copied to durable object storage."

@mcp.prompt()
def short_comedy_prompt(topic: str, duration: int=20) -> str:
    """Create a concise comedic beat sheet for the deterministic animation engine."""
    return f"""Write a {duration}-second 2D comedy short about: {topic}.
Use 4-6 timed beats. Include anticipation, clear action, held reaction, follow-through and final punchline.
Return JSON scenes with start, duration, caption/dialogue, character staging, camera and sound cue notes.
Keep every scene within {duration} seconds."""

def main():
    mode = os.getenv("MCP_TRANSPORT", "http").lower()
    if mode == "stdio":
        mcp.run(transport="stdio")
        return
    import uvicorn
    app = mcp.streamable_http_app()
    uvicorn.run(app, host=os.getenv("HOST", "0.0.0.0"), port=int(os.getenv("PORT", "10000")))

if __name__=="__main__": main()
