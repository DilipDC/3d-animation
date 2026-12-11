from __future__ import annotations
import os, time, uuid, math, logging
from typing import Any, Literal
from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ConfigDict, field_validator
from oauth_auth import router as oauth_router, require_mcp_oauth

logging.basicConfig(level=logging.INFO)
log=logging.getLogger("frame-studio-ai")
APP_VERSION="1.1.0"
API_KEY=os.getenv("FRAME_STUDIO_AGENT_KEY","")
ADMIN_KEY=os.getenv("FRAME_STUDIO_ADMIN_KEY","")
ORIGINS=[x.strip() for x in os.getenv("CORS_ORIGINS","https://dilip-frame-studio-manual.onrender.com").split(",") if x.strip()]

app=FastAPI(title="Frame Studio AI Control API",version=APP_VERSION,description="Model-neutral tools for character libraries, 2D rig motion, expressions, animation planning and diagnostics. This API does not alter editor UI or canvas design.")
app.include_router(oauth_router)
app.add_middleware(CORSMiddleware,allow_origins=ORIGINS,allow_credentials=False,allow_methods=["GET","POST","PATCH","DELETE","OPTIONS"],allow_headers=["Content-Type","Authorization","X-Agent-Key","X-Admin-Key","X-Editor-Session"])

# The starter cast is immutable to ordinary users. Replace or extend this registry
# through the privileged admin route; custom user characters remain separate.
BUILT_INS=[
 {"id":"core-girlfriend","name":"Dilip's Girlfriend","kind":"built_in","protected":True},
 {"id":"core-best-friend","name":"Dilip's Best Friend","kind":"built_in","protected":True},
 {"id":"core-close-girlfriend","name":"Dilip's Close Girlfriend","kind":"built_in","protected":True},
 {"id":"npc-arjun","name":"Arjun","kind":"built_in","protected":True},
 {"id":"npc-kavya","name":"Kavya","kind":"built_in","protected":True},
 {"id":"npc-rohan","name":"Rohan","kind":"built_in","protected":True},
 {"id":"npc-meera","name":"Meera","kind":"built_in","protected":True},
 {"id":"npc-vikram","name":"Vikram","kind":"built_in","protected":True},
]
# Ephemeral in-process registry. Deploy with a persistent database before relying on
# server-side storage across restarts; clients may continue to store custom assets locally.
custom_characters:dict[str,dict[str,Any]]={}
admin_characters:dict[str,dict[str,Any]]={}
errors:list[dict[str,Any]]=[]
MOTIONS={"idle","walk","run","jump","dance","wave","talk","blink","shake","nod","turn","custom"}
EXPRESSIONS={"neutral","happy","laugh","sad","angry","surprised","worried","blink","talking"}
PARTS={"head","face","expression","neck","torso","pelvis","upper_arm_l","forearm_l","hand_l","upper_arm_r","forearm_r","hand_r","thigh_l","lower_leg_l","foot_l","thigh_r","lower_leg_r","foot_r"}

class CharacterIn(BaseModel):
 model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
 name:str=Field(min_length=1,max_length=80)
 asset_url:str|None=Field(default=None,max_length=2048)
 asset_data:str|None=Field(default=None,max_length=12_000_000)
 parts:list[dict[str,Any]]=Field(default_factory=list,max_length=100)
 metadata:dict[str,Any]=Field(default_factory=dict)
