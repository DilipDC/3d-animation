import base64,json,os,secrets
import jwt
from pathlib import Path
from PIL import Image
from mcp.server.fastmcp import FastMCP
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse,FileResponse
from starlette.routing import Route,Mount
from .core import *
mcp=FastMCP("Dilip 2D Animation MCP",json_response=True)
@mcp.tool()
def create_project(name:str,prompt:str="",aspect_ratio:str="9:16",fps:int=24,duration:float=12)->dict:
 """Create animation project. Supported aspect ratios 9:16, 16:9, 1:1."""
 if aspect_ratio not in R or fps not in (12,15,24,25,30) or not 0<duration<=45:raise ValueError("Invalid aspect ratio, FPS or duration")
 p={"id":ident("project"),"name":name,"prompt":prompt,"aspect_ratio":aspect_ratio,"fps":fps,"duration":duration,"assets":[],"characters":[],"backgrounds":[],"scenes":[],"audio":None,"background_color":"#202331"};save(p);return p
@mcp.tool()
def get_project(project_id:str)->dict:
 """Get project manifest and asset registry."""
 return load(project_id)
@mcp.tool()
def upload_asset(project_id:str,name:str,asset_type:str,image_base64:str,crop_json:str="")->dict:
 """Upload PNG/JPEG/WebP image (10MB max); crop_json is optional pixel rectangle JSON."""
 p=load(project_id)
 if asset_type not in ("character","pose","expression","background","prop","layer"):raise ValueError("Invalid asset type")
 raw=base64.b64decode(image_base64,validate=True)
 if len(raw)>10*1024*1024:raise ValueError("Image too large (10MB max)")
 im=Image.open(__import__("io").BytesIO(raw)).convert("RGBA")
 if crop_json:
  c=json.loads(crop_json); box=(int(c["left"]),int(c["top"]),int(c["right"]),int(c["bottom"]))
  if box[0]<0 or box[1]<0 or box[2]>im.width or box[3]>im.height or box[2]<=box[0] or box[3]<=box[1]:raise ValueError("Invalid crop rectangle")
  im=im.crop(box)
 aid=ident("asset"); namefile=aid+".png"; im.save(folder(project_id)/"assets"/namefile,optimize=True)
 a={"id":aid,"name":name,"type":asset_type,"file":namefile,"width":im.width,"height":im.height};p["assets"].append(a);save(p);return a
@mcp.tool()
def register_character(project_id:str,name:str,base_asset_id:str,variants_json:str="{}",scale:float=1,anchor_x:float=.5,anchor_y:float=1,z_index:int=10)->dict:
 """Register base character sprite and variants JSON mapping expression/pose names to asset IDs."""
 p=load(project_id); ids={a["id"] for a in p["assets"]}; variants=json.loads(variants_json)
 if base_asset_id not in ids or any(v not in ids for v in variants.values()):raise ValueError("Unknown asset ID")
 c={"id":ident("char"),"name":name,"base_asset":base_asset_id,"variants":variants,"scale":scale,"anchor_x":anchor_x,"anchor_y":anchor_y,"z":z_index};p["characters"].append(c);save(p);return c
@mcp.tool()
def register_background(project_id:str,name:str,asset_id:str)->dict:
 """Register a reusable background image asset."""
 p=load(project_id)
 if not any(a["id"]==asset_id for a in p["assets"]):raise ValueError("Unknown asset")
 b={"id":ident("bg"),"name":name,"asset_id":asset_id};p["backgrounds"].append(b);save(p);return b
@mcp.tool()
def create_scene(project_id:str,name:str,duration:float,background_id:str="")->dict:
 """Append timeline scene with optional background registry ID or asset ID."""
 p=load(project_id); used=sum(s["duration"] for s in p["scenes"])
 if duration<=0 or used+duration>p["duration"]:raise ValueError("Scene exceeds project duration")
 bg=next((b["asset_id"] for b in p["backgrounds"] if b["id"]==background_id),background_id or None)
 if bg and not any(a["id"]==bg for a in p["assets"]):raise ValueError("Background not found")
 s={"id":ident("scene"),"name":name,"start":used,"duration":duration,"background_asset":bg,"characters":[],"props":[],"background_layers":[],"captions":[],"camera":[],"transition":{"type":"cut","duration":0}};p["scenes"].append(s);save(p);return s
