from __future__ import annotations
import base64, json, os, re, secrets, shutil, uuid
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
class ApiKeyMiddleware:
    """Optional bearer-token gate for MCP requests; health and file downloads stay public."""
    def __init__(self, app, api_key: str):
        self.app=app
        self.api_key=("Bearer "+api_key).encode()

    async def __call__(self, scope, receive, send):
        if scope.get("type")=="http" and scope.get("path","").startswith("/mcp"):
            headers={key.lower():value for key,value in scope.get("headers",[])}
            supplied=headers.get(b"authorization",b"")
            if not secrets.compare_digest(supplied,self.api_key):
                response=JSONResponse({"error":"Unauthorized; provide Authorization: Bearer <MCP_API_KEY>"},status_code=401,headers={"WWW-Authenticate":"Bearer"})
                await response(scope,receive,send)
                return
        await self.app(scope,receive,send)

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
    if asset_type not in {"character","prop","background","overlay"}: raise ValueError("asset_type must be character, prop, background or overlay")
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
def set_character_keyframes(project_id: str, scene_id: str, character_index: int, keyframes_json: str) -> dict:
    """Set timed character pose/position/scale/rotation keyframes in scene-relative time (0..1). Each key may include asset_id to swap expression/pose cards."""
    p=load_project(_safe_id(project_id))
    scene=next((s for s in p["scenes"] if s["id"]==scene_id),None)
    if not scene: raise ValueError("Scene not found")
    actors=scene.get("characters",[])
    if character_index<0 or character_index>=len(actors): raise ValueError("Character index out of range")
    keys=json.loads(keyframes_json)
    if not isinstance(keys,list) or not keys: raise ValueError("keyframes_json must be a non-empty array")
    allowed_assets={a["id"] for a in p.get("assets",[])}
    for key in keys:
        t=float(key.get("t",-1))
        if not 0<=t<=1: raise ValueError("Every keyframe t must be between 0 and 1")
        for field in ("x","y"):
            if field in key and not 0<=float(key[field])<=1: raise ValueError(f"{field} must be between 0 and 1")
        if "scale" in key and not .1<=float(key["scale"])<=3: raise ValueError("scale must be between 0.1 and 3")
        if "rotation" in key and not -360<=float(key["rotation"])<=360: raise ValueError("rotation must be between -360 and 360")
        if "asset_id" in key and key["asset_id"] not in allowed_assets: raise ValueError("keyframe asset_id is not registered in this project")
        if key.get("easing","linear") not in {"linear","ease_in","ease_out","ease_in_out"}: raise ValueError("Unsupported easing")
    actors[character_index].setdefault("motion",{})["keyframes"]=sorted(keys,key=lambda k:float(k["t"]))
    save_project(p)
    return {"scene_id":scene_id,"character_index":character_index,"keyframes":actors[character_index]["motion"]["keyframes"]}

@mcp.tool()
def plan_scenes_from_script(project_id: str, script: str, beat_seconds: float=3.0) -> dict:
    """Turn each non-empty script/dialogue line into a timed scene beat. This is deterministic beat segmentation, not AI script writing."""
    p=load_project(_safe_id(project_id))
    if not .5<=beat_seconds<=15: raise ValueError("beat_seconds must be between 0.5 and 15")
    beats=[line.strip() for line in script.replace("\r","").splitlines() if line.strip()]
    if not beats:
        beats=[part.strip() for part in re.split(r"(?<=[.!?])\s+",script) if part.strip()]
    if not beats: raise ValueError("script contains no usable dialogue beats")
    if len(beats)>30: raise ValueError("A single project supports at most 30 generated script beats")
    p["duration"]=max(beat_seconds*len(beats),.5)
    p["scenes"]=[]
    for i,beat in enumerate(beats):
        p["scenes"].append({"id":f"beat-{i+1}","start":round(i*beat_seconds,3),"duration":beat_seconds,"caption":beat,"dialogue":beat,"characters":[],"props":[],"camera":{"zoom":1.0,"shake":0}})
    validate_project(p); save_project(p)
    return {"project_id":p["id"],"scene_count":len(beats),"duration":p["duration"],"scenes":p["scenes"]}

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
def add_image_prop(project_id: str, scene_id: str, asset_id: str, x: float=0.5, y: float=0.5, scale: float=1.0, rotation: float=0.0) -> dict:
    """Place a registered transparent image as a foreground prop/overlay in a scene."""
    p=load_project(_safe_id(project_id))
    scene=next((s for s in p["scenes"] if s["id"]==scene_id),None)
    if not scene: raise ValueError("Scene not found")
    if not any(a["id"]==asset_id for a in p.get("assets",[])): raise ValueError("Asset not found")
    if not 0<=x<=1 or not 0<=y<=1: raise ValueError("x and y must be normalized between 0 and 1")
    if not .1<=scale<=3 or not -360<=rotation<=360: raise ValueError("scale must be 0.1..3 and rotation -360..360")
    item={"asset_id":asset_id,"x":x,"y":y,"scale":scale,"rotation":rotation}
    scene.setdefault("image_props",[]).append(item); save_project(p); return item