class MotionIn(BaseModel):
 model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
 motion:Literal["idle","walk","run","jump","dance","wave","talk","blink","shake","nod","turn","custom"]
 duration_ms:int=Field(default=1000,ge=100,le=120000)
 intensity:float=Field(default=1,ge=0,le=2)
 speed:float=Field(default=1,ge=.1,le=5)
 loop:bool=False
 expression:str|None=None
 part_transforms:dict[str,dict[str,float]]=Field(default_factory=dict)
 @field_validator("expression")
 @classmethod
 def valid_expression(cls,value):
  if value is not None and value not in EXPRESSIONS: raise ValueError("Unsupported facial expression")
  return value
 @field_validator("part_transforms")
 @classmethod
 def valid_part_transforms(cls,value):
  allowed={"x","y","rotation","scale_x","scale_y"}
  for part,transform in value.items():
   if part not in PARTS: raise ValueError(f"Unknown body part: {part}")
   if not transform or set(transform)-allowed: raise ValueError(f"Invalid transform fields for {part}")
   if any(not math.isfinite(number) for number in transform.values()): raise ValueError(f"Non-finite transform value for {part}")
  return value
class AgentCommand(BaseModel):
 model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
 action:Literal["list_characters","add_character","remove_character","animate_character","set_expression","transform_part","diagnose"]
 character_id:str|None=None
 character:CharacterIn|None=None
 motion:MotionIn|None=None
 expression:str|None=None
 part:str|None=None
 transform:dict[str,float]|None=None
class AdminCharacter(BaseModel):
 model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
 id:str|None=Field(default=None,max_length=100)
 name:str=Field(min_length=1,max_length=80)
 asset_url:str|None=Field(default=None,max_length=2048)
 asset_data:str|None=Field(default=None,max_length=12_000_000)
 parts:list[dict[str,Any]]=Field(default_factory=list,max_length=100)
 metadata:dict[str,Any]=Field(default_factory=dict)

MCP_AUTH_SENTINEL = object()

def require_agent(key:str|None):
 if key is MCP_AUTH_SENTINEL: return
 if not API_KEY or key!=API_KEY: raise HTTPException(401,detail={"code":"AGENT_AUTH_REQUIRED","message":"Set FRAME_STUDIO_AGENT_KEY on the service and send it as X-Agent-Key."})
def require_admin(key:str|None):
 if not ADMIN_KEY or key!=ADMIN_KEY: raise HTTPException(403,detail={"code":"ADMIN_AUTH_REQUIRED","message":"Only the privileged AI administrator can modify protected built-in characters."})
def find_character(cid:str):
 for c in BUILT_INS:
  if c["id"]==cid:return c
 if cid in admin_characters:return admin_characters[cid]
 if cid in custom_characters:return custom_characters[cid]
 raise HTTPException(404,detail={"code":"CHARACTER_NOT_FOUND","message":f"Character '{cid}' was not found."})
def character_list():
 return [*BUILT_INS,*admin_characters.values(),*custom_characters.values()]
