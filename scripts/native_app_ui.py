#!/usr/bin/env python3
"""Drive the exact installed Settings/Creator executables through OS mouse and keyboard.
The opt-in app probe reports widget rectangles and state, but never injects input.
"""
import argparse
import ctypes
import hashlib
import json
import os
import subprocess
import sys
import time
import tomllib
from pathlib import Path

if sys.platform=="win32":
    ctypes.windll.user32.SetProcessDPIAware()
import pyautogui as gui
import mss
import numpy as np
from PIL import Image
from native_desktop_acceptance import native_window
from native_visual_oracle import sprite_tiles

gui.FAILSAFE=False
gui.PAUSE=.08


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class App:
    def __init__(self,exe,built,title,out,report):
        assert sha(exe)==sha(built), "installed UI binary differs from built binary"
        self.out=out
        self.title=title
        self.report=report
        self.log=(out/(exe.stem+".log")).open("wb")
        env=dict(os.environ,DIYPETS_UI_TEST_DIR=str(out))
        self.proc=subprocess.Popen([str(exe)],cwd=exe.parent,env=env,stdout=self.log,stderr=subprocess.STDOUT)
        self.path=out/(str(self.proc.pid)+".json")
        self.prefix=exe.stem
        report["binaries"][self.prefix]={"sha256":sha(exe),"pid":self.proc.pid}
    def snapshot(self):
        if self.proc.poll() is not None:
            raise RuntimeError(f"{self.title} exited {self.proc.returncode}")
        try:
            x=json.loads(self.path.read_text())
        except (OSError,ValueError):
            return None
        return x if x["pid"]==self.proc.pid and x.get("inner") and x.get("monitor") else None
    def wait(self,predicate,desc,timeout=20):
        deadline=time.monotonic()+timeout
        last=None
        while time.monotonic()<deadline:
            last=self.snapshot()
            if last and predicate(last):
                return last
            time.sleep(.12)
        raise AssertionError(f"{self.title}: {desc}; last state {str(last)[:1600]}")
    def coords(self,snap,rect,fx=.5,fy=.5):
        sw,sh=gui.size()
        mw,mh=snap["monitor"]
        x0,y0,_,_=snap["inner"]
        l,t,r,b=rect
        x=round((x0+l+(r-l)*fx)*sw/mw)
        y=round((y0+t+(b-t)*fy)*sh/mh)
        assert 0<=x<sw and 0<=y<sh, f"widget offscreen: {(x,y)}"
        return x,y
    def widget(self,key):
        return self.wait(lambda s:s["widgets"].get(key,{}).get("enabled",False),
                         f"widget not visible/enabled: {key}")
    def click(self,key,fx=.5,fy=.5):
        s=self.widget(key)
        native_window(self.proc.pid,self.title)
        x,y=self.coords(s,s["widgets"][key]["rect"],fx,fy)
        gui.click(x,y)
    def capture(self,label):
        s=self.wait(lambda x:True,"missing viewport")
        native_window(self.proc.pid,self.title)
        # Capture the actual desktop, not a synthesized widget image.
        with mss.MSS() as screen:
            shot=screen.grab(screen.monitors[1])
            img=Image.frombytes("RGB",shot.size,shot.rgb)
        img.save(self.out/(self.prefix+"-"+label+".png"))
        sw,sh=gui.size()
        mw,mh=s["monitor"]
        l,t,r,b=s["inner"]
        crop=img.crop((max(0,round(l*img.width/mw)),max(0,round(t*img.height/mh)),
                       min(img.width,round(r*img.width/mw)),min(img.height,round(b*img.height/mh))))
        arr=np.asarray(crop)
        assert arr.size and arr.std()>8 and len(np.unique(arr.reshape(-1,3)[::32]//16,axis=0))>8, "blank or uniform app viewport"
        self.report["cases"].append({"app":self.prefix,"case":label,"state":s["state"],"status":"passed"})
    def tab(self,key,value):
        self.click("tab:"+key)
        self.wait(lambda s:s["state"]["tab"]==value,"tab did not change to "+value)
        self.capture("tab-"+key)
    def close(self):
        # Terminate only the owned process, not other apps. Clean Quit/close
        # confirmation is a separate outstanding acceptance scenario.
        if self.proc.poll() is None:
            self.proc.terminate()
            try:self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait(timeout=5)
        self.log.close()


def persisted(path,key,expected):
    try:
        return tomllib.loads(path.read_text()).get(key)==expected
    except (OSError,ValueError):
        return False


def settings_flow(app,path):
    app.wait(lambda s:s["state"]["tab"]=="Gallery","initial gallery")
    app.capture("gallery")
    app.tab("herd","Herd")
    app.click("herd:add:dog")
    app.wait(lambda s:s["state"]["settings"]["extra_pets"]==["dog"] and persisted(path,"extra_pets",["dog"]),"add dog not persisted")
    app.capture("herd-add")
    app.click("herd:dismiss:1")
    app.wait(lambda s:s["state"]["settings"]["extra_pets"]==[] and persisted(path,"extra_pets",[]),"dismiss not persisted")
    app.click("herd:add:dog")
    app.wait(lambda s:s["state"]["settings"]["extra_pets"]==["dog"],"add dog again")
    app.click("herd:clear")
    app.wait(lambda s:s["state"]["settings"]["extra_pets"]==[] and persisted(path,"extra_pets",[]),"clear herd not persisted")
    app.capture("herd-clear")
    app.tab("controls","Controls")
    for key in ("always_on_top","climb_windows","click_through","typing_reflex","cpu_sprint","start_on_login"):
        old=app.wait(lambda s:True,"settings state")["state"]["settings"][key]
        for expected in (not old,old):
            app.click("settings:"+key)
            app.wait(lambda s:s["state"]["settings"][key]==expected and persisted(path,key,expected),f"{key} not saved as {expected}")
        app.capture("toggle-"+key)
    for key in ("pet_size","walk_speed"):
        old=app.wait(lambda s:True,"slider state")["state"]["settings"][key]
        app.click("settings:"+key,fx=.15)
        app.wait(lambda s:s["state"]["settings"][key]!=old and persisted(path,key,s["state"]["settings"][key]),f"{key} slider did not persist")
        app.capture("slider-"+key)
    app.tab("gallery","Gallery")


def studio_flow(app,installed):
    app.wait(lambda s:s["state"]["tab"]=="Draw","initial studio")
    app.capture("draw-start")
    # A real click clears the layer; undo/redo must restore exact pixel hashes.
    original=app.wait(lambda s:True,"initial art")["state"]["body_hash"]
    app.click("clear")
    blank=app.wait(lambda s:s["state"]["body_pixels"]==0 and s["state"]["body_hash"]!=original,"clear layer failed")["state"]["body_hash"]
    app.click("draw:canvas",fx=.55,fy=.55)
    painted=app.wait(lambda s:s["state"]["body_pixels"]>0 and s["state"]["body_hash"]!=blank,"brush click did not paint")["state"]["body_hash"]
    app.capture("paint")
    app.click("undo")
    app.wait(lambda s:s["state"]["body_hash"]==blank,"undo did not restore exact blank pixels")
    app.capture("undo")
    app.click("redo")
    app.wait(lambda s:s["state"]["body_hash"]==painted,"redo did not restore exact stroke")
    app.capture("redo")
    app.click("undo")
    app.wait(lambda s:s["state"]["body_hash"]==blank,"undo stroke")
    app.click("undo")
    app.wait(lambda s:s["state"]["body_hash"]==original,"undo clear")
    app.tab("Costumes","Costumes")
    count=app.wait(lambda s:s["state"]["costumes"]>0,"costumes not initialized")["state"]["costumes"]
    app.click("costume:duplicate")
    app.wait(lambda s:s["state"]["costumes"]==count+1,"duplicate frame failed")
    app.capture("costume-duplicate")
    app.click("costume:capture")
    app.wait(lambda s:s["state"]["costumes"]==1,"capture current artwork failed")
    app.capture("costume-capture")
    for tab in ("Rig","Animate","ImportSheet"):
        app.tab(tab,tab)
    for key,mode in (("manual",2),("islands",1),("auto",0)):
        app.click("sheet:"+key)
        app.wait(lambda s:s["state"]["sheet_mode"]==mode,"slice mode did not change")
        app.capture("sheet-"+key)
    app.tab("Sandbox","Sandbox")
    app.click("sandbox:ball")
    app.wait(lambda s:s["state"]["sandbox_ball"],"ball not spawned")
    app.capture("sandbox-ball")
    app.click("sandbox:reset")
    app.wait(lambda s:not s["state"]["sandbox_ball"],"sandbox reset did not clear ball")
    app.capture("sandbox-reset")
    app.tab("Export","Export")
    app.click("export:id")
    gui.hotkey("command" if sys.platform=="darwin" else "ctrl","a")
    gui.write("ci_native_pet",interval=.03)
    app.wait(lambda s:s["state"]["pack_id"]=="ci_native_pet","pack ID edit failed")
    app.click("export:library")
    target=installed/"assets"/"ci_native_pet"
    app.wait(lambda s:(target/"deskpet.xml").is_file() and (target/"icon.png").is_file(),"export files not created",timeout=40)
    assert sprite_tiles(target/"deskpet.xml"),"exported pack has no visible source tiles"
    app.capture("export-library")


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--installed-dir",type=Path,required=True)
    p.add_argument("--built-dir",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--commit",required=True)
    args=p.parse_args()
    installed=args.installed_dir.resolve()
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    suffix=".exe" if sys.platform=="win32" else ""
    report={"commit":args.commit,"status":"failed","binaries":{},"cases":[]}
    settings=installed/"settings.toml"
    backup=settings.read_bytes() if settings.exists() else None
    app=None
    try:
        settings.write_text('pet_pack = "highland_cow"\nextra_pets = []\npet_size = 96\nwalk_speed = 14\nstart_on_login = false\n',encoding="utf-8")
        for stem,title,flow in (("diypets-settings","DIYPets Settings",lambda a:settings_flow(a,settings)),("diypets-creator","DIYPets Studio V3",lambda a:studio_flow(a,installed))):
            app=App(installed/(stem+suffix),args.built_dir/(stem+suffix),title,out,report)
            flow(app)
            app.close();app=None
        report["status"]="passed"
    except Exception as e:
        report["error"]=str(e)
        if app:
            try:app.capture("failure")
            except Exception:pass
        raise
    finally:
        if app:app.close()
        if backup is None:settings.unlink(missing_ok=True)
        else:settings.write_bytes(backup)
        # Remove only the disposable pack created by this acceptance run.
        target=installed/"assets"/"ci_native_pet"
        if target.exists():
            import shutil
            shutil.rmtree(target)
        (out/"ui-report.json").write_text(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