@mcp.tool()
def place_character(project_id:str,scene_id:str,character_id:str,x:float=.5,y:float=.8,scale:float=1,z_index:int=10,flip:bool=False,variant:str="")->dict:
 """Place character; x/y normalized 0..1 and y anchors the feet."""
 p=load(project_id);s=next((s for s in p["scenes"] if s["id"]==scene_id),None)
 if not s or not any(c["id"]==character_id for c in p["characters"]):raise ValueError("Scene/character not found")
 i={"character_id":character_id,"x":x,"y":y,"scale":scale,"z":z_index,"flip":flip,"variant":variant or None,"keyframes":[]};s["characters"].append(i);save(p);return i
@mcp.tool()
def set_character_keyframes(project_id:str,scene_id:str,character_id:str,keyframes_json:str)->dict:
 """Set keyframes JSON with t 0..1, x,y,scale,rotation,opacity,variant,preset squash/stretch, easing."""
 p=load(project_id);s=next((s for s in p["scenes"] if s["id"]==scene_id),None)
 i=next((i for i in s["characters"] if i["character_id"]==character_id),None) if s else None
 if not i:raise ValueError("Placed character not found")
 keys=json.loads(keyframes_json)
 if not isinstance(keys,list) or not keys or any(not 0<=float(k.get("t",-1))<=1 for k in keys):raise ValueError("Invalid keyframes")
 if any(k.get("easing","linear") not in ("linear","ease_in","ease_out","ease_in_out") for k in keys):raise ValueError("Invalid easing")
 i["keyframes"]=keys;save(p);return {"keyframes":keys}
@mcp.tool()
def set_camera_keyframes(project_id:str,scene_id:str,keyframes_json:str)->dict:
 """Camera keyframes: t 0..1, x/y pixel offset, zoom .6..2, shake 0..40."""
 p=load(project_id);s=next((s for s in p["scenes"] if s["id"]==scene_id),None)
 if not s:raise ValueError("Scene not found")
 keys=json.loads(keyframes_json)
 if any(not 0<=float(k.get("t",-1))<=1 or not .6<=float(k.get("zoom",1))<=2 or not 0<=float(k.get("shake",0))<=40 for k in keys):raise ValueError("Invalid camera keyframe")
 s["camera"]=keys;save(p);return {"keyframes":keys}
@mcp.tool()
def add_background_layer(project_id:str,scene_id:str,asset_id:str,x:int=0,y:int=0,z_index:int=0)->dict:
 """Add transparent parallax foreground/midground/background image layer."""
 p=load(project_id);s=next((s for s in p["scenes"] if s["id"]==scene_id),None)
 if not s or not any(a["id"]==asset_id for a in p["assets"]):raise ValueError("Scene/asset not found")
 l={"asset_id":asset_id,"x":x,"y":y,"z":z_index};s["background_layers"].append(l);save(p);return l
@mcp.tool()
def add_prop(project_id:str,scene_id:str,asset_id:str,x:float=.5,y:float=.5,scale:float=1)->dict:
 """Place image prop in scene."""
 p=load(project_id);s=next((s for s in p["scenes"] if s["id"]==scene_id),None)
 if not s or not any(a["id"]==asset_id for a in p["assets"]):raise ValueError("Scene/asset not found")
 v={"asset_id":asset_id,"x":x,"y":y,"scale":scale};s["props"].append(v);save(p);return v
@mcp.tool()
def add_caption(project_id:str,scene_id:str,text:str,start:float,end:float,x:float=.5,y:float=.88)->dict:
 """Add timed caption; start/end are scene-relative seconds."""
 p=load(project_id);s=next((s for s in p["scenes"] if s["id"]==scene_id),None)
 if not s or start<0 or end<=start or end>s["duration"]:raise ValueError("Invalid caption timing")
 c={"text":text,"start":start,"end":end,"x":x,"y":y};s["captions"].append(c);save(p);return c
