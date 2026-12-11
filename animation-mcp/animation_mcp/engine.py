from __future__ import annotations
import hashlib, json, math, os, shutil, subprocess
from pathlib import Path
from typing import Any
from PIL import Image, ImageDraw, ImageEnhance, ImageFont

WIDTHS = {"9:16": (720, 1280), "1:1": (960, 960), "16:9": (1280, 720)}
MAX_DURATION = 90
MAX_FPS = 30

def root() -> Path:
    p = Path(os.getenv("ANIMATION_MCP_DATA_DIR", "/tmp/animation-mcp")).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p

def load_project(project_id: str) -> dict:
    path = root() / "projects" / f"{project_id}.json"
    if not path.exists(): raise ValueError(f"Project not found: {project_id}")
    return json.loads(path.read_text())

def save_project(project: dict) -> Path:
    folder = root() / "projects"; folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{project['id']}.json"
    tmp = path.with_suffix(".tmp"); tmp.write_text(json.dumps(project, indent=2)); tmp.replace(path)
    return path

def validate_project(p: dict) -> dict:
    ratio = p.get("aspect_ratio", "9:16")
    if ratio not in WIDTHS: raise ValueError("aspect_ratio must be 9:16, 1:1 or 16:9")
    fps = int(p.get("fps", 24)); duration = float(p.get("duration", 10))
    if not 1 <= fps <= MAX_FPS: raise ValueError("fps must be between 1 and 30")
    if not 0.5 <= duration <= MAX_DURATION: raise ValueError("duration must be between 0.5 and 90 seconds")
    scenes = p.get("scenes", [])
    if not isinstance(scenes, list) or not scenes: raise ValueError("At least one scene is required")
    for i, s in enumerate(scenes):
        if float(s.get("start", 0)) < 0 or float(s.get("duration", 1)) <= 0: raise ValueError(f"Invalid timing in scene {i}")
        if float(s.get("start", 0)) + float(s.get("duration", 1)) > duration + 0.001: raise ValueError(f"Scene {i} exceeds project duration")
    p.update(aspect_ratio=ratio, fps=fps, duration=duration)
    return p

def _font(size: int):
    for candidate in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"]:
        if Path(candidate).exists(): return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()

def _ease(v: float, kind: str) -> float:
    v=max(0,min(1,v))
    if kind=="ease_in": return v*v
    if kind=="ease_out": return 1-(1-v)*(1-v)
    if kind=="ease_in_out": return v*v*(3-2*v)
    return v

def _image_asset(asset: dict, assets: Path, size: tuple[int,int]) -> Image.Image | None:
    file=asset.get("file")
    if not file: return None
    path=(assets/file).resolve()
    if assets.resolve() not in path.parents: raise ValueError("Invalid asset path")
    if not path.exists(): return None
    im=Image.open(path).convert("RGBA")
    im.thumbnail(size, Image.Resampling.LANCZOS)
    return im

