#!/usr/bin/env python3
"""Run the installed runner against a real composited desktop, never an offscreen sprite preview."""
import argparse, ctypes, hashlib, json, os, platform, subprocess, sys, time, traceback, threading, shutil
from pathlib import Path
from datetime import datetime, timezone
from PIL import Image
from native_visual_oracle import motion, test_negative_controls, sprite_tiles
from native_capture_registration import registered_capture, RegistrationError
from native_drag_target import interior_grab
from native_transition_checks import linux_compositor_cycle, macos_transitions
from native_opaque_artwork import opaque_artwork
from native_backdrop import require_backdrop

PETS=("highland_cow","dog","polar_bear","goat","stegosaurus")
_x11_windows=None
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def stamp():
    return datetime.now(timezone.utc).isoformat()
def native_window(pid, title):
    if sys.platform=="win32":
        from ctypes import wintypes as W
        u=ctypes.windll.user32
        found=[]
        @ctypes.WINFUNCTYPE(W.BOOL,W.HWND,W.LPARAM)
        def visit(hwnd,_):
            owner=W.DWORD()
            u.GetWindowThreadProcessId(hwnd,ctypes.byref(owner))
            buf=ctypes.create_unicode_buffer(512)
            u.GetWindowTextW(hwnd,buf,len(buf))
            if owner.value==pid and u.IsWindowVisible(hwnd) and buf.value==title:
                rect=W.RECT()
                if u.GetWindowRect(hwnd,ctypes.byref(rect)):
                    found.append((rect.left,rect.top,rect.right-rect.left,rect.bottom-rect.top))
            return True
        u.EnumWindows(visit,0)
    elif sys.platform=="darwin":
        import Quartz as Q
        found=[]
        for win in Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly,Q.kCGNullWindowID) or []:
            if win.get("kCGWindowOwnerPID")==pid and win.get("kCGWindowName")==title:
                b=win["kCGWindowBounds"]
                found.append(tuple(round(b[k]) for k in ("X","Y","Width","Height")))
    else:
        global _x11_windows
        if _x11_windows is None:
            from native_x11_window import X11Windows
            _x11_windows=X11Windows()
        return _x11_windows.bounds(pid,title)
    if len(found)!=1:
        raise AssertionError(f"expected one visible window for pid={pid} {title!r}, got {found}")
    return found[0]

