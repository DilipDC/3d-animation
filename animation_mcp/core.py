import json,os,uuid,hashlib,subprocess,base64,io
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
R={"9:16":(720,1280),"16:9":(1280,720),"1:1":(900,900)}
def root():
 p=Path(os.getenv("DATA_DIR","./data")); p.mkdir(parents=True,exist_ok=True); return p
def ident(prefix): return prefix+"_"+uuid.uuid4().hex[:12]
def folder(pid):
 p=root()/pid
 if not p.resolve().is_relative_to(root().resolve()): raise ValueError("Invalid project id")
 (p/"assets").mkdir(parents=True,exist_ok=True); (p/"renders").mkdir(exist_ok=True); return p
def save(p):
 f=folder(p["id"])/"project.json"; q=f.with_suffix(".tmp"); q.write_text(json.dumps(p,indent=2)); q.replace(f)
def load(pid):
 f=folder(pid)/"project.json"
 if not f.exists(): raise ValueError("Project not found")
 return json.loads(f.read_text())
def ease(v,e):
 v=max(0,min(1,v))
 return {"ease_in":v*v,"ease_out":1-(1-v)**2,"ease_in_out":3*v*v-2*v**3}.get(e,v)
def state(keys,t,defaults):
 if not keys:return defaults.copy()
 keys=sorted(keys,key=lambda x:x["t"])
 if t<=keys[0]["t"]:return {**defaults,**keys[0]}
 if t>=keys[-1]["t"]:return {**defaults,**keys[-1]}
 for a,b in zip(keys,keys[1:]):
  if a["t"]<=t<=b["t"]:
   u=ease((t-a["t"])/max(.0001,b["t"]-a["t"]),b.get("easing","linear")); out={**defaults,**a}
   for k in ("x","y","scale","rotation","opacity","zoom","shake"):
    if k in a or k in b:out[k]=float(a.get(k,defaults.get(k,0)))+(float(b.get(k,a.get(k,defaults.get(k,0))))-float(a.get(k,defaults.get(k,0))))*u
   return out
 return defaults.copy()
def frame(p,t):
 w,h=R[p["aspect_ratio"]]; f=folder(p["id"]); canvas=Image.new("RGBA",(w,h),p.get("background_color","#202331"))
 scene=next((s for s in p["scenes"] if s["start"]<=t<s["start"]+s["duration"]),p["scenes"][-1]); local=max(0,min(1,(t-scene["start"])/scene["duration"])); assets=f/"assets"
 def img(aid):
  a=next((x for x in p["assets"] if x["id"]==aid),None)
  return Image.open(assets/a["file"]).convert("RGBA") if a else None
 bg=img(scene.get("background_asset"))
 if bg: canvas.alpha_composite(bg.resize((w,h),Image.Resampling.LANCZOS))
 for layer in sorted(scene["background_layers"],key=lambda x:x["z"]):
  im=img(layer["asset_id"])
  if im: canvas.alpha_composite(im,(layer["x"],layer["y"]))
 for item in sorted(scene["characters"],key=lambda x:x["z"]):
  ch=next((c for c in p["characters"] if c["id"]==item["character_id"]),None)
  if not ch:continue
  st=state(item["keyframes"],local,{"x":item["x"],"y":item["y"],"scale":item["scale"],"rotation":0,"opacity":1})
  aid=item.get("variant") or ch["base_asset"]
  for k in item["keyframes"]:
   if k["t"]<=local and k.get("variant"):aid=ch["variants"].get(k["variant"],aid)
  im=img(aid)
  if im is None:continue
  sc=max(.05,min(4,st["scale"]*ch["scale"])); im.thumbnail((int(w*.72*sc),int(h*.72*sc)),Image.Resampling.LANCZOS)
  if item["flip"]:im=im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
  if st.get("rotation"):im=im.rotate(-st["rotation"],expand=True,resample=Image.Resampling.BICUBIC)
  if st.get("preset")=="squash":im=im.resize((int(im.width*1.16),int(im.height*.86)))
  if st.get("preset")=="stretch":im=im.resize((int(im.width*.88),int(im.height*1.14)))
  im.putalpha(im.getchannel("A").point(lambda a:int(a*max(0,min(1,st["opacity"])))))
  canvas.alpha_composite(im,(int(st["x"]*w-im.width*ch["anchor_x"]),int(st["y"]*h-im.height*ch["anchor_y"])))
 for prop in scene["props"]:
  im=img(prop["asset_id"])
  if im:
   im.thumbnail((int(w*.45*prop["scale"]),int(h*.45*prop["scale"])),Image.Resampling.LANCZOS); canvas.alpha_composite(im,(int(prop["x"]*w-im.width/2),int(prop["y"]*h-im.height/2)))
 cam=state(scene["camera"],local,{"x":0,"y":0,"zoom":1,"shake":0}); z=max(.6,min(2,cam["zoom"]))
 if z!=1 or cam["x"] or cam["y"]:
  nw,nh=int(w*z),int(h*z); im=canvas.resize((nw,nh),Image.Resampling.LANCZOS); out=Image.new("RGBA",(w,h),p.get("background_color","#202331")); out.alpha_composite(im,(int((w-nw)/2-cam["x"]),int((h-nh)/2-cam["y"]))); canvas=out
 draw=ImageDraw.Draw(canvas)
 for c in scene["captions"]:
  if c["start"]<=t<=c["end"]:
   try:font=ImageFont.truetype("DejaVuSans-Bold.ttf",max(18,int(h*.044)))
   except:font=ImageFont.load_default()
   box=draw.textbbox((0,0),c["text"],font=font); tw=box[2]-box[0]; th=box[3]-box[1]; x=int(c["x"]*w-tw/2); y=int(c["y"]*h-th/2); draw.rounded_rectangle((x-16,y-8,x+tw+16,y+th+8),radius=12,fill=(0,0,0,190)); draw.text((x,y),c["text"],font=font,fill="white")
 # fade-in/fade-out for scene transitions
 tr=scene.get("transition",{})
 if tr.get("type")=="fade" and tr.get("duration",0)>0:
  d=tr["duration"]; alpha=0
  if local<d/scene["duration"]:alpha=int(255*(1-local*scene["duration"]/d))
  elif local>1-d/scene["duration"]:alpha=int(255*(local-(1-d/scene["duration"]))*scene["duration"]/d)
  if alpha: ImageDraw.Draw(canvas).rectangle((0,0,w,h),fill=(0,0,0,alpha))
 return canvas.convert("RGB")