def _draw_frame(project: dict, t: float, assets: Path) -> Image.Image:
    w,h=WIDTHS[project["aspect_ratio"]]
    frame=Image.new("RGB",(w,h),project.get("background","#182334"))
    draw=ImageDraw.Draw(frame)
    active=next((s for s in reversed(project["scenes"]) if s["start"] <= t < s["start"]+s["duration"]),project["scenes"][-1])
    local=max(0,min(1,(t-active["start"])/active["duration"]))
    cam=dict(active.get("camera",{}))
    camera_keys=sorted(cam.get("keyframes",[]),key=lambda key:float(key.get("t",0)))
    if camera_keys:
        left=camera_keys[0]; right=camera_keys[-1]
        for candidate in camera_keys:
            if float(candidate.get("t",0))<=local: left=candidate
            if float(candidate.get("t",0))>=local:
                right=candidate
                break
        span=max(.0001,float(right.get("t",0))-float(left.get("t",0)))
        u=_ease((local-float(left.get("t",0)))/span,right.get("easing","linear"))
        for field,default in (("x",0.0),("y",0.0),("zoom",1.0),("shake",0.0)):
            a=float(left.get(field,cam.get(field,default))); b=float(right.get(field,a))
            cam[field]=a+(b-a)*u
    zoom=max(.6,min(2.0,float(cam.get("zoom",1.0))))
    shake=max(0.0,min(60.0,float(cam.get("shake",0))))
    dx=math.sin(t*45)*shake; dy=math.cos(t*39)*shake
    cx=w/2+float(cam.get("x",0)); cy=h/2+float(cam.get("y",0))
    # Scene backdrop and optional image layer.
    bg=active.get("background_asset")
    if bg:
        art=next((a for a in project.get("assets",[]) if a["id"]==bg),None)
        if art:
            im=_image_asset(art,assets,(w,h))
            if im: frame.paste(im,(0,0),im)
    draw=ImageDraw.Draw(frame)
    caption=active.get("caption") or active.get("dialogue","")
    if caption:
        f=_font(max(20,int(w*.042)))
        maxw=int(w*.84)
        words=caption.split(); lines=[]; line=""
        for word in words:
            candidate=(line+" "+word).strip()
            if draw.textbbox((0,0),candidate,font=f)[2] > maxw and line:
                lines.append(line); line=word
            else: line=candidate
        if line: lines.append(line)
        y=int(h*.78)
        boxh=len(lines)*int(w*.05)+30
        draw.rounded_rectangle((w*.06,y-12,w*.94,y+boxh),radius=18,fill=(0,0,0))
        for i,line in enumerate(lines): draw.text((w*.08,y+i*int(w*.05)),line,font=f,fill="white")
    for actor in active.get("characters",[]):
        motion=actor.get("motion",{})
        aid=actor.get("asset_id")
        x=float(actor.get("x",.5)); y=float(actor.get("y",.72))
        scale=float(actor.get("scale",1)); rotation=0.0; bounce=0.0
        keyframes=sorted(motion.get("keyframes",[]),key=lambda key:float(key.get("t",0)))
        if keyframes:
            left=keyframes[0]; right=keyframes[-1]
            for candidate in keyframes:
                if float(candidate.get("t",0)) <= local: left=candidate
                if float(candidate.get("t",0)) >= local:
                    right=candidate
                    break
            span=max(.0001,float(right.get("t",0))-float(left.get("t",0)))
            u=_ease((local-float(left.get("t",0)))/span,right.get("easing","linear"))
            for field,default in (("x",x),("y",y),("scale",scale),("rotation",0.0)):
                a=float(left.get(field,default)); b=float(right.get(field,a))
                value=a+(b-a)*u
                if field=="x": x=value
                elif field=="y": y=value
                elif field=="scale": scale=value
                elif field=="rotation": rotation=value
            if left.get("asset_id"): aid=left["asset_id"]
        else:
            start=motion.get("start",0); end=motion.get("end",1)
            u=_ease((local-start)/max(.001,end-start),motion.get("easing","ease_out"))
            x += float(motion.get("move_x",0))*u
            y += float(motion.get("move_y",0))*u
            bounce=math.sin(u*math.pi*2)*float(motion.get("bounce",0))
            scale=max(.1,scale*(1+math.sin(u*math.pi)*float(motion.get("squash",0))))
        asset=next((a for a in project.get("assets",[]) if a["id"]==aid),None)
        if not asset: continue
        im=_image_asset(asset,assets,(int(w*.48),int(h*.65)))
        if not im: continue
        scale=max(.1,min(3.0,scale))
        im=im.resize((max(1,int(im.width*scale*zoom)),max(1,int(im.height*scale*zoom))),Image.Resampling.LANCZOS)
        if rotation: im=im.rotate(-rotation,resample=Image.Resampling.BICUBIC,expand=True)
        px=int(cx+(x*w-cx)*zoom+dx-im.width/2); py=int(cy+(y*h-cy)*zoom+dy-im.height+bounce*h)
        frame.paste(im,(px,py),im)
    # Foreground image props are drawn above character layers.
    for prop in active.get("image_props",[]):
        asset=next((a for a in project.get("assets",[]) if a["id"]==prop.get("asset_id")),None)
        if not asset: continue
        im=_image_asset(asset,assets,(int(w*.28),int(h*.28)))
        if not im: continue
        scale=max(.1,min(3.0,float(prop.get("scale",1))))
        im=im.resize((max(1,int(im.width*scale)),max(1,int(im.height*scale))),Image.Resampling.LANCZOS)
        rotation=float(prop.get("rotation",0))
        if rotation: im=im.rotate(-rotation,resample=Image.Resampling.BICUBIC,expand=True)
        px=int(float(prop.get("x",.5))*w-im.width/2)
        py=int(float(prop.get("y",.5))*h-im.height/2)
        frame.paste(im,(px,py),im)
    # Text props and hand-drawn speech balloons are drawn on top.
    for prop in active.get("props",[]):
        x=int(float(prop.get("x",.5))*w); y=int(float(prop.get("y",.5))*h)
        text=prop.get("text","")
        f=_font(max(18,int(w*.03)))
        if text:
            box=draw.textbbox((x,y),text,font=f)
            draw.rounded_rectangle((box[0]-14,box[1]-12,box[2]+14,box[3]+12),radius=18,fill=prop.get("color","#fff2b3"),outline="#141820",width=3)
            draw.text((x,y),text,font=f,fill="#141820")
    transition=active.get("transition","cut")
    if transition=="fade":
        td=max(.05,min(float(active.get("transition_duration",.35)),active["duration"]/2))
        fade_in=max(0.0,min(1.0,local/td))
        fade_out=max(0.0,min(1.0,(active["duration"]-local)/td))
        frame=ImageEnhance.Brightness(frame).enhance(min(fade_in,fade_out))
    return frame