class DesktopRecording:
    """Sample the actual primary desktop continuously while the real input runs."""
    def __init__(self,out):
        self.out=out
        self.stop=threading.Event()
        self.timestamps=[]
        self.events=[]
        self.error=None
        self.thread=threading.Thread(target=self.run,daemon=True)
        self.folder=out/"recording-frames"
        self.folder.mkdir(exist_ok=True)
        self.start=time.monotonic()
        self.thread.start()
    def event(self,name):
        self.events.append({"time_seconds":time.monotonic()-self.start,"event":name})
    def run(self):
        try:
            import mss
            with mss.MSS() as screen:
                mon=screen.monitors[1]
                while not self.stop.is_set():
                    t=time.monotonic()
                    shot=screen.grab(mon)
                    im=Image.frombytes("RGB",shot.size,shot.rgb)
                    im.thumbnail((960,720),Image.Resampling.LANCZOS)
                    im.save(self.folder/f"{len(self.timestamps):06}.jpg",quality=85)
                    self.timestamps.append(time.monotonic()-self.start)
                    self.stop.wait(max(0,.125-(time.monotonic()-t)))
        except Exception as e:
            self.error=str(e)
    def finish(self):
        self.stop.set()
        self.thread.join(timeout=10)
        (self.out/"visual-timeline.json").write_text(json.dumps({"frames":self.timestamps,"events":self.events,"error":self.error},indent=2))
        if self.thread.is_alive() or self.error or len(self.timestamps)<8:
            raise RuntimeError(f"desktop recording unavailable: {self.error}")
        import imageio_ffmpeg
        ffmpeg=imageio_ffmpeg.get_ffmpeg_exe()
        concat=self.folder/"frames.txt"
        with concat.open("w",encoding="utf-8") as fp:
            for i,t in enumerate(self.timestamps):
                fp.write(f"file '{i:06}.jpg'\n")
                if i+1<len(self.timestamps):
                    fp.write(f"duration {max(.001,self.timestamps[i+1]-t):.6f}\n")
            fp.write(f"file '{len(self.timestamps)-1:06}.jpg'\n")
        movie=self.out/"full-interaction-run.mp4"
        subprocess.run([ffmpeg,"-y","-loglevel","error","-f","concat","-safe","0","-i",str(concat),
                        "-vf","fps=12,scale=trunc(iw/2)*2:trunc(ih/2)*2","-c:v","libx264","-pix_fmt","yuv420p",
                        str(movie)],check=True,timeout=90)
        subprocess.run([ffmpeg,"-y","-loglevel","error","-i",str(movie),"-vf","fps=6,scale=480:-1",
                        "-t","25",str(self.out/"desktop-recording-preview.gif")],check=True,timeout=90)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--installed",type=Path,required=True)
    ap.add_argument("--built",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--commit",required=True)
    ap.add_argument("--pet",choices=PETS,help="Isolate one mascot for baseline/diagnostic evidence")
    args=ap.parse_args()
    out=args.out.resolve(); out.mkdir(parents=True,exist_ok=True)
    report={"commit":args.commit,"os":platform.platform(),"arch":platform.machine(),"started":stamp(),"status":"failed","cases":[],"unverified":["physical trackpad and Stage Manager","native Wayland","physical mixed-DPI and monitor hotplug","all animation states and partial alpha","clean tray quit","baseline performance"]}
    proc=None; root=None; log=None; frames=[]; recorder=None; screen=None; spawned_pids=[]
    def write():
        (out/"test-report.json").write_text(json.dumps(report,indent=2))
    try:
        import tkinter as tk
        if sys.platform=="win32":
            ctypes.windll.user32.SetProcessDPIAware()
        if sys.platform=="darwin":
            import Quartz as Q
            import ApplicationServices as AX
            if not Q.CGPreflightScreenCaptureAccess() or not AX.AXIsProcessTrusted():
                report["status"]="blocked"
                raise RuntimeError("macOS native screen capture or Accessibility permission absent")
        import pyautogui as gui
        gui.FAILSAFE=False
        gui.PAUSE=.02
        import mss
        screen=mss.MSS()
        def screenshot():
            shot=screen.grab(screen.monitors[1])
            return Image.frombytes("RGB",shot.size,shot.rgb)
        exe=args.installed.resolve()
        report["built_sha256"]=sha(args.built)
        report["installed_sha256"]=sha(exe)
        if report["built_sha256"]!=report["installed_sha256"]:
            raise AssertionError("installed binary differs from built binary")
        report["version"]=subprocess.check_output([str(exe),"--version"],cwd=exe.parent,text=True,timeout=10).strip()
        report["negative_controls"]=test_negative_controls()
        report["display"]=list(gui.size())
        report["backend"]="Cocoa" if sys.platform=="darwin" else ("Win32" if sys.platform=="win32" else "X11")
        if sys.platform.startswith("linux"):
            report["x11_info"]=subprocess.check_output(["xdpyinfo"],text=True,timeout=10)[:12000]
            # Probe actual compositing selection; Xvfb alone is insufficient.
            import Xlib.display
            display=Xlib.display.Display()
            atom=display.intern_atom("_NET_WM_CM_S"+str(display.get_default_screen()))
            if not display.get_selection_owner(atom):
                report["status"]="blocked"
                raise RuntimeError("no X11 compositing manager")
        root=tk.Tk()
        root.title("DIYPets acceptance background")
        root.overrideredirect(True)
        sw,sh=gui.size()
        root.geometry(f"{sw}x{sh}+0+0")
        canvas=tk.Canvas(root,highlightthickness=0)
        canvas.pack(fill="both",expand=True)
        root.update()
        recorder=DesktopRecording(out)
        def paint(color):
            canvas.delete("all")
            canvas.configure(background=color)
            root.update()
            if sys.platform.startswith("linux"):
                root.lower()
                root.update()
            time.sleep(.5)
            return screenshot()
        def capture(name):
            img=screenshot()
            img.save(out/(name+".png"))
            frames.append(img.copy())
            return img
        def find(pid,title,timeout=12):
            until=time.monotonic()+timeout
            while time.monotonic()<until:
                root.update()
                if proc.poll() is not None: raise AssertionError(f"runner exited prematurely: pid={proc.pid}, status={proc.returncode}")
                try: return native_window(pid,title)
                except AssertionError: time.sleep(.15)
            raise AssertionError(f"no visible native window: {title}")
        def scale(rect,img):
            sx=img.width/sw; sy=img.height/sh
            x,y,w,h=rect
            return tuple(round(v*f) for v,f in zip(rect,(sx,sy,sx,sy)))
        for pet in ((args.pet,) if args.pet else PETS):
            dark_base=paint("#182d49")
            dark_base.save(out/(pet+"-baseline-dark.png"))
            require_backdrop(dark_base,(24,45,73))
            baseline=paint("#e2b06a")
            tiles=sprite_tiles(exe.parent/"assets"/pet/"deskpet.xml")
            baseline.save(out/(pet+"-baseline-light.png"))
            require_backdrop(baseline,(226,176,106))
            settings=exe.parent/"settings.toml"
            settings.write_text(f'pet_pack = "{pet}"\npet_size = 128\nwalk_speed = 14\nclick_through = false\nalways_on_top = true\nclimb_windows = false\nauto_hide_fullscreen = false\n',encoding="utf-8")
            log=open(out/(pet+"-native-app.log"),"wb")
            proc=subprocess.Popen([str(exe)],cwd=exe.parent,stdout=log,stderr=subprocess.STDOUT)
            spawned_pids.append(proc.pid)
            title="diypets - "+pet
            recorder.event(pet+": installed runner launched")
            find(proc.pid,title)
            if sys.platform.startswith("linux"):
                # Openbox can stack an override-redirect Tk window over an
                # otherwise valid always-on-top ARGB client.
                root.lower()
                root.update()
            time.sleep(.5)
            recorder.event(pet+": autonomous animation")
            trace=[]
            deadline=time.monotonic()+45
            n=0
            rejected_registration=0
            while time.monotonic()<deadline:
                n+=1
                # Bounds bracket the capture. A moving window may cross pixels between
                # reads; reject badly misregistered samples instead of passing them.
                r1=find(proc.pid,title,2)
                im=screenshot()
                r2=find(proc.pid,title,2)
                try:
                    rect,stats,artwork=registered_capture(baseline,im,scale(r1,im),scale(r2,im),tiles)
                except RegistrationError:
                    rejected_registration+=1
                    if rejected_registration in (1,20):
                        im.save(out/(f"{pet}-unregistered-{rejected_registration}.png"))
                    time.sleep(.03)
                    continue
                except AssertionError:
                    im.save(out/(f"{pet}-fatal-artwork.png"))
                    (out/(f"{pet}-fatal-artwork.json")).write_text(json.dumps({"native_before":list(r1),"native_after":list(r2),"pixel_before":list(scale(r1,im)),"pixel_after":list(scale(r2,im))},indent=2))
                    raise
                x,y,w,h=rect
                crop=im.crop((x,y,x+w,y+h))
                trace.append({"time":stamp(),"rect":list(rect),"native_before":list(r1),"native_after":list(r2),"crop_hash":hashlib.sha256(crop.tobytes()).hexdigest(),"artwork":artwork,**stats})
                if len(trace) in (1,8,16,24): frames.append(im.resize((640,round(im.height*640/im.width))))
                if len(trace) in (1,8,16,24): im.save(out/(f"{pet}-motion-{n:02}.png"))
                if len(trace)>=24:
                    try:
                        motion(trace)
                    except AssertionError:
                        pass
                    else:
                        break
                time.sleep(.12)
            (out/(pet+"-motion-trace.json")).write_text(json.dumps({"samples":trace,"rejected_registration":rejected_registration},indent=2))
            motion_result=motion(trace)
            # Actual native mouse input (not a direct state-machine call).
            drag_attempts=[]
            for attempt in range(3):
                for _ in range(40):
                    r1=find(proc.pid,title)
                    shot=screenshot()
                    r2=find(proc.pid,title)
                    try:
                        pixel_rect,_,_=registered_capture(baseline,shot,scale(r1,shot),scale(r2,shot),tiles)
                    except RegistrationError:
                        continue
                    ox,oy=interior_grab(baseline,shot,pixel_rect)
                    x,y,w,h=find(proc.pid,title)
                    grab_x=x+round(ox*w/pixel_rect[2])
                    grab_y=y+round(oy*h/pixel_rect[3])
                    break
                else:
                    raise AssertionError("could not identify visible sprite pixels before drag")
                recorder.event(pet+f": native mouse drag attempt {attempt+1}")
                gui.moveTo(grab_x,grab_y,_pause=False)
                gui.mouseDown(_pause=False)
                try:
                    target_x=max(100,min(sw-100,grab_x+(180 if grab_x<sw//2 else -180)))
                    target_y=max(120,grab_y-150)
                    gui.moveTo(target_x,target_y,duration=.8)
                    capture(pet+f"-drag-attempt-{attempt+1}")
                    dragged=find(proc.pid,title)
                    followed=(abs(dragged[1]-y)>=30 and
                        dragged[0]<=target_x<=dragged[0]+dragged[2] and
                        dragged[1]<=target_y<=dragged[1]+dragged[3])
                    drag_attempts.append({"before":[x,y,w,h],"grab":[grab_x,grab_y],"pointer":[target_x,target_y],"during":list(dragged),"followed":followed})
                finally:
                    gui.mouseUp()
                (out/(pet+"-drag-attempts.json")).write_text(json.dumps(drag_attempts,indent=2))
                if followed:
                    break
            else:
                raise AssertionError(f"native drag did not follow visible sprite hit target after three attempts: {drag_attempts}")
            recorder.event(pet+": native mouse released")
            capture(pet+"-release")
            # Record the actual app over a second background. The test window
            # stays behind the always-on-top pet; do not capture its private surface.
            recorder.event(pet+": dark background")
            dark=paint("#182d49")
            # Use the actual pre-launch capture, not a synthesized backdrop.
            if dark.getpixel((dark.width//2,dark.height//3))[:3] != dark_base.getpixel((dark.width//2,dark.height//3))[:3]:
                raise AssertionError("controlled dark background not visible")
            for _ in range(30):
                r1=find(proc.pid,title)
                dark=screenshot()
                r2=find(proc.pid,title)
                try:
                    _,stats_dark,artwork=registered_capture(dark_base,dark,scale(r1,dark),scale(r2,dark),tiles)
                except RegistrationError:
                    time.sleep(.03)
                else:
                    stats_dark["artwork"]=artwork
                    break
            else: raise AssertionError("unable to register dark-background capture")
            dark.save(out/(pet+"-transparent-dark.png")); frames.append(dark)
            # Change settings in the installed app's real data directory, wait
            # for the production watcher, then assert the native window resizes.
            before_resize=find(proc.pid,title)
            recorder.event(pet+": settings resize requested")
            settings.write_text(settings.read_text().replace("pet_size = 128","pet_size = 160"))
            until=time.monotonic()+8
            while time.monotonic()<until:
                resized=find(proc.pid,title,2)
                if resized[2]>=before_resize[2]+20: break
                time.sleep(.2)
            else: raise AssertionError("settings reload did not resize the native window")
            capture(pet+"-resized")
            report["cases"].append({"pet":pet,"status":"passed","motion":motion_result,"trace":trace,"drag":{"before":[x,y,w,h],"during":list(dragged),"attempts":drag_attempts},"dark":stats_dark,"resized":list(resized)})
            # Extra real system transitions run on the last mascot, so no
            # subsequent test can accidentally rely on a changed desktop state.
            if pet == PETS[-1] and sys.platform in ("darwin", "linux"):
                def verify_visible(label):
                    current=paint("#182d49")
                    deadline=time.monotonic()+10
                    while time.monotonic()<deadline:
                        r1=find(proc.pid,title,2)
                        current=screenshot()
                        r2=find(proc.pid,title,2)
                        try:
                            rect,stats,art=registered_capture(dark_base,current,scale(r1,current),scale(r2,current),tiles)
                        except RegistrationError:
                            time.sleep(.1)
                            continue
                        current.save(out/(label+".png"))
                        return
                    raise AssertionError("no registered visible artwork after "+label)
                recorder.event(pet+": native system transitions")
                if sys.platform=="darwin":
                    def verify_onscreen(label):
                        deadline=time.monotonic()+4
                        last=None
                        while time.monotonic()<deadline:
                            try:
                                r1=native_window(proc.pid,title)
                                im=screenshot()
                                r2=native_window(proc.pid,title)
                                for candidate in (r1,r2):
                                    try:
                                        art=opaque_artwork(im,scale(candidate,im),tiles)
                                    except AssertionError as exc:
                                        last=exc
                                        continue
                                    im.save(out/(label+".png"))
                                    return art
                            except AssertionError as exc:
                                last=exc
                            time.sleep(.1)
                        # Preserve the failing desktop before the transition's
                        # finally block closes Mission Control or switches Space.
                        # Metadata is diagnostic only; it cannot certify artwork.
                        try:
                            screenshot().save(out/(label+"-failure.png"))
                            import Quartz as Q
                            windows=Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly,Q.kCGNullWindowID) or []
                            evidence=[{k:w.get(k) for k in ("kCGWindowNumber","kCGWindowOwnerPID","kCGWindowOwnerName","kCGWindowName","kCGWindowLayer","kCGWindowAlpha","kCGWindowBounds")} for w in windows]
                            (out/(label+"-windows.json")).write_text(json.dumps(evidence,indent=2,default=str))
                        except Exception as exc:
                            print(f"{label}: diagnostic capture unavailable: {exc}",flush=True)
                        raise AssertionError(f"{label}: pet not visibly present: {last}")
                    report["system_transitions"]=macos_transitions(root,gui,proc,capture,screenshot,verify_visible,verify_onscreen,out)
                else:
                    report["system_transitions"]=linux_compositor_cycle(proc,native_window,title,capture,verify_visible,out)
            # Terminate only the process started by this harness; clean tray quit
            # is deliberately not claimed by this test.
            proc.terminate()
            proc.wait(timeout=10)
            proc=None; log.close(); log=None
            write()
        report["status"]="passed"
    except Exception as e:
        report["error"]=str(e)
        report["traceback"]=traceback.format_exc()
        raise
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=5)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=5)
        if log: log.close()
        if screen: screen.close()
        if _x11_windows is not None: _x11_windows.close()
        # Release Rust diagnostics are written to rotating files, not stderr.
        if sys.platform=="win32":
            logdir=Path(os.environ.get("APPDATA",str(Path.home())))/"diypets"/"logs"
        elif sys.platform=="darwin":
            logdir=Path.home()/"Library"/"Application Support"/"diypets"/"logs"
        else:
            logdir=Path.home()/".local"/"share"/"diypets"/"logs"
        for pid in spawned_pids:
            for source in logdir.glob(f"diypets-*-{pid}.log"):
                shutil.copy2(source,out/source.name)
                if report["status"]!="passed":
                    print(source.name,source.read_text(errors="replace")[-12000:],file=sys.stderr)
        if root:
            try: root.destroy()
            except Exception: pass
        if frames:
            # Recorded full-desktop screenshot samples, not exported sprite frames.
            small=[im.resize((640,round(im.height*640/im.width))) for im in frames]
            small[0].save(out/"actual-desktop-samples.gif",save_all=True,append_images=small[1:],duration=150,loop=0)
        if recorder:
            try: recorder.finish()
            except Exception as e:
                report["recording_error"]=str(e)
                if report["status"]=="passed": report["status"]="failed"
        report["finished"]=stamp()
        write()
        (out/"checksums.sha256").write_text("".join(f"{sha(p)}  {p.name}\n" for p in sorted(out.iterdir()) if p.is_file() and p.name!="checksums.sha256"))
        if report["status"]!="passed" and not report.get("traceback"):
            raise RuntimeError("desktop acceptance or recording failed")
if __name__=="__main__":
    main()