def render(p,quality):
 fps=p["fps"]; dur=p["duration"]
 if dur>float(os.getenv("MAX_RENDER_SECONDS","45")):raise ValueError("Render duration limit exceeded")
 w,h=R[p["aspect_ratio"]]
 if quality=="preview":w=min(w,540);h=int(w*R[p["aspect_ratio"]][1]/R[p["aspect_ratio"]][0]);fps=min(fps,15)
 sig=hashlib.sha256(json.dumps([p,quality],sort_keys=True).encode()).hexdigest()[:20]; out=folder(p["id"])/"renders"/(p["id"]+"-"+sig+".mp4")
 if out.exists():return {"path":str(out),"cached":True,"width":w,"height":h,"fps":fps,"duration":dur}
 cmd=["ffmpeg","-y","-loglevel","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{w}x{h}","-r",str(fps),"-i","-"]
 audio=p.get("audio")
 if audio:cmd+=["-i",str(folder(p["id"])/"assets"/audio)]
 cmd+=["-map","0:v:0"]
 if audio:cmd+=["-map","1:a:0","-c:a","aac","-b:a","160k"]
 else:cmd+=["-an"]
 cmd+=["-c:v","libx264","-preset","ultrafast" if quality=="preview" else "veryfast","-crf","24" if quality=="preview" else "19","-pix_fmt","yuv420p","-movflags","+faststart"]
 tmp=Path(str(out)+".tmp.mp4"); proc=subprocess.Popen(cmd+[str(tmp)],stdin=subprocess.PIPE,stderr=subprocess.PIPE)
 try:
  for i in range(int(dur*fps)):proc.stdin.write(frame(p,i/fps).resize((w,h)).tobytes())
  proc.stdin.close(); err=proc.stderr.read(); code=proc.wait()
  if code:raise RuntimeError(err.decode(errors="replace")[-1500:])
  tmp.replace(out)
 except Exception:
  proc.kill();tmp.unlink(missing_ok=True);raise
 return {"path":str(out),"cached":False,"width":w,"height":h,"fps":fps,"duration":dur}