def render(project_id: str, quality: str="preview") -> dict:
    p=validate_project(load_project(project_id))
    if quality not in ("preview","final"): raise ValueError("quality must be preview or final")
    ffmpeg=shutil.which("ffmpeg")
    if not ffmpeg: raise RuntimeError("ffmpeg executable not found")
    fingerprint=hashlib.sha256(json.dumps(p,sort_keys=True).encode())
    assets_dir=root()/"assets"/project_id
    # Include uploaded image/audio bytes, not merely their filenames, in the cache key.
    for path in sorted(assets_dir.glob("*")):
        if path.is_file():
            fingerprint.update(path.name.encode())
            with path.open("rb") as source:
                for chunk in iter(lambda: source.read(1024 * 1024), b""):
                    fingerprint.update(chunk)
    digest=fingerprint.hexdigest()[:20]
    outdir=root()/"renders"; outdir.mkdir(exist_ok=True)
    output=outdir/f"{project_id}-{quality}-{digest}.mp4"
    w,h=WIDTHS[p["aspect_ratio"]]
    fps=min(p["fps"],15) if quality=="preview" else p["fps"]
    if quality=="preview": w//=2; h//=2
    if output.exists():
        return {"project_id":project_id,"output_path":str(output),"cached":True,"duration":p["duration"],
                "fps":fps,"width":w,"height":h,"size_bytes":output.stat().st_size}

    assets=root()/"assets"/project_id; assets.mkdir(parents=True,exist_ok=True)
    # Stream raw frames directly into FFmpeg: no giant uncompressed frame file is written to Render's ephemeral disk.
    output_part=output.with_name(output.stem+".part.mp4")
    cmd=[ffmpeg,"-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{w}x{h}","-r",str(fps),"-i","pipe:0"]
    audio=p.get("audio_file")
    if audio:
        ap=(assets/audio).resolve()
        if assets.resolve() not in ap.parents or not ap.exists(): raise ValueError("Audio file not found")
        audio_start=max(0.0,float(p.get("audio_start",0)))
        if audio_start: cmd += ["-itsoffset",str(audio_start)]
        cmd += ["-i",str(ap)]
    else: cmd += ["-an"]
    cmd += ["-t",str(p["duration"]),"-c:v","libx264","-preset","ultrafast" if quality=="preview" else "veryfast","-crf","28" if quality=="preview" else "20","-pix_fmt","yuv420p"]
    if audio:
        volume=max(0.0,min(2.0,float(p.get("audio_volume",1.0))))
        cmd += ["-af",f"volume={volume}","-c:a","aac","-b:a","128k"]
    cmd += ["-movflags","+faststart",str(output_part)]
    process=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    try:
        total=math.ceil(p["duration"]*fps)
        assert process.stdin is not None
        for i in range(total):
            frame=_draw_frame(p,i/fps,assets).resize((w,h),Image.Resampling.LANCZOS)
            process.stdin.write(frame.tobytes())
        process.stdin.close()
        process.stdin=None
        _,stderr=process.communicate(timeout=max(60,int(p["duration"]*fps*2)))
        if process.returncode:
            raise RuntimeError(f"FFmpeg failed: {stderr.decode(errors='replace')[-4000:]}")
        output_part.replace(output)
    except Exception:
        if process.poll() is None: process.kill()
        process.communicate()
        output_part.unlink(missing_ok=True)
        raise
    return {"project_id":project_id,"output_path":str(output),"cached":False,"duration":p["duration"],"fps":fps,"width":w,"height":h,"size_bytes":output.stat().st_size}