@mcp.tool()
def set_scene_background(project_id: str, scene_id: str, asset_id: str) -> dict:
    """Set a registered background image for a scene."""
    p=load_project(_safe_id(project_id))
    scene=next((s for s in p["scenes"] if s["id"]==scene_id),None)
    if not scene: raise ValueError("Scene not found")
    asset=next((a for a in p.get("assets",[]) if a["id"]==asset_id),None)
    if not asset: raise ValueError("Asset not found")
    scene["background_asset"]=asset_id; save_project(p)
    return {"scene_id":scene_id,"background_asset":asset_id}

@mcp.tool()
def set_camera_keyframes(project_id: str, scene_id: str, keyframes_json: str) -> dict:
    """Animate camera pan x/y (pixels), zoom (0.6..2) and shake (0..60 px) using scene-relative key times 0..1."""
    p=load_project(_safe_id(project_id))
    scene=next((s for s in p["scenes"] if s["id"]==scene_id),None)
    if not scene: raise ValueError("Scene not found")
    keys=json.loads(keyframes_json)
    if not isinstance(keys,list) or not keys: raise ValueError("keyframes_json must be a non-empty array")
    for key in keys:
        if not 0<=float(key.get("t",-1))<=1: raise ValueError("Every camera keyframe t must be between 0 and 1")
        for field in ("x","y"):
            if field in key and not -2000<=float(key[field])<=2000: raise ValueError(f"camera {field} must be within -2000..2000 pixels")
        if "zoom" in key and not .6<=float(key["zoom"])<=2: raise ValueError("camera zoom must be 0.6..2")
        if "shake" in key and not 0<=float(key["shake"])<=60: raise ValueError("camera shake must be 0..60 pixels")
        if key.get("easing","linear") not in {"linear","ease_in","ease_out","ease_in_out"}: raise ValueError("Unsupported easing")
    scene.setdefault("camera",{})["keyframes"]=sorted(keys,key=lambda key:float(key["t"]))
    save_project(p)
    return {"scene_id":scene_id,"keyframes":scene["camera"]["keyframes"]}

@mcp.tool()
def set_scene_transition(project_id: str, scene_id: str, transition: str="fade", duration: float=0.35) -> dict:
    """Set a scene transition: cut or timed fade in/out to black."""
    if transition not in {"cut","fade"}: raise ValueError("transition must be cut or fade")
    if not .05<=duration<=2: raise ValueError("transition duration must be between 0.05 and 2 seconds")
    p=load_project(_safe_id(project_id)); scene=next((s for s in p["scenes"] if s["id"]==scene_id),None)
    if not scene: raise ValueError("Scene not found")
    if duration*2>float(scene["duration"]): raise ValueError("Fade duration cannot exceed half the scene duration")
    scene["transition"]=transition
    scene["transition_duration"]=duration
    save_project(p)
    return {"scene_id":scene_id,"transition":transition,"duration":duration}

@mcp.tool()
def attach_audio(project_id: str, filename: str, audio_base64: str, start_seconds: float=0.0, volume: float=1.0) -> dict:
    """Attach an audio file (MP3, WAV, M4A or AAC) to the project for soundtrack/voiceover muxing."""
    p=load_project(_safe_id(project_id)); raw=base64.b64decode(audio_base64,validate=True)
    if len(raw)>20*1024*1024: raise ValueError("Audio upload limit is 20 MB")
    if not 0<=start_seconds<=p["duration"]: raise ValueError("start_seconds must be within the project duration")
    if not 0<=volume<=2: raise ValueError("volume must be between 0 and 2")
    ext=Path(filename).suffix.lower()
    if ext not in {".mp3",".wav",".m4a",".aac"}: raise ValueError("Unsupported audio type")
    safe=f"audio{ext}"; (_asset_dir(p["id"])/safe).write_bytes(raw)
    p["audio_file"]=safe; p["audio_start"]=start_seconds; p["audio_volume"]=volume; save_project(p)
    return {"project_id":p["id"],"audio_file":safe,"bytes":len(raw),"start_seconds":start_seconds,"volume":volume}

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
    api_key=os.getenv("MCP_API_KEY","").strip()
    if api_key:
        app=ApiKeyMiddleware(app,api_key)
    uvicorn.run(app, host=os.getenv("HOST", "0.0.0.0"), port=int(os.getenv("PORT", "10000")))

if __name__=="__main__": main()