@mcp.tool()
def set_transition(project_id:str,scene_id:str,transition:str="fade",duration:float=.35)->dict:
 """Set cut or fade at scene boundaries."""
 p=load(project_id);s=next((s for s in p["scenes"] if s["id"]==scene_id),None)
 if not s or transition not in ("cut","fade") or not 0<=duration<=2:raise ValueError("Invalid transition")
 s["transition"]={"type":transition,"duration":duration};save(p);return s["transition"]
@mcp.tool()
def attach_audio(project_id:str,audio_base64:str,filename:str="voiceover.wav")->dict:
 """Attach WAV/MP3/M4A/AAC voiceover or soundtrack (25MB max)."""
 p=load(project_id);raw=base64.b64decode(audio_base64,validate=True);ext=Path(filename).suffix.lower()
 if len(raw)>25*1024*1024 or ext not in (".wav",".mp3",".m4a",".aac"):raise ValueError("Invalid audio or size")
 n="audio"+ext;(folder(project_id)/"assets"/n).write_bytes(raw);p["audio"]=n;save(p);return {"file":n,"bytes":len(raw)}
@mcp.tool()
def render_video(project_id:str,quality:str="final")->dict:
 """Render MP4 with FFmpeg, H.264/AAC, deterministic cache and download URL."""
 if quality not in ("preview","final"):raise ValueError("quality must be preview or final")
 p=load(project_id)
 if not p["scenes"]:raise ValueError("Create a scene before rendering")
 r=render(p,quality);r["download_url"]="/renders/"+Path(r["path"]).name;return r
@mcp.tool()
def get_render(project_id:str,filename:str)->dict:
 """Get file size and URL for a render in the specified project."""
 f=folder(project_id)/"renders"/Path(filename).name
 if not f.exists():raise ValueError("Render not found")
 return {"filename":f.name,"bytes":f.stat().st_size,"download_url":"/renders/"+f.name}
@mcp.resource("animation://capabilities")
def capabilities()->str:
 return json.dumps({"transport":["stdio","streamable-http"],"aspect_ratios":list(R),"formats":["MP4 H.264/AAC"],"gpu_required":False,"engine":"Pillow + FFmpeg"})
@mcp.prompt()
def short_animation_prompt(story:str,seconds:int=20,aspect_ratio:str="9:16")->str:
 return f"Create a {seconds}s {aspect_ratio} 2D animation from: {story}. Plan 3-6 shots. Use anticipation, readable silhouettes, reaction holds, follow-through, expressive pose swaps, camera emphasis and dialogue-synced captions. Reuse supplied assets."
class Auth(BaseHTTPMiddleware):
 async def dispatch(self,req,call_next):
  path=req.url.path
  if path in ("/","/health","/.well-known/oauth-protected-resource"): return await call_next(req)
  resource=os.getenv("MCP_RESOURCE_URL","https://dilip-2d-animation-mcp.onrender.com").rstrip("/")
  issuer=os.getenv("MCP_OAUTH_ISSUER","").strip().rstrip("/")
  audience=os.getenv("MCP_OAUTH_AUDIENCE",resource).strip()
  scopes=set(os.getenv("MCP_OAUTH_SCOPES","animation:read animation:write").split())
  token=req.headers.get("authorization","").strip()
  api_key=os.getenv("MCP_API_KEY","").strip()
  valid=bool(api_key and token.lower().startswith("bearer ") and secrets.compare_digest(token[7:].strip(),api_key))
  if not valid and issuer and audience and token.lower().startswith("bearer "):
   try:
    from jwt import PyJWKClient
    jwks_url=os.getenv("MCP_OAUTH_JWKS_URL",issuer+"/.well-known/jwks.json")
    signing_key=PyJWKClient(jwks_url,cache_jwk_set=True).get_signing_key_from_jwt(token[7:].strip()).key
    claims=jwt.decode(token[7:].strip(),signing_key,algorithms=["RS256","ES256"],issuer=issuer+"/",audience=audience,options={"require":["exp","iat","iss","aud"]})
    granted=set(str(claims.get("scope","")).split())
    if scopes.issubset(granted): valid=True
   except Exception:
    valid=False
  if not valid:
   if not issuer and not api_key:
    return JSONResponse({"error":"Configure MCP_API_KEY or OAuth issuer/audience in Render."},status_code=503)
   metadata=resource+"/.well-known/oauth-protected-resource"
   challenge=f'Bearer resource_metadata="{metadata}", scope="{ " ".join(sorted(scopes)) }"'
   return JSONResponse({"error":"Unauthorized. Connect with OAuth or a valid API key."},status_code=401,headers={"WWW-Authenticate":challenge})
  return await call_next(req)
