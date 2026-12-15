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
from native_file_dialog import exercise, native_close, paste_text
from native_backdrop import establish_backdrop
from native_ui_layout import layout_case, resize, navigation_layout
from native_draw_edges import drawing_edges
from native_capture_registration import registered_capture, RegistrationError
from native_readiness import StartupPaint

gui.FAILSAFE=False
gui.PAUSE=.08


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class App:
    def __init__(self,exe,built,title,out,report,extra_env=None):
        assert sha(exe)==sha(built), "installed UI binary differs from built binary"
        self.out=out
        self.title=title
        self.report=report
        self.log=(out/(exe.stem+".log")).open("wb")
        env=dict(os.environ,DIYPETS_UI_TEST_DIR=str(out))
        if extra_env: env.update(extra_env)
        self.proc=subprocess.Popen([str(exe)],cwd=exe.parent,env=env,stdout=self.log,stderr=subprocess.STDOUT,start_new_session=sys.platform.startswith('linux'))
        self.path=out/(str(self.proc.pid)+".json")
        self.prefix=exe.stem
        self.fixtures=out/"fixtures"
        self.fixtures.mkdir(exist_ok=True)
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
    def ready(self):
        # egui can produce its first state snapshot before the window manager
        # maps the native window. Wait for both signals, not just the probe file.
        deadline=time.monotonic()+30
        last=None
        while time.monotonic()<deadline:
            snap=self.snapshot()
            if snap:
                try:
                    native_window(self.proc.pid,self.title)
                    if snap.get("focused"):
                        return snap
                except AssertionError as e:
                    last=str(e)
            time.sleep(.15)
        raise AssertionError(f"{self.title}: native mapped/focused window not ready: {last}")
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
    def focus(self):
        # Returning from a native modal can leave the app inactive. Activate
        # the owned window before sending input; never repeat a widget click.
        snap=self.wait(lambda s:True,"missing focus snapshot")
        if snap.get("focused"):
            return snap
        x,y,w,h=native_window(self.proc.pid,self.title)
        if sys.platform=="darwin":
            from AppKit import NSRunningApplication, NSApplicationActivateIgnoringOtherApps
            application=NSRunningApplication.runningApplicationWithProcessIdentifier_(self.proc.pid)
            assert application is not None,"missing running Mac application"
            application.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
        elif sys.platform=="win32":
            from pywinauto import Desktop
            Desktop(backend="uia").window(process=self.proc.pid,title=self.title).set_focus()
        else:
            # X11 window activation via EWMH, not a click on client content.
            listing=subprocess.check_output(["wmctrl","-lp"],text=True,timeout=5)
            candidates=[]
            for line in listing.splitlines():
                parts=line.split(None,4)
                if len(parts)==5 and parts[2]==str(self.proc.pid) and parts[4]==self.title:
                    candidates.append(parts[0])
            assert len(candidates)==1,"owned X11 window not uniquely available for activation"
            subprocess.run(["wmctrl","-ia",candidates[0]],check=True,timeout=5)
        return self.wait(lambda s:s.get("focused"),"native application did not regain focus",timeout=8)
    def click(self,key,fx=.5,fy=.5):
        self.focus()
        s=self.widget(key)
        native_window(self.proc.pid,self.title)
        x,y=self.coords(s,s["widgets"][key]["rect"],fx,fy)
        gui.moveTo(x,y)
        time.sleep(.10)
        gui.mouseDown()
        time.sleep(.08)
        gui.mouseUp()
    def drag(self,key,start,end):
        self.focus()
        s=self.widget(key)
        native_window(self.proc.pid,self.title)
        rect=s["widgets"][key]["rect"]
        a=self.coords(s,rect,*start); b=self.coords(s,rect,*end)
        gui.moveTo(*a)
        gui.mouseDown()
        try:
            gui.moveTo(*b,duration=.6)
            time.sleep(.2)
        finally:
            gui.mouseUp()
    def dialog(self,key,title,path=None,save=False):
        result=exercise(self,key,title,gui,path,save)
        self.focus()
        self.capture(key.replace(":","-")+("-cancelled" if path is None else "-accepted"))
        return result
    def text(self,key,text):
        self.click(key)
        def focused(s):
            return s.get("focused") and s["widgets"].get(key,{}).get("focused",False)
        self.wait(focused,"text field did not acquire keyboard focus: "+key)
        # One native clipboard paste avoids per-character key loss and the
        # ambiguity of keyboard layouts. The caller still asserts exact text.
        gui.hotkey("command" if sys.platform=="darwin" else "ctrl","a")
        if text:
            paste_text(gui,text)
        else:
            gui.press("backspace")
        self.wait(focused,"text field lost keyboard focus: "+key)
    def capture(self,label):
        s=self.wait(lambda x:True,"missing viewport")
        native_window(self.proc.pid,self.title)
        # Capture the actual desktop, not a synthesized widget image.
        with mss.MSS() as screen:
            shot=screen.grab(screen.monitors[1])
            img=Image.frombytes("RGB",shot.size,shot.rgb)
        filename=f"{self.prefix}-{len(self.report['cases']):03}-{label}.png"
        img.save(self.out/filename)
        sw,sh=gui.size()
        mw,mh=s["monitor"]
        l,t,r,b=s["inner"]
        crop=img.crop((max(0,round(l*img.width/mw)),max(0,round(t*img.height/mh)),
                       min(img.width,round(r*img.width/mw)),min(img.height,round(b*img.height/mh))))
        arr=np.asarray(crop)
        assert arr.size and arr.std()>8 and len(np.unique(arr.reshape(-1,3)[::32]//16,axis=0))>8, "blank or uniform app viewport"
        self.report["cases"].append({"app":self.prefix,"case":label,"state":s["state"],"status":"passed","screenshot":filename})
    def tab(self,key,value):
        self.click("tab:"+key)
        self.wait(lambda s:s["state"]["tab"]==value,"tab did not change to "+value)
        self.capture("tab-"+key)
    def close(self):
        try:
            if sys.platform.startswith("linux"):
                from native_linux_dialog import stop_owned_linux_group
                stop_owned_linux_group(self.proc)
            else:
                if self.proc.poll() is None:
                    self.proc.terminate()
                    try:self.proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait(timeout=5)
        finally:
            self.log.close()


def persisted(path,key,expected):
    try:
        return tomllib.loads(path.read_text()).get(key)==expected
    except (OSError,ValueError):
        return False


def update_reminder_flow(app, directory):
    # Real native UI; synthetic cache only, isolated from the normal user data.
    app.wait(lambda s: "updates:later" in s["widgets"], "new release banner missing")
    app.capture("update-available")
    app.click("updates:options")
    app.wait(lambda s: "updates:method:Not sure" in s["widgets"] and "updates:command" not in s["widgets"], "unknown origin must not suggest a command")
    app.capture("update-origin-unknown")
    app.click("updates:method:Cargo")
    app.wait(lambda s: "updates:command" in s["widgets"] and "updates:copy" in s["widgets"], "confirmed Cargo origin must offer scoped command")
    app.capture("update-origin-cargo")
    # A widget present in the probe may still be visually clipped by a panel.
    # Exercise the actual compact window and verify the OS clipboard round trip.
    before=app.wait(lambda s:True,"pre-resize upgrade snapshot")
    resize(app,640,480)
    keys=["updates:method:Cargo","updates:copy","updates:close"]
    def compact_dialog(s):
        l,t,r,b=s["inner"]
        if abs(r-l-640)>45 or abs(b-t-480)>65 or s["frame"]<before["frame"]+5:
            return False
        try:
            layout=navigation_layout(s,keys)
            x0,y0,x1,y1=s["widgets"]["updates:dialog-content"]["rect"]
            return 0<=x0<x1<=layout["width"] and 0<=y0<y1<=layout["height"]
        except (AssertionError,KeyError):
            return False
    snap=app.wait(compact_dialog,"full upgrade dialog did not settle within compact viewport")
    layout=navigation_layout(snap,keys)
    layout["dialog_bounds"]=snap["widgets"]["updates:dialog-content"]["rect"]
    app.capture("update-origin-cargo-compact")
    app.report["cases"][-1]["layout"]=layout
    # Seed a distinct value to prevent stale clipboard contents passing the test.
    sentinel="DIYPets native clipboard negative control"
    if sys.platform=="darwin":
        write_cmd,read_cmd,encoding=["pbcopy"],["pbpaste"],"utf-8"
    elif sys.platform=="win32":
        write_cmd,read_cmd,encoding=["clip.exe"],["powershell.exe","-NoProfile","-NonInteractive",
            "-Command","[Console]::Write((Get-Clipboard -Raw))"],"utf-16le"
    else:
        write_cmd,read_cmd,encoding=["xclip","-selection","clipboard","-i"],["xclip","-selection","clipboard","-o"],"utf-8"
    def clipboard():
        return subprocess.check_output(read_cmd,text=True,timeout=5).strip()
    subprocess.run(write_cmd,input=sentinel.encode(encoding),check=True,timeout=5,
                   stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    assert clipboard()==sentinel,"could not seed native clipboard"
    app.click("updates:copy")
    app.wait(lambda s:clipboard()=="cargo install diypets --locked","native clipboard did not receive exact command")
    app.report["cases"][-1]["clipboard_verified"]=True
    # Exercise the real package-source button with a deliberately unpublished
    # release. Network outages are represented as unavailable, never listed.
    layout_case(app,["updates:registry-check","updates:close"],960,640,"update-registry-ready")
    assert app.wait(lambda s:s["state"]["registry_status"] is None,"unexpected prior registry result")
    app.click("updates:registry-check")
    terminal={"This version is not confirmed in the package source; it may lag GitHub.",
              "Package source check unavailable. Check your package manager manually."}
    snap=app.wait(lambda s:s["state"]["registry_status"] in terminal
                  and "updates:registry-status" in s["widgets"],"registry check never reached honest terminal result",timeout=25)
    assert not snap["widgets"]["updates:registry-check"]["enabled"],"registry retry throttle not active"
    app.capture("update-registry-result")
    app.click("updates:method:Not sure")
    app.wait(lambda s:s["state"]["registry_status"] is None
             and "updates:registry-check" not in s["widgets"],"registry result leaked across install methods")
    app.capture("update-registry-origin-isolated")
    app.click("updates:close")
    app.wait(lambda s: "updates:method:Cargo" not in s["widgets"], "upgrade dialog did not close")
    app.click("updates:later")
    app.wait(lambda s: "updates:later" not in s["widgets"], "snooze did not hide banner")
    prefs = directory/"preferences.json"
    saved = json.loads(prefs.read_text())
    assert saved["snooze_until"] > time.time()
    assert saved["snoozed_version"] == "999.0.0"
    app.capture("update-snoozed")
    # A different upstream release must appear even while the prior one is snoozed.
    cache_path = directory/"cache.json"
    cache = json.loads(cache_path.read_text())
    cache["latest"] = "999.0.1"
    cache_path.write_text(json.dumps(cache))
    app.wait(lambda s: "updates:skip" in s["widgets"], "new release hidden by old snooze", timeout=15)
    app.capture("update-new-version-after-snooze")
    app.click("updates:skip")
    app.wait(lambda s: "updates:skip" not in s["widgets"], "skip did not hide banner")
    assert json.loads(prefs.read_text())["skipped"] == "999.0.1"
    app.capture("update-skipped")
    app.click("updates:check")
    app.wait(lambda s: "updates:skip" in s["widgets"], "manual check did not reveal skipped version")
    app.capture("update-manual-check")
    app.click("updates:skip")
    app.wait(lambda s: "updates:skip" not in s["widgets"], "second skip did not hide banner")
    app.click("updates:auto")
    app.wait(lambda s: not json.loads(prefs.read_text())["enabled"], "auto-check preference did not persist")
    app.capture("update-auto-disabled")


def settings_flow(app,path):
    app.wait(lambda s:s["state"]["tab"]=="Gallery","initial gallery")
    keys=["tab:gallery","tab:herd","tab:controls","import:pack","runner:launch"]
    layout_case(app,keys,640,480,"compact-layout")
    layout_case(app,keys,960,640,"normal-layout")
    app.capture("gallery")
    app.wait(lambda s:s["widgets"].get("gallery:dog",{}).get("enabled",False),"dog gallery card unavailable")
    app.text("gallery:search","dog")
    app.wait(lambda s:s["state"]["search"]=="dog" and "gallery:dog" in s["widgets"],"search did not filter gallery")
    app.wait(lambda s:"gallery:highland_cow" not in s["widgets"],"unmatched card not filtered")
    app.capture("gallery-search")
    app.click("gallery:dog")
    app.wait(lambda s:s["state"]["settings"]["pet_pack"]=="dog" and persisted(path,"pet_pack","dog"),"select dog not persisted")
    app.text("gallery:search","highland")
    app.wait(lambda s:s["widgets"].get("gallery:highland_cow",{}).get("enabled",False),"cow card not found")
    app.click("gallery:highland_cow")
    app.wait(lambda s:persisted(path,"pet_pack","highland_cow"),"restore primary")
    app.text("gallery:search","")
    app.wait(lambda s:s["state"]["search"]=="","clear search")
    initial=app.wait(lambda s:True,"settings snapshot")["state"]["settings"]
    app.dialog("import:pack","Import DIYPets pack")
    app.wait(lambda s:s["state"]["settings"]==initial,"cancel import modified settings")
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
    for n in range(1,8):
        app.click("herd:add:dog")
        app.wait(lambda s:len(s["state"]["settings"]["extra_pets"])==n,"herd slot add failed")
    app.wait(lambda s:not s["widgets"].get("herd:add:dog",{}).get("enabled",False),"ninth pet not disabled")
    app.capture("herd-cap")
    app.click("herd:clear")
    app.wait(lambda s:persisted(path,"extra_pets",[]),"clear full herd not persisted")
    app.tab("controls","Controls")
    for key in ("always_on_top","climb_windows","click_through","typing_reflex","cpu_sprint","start_on_login"):
        old=app.wait(lambda s:True,"settings state")["state"]["settings"][key]
        for expected in (not old,old):
            app.click("settings:"+key)
            app.wait(lambda s:s["state"]["settings"][key]==expected and persisted(path,key,expected),f"{key} not saved as {expected}")
        app.capture("toggle-"+key)
    for key in ("pet_size","walk_speed"):
        old=app.wait(lambda s:True,"slider state")["state"]["settings"][key]
        # Response includes track, number field and label. Drag inside track.
        app.drag("settings:"+key,(.12,.5),(.38,.5))
        app.wait(lambda s:s["state"]["settings"][key]!=old and persisted(path,key,s["state"]["settings"][key]),f"{key} slider did not persist")
        app.capture("slider-"+key)
    app.tab("gallery","Gallery")
    native_close(app,gui)
    assert app.proc.wait(timeout=10)==0,"Settings did not close cleanly"
    app.report["cases"].append({"app":app.prefix,"case":"clean-close","status":"passed"})


def studio_flow(app,installed):
    app.wait(lambda s:s["state"]["tab"]=="Draw","initial studio")
    keys=["tab:"+key for key in ("Draw","Costumes","Rig","Animate","Export","ImportSheet","Sandbox")]
    layout_case(app,keys,920,600,"compact-layout")
    # Hosted Mac and Windows can be 1024x768; do not require a wider monitor.
    sw,sh=gui.size()
    snap=app.wait(lambda s:True,"monitor geometry")
    mw,mh=snap["monitor"]
    layout_case(app,keys,min(1200,int(mw)-40),min(720,int(mh)-100),"normal-layout")
    app.capture("draw-start")
    app.click("modal:shortcuts")
    app.wait(lambda s:s["state"]["shortcuts"],"shortcuts modal did not open")
    app.capture("shortcuts-open")
    app.click("modal:shortcuts-close")
    app.wait(lambda s:not s["state"]["shortcuts"],"shortcuts modal did not close")
    for key,tool in (("erase","Eraser"),("fill","Fill"),("shade","Shade"),("recolor","Recolor"),("pick","Eyedropper"),("line","Line"),("rect","Rect"),("oval","Circle"),("select","Select"),("brush","Brush")):
        app.click("tool:"+key)
        app.wait(lambda s:s["state"]["tool"]==tool,"tool selection failed: "+key)
        app.capture("tool-"+key)
    gui.press("e")
    app.wait(lambda s:s["state"]["tool"]=="Eraser","keyboard shortcut E failed")
    gui.press("b")
    app.wait(lambda s:s["state"]["tool"]=="Brush","keyboard shortcut B failed")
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
    # Native picker cancellation must leave the artwork unchanged.
    app.dialog("dialog:png","Import PNG")
    app.wait(lambda s:s["state"]["body_hash"]==original,"cancelled PNG import changed artwork")
    # Save and reopen the same project using OS dialogs, with exact pixel recovery.
    project=app.fixtures/"native project with spaces.diypet.json"
    app.dialog("dialog:save","Save DIYPets project",project,save=True)
    assert project.is_file() and project.stat().st_size>100,"save project missing"
    app.wait(lambda s:not s["state"]["unsaved"],"successful save left project dirty")
    app.dialog("dialog:save","Save DIYPets project",save=True)
    app.wait(lambda s:not s["state"]["unsaved"],"cancelled save changed dirty flag")
    # A cancelled save must not overwrite the previous successful project.
    saved_digest=sha(project)
    app.dialog("dialog:save","Save DIYPets project",save=True)
    assert sha(project)==saved_digest,"repeated cancelled save changed project bytes"
    app.capture("save-cancel-preserves-file")
    app.click("clear")
    app.wait(lambda s:s["state"]["body_pixels"]==0,"clear before reopen failed")
    app.dialog("dialog:open","Open DIYPets project",project)
    app.wait(lambda s:s["state"]["body_hash"]==original and not s["state"]["unsaved"],"reopened project does not restore original clean art")
    drawing_edges(app,gui,project)
    # A real PNG import changes pixels. Reopen the project to recover the master.
    fixture=app.fixtures/"native import with spaces.png"
    png=Image.new("RGBA",(128,128),(0,0,0,0))
    png.paste((211,44,98,255),(30,35,90,95));png.save(fixture)
    app.dialog("dialog:png","Import PNG",fixture)
    app.wait(lambda s:s["state"]["body_pixels"]>0 and s["state"]["body_hash"]!=original,"PNG import failed")
    app.dialog("dialog:open","Open DIYPets project",project)
    app.wait(lambda s:s["state"]["body_hash"]==original,"project restore after PNG import failed")
    bad_png=app.fixtures/"corrupt.png"
    bad_png.write_bytes(b"not a PNG")
    app.dialog("dialog:png","Import PNG",bad_png)
    app.wait(lambda s:s["state"]["status"] is not None and s["state"]["status"][1] and s["state"]["body_hash"]==original,"corrupt PNG not rejected without mutation")
    app.capture("reject-corrupt-png")
    bad_project=app.fixtures/"corrupt.diypet.json"
    bad_project.write_text("{ invalid json")
    app.dialog("dialog:open","Open DIYPets project",bad_project)
    app.wait(lambda s:s["state"]["status"] is not None and s["state"]["status"][1] and s["state"]["body_hash"]==original,"corrupt project not rejected without mutation")
    app.capture("reject-corrupt-project")
    svg=app.fixtures/"native-vector.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><g id="body"><ellipse cx="64" cy="64" rx="26" ry="19" fill="#df5848"/></g><g id="wing"><ellipse cx="72" cy="64" rx="12" ry="7" fill="#86583b"/></g></svg>')
    app.dialog("dialog:svg","Import SVG",svg)
    app.wait(lambda s:s["state"]["status"] is not None and not s["state"]["status"][1] and s["state"]["body_pixels"]>0 and s["state"]["body_hash"]!=original,"SVG import failed")
    app.capture("svg-import")
    app.dialog("dialog:open","Open DIYPets project",project)
    app.wait(lambda s:s["state"]["body_hash"]==original,"restore after SVG import failed")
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
    sheet=app.fixtures/"native-sheet.png"
    im=Image.new("RGBA",(128,64))
    im.paste((220,70,90,255),(12,12,52,52))
    im.paste((90,180,230,255),(76,12,116,52))
    im.save(sheet)
    app.dialog("dialog:sheet","Open sprite sheet",sheet)
    app.wait(lambda s:s["state"]["sheet_frames"]>0,"sheet import produced no frames")
    app.capture("sheet-import")
    app.tab("Sandbox","Sandbox")
    app.click("sandbox:ball")
    app.wait(lambda s:s["state"]["sandbox_ball"],"ball not spawned")
    app.capture("sandbox-ball")
    app.click("sandbox:reset")
    app.wait(lambda s:not s["state"]["sandbox_ball"],"sandbox reset did not clear ball")
    app.capture("sandbox-reset")
    app.tab("Export","Export")
    builtin=installed/"assets"/"highland_cow"/"deskpet.xml"
    original_builtin=sha(builtin)
    app.text("export:id","highland_cow")
    app.wait(lambda s:s["state"]["pack_id"]=="highland_cow" and s["state"]["unsaved"],"metadata edit not dirty")
    app.click("export:library")
    app.wait(lambda s:s["state"]["status"] is not None and s["state"]["status"][1] and "bundled pet name" in s["state"]["status"][0],"reserved pack ID accepted")
    assert sha(builtin)==original_builtin,"built-in artwork overwritten"
    app.capture("reject-reserved-pack-id")
    app.text("export:id","ci_native_pet")
    app.wait(lambda s:s["state"]["pack_id"]=="ci_native_pet","pack ID edit failed")
    app.click("export:library")
    target=installed/"assets"/"ci_native_pet"
    app.wait(lambda s:(target/"deskpet.xml").is_file() and (target/"icon.png").is_file(),"export files not created",timeout=40)
    assert sprite_tiles(target/"deskpet.xml"),"exported pack has no visible source tiles"
    app.capture("export-library")
    # Re-export must prompt for overwrite; Cancel leaves the exact XML unchanged.
    digest=sha(target/"deskpet.xml")
    app.click("export:library")
    app.wait(lambda s:s["state"]["confirm_overwrite"],"missing overwrite confirmation")
    app.capture("overwrite-modal")
    app.click("modal:overwrite-cancel")
    app.wait(lambda s:not s["state"]["confirm_overwrite"],"overwrite cancel failed")
    assert sha(target/"deskpet.xml")==digest,"cancelled overwrite modified pack"
    app.click("export:library")
    app.wait(lambda s:s["state"]["confirm_overwrite"],"missing overwrite modal")
    app.click("modal:overwrite")
    app.wait(lambda s:not s["state"]["confirm_overwrite"] and s["state"]["status"] is not None and not s["state"]["status"][1],"overwrite did not complete")
    assert sprite_tiles(target/"deskpet.xml")
    app.capture("overwrite-accepted")
    xml=app.fixtures/"shareable.xml"
    app.dialog("dialog:xml","Save shareable XML",xml,save=True)
    assert xml.is_file() and sprite_tiles(xml),"shareable XML export invalid"
    gif=app.fixtures/"animation.gif"
    app.dialog("dialog:gif","Save animated GIF",gif,save=True)
    with Image.open(gif) as rendered:
        assert rendered.format=="GIF" and rendered.n_frames>1,"GIF export not animated"
    card=app.fixtures/"card-animation.gif"
    app.dialog("dialog:card-gif","Save animated GIF",card,save=True)
    with Image.open(card) as rendered:
        assert rendered.format=="GIF" and rendered.n_frames>1,"social GIF export not animated"
    # Native close of unsaved edits must ask; Cancel and Discard are distinct.
    app.tab("Draw","Draw")
    app.click("draw:canvas",fx=.4,fy=.4)
    app.wait(lambda s:s["state"]["unsaved"],"expected unsaved edits")
    native_close(app,gui)
    app.wait(lambda s:s["state"]["confirm_close"],"missing unsaved close modal")
    app.capture("unsaved-modal")
    app.click("modal:close-cancel")
    app.wait(lambda s:not s["state"]["confirm_close"],"close cancellation failed")
    native_close(app,gui)
    app.wait(lambda s:s["state"]["confirm_close"],"missing second close modal")
    app.click("modal:discard")
    assert app.proc.wait(timeout=10)==0,"Creator did not close cleanly"
    app.report["cases"].append({"app":app.prefix,"case":"close-discard","status":"passed"})


def custom_playback(installed,built,out,report,suffix):
    # Launch the just-exported user-created artwork, not a built-in fallback.
    import tkinter as tk
    exe=installed/("diypets"+suffix)
    assert sha(exe)==sha(built/("diypets"+suffix))
    tiles=sprite_tiles(installed/"assets"/"ci_native_pet"/"deskpet.xml")
    settings=installed/"settings.toml"
    settings.write_text('pet_pack = "ci_native_pet"\npet_size = 128\nwalk_speed = 14\n'
                        'click_through = false\nalways_on_top = true\nclimb_windows = false\nauto_hide_fullscreen = false\n',encoding="utf-8")
    root=tk.Tk()
    root.overrideredirect(True)
    sw,sh=gui.size()
    root.geometry(f"{sw}x{sh}+0+0")
    root.title("DIYPets custom acceptance background")
    canvas=tk.Canvas(root,highlightthickness=0,background="#e2b06a")
    canvas.pack(fill="both",expand=True)
    proc=None
    log=None
    try:
        root.update()
        if sys.platform.startswith("linux"):
            root.lower();root.update()
        time.sleep(.5)
        with mss.MSS() as screen:
            def shot():
                im=screen.grab(screen.monitors[1])
                return Image.frombytes("RGB",im.size,im.rgb)
            baseline=establish_backdrop(root, shot, (226,176,106),
                out/"custom-pet-backdrop-failure.png", windows=sys.platform=="win32")
            baseline.save(out/"custom-pet-baseline.png")
            log=(out/"custom-runner.log").open("wb")
            proc=subprocess.Popen([str(exe)],cwd=installed,stdout=log,stderr=subprocess.STDOUT)
            title="diypets - ci_native_pet"
            deadline=time.monotonic()+25
            paint=StartupPaint(time.monotonic())
            samples=[]
            mapped=False
            while time.monotonic()<deadline and len(samples)<8:
                root.update()
                assert proc.poll() is None,"custom runner exited"
                try:
                    a=native_window(proc.pid,title)
                    if not mapped:
                        # Match the built-in acceptance route: lower the
                        # backdrop after the actual pet window is mapped.
                        if sys.platform.startswith("linux"):
                            root.lower();root.update()
                        mapped=True
                        time.sleep(.15)
                        continue
                    im=shot()
                    b=native_window(proc.pid,title)
                except AssertionError:
                    time.sleep(.15);continue
                def scaled(r):
                    return tuple(round(v*f) for v,f in zip(r,(im.width/sw,im.height/sh,im.width/sw,im.height/sh)))
                try:
                    if paint.pending(baseline,im,time.monotonic()):
                        if paint.blank_frames==1:
                            im.save(out/"custom-pet-first-paint-pending.png")
                        time.sleep(.12)
                        continue
                    rect,stats,art=registered_capture(baseline,im,scaled(a),scaled(b),tiles)
                    paint.verified()
                except RegistrationError:
                    time.sleep(.1);continue
                except AssertionError:
                    im.save(out/"custom-pet-visual-failure.png")
                    raise
                samples.append({"rect":list(rect),"artwork":art,"stats":stats})
                im.save(out/f"custom-pet-{len(samples):02}.png")
                time.sleep(.18)
            assert len(samples)==8,"custom artwork not captured eight times"
            report["custom_playback_startup"]={"blank_frames":paint.blank_frames,"verified_first_paint":paint.ready}
            assert len({tuple(x["rect"][:2]) for x in samples})>1,"custom pet did not move"
            report["cases"].append({"app":"diypets","case":"custom-export-playback","status":"passed","samples":samples,"sha256":sha(exe)})
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=5)
            except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
        if log:log.close()
        root.destroy()


def runner_update_flow(installed, built, out, report, suffix, extra_env, updates):
    exe=installed/("diypets"+suffix)
    digest=sha(exe)
    assert digest==sha(built/("diypets"+suffix)), "runner binary differs from build"
    stamp=int(time.time())
    (updates/"cache.json").write_text(json.dumps({"checked":stamp,"next_check":stamp+86400,
        "latest":"999.1.0","etag":None,"failures":0}))
    (updates/"preferences.json").write_text(json.dumps({"enabled":True}))
    notice=updates/"notice.json"
    notice.unlink(missing_ok=True)
    env=dict(os.environ,**extra_env)
    previous=None
    for restart in (False,True):
        proc=None
        with (out/("update-runner-restart.log" if restart else "update-runner.log")).open("wb") as log:
            try:
                proc=subprocess.Popen([str(exe)],cwd=installed,env=env,stdout=log,stderr=subprocess.STDOUT)
                deadline=time.monotonic()+25
                while time.monotonic()<deadline:
                    assert proc.poll() is None,"update runner exited"
                    try:
                        native_window(proc.pid,"diypets - highland_cow")
                        break
                    except AssertionError:time.sleep(.15)
                else:raise AssertionError("update runner window missing")
                if restart:
                    until=time.monotonic()+11
                    while time.monotonic()<until:
                        assert proc.poll() is None,"restarted runner exited"
                        assert notice.read_bytes()==previous,"duplicate release notice recorded"
                        time.sleep(.2)
                    label="update-runner-restart-dedup"
                else:
                    until=time.monotonic()+25
                    while time.monotonic()<until:
                        assert proc.poll() is None,"update runner exited before reminder"
                        if notice.is_file():
                            try:
                                saved=json.loads(notice.read_text())
                                native_window(proc.pid,"diypets-bubble")
                                if saved["version"]=="999.1.0":
                                    previous=notice.read_bytes()
                                    break
                            except (AssertionError, OSError, ValueError):pass
                        time.sleep(.15)
                    else:raise AssertionError("native update bubble or persisted notice missing")
                    time.sleep(.3)
                    label="update-runner-bubble"
                filename=label+".png"
                with mss.MSS() as screen:
                    shot=screen.grab(screen.monitors[1])
                    Image.frombytes("RGB",shot.size,shot.rgb).save(out/filename)
                report["cases"].append({"app":"diypets","case":label,"status":"passed",
                    "screenshot":filename,"sha256":digest,"release":"999.1.0"})
            finally:
                if proc is not None and proc.poll() is None:
                    proc.terminate()
                    try:proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)


def updater_idle_measurement(installed, built, out, report, suffix, extra_env, updates):
    # Same installed binary, same moving pet, warm cache, counterbalanced
    # preference states. This measures idle preference overhead, not cold
    # network or historical-release performance.
    import psutil
    exe=installed/("diypets"+suffix)
    digest=sha(exe)
    assert digest==sha(built/("diypets"+suffix)), "benchmark runner differs from build"
    stamp=int(time.time())
    (updates/"cache.json").write_text(json.dumps({"checked":stamp,"next_check":stamp+86400,
        "latest":"0.0.0","etag":None,"failures":0}))
    prefs=updates/"preferences.json"
    prefs.write_text(json.dumps({"enabled":False}))
    env=dict(os.environ,**extra_env)
    proc=None
    with (out/"update-idle-benchmark.log").open("wb") as log:
        try:
            proc=subprocess.Popen([str(exe)],cwd=installed,env=env,stdout=log,stderr=subprocess.STDOUT)
            deadline=time.monotonic()+25
            while time.monotonic()<deadline:
                assert proc.poll() is None,"benchmark runner exited"
                try:
                    native_window(proc.pid,"diypets - highland_cow")
                    break
                except AssertionError:time.sleep(.15)
            else:raise AssertionError("benchmark runner window missing")
            process=psutil.Process(proc.pid)
            samples=[]
            for enabled in (False,True,True,False):
                temp=prefs.with_suffix(".bench.tmp")
                temp.write_text(json.dumps({"enabled":enabled}))
                os.replace(temp,prefs)
                time.sleep(6)
                start=time.monotonic_ns()
                cpu=process.cpu_times()
                first=cpu.user+cpu.system
                rss=[]
                for index in range(1,13):
                    deadline=start+index*1_000_000_000
                    while (remaining:=deadline-time.monotonic_ns())>0:
                        time.sleep(remaining/1_000_000_000)
                    assert proc.poll() is None,"benchmark runner exited"
                    rss.append(process.memory_info().rss)
                cpu=process.cpu_times()
                elapsed=(time.monotonic_ns()-start)/1_000_000_000
                samples.append({"auto_check":enabled,"elapsed_seconds":elapsed,
                    "cpu_seconds":cpu.user+cpu.system-first,
                    "rss_bytes":rss})
            data={"scope":"same-binary warm-cache idle preference comparison",
                "sha256":digest,"pid":proc.pid,"samples":samples}
            (out/"update-idle-benchmark.json").write_text(json.dumps(data,indent=2))
            report["updater_idle_benchmark"]=data
        finally:
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)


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
        failures=[]
        # Isolate only this Settings process, using the existing user-data path
        # contract; neither the fixture nor its preferences reach real users.
        isolated=out/"update-fixture-home"
        isolated.mkdir(exist_ok=True)
        if sys.platform=="win32":
            extra_env={"APPDATA":str(isolated)}
            updates=isolated/"diypets"/"updates"
        elif sys.platform=="darwin":
            extra_env={"HOME":str(isolated)}
            updates=isolated/"Library"/"Application Support"/"diypets"/"updates"
        else:
            extra_env={"XDG_DATA_HOME":str(isolated)}
            updates=isolated/"diypets"/"updates"
        updates.mkdir(parents=True,exist_ok=True)
        stamp=int(time.time())
        (updates/"cache.json").write_text(json.dumps({"checked":stamp,"next_check":stamp+86400,
            "latest":"999.0.0","etag":None,"failures":0}))
        try:
            app=App(installed/("diypets-settings"+suffix),args.built_dir/("diypets-settings"+suffix),
                    "DIYPets Settings",out,report,extra_env=extra_env)
            app.ready()
            update_reminder_flow(app,updates)
        except Exception as e:
            import traceback
            failures.append({"app":"update-reminder","error":str(e),"traceback":traceback.format_exc()})
        finally:
            if app:
                app.close()
                app=None
        try:
            runner_update_flow(installed,args.built_dir.resolve(),out,report,suffix,extra_env,updates)
            updater_idle_measurement(installed,args.built_dir.resolve(),out,report,suffix,extra_env,updates)
        except Exception as e:
            import traceback
            failures.append({"app":"update-runner","error":str(e),"traceback":traceback.format_exc()})
        for stem,title,flow in (("diypets-settings","DIYPets Settings",lambda a:settings_flow(a,settings)),("diypets-creator","DIYPets Studio V3",lambda a:studio_flow(a,installed))):
            try:
                app=App(installed/(stem+suffix),args.built_dir/(stem+suffix),title,out,report)
                app.ready()
                flow(app)
            except Exception as e:
                import traceback
                failures.append({"app":stem,"error":str(e),"traceback":traceback.format_exc()})
                # Capture even if process exited or no probe state is available.
                try:
                    with mss.MSS() as screen:
                        shot=screen.grab(screen.monitors[1])
                        Image.frombytes("RGB",shot.size,shot.rgb).save(out/(stem+"-failure.png"))
                except Exception as capture_error:
                    failures[-1]["capture_error"]=str(capture_error)
            finally:
                if app:
                    app.close()
                    app=None
                (out/"ui-report.json").write_text(json.dumps(report|{"failures":failures},indent=2))
        # Keep custom playback dependent on real exported artwork, but report
        # explicitly if an earlier Creator failure prevented the prerequisite.
        try:
            if not (installed/"assets"/"ci_native_pet"/"deskpet.xml").is_file():
                raise AssertionError("custom playback blocked: Creator did not export the required pack")
            custom_playback(installed,args.built_dir.resolve(),out,report,suffix)
        except Exception as e:
            import traceback
            failures.append({"app":"diypets","error":str(e),"traceback":traceback.format_exc()})
        report["failures"]=failures
        if failures:
            raise AssertionError("; ".join(x["app"]+": "+x["error"] for x in failures))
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