def motion_plan(req:MotionIn):
 m=req.motion; a=req.intensity; s=req.speed
 # Relative normalized joint offsets; renderer/agent maps these to its own rig coordinates.
 poses={
 "idle":{"head":{"rotation":0},"torso":{"rotation":0},"hand_l":{"rotation":-3},"hand_r":{"rotation":3}},
 "walk":{"torso":{"y":-0.025*a},"upper_arm_l":{"rotation":-24*a},"upper_arm_r":{"rotation":24*a},"thigh_l":{"rotation":28*a},"thigh_r":{"rotation":-28*a},"lower_leg_l":{"rotation":12*a},"lower_leg_r":{"rotation":-12*a}},
 "run":{"torso":{"rotation":-7*a},"upper_arm_l":{"rotation":-48*a},"upper_arm_r":{"rotation":48*a},"thigh_l":{"rotation":48*a},"thigh_r":{"rotation":-48*a},"lower_leg_l":{"rotation":32*a},"lower_leg_r":{"rotation":-32*a}},
 "jump":{"torso":{"y":-0.18*a},"upper_arm_l":{"rotation":-65*a},"upper_arm_r":{"rotation":65*a},"thigh_l":{"rotation":-18*a},"thigh_r":{"rotation":18*a}},
 "dance":{"torso":{"rotation":8*a},"upper_arm_l":{"rotation":-70*a},"upper_arm_r":{"rotation":70*a},"hand_l":{"rotation":25*a},"hand_r":{"rotation":-25*a},"thigh_l":{"rotation":18*a},"thigh_r":{"rotation":-18*a}},
 "wave":{"upper_arm_r":{"rotation":-45*a},"forearm_r":{"rotation":-80*a},"hand_r":{"rotation":25*a},"head":{"rotation":5*a}},
 "talk":{"head":{"rotation":3*a},"hand_r":{"rotation":-18*a},"forearm_r":{"rotation":-22*a}},
 "blink":{"expression":{"preset":"blink"}},
 "shake":{"head":{"rotation":8*a},"torso":{"rotation":2*a}},
 "nod":{"head":{"rotation":-12*a}},
 "turn":{"head":{"rotation":25*a},"torso":{"rotation":12*a}},
 "custom":req.part_transforms
 }
 keys=poses[m]
 return {"motion":m,"duration_ms":req.duration_ms,"speed":s,"loop":req.loop,"intensity":a,"keyframes":[{"time_ms":0,"parts":{}},{"time_ms":req.duration_ms//2,"parts":keys},{"time_ms":req.duration_ms,"parts":{} }],"expression":req.expression,"notes":"Apply as rig keyframes. Preserve original artwork; do not flatten or redraw the source character."}

@app.middleware("http")
async def diagnostics(request:Request,call_next):
 request_id=str(uuid.uuid4())
 request.state.request_id=request_id
 try:
  length=request.headers.get("content-length")
  if length and int(length)>16*1024*1024:
   return JSONResponse(status_code=413,content={"error":{"code":"REQUEST_TOO_LARGE","message":"Request body exceeds the 16 MB limit.","request_id":request_id}})
  response=await call_next(request)
  if response.status_code>=400:
   errors.append({"time":time.time(),"path":request.url.path,"method":request.method,"status":response.status_code,"request_id":request_id})
   del errors[:-100]
  response.headers["X-Frame-Studio-API"]=APP_VERSION
  response.headers["X-Request-ID"]=request_id
  return response
 except Exception as exc:
  log.exception("Unhandled API error request_id=%s",request_id)
  errors.append({"time":time.time(),"path":request.url.path,"method":request.method,"status":500,"type":type(exc).__name__,"request_id":request_id})
  del errors[:-100]
  return JSONResponse(status_code=500,headers={"X-Frame-Studio-API":APP_VERSION,"X-Request-ID":request_id},content={"error":{"code":"INTERNAL_ERROR","message":"The AI control service encountered an unexpected error.","request_id":request_id,"suggestion":"Retry once. If it continues, share the request ID with support."}})
@app.get("/")
def root(): return {"service":"Frame Studio AI Control API","version":APP_VERSION,"docs":"/docs","health":"/health"}
@app.head("/")
def root_head(): return Response(status_code=200,headers={"X-Frame-Studio-API":APP_VERSION})
@app.get("/ready")
def ready(): return {"ready":True,"version":APP_VERSION}
@app.get("/health")
def health(): return {"status":"ok","version":APP_VERSION,"agent_auth_configured":bool(API_KEY),"admin_auth_configured":bool(ADMIN_KEY),"storage":"ephemeral-memory","features":["character-registry","protected-built-ins","agent-commands","rig-keyframes","expressions","diagnostics"]}
@app.get("/v1/capabilities")
def capabilities():
 return {"protocol":"frame-studio-agent-tools-v1","ui_mutations":False,"canvas_or_design_changed":False,"tools":[
 {"name":"list_characters","description":"List protected built-in, admin-managed and user-added characters."},
 {"name":"add_character","description":"Add a user character; requires X-Agent-Key."},
 {"name":"remove_character","description":"Remove only a user-added character; built-ins are protected."},
 {"name":"admin_add_builtin","description":"Privileged AI administrator adds a built-in character; requires X-Admin-Key."},
 {"name":"admin_remove_builtin","description":"Privileged AI administrator removes an admin-managed or protected built-in character; requires X-Admin-Key."},
 {"name":"animate_character","description":"Generate editable character-rig keyframes for walking, running, jumping, dancing, waving, talking, blinking, shaking, nodding and turning."},
 {"name":"set_expression","description":"Set a facial expression preset."},
 {"name":"transform_part","description":"Move, rotate or scale a named body part."},
 {"name":"diagnose","description":"Return recent API errors and actionable diagnostics."}],
 "motions":sorted(MOTIONS),"expressions":sorted(EXPRESSIONS),"body_parts":sorted(PARTS)}
@app.get("/v1/characters")
def list_characters(x_agent_key:str|None=Header(default=None,alias="X-Agent-Key")):
 require_agent(x_agent_key)
 return {"characters":character_list(),"count":len(character_list())}
@app.post("/v1/characters",status_code=201)
def add_character(body:CharacterIn,x_agent_key:str|None=Header(default=None,alias="X-Agent-Key")):
 require_agent(x_agent_key)
 cid="user-"+uuid.uuid4().hex[:12]
 c={"id":cid,"name":body.name,"kind":"user","protected":False,"asset_url":body.asset_url,"asset_data":body.asset_data,"parts":body.parts,"metadata":body.metadata}
 custom_characters[cid]=c
 return {"character":c,"message":"User character added."}
@app.delete("/v1/characters/{cid}")
def remove_character(cid:str,x_agent_key:str|None=Header(default=None,alias="X-Agent-Key")):
 require_agent(x_agent_key); c=find_character(cid)
 if c.get("kind")!="user": raise HTTPException(403,detail={"code":"PROTECTED_CHARACTER","message":"This character is protected. Only the privileged AI administrator may modify built-in characters."})
 del custom_characters[cid]
 return {"removed":cid}
@app.post("/v1/admin/characters",status_code=201)
def admin_add(body:AdminCharacter,x_admin_key:str|None=Header(default=None,alias="X-Admin-Key")):
 require_admin(x_admin_key); cid=request_id or "ai-core-"+uuid.uuid4().hex[:10]
 if any(c["id"]==cid for c in character_list()): raise HTTPException(409,detail={"code":"CHARACTER_ID_EXISTS","message":"That character ID already exists."})
 c={"id":cid,"name":body.name,"kind":"built_in","protected":True,"asset_url":body.asset_url,"asset_data":body.asset_data,"parts":body.parts,"metadata":body.metadata}
 admin_characters[cid]=c
 return {"character":c}
@app.delete("/v1/admin/characters/{cid}")
def admin_remove(cid:str,x_admin_key:str|None=Header(default=None,alias="X-Admin-Key")):
 require_admin(x_admin_key)
 if cid in admin_characters: del admin_characters[cid];return {"removed":cid}
 if any(c["id"]==cid for c in BUILT_INS): BUILT_INS[:]=[c for c in BUILT_INS if c["id"]!=cid];return {"removed":cid}
 raise HTTPException(404,detail={"code":"CHARACTER_NOT_FOUND","message":"No built-in character exists with that ID."})
@app.post("/v1/characters/{cid}/animate")
def animate(cid:str,body:MotionIn,x_agent_key:str|None=Header(default=None,alias="X-Agent-Key")):
 require_agent(x_agent_key)
 c=find_character(cid);plan=motion_plan(body)
 return {"character_id":cid,"character_name":c["name"],"plan":plan}
@app.post("/v1/characters/{cid}/expression")
def expression(cid:str,body:dict[str,Any],x_agent_key:str|None=Header(default=None,alias="X-Agent-Key")):
 require_agent(x_agent_key)
 c=find_character(cid);value=body.get("expression")
 if value not in EXPRESSIONS: raise HTTPException(422,detail={"code":"INVALID_EXPRESSION","message":"Unsupported expression.","allowed":sorted(EXPRESSIONS)})
 return {"character_id":cid,"expression":value,"target_part":"face","preserve_character_identity":True}
@app.post("/v1/characters/{cid}/parts/{part}/transform")
def transform_part(cid:str,part:str,body:dict[str,Any],x_agent_key:str|None=Header(default=None,alias="X-Agent-Key")):
 require_agent(x_agent_key)
 find_character(cid)
 if part not in PARTS: raise HTTPException(422,detail={"code":"INVALID_BODY_PART","message":"Unknown body part.","allowed":sorted(PARTS)})
 allowed={"x","y","rotation","scale_x","scale_y"}
 if not body or set(body)-allowed: raise HTTPException(422,detail={"code":"INVALID_TRANSFORM","message":"Use only x, y, rotation, scale_x and scale_y numeric values."})
 if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in body.values()): raise HTTPException(422,detail={"code":"INVALID_TRANSFORM","message":"All transform values must be finite numbers."})
 return {"character_id":cid,"part":part,"transform":body,"editable":True}
@app.post("/v1/agent/execute")
def execute(cmd:AgentCommand,x_agent_key:str|None=Header(default=None,alias="X-Agent-Key")):
 require_agent(x_agent_key)
 if cmd.action=="list_characters": return {"characters":character_list()}
 if cmd.action=="add_character":
  if not cmd.character: raise HTTPException(422,detail={"code":"MISSING_CHARACTER","message":"Provide character details."})
  return add_character(cmd.character,x_agent_key)
 if cmd.action=="remove_character":
  if not cmd.character_id: raise HTTPException(422,detail={"code":"MISSING_CHARACTER_ID","message":"Provide character_id."})
  return remove_character(cmd.character_id,x_agent_key)
 if cmd.action=="animate_character":
  if not cmd.character_id or not cmd.motion: raise HTTPException(422,detail={"code":"MISSING_ANIMATION_DATA","message":"Provide character_id and motion."})
  return animate(cmd.character_id,cmd.motion,x_agent_key)
 if cmd.action=="set_expression":
  if not cmd.character_id: raise HTTPException(422,detail={"code":"MISSING_CHARACTER_ID","message":"Provide character_id."})
  return expression(cmd.character_id,{"expression":cmd.expression},x_agent_key)
 if cmd.action=="transform_part":
  if not cmd.character_id or not cmd.part or not cmd.transform: raise HTTPException(422,detail={"code":"MISSING_TRANSFORM_DATA","message":"Provide character_id, part and transform."})
  return transform_part(cmd.character_id,cmd.part,cmd.transform,x_agent_key)
 if cmd.action=="diagnose": return {"recent_errors":errors[-30:],"count":len(errors)}
 raise HTTPException(400,detail={"code":"UNKNOWN_ACTION","message":"Unsupported agent action."})
@app.get("/v1/diagnostics")
def diagnostics_report(x_agent_key:str|None=Header(default=None,alias="X-Agent-Key")):
 require_agent(x_agent_key)
 return {"recent_errors":errors[-30:],"count":len(errors),"checks":{"agent_key_configured":bool(API_KEY),"admin_key_configured":bool(ADMIN_KEY),"storage":"ephemeral-memory"}}
@app.exception_handler(HTTPException)
async def http_error_handler(request:Request,exc:HTTPException):
 detail=exc.detail if isinstance(exc.detail,dict) else {"message":str(exc.detail)}
 return JSONResponse(status_code=exc.status_code,headers={"X-Request-ID":getattr(request.state,"request_id","")},content={"error":{"code":detail.get("code","REQUEST_ERROR"),**detail,"path":request.url.path,"request_id":getattr(request.state,"request_id",None)}})


# Model Context Protocol (MCP) adapter.
# The MCP endpoint exposes only the same least-privilege agent operations as the REST API.
# Privileged admin-key operations are deliberately not exposed to general AI clients.
class MCPEnvelope(BaseModel):
 model_config=ConfigDict(extra="allow")
 jsonrpc:Literal["2.0"]
 id:str|int|None=None
 method:str
 params:dict[str,Any]=Field(default_factory=dict)


MCP_TOOLS=[
 {"name":"frame_studio_list_characters","description":"List built-in and user characters in Frame Studio.","inputSchema":{"type":"object","properties":{},"additionalProperties":False}},
 {"name":"frame_studio_add_character","description":"Add a user character to Frame Studio. Supply a name and optional asset URL/data and rig parts.","inputSchema":{"type":"object","properties":{"name":{"type":"string","minLength":1,"maxLength":80},"asset_url":{"type":"string"},"asset_data":{"type":"string"},"parts":{"type":"array","items":{"type":"object"}},"metadata":{"type":"object"}},"required":["name"],"additionalProperties":False}},
 {"name":"frame_studio_remove_character","description":"Remove a user-added character. Protected built-in characters cannot be removed by this tool.","inputSchema":{"type":"object","properties":{"character_id":{"type":"string"}},"required":["character_id"],"additionalProperties":False}},
 {"name":"frame_studio_animate_character","description":"Create editable rig keyframes for idle, walk, run, jump, dance, wave, talk, blink, shake, nod, turn or custom motion.","inputSchema":{"type":"object","properties":{"character_id":{"type":"string"},"motion":{"type":"string","enum":sorted(MOTIONS)},"duration_ms":{"type":"integer","minimum":100,"maximum":120000},"intensity":{"type":"number","minimum":0,"maximum":2},"speed":{"type":"number","minimum":0.1,"maximum":5},"loop":{"type":"boolean"},"expression":{"type":"string","enum":sorted(EXPRESSIONS)}},"required":["character_id","motion"],"additionalProperties":False}},
 {"name":"frame_studio_set_expression","description":"Set a character facial expression preset.","inputSchema":{"type":"object","properties":{"character_id":{"type":"string"},"expression":{"type":"string","enum":sorted(EXPRESSIONS)}},"required":["character_id","expression"],"additionalProperties":False}},
 {"name":"frame_studio_transform_part","description":"Return a validated transform for a named rig body part.","inputSchema":{"type":"object","properties":{"character_id":{"type":"string"},"part":{"type":"string","enum":sorted(PARTS)},"transform":{"type":"object","properties":{"x":{"type":"number"},"y":{"type":"number"},"rotation":{"type":"number"},"scale_x":{"type":"number"},"scale_y":{"type":"number"}},"minProperties":1,"additionalProperties":False}},"required":["character_id","part","transform"],"additionalProperties":False}},
 {"name":"frame_studio_diagnostics","description":"Read recent API errors and service configuration checks.","inputSchema":{"type":"object","properties":{},"additionalProperties":False}}
]

MCP_TOOLS.extend([
 {"name":"frame_studio_pair_editor","description":"Pair the browser editor using its six-digit code. The browser keeps its session token private.","inputSchema":{"type":"object","properties":{"pairing_code":{"type":"string","pattern":"^[0-9]{6}$"}},"required":["pairing_code"],"additionalProperties":False}},
 {"name":"frame_studio_editor_command","description":"Send a live operation to the paired browser editor. Allowed actions: status, add_frame, duplicate_frame, set_background, set_project_name, set_fps, set_transition, set_hold, add_text, draw_stroke, insert_image, export_video, export_project.","inputSchema":{"type":"object","properties":{"pairing_code":{"type":"string","pattern":"^[0-9]{6}$"},"action":{"type":"string","enum":["status","add_frame","duplicate_frame","set_background","set_project_name","set_fps","set_transition","set_hold","add_text","draw_stroke","insert_image","export_video","export_project"]},"payload":{"type":"object"}},"required":["pairing_code","action"],"additionalProperties":False}},
 {"name":"frame_studio_editor_results","description":"Read recent execution results reported by the paired browser editor.","inputSchema":{"type":"object","properties":{"pairing_code":{"type":"string","pattern":"^[0-9]{6}$"}},"required":["pairing_code"],"additionalProperties":False}}
])
for _mcp_tool in MCP_TOOLS:
 _mcp_tool["securitySchemes"]=[{"type":"oauth2","scopes":["frame_studio"]}]

EDITOR_SESSIONS:dict[str,dict[str,Any]]={}

@app.post("/mcp")
async def mcp_endpoint(body:dict[str,Any], authorization:str|None=Header(default=None,alias="Authorization")):
 require_mcp_oauth(authorization)
 # Parse JSON-RPC manually so optional notification IDs/null params and newer
 # MCP clients do not get rejected by FastAPI/Pydantic with an opaque 422.
 request_id=body.get("id")
 method=body.get("method")
 params=body.get("params") or {}
 if body.get("jsonrpc")!="2.0" or not isinstance(method,str) or not isinstance(params,dict):
  return JSONResponse(status_code=400,content={"jsonrpc":"2.0","id":request_id,"error":{"code":-32600,"message":"Invalid JSON-RPC request"}})
 x_agent_key=MCP_AUTH_SENTINEL
 if method=="initialize":
  version=params.get("protocolVersion","2025-03-26")
  supported={"2025-11-25","2025-06-18","2025-03-26","2024-11-05"}
  if version not in supported:
   return JSONResponse(status_code=400,content={"jsonrpc":"2.0","id":request_id,"error":{"code":-32602,"message":"Unsupported MCP protocol version"}})
  return {"jsonrpc":"2.0","id":request_id,"result":{"protocolVersion":version,"capabilities":{"tools":{"listChanged":False}},"serverInfo":{"name":"Dilip Frame Studio AI Tools","version":APP_VERSION}}}
 if method=="notifications/initialized": return Response(status_code=202)
 if method=="ping": return {"jsonrpc":"2.0","id":request_id,"result":{}}
 if method=="tools/list":
  return {"jsonrpc":"2.0","id":request_id,"result":{"tools":MCP_TOOLS}}
 if method=="tools/call":
  name=params.get("name")
  args=params.get("arguments") or {}
  try:
   if name=="frame_studio_pair_editor":
    code=args.get("pairing_code","")
    session=EDITOR_SESSIONS.get(code)
    if not session or session["expires"]<time.time():
     return {"jsonrpc":"2.0","id":request_id,"error":{"code":-32602,"message":"Pairing code is invalid or expired"}}
    session["paired"]=True
    result={"paired":True,"message":"Editor paired. The browser receives its own private session token."}
   elif name=="frame_studio_editor_command":
    code=args.get("pairing_code",""); session=EDITOR_SESSIONS.get(code)
    if not session or not session.get("paired") or session["expires"]<time.time():
     return {"jsonrpc":"2.0","id":request_id,"error":{"code":-32602,"message":"Pair the browser editor first; pairing code may have expired."}}
    action=args.get("action"); payload=args.get("payload") or {}
    command_id=str(uuid.uuid4())
    session["commands"].append({"id":command_id,"action":action,"payload":payload,"created":time.time()})
    if len(session["commands"])>100: session["commands"]=session["commands"][-100:]
    result={"queued":True,"command_id":command_id,"action":action}
   elif name=="frame_studio_editor_results":
    session=EDITOR_SESSIONS.get(args.get("pairing_code",""))
    if not session or not session.get("paired") or session["expires"]<time.time():
     return {"jsonrpc":"2.0","id":request_id,"error":{"code":-32602,"message":"Pair the browser editor first."}}
    result={"results":session["results"][-30:]}
   elif name=="frame_studio_list_characters":
    result=list_characters(x_agent_key)
   elif name=="frame_studio_add_character":
    result=add_character(CharacterIn.model_validate(args),x_agent_key)
   elif name=="frame_studio_remove_character":
    result=remove_character(args.get("character_id",""),x_agent_key)
   elif name=="frame_studio_animate_character":
    cid=args.get("character_id","")
    motion=MotionIn.model_validate({k:v for k,v in args.items() if k!="character_id"})
    result=animate(cid,motion,x_agent_key)
   elif name=="frame_studio_set_expression":
    result=expression(args.get("character_id",""),{"expression":args.get("expression")},x_agent_key)
   elif name=="frame_studio_transform_part":
    result=transform_part(args.get("character_id",""),args.get("part",""),args.get("transform") or {},x_agent_key)
   elif name=="frame_studio_diagnostics":
    result=diagnostics_report(x_agent_key)
   else:
    return {"jsonrpc":"2.0","id":request_id,"error":{"code":-32602,"message":"Unknown Frame Studio tool"}}
   import json
   return {"jsonrpc":"2.0","id":request_id,"result":{"content":[{"type":"text","text":json.dumps(result,ensure_ascii=False,default=str)}],"structuredContent":result,"isError":False}}
  except HTTPException as exc:
   detail=exc.detail if isinstance(exc.detail,dict) else {"message":str(exc.detail)}
   return {"jsonrpc":"2.0","id":request_id,"result":{"content":[{"type":"text","text":detail.get("message","Tool call failed")}],"structuredContent":{"status":exc.status_code,"error":detail},"isError":True}}
  except Exception as exc:
   log.exception("MCP tool call failed")
   return {"jsonrpc":"2.0","id":request_id,"result":{"content":[{"type":"text","text":"Invalid tool arguments"}],"isError":True}}
 return {"jsonrpc":"2.0","id":request_id,"error":{"code":-32601,"message":"Method not found"}}


@app.post("/v1/editor/pairing")
def create_editor_pairing():
 import secrets
 code=f"{secrets.randbelow(1000000):06d}"
 for old_code in list(EDITOR_SESSIONS):
  if EDITOR_SESSIONS[old_code]["expires"]<time.time(): EDITOR_SESSIONS.pop(old_code,None)
 EDITOR_SESSIONS[code]={"token":secrets.token_urlsafe(32),"paired":False,"expires":time.time()+300,"commands":[],"results":[]}
 return {"pairing_code":code,"expires_in":300}

@app.get("/v1/editor/pairing/{code}")
def poll_editor_pairing(code:str):
 session=EDITOR_SESSIONS.get(code)
 if not session or session["expires"]<time.time(): raise HTTPException(404,detail={"code":"PAIRING_EXPIRED","message":"Pairing code expired."})
 if not session["paired"]: return {"paired":False}
 return {"paired":True,"session_token":session["token"]}

def editor_session(token:str|None):
 if not token: raise HTTPException(401,detail={"code":"EDITOR_SESSION_REQUIRED","message":"A paired editor session token is required."})
 for session in EDITOR_SESSIONS.values():
  if session["token"]==token and session["paired"] and session["expires"]>=time.time(): return session
 raise HTTPException(401,detail={"code":"EDITOR_SESSION_INVALID","message":"Editor session expired or invalid."})

@app.get("/v1/editor/commands")
def poll_editor_commands(x_editor_session:str|None=Header(default=None,alias="X-Editor-Session")):
 session=editor_session(x_editor_session)
 commands=session["commands"];session["commands"]=[]
 return {"commands":commands}

@app.post("/v1/editor/results")
def report_editor_results(result:dict[str,Any],x_editor_session:str|None=Header(default=None,alias="X-Editor-Session")):
 session=editor_session(x_editor_session)
 session["results"].append({"result":result,"time":time.time()})
 session["results"]=session["results"][-100:]
 return {"accepted":True}