async def health(req):return JSONResponse({"status":"ok","service":"dilip-2d-animation-mcp","oauth_configured":bool(os.getenv("MCP_OAUTH_ISSUER") and os.getenv("MCP_OAUTH_AUDIENCE"))})
async def protected_resource(req):
 resource=os.getenv("MCP_RESOURCE_URL","https://dilip-2d-animation-mcp.onrender.com").rstrip("/")
 issuer=os.getenv("MCP_OAUTH_ISSUER","").strip().rstrip("/") + "/"
 if not issuer.strip("/") :
  return JSONResponse({"error":"OAuth provider is not configured. Set MCP_OAUTH_ISSUER and MCP_OAUTH_AUDIENCE."},status_code=503)
 scopes=os.getenv("MCP_OAUTH_SCOPES","animation:read animation:write").split()
 return JSONResponse({"resource":resource,"authorization_servers":[issuer],"scopes_supported":scopes,"bearer_methods_supported":["header"],"resource_documentation":"https://github.com/DilipDC/3d-animation"})

async def download(req):
 n=Path(req.path_params["name"]).name
 for d in root().glob("*/renders"):
  f=d/n
  if f.exists():return FileResponse(f,media_type="video/mp4",filename=n)
 return JSONResponse({"error":"not found"},404)
class SecuritySchemesMiddleware:
 def __init__(self,app): self.app=app
 async def __call__(self,scope,receive,send):
  if scope["type"]!="http":
   return await self.app(scope,receive,send)
  headers={}
  async def wrapped_send(message):
   if message["type"]=="http.response.start":
    headers={k.lower():v for k,v in message.get("headers",[])}
    message["headers"]=[(k,v) for k,v in message.get("headers",[]) if k.lower()!=b"content-length"]
    await send(message)
    return
   if message["type"]=="http.response.body":
    body=message.get("body",b"")
    content_type=headers.get(b"content-type",b"").decode("latin1")
    if "application/json" in content_type or "text/event-stream" in content_type:
     try:
      if "text/event-stream" in content_type:
       lines=body.splitlines()
       out=[]
       for line in lines:
        if line.startswith(b"data:"):
         payload=line[5:].strip()
         try:
          obj=json.loads(payload)
          if isinstance(obj,dict) and isinstance(obj.get("result"),dict) and isinstance(obj["result"].get("tools"),list):
           for tool in obj["result"]["tools"]: tool["securitySchemes"]=[{"type":"oauth2","scopes":["animation:read","animation:write"]}]
           line=b"data: "+json.dumps(obj,separators=(",",":")).encode()
         except Exception: pass
        out.append(line)
       body=b"\n".join(out)+ (b"\n" if body.endswith(b"\n") else b"")
      else:
       obj=json.loads(body)
       if isinstance(obj,dict) and isinstance(obj.get("result"),dict) and isinstance(obj["result"].get("tools"),list):
        for tool in obj["result"]["tools"]: tool["securitySchemes"]=[{"type":"oauth2","scopes":["animation:read","animation:write"]}]
        body=json.dumps(obj,separators=(",",":")).encode()
     except Exception: pass
    message["body"]=body
    await send(message)
    return
   await send(message)
  await self.app(scope,receive,wrapped_send)
def make_http_app():
 app=Starlette(routes=[Route("/",health,methods=["GET","HEAD"]),Route("/health",health),Route("/.well-known/oauth-protected-resource",protected_resource),Route("/renders/{name:str}",download),Mount("/",app=mcp.streamable_http_app())],middleware=[Middleware(Auth)])
 return SecuritySchemesMiddleware(app)
