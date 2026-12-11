import json, os, shutil, subprocess, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from animation_mcp.engine import validate_project, save_project, root, render

def test_validate_portrait_project():
    p={"id":"test","aspect_ratio":"9:16","fps":24,"duration":2,"scenes":[{"id":"one","start":0,"duration":2}]}
    assert validate_project(p)["fps"]==24

def test_reject_scene_overrun():
    p={"id":"test","aspect_ratio":"9:16","fps":24,"duration":2,"scenes":[{"id":"one","start":1,"duration":2}]}
    try: validate_project(p)
    except ValueError: return
    assert False, "expected overrun validation"

def test_render_mp4_when_ffmpeg_exists(tmp_path, monkeypatch):
    if not shutil.which("ffmpeg"): return
    monkeypatch.setenv("ANIMATION_MCP_DATA_DIR",str(tmp_path))
    p={"id":"smoke","title":"smoke","aspect_ratio":"9:16","fps":6,"duration":1,"background":"#123456","scenes":[{"id":"one","start":0,"duration":1,"caption":"Hello animation","characters":[],"props":[],"camera":{}}],"assets":[]}
    save_project(p)
    out=render("smoke","preview")
    assert Path(out["output_path"]).exists()
    probe=subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nw=1:nk=1",out["output_path"]],capture_output=True,text=True)
    assert probe.returncode==0 and float(probe.stdout.strip())>0

def test_asset_bytes_invalidate_render_cache(tmp_path, monkeypatch):
    if not shutil.which("ffmpeg"): return
    from PIL import Image
    monkeypatch.setenv("ANIMATION_MCP_DATA_DIR",str(tmp_path))
    assets=tmp_path/"assets"/"cached"; assets.mkdir(parents=True)
    asset=assets/"character.png"
    Image.new("RGBA",(32,48),(255,0,0,255)).save(asset)
    p={"id":"cached","title":"cache","aspect_ratio":"9:16","fps":6,"duration":1,"background":"#123456",
       "scenes":[{"id":"one","start":0,"duration":1,"caption":"","characters":[{"asset_id":"char","x":.5,"y":.8,"scale":1,"motion":{}}],"props":[],"camera":{}}],
       "assets":[{"id":"char","name":"Hero","type":"character","file":"character.png"}]}
    save_project(p)
    first=render("cached","preview")
    assert first["cached"] is False
    second=render("cached","preview")
    assert second["cached"] is True
    Image.new("RGBA",(32,48),(0,0,255,255)).save(asset)
    third=render("cached","preview")
    assert third["cached"] is False
    assert third["output_path"] != first["output_path"]

def test_scene_fade_renders_black_at_scene_edges(tmp_path, monkeypatch):
    from animation_mcp.engine import _draw_frame
    monkeypatch.setenv("ANIMATION_MCP_DATA_DIR", str(tmp_path))
    p={"id":"fade","aspect_ratio":"9:16","fps":6,"duration":1,"background":"#ffffff",
       "scenes":[{"id":"one","start":0,"duration":1,"caption":"","characters":[],"props":[],"camera":{},
                  "transition":"fade","transition_duration":0.2}],"assets":[]}
    assets=tmp_path/"assets"/"fade"; assets.mkdir(parents=True)
    start=_draw_frame(p,0.0,assets)
    middle=_draw_frame(p,0.5,assets)
    assert start.getpixel((10,10)) == (0,0,0)
    assert middle.getpixel((10,10)) == (255,255,255)

def test_audio_track_is_muxed_and_output_is_atomic(tmp_path, monkeypatch):
    if not shutil.which("ffmpeg"):
        return
    import math, struct, wave
    monkeypatch.setenv("ANIMATION_MCP_DATA_DIR", str(tmp_path))
    assets=tmp_path/"assets"/"audio"; assets.mkdir(parents=True)
    audio=assets/"tone.wav"
    with wave.open(str(audio),"wb") as wav:
        wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(16000)
        samples=[int(4000*math.sin(2*math.pi*440*n/16000)) for n in range(8000)]
        wav.writeframes(b"".join(struct.pack("<h",sample) for sample in samples))
    p={"id":"audio","title":"audio","aspect_ratio":"9:16","fps":6,"duration":1,"background":"#123456",
       "scenes":[{"id":"one","start":0,"duration":1,"caption":"","characters":[],"props":[],"camera":{}}],
       "assets":[],"audio_file":"tone.wav","audio_start":0.15,"audio_volume":0.75}
    save_project(p)
    out=render("audio","preview")
    final=Path(out["output_path"])
    assert final.exists()
    assert not final.with_name(final.stem+".part.mp4").exists()
    probe=subprocess.run(["ffprobe","-v","error","-select_streams","a:0","-show_entries","stream=codec_name","-of","csv=p=0",str(final)],capture_output=True,text=True)
    assert probe.returncode==0 and "aac" in probe.stdout

def test_image_prop_layer_is_composited(tmp_path, monkeypatch):
    from PIL import Image
    from animation_mcp.engine import _draw_frame
    monkeypatch.setenv("ANIMATION_MCP_DATA_DIR", str(tmp_path))
    assets=tmp_path/"assets"/"image-prop"; assets.mkdir(parents=True)
    Image.new("RGBA",(30,30),(255,0,0,255)).save(assets/"red.png")
    p={"id":"image-prop","aspect_ratio":"9:16","fps":6,"duration":1,"background":"#000000",
       "scenes":[{"id":"one","start":0,"duration":1,"caption":"","characters":[],"props":[],"camera":{},
                  "image_props":[{"asset_id":"prop","x":0.5,"y":0.5,"scale":1,"rotation":0}]}],
       "assets":[{"id":"prop","name":"Red square","type":"prop","file":"red.png"}]}
    frame=_draw_frame(p,0.5,assets)
    assert frame.getpixel((360,640)) == (255,0,0)
