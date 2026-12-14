"""Native transition tests with explicit, independently observed preconditions."""
import os
import signal
import subprocess
import time


def wait_for(predicate, label, timeout=8):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        if predicate():
            return
        time.sleep(.1)
    raise AssertionError(label)


def linux_compositor_cycle(proc, native_bounds, title, capture, verify_visible, out):
    """Stop the actual CI compositor, require hide and recover the same PID."""
    from Xlib.display import Display
    d=Display()
    atom=d.intern_atom("_NET_WM_CM_S"+str(d.get_default_screen()))
    pid=int(os.environ["DIYPETS_TEST_COMPOSITOR_PID"])
    def owner():
        return bool(d.get_selection_owner(atom))
    def mapped():
        if proc.poll() is not None:
            raise AssertionError("runner exited during compositor transition")
        try:
            native_bounds(proc.pid,title)
            return True
        except AssertionError:
            return False
    replacement=None
    log=None
    try:
        assert owner() and mapped(), "compositor and mapped pet required before loss"
        capture("x11-before-compositor-loss")
        os.kill(pid,signal.SIGTERM)
        wait_for(lambda:not owner(),"compositor did not release X11 selection")
        wait_for(lambda:not mapped(),"pet stayed mapped after compositor loss")
        capture("x11-compositor-absent")
        # Ensure the window isn't periodically shown while no compositor exists.
        for _ in range(10):
            assert not mapped(), "pet remapped without compositor"
            time.sleep(.1)
        log=(out/"picom-restart.log").open("wb")
        replacement=subprocess.Popen(["picom","--backend","xrender","--no-vsync","--config","/dev/null"],stdout=log,stderr=subprocess.STDOUT)
        wait_for(owner,"replacement compositor failed to acquire selection")
        wait_for(mapped,"same runner did not restore its pet after compositor restart")
        verify_visible("x11-compositor-restored")
        return {"status":"passed","pid":proc.pid,"hidden_without_compositor":True,"visible_after_restart":True}
    finally:
        d.close()
        if replacement is not None:
            replacement.terminate()
            try: replacement.wait(timeout=5)
            except subprocess.TimeoutExpired: replacement.kill();replacement.wait(timeout=5)
        if log:log.close()


def macos_transitions(root, gui, proc, capture, screenshot, verify_visible, verify_onscreen, out):
    """Use actual WindowServer transitions; do not call simulated gestures hardware tests."""
    import tkinter as tk
    import json
    import Quartz as Q
    from PIL import Image
    from native_space_state import classify_space, stable_state
    from AppKit import NSWorkspace, NSRunningApplication, NSApplicationActivateIgnoringOtherApps
    import numpy as np
    import ApplicationServices as AX
    driver=os.environ.get("DIYPETS_TEST_DOCKSWIPE")
    witness=tk.Toplevel(root)
    witness.title("DIYPets transition witness")
    witness.geometry("300x180+100+100")
    witness.configure(background="#ed1268")
    witness.lift()
    root.update()
    def frontmost():
        app=NSWorkspace.sharedWorkspace().frontmostApplication()
        return int(app.processIdentifier()) if app is not None else -1
    # Activate a known real app, then require it to retain focus while the pet runs.
    app=NSRunningApplication.runningApplicationWithProcessIdentifier_(os.getpid())
    witness.focus_force()
    root.update()
    app.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
    wait_for(lambda:frontmost()==os.getpid(),"test witness could not take macOS foreground")
    for _ in range(15):
        root.update()
        assert proc.poll() is None and frontmost()==os.getpid(),"pet stole application focus"
        time.sleep(.1)
    results={"focus_retention":"passed"}
    def witness_visible():
        im=screenshot()
        sx=im.width/gui.size()[0];sy=im.height/gui.size()[1]
        x=round((witness.winfo_rootx()+witness.winfo_width()/2)*sx)
        y=round((witness.winfo_rooty()+witness.winfo_height()/2)*sy)
        crop=np.asarray(im.crop((x-8,y-8,x+8,y+8)).convert("RGB"),dtype=np.int16)
        return float((np.max(np.abs(crop-[237,18,104]),axis=2)<35).mean())>.85
    def stable_witness(visible, label, timeout=12):
        # A single pixel miss during an animation is not a settled transition.
        assert stable_state(lambda: "home" if witness_visible() else "away",
                            "home" if visible else "away",
                            timeout=timeout, dwell=.7), label
    def swipe(preset):
        if not driver:
            raise AssertionError("test-only dock-swipe driver not provisioned")
        subprocess.run([driver,preset,"--duration","500","--end-resends","2"],
                       check=True,timeout=15)

    def add_desktop():
        # Direct Accessibility inspection avoids Apple Events automation prompts.
        apps=NSRunningApplication.runningApplicationsWithBundleIdentifier_("com.apple.dock")
        if not apps:
            raise AssertionError("Dock unavailable for Spaces setup")
        dock=AX.AXUIElementCreateApplication(int(apps[0].processIdentifier()))
        def attr(element,name):
            error,value=AX.AXUIElementCopyAttributeValue(element,name,None)
            return value if error==0 else None
        def find_add():
            queue=[(dock,0)]
            visited=0
            while queue and visited<500:
                element,depth=queue.pop(0)
                visited+=1
                ident=attr(element,"AXIdentifier")
                desc=attr(element,"AXDescription")
                if ident=="mc.spaces.add" or (isinstance(desc,str) and desc.casefold()=="add desktop"):
                    return element
                if depth<8:
                    queue.extend((child,depth+1) for child in (attr(element,"AXChildren") or []))
            return None
        subprocess.run(["open","-a","Mission Control"],check=True,timeout=10)
        try:
            gui.moveTo(gui.size()[0]//2,5)
            deadline=time.monotonic()+8
            while time.monotonic()<deadline:
                button=find_add()
                if button is not None:
                    assert AX.AXUIElementPerformAction(button,"AXPress")==0,"cannot add test Space"
                    time.sleep(.5)
                    return
                time.sleep(.25)
            raise AssertionError("Mission Control Add Desktop AX element not found")
        finally:
            gui.press("escape")

    try:
        root.update()
        stable_witness(True,"controlled witness not visible before Mission Control")
        capture("macos-before-mission-control")
        # Open the real system Mission Control application. A witness moving
        # away from its original position is required; command exit alone is not proof.
        subprocess.run(["open","-a","Mission Control"],check=True,timeout=10)
        try:
            stable_witness(False,"Mission Control transition not observed")
            capture("macos-mission-control")
            verify_onscreen("macos-mission-control-artwork")
        finally:
            gui.press("escape")
        stable_witness(True,"desktop witness did not return from Mission Control")
        capture("macos-after-mission-control")
        results["mission_control"]="passed"
        verify_visible("macos-mission-control-recovered")
        # A separate synthetic Dock gesture tests the OS gesture route (not physical hardware).
        swipe("mission-control")
        try:
            stable_witness(False,"synthetic Mission Control gesture not observed")
            verify_onscreen("macos-synthetic-mission-control")
        finally:
            gui.press("escape")
        stable_witness(True,"witness did not return after synthetic Mission Control")
        verify_visible("macos-synthetic-mission-control-recovered")
        results["synthetic_mission_control"]="passed"

        # New Space provisioning is confined to this disposable hosted desktop.
        add_desktop()
        stable_witness(True,"witness did not return from Space provisioning")
        # Capture the witness identity and original screen position once.
        # A transient pixel miss during a cancelled swipe is not a Space change.
        def window_ids(options, identify=False):
            windows=Q.CGWindowListCopyWindowInfo(options,Q.kCGNullWindowID)
            assert windows is not None,"WindowServer window list unavailable"
            return {int(w["kCGWindowNumber"]) for w in windows if w.get("kCGWindowOwnerPID")==os.getpid()
                    and (not identify or w.get("kCGWindowName")=="DIYPets transition witness")}
        ids=window_ids(Q.kCGWindowListOptionOnScreenOnly, identify=True)
        assert len(ids)==1,"cannot identify unique original Space witness"
        witness_id=next(iter(ids))
        im=screenshot()
        center=(round((witness.winfo_rootx()+witness.winfo_width()/2)*im.width/gui.size()[0]),
                round((witness.winfo_rooty()+witness.winfo_height()/2)*im.height/gui.size()[1]))
        trace=[]
        def membership():
            return witness_id in window_ids(Q.kCGWindowListOptionOnScreenOnly)
        def observe():
            root.update()
            before=membership()
            image=screenshot()
            after=membership()
            exists=witness_id in window_ids(Q.kCGWindowListOptionAll)
            state=classify_space(image,center,before,after,exists)
            trace.append({"time":time.monotonic(),"before":before,"after":after,"exists":exists,"state":state})
            return state
        def persist():
            (out/"macos-space-observations.json").write_text(json.dumps(trace,indent=2))
        direction=None
        repeats=int(os.environ.get("DIYPETS_TEST_SPACE_REPEATS","1"))
        assert 1<=repeats<=10,"invalid Space repeat count"
        cycles=[]
        try:
            for i in range(1,repeats+1):
                assert stable_state(observe,"home"),"original witness not stably visible before swipe"
                if direction is None:
                    for candidate in ("space-right","space-left"):
                        swipe(candidate)
                        if stable_state(observe,"away",timeout=6):
                            direction=candidate
                            break
                        assert stable_state(observe,"home"),"ambiguous Space transition; refusing another swipe"
                    assert direction is not None,"no stable actual Spaces transition after synthetic swipe"
                else:
                    swipe(direction)
                    assert stable_state(observe,"away"),"repeat swipe did not reach another Space"
                suffix="" if i==1 else f"-{i:02}"
                away_label="macos-synthetic-space-away"+suffix
                home_label="macos-synthetic-space-recovered"+suffix
                try:
                    verify_onscreen(away_label)
                    # Reject screenshots where the supposedly absent witness
                    # was actually present, including the historical failure.
                    with Image.open(out/(away_label+".png")) as image:
                        assert classify_space(image,center,False,False,True)=="away","away artwork captured the original witness"
                    assert stable_state(observe,"away"),"Space changed while verifying away artwork"
                finally:
                    swipe("space-left" if direction=="space-right" else "space-right")
                assert stable_state(observe,"home"),"witness did not stably return to original Space"
                verify_visible(home_label)
                with Image.open(out/(home_label+".png")) as image:
                    assert classify_space(image,center,True,True,True)=="home","return screenshot missing original witness"
                cycles.append({"trial":i,"direction":direction,"away":away_label+".png","home":home_label+".png","status":"passed"})
                (out/"macos-space-cycles.json").write_text(json.dumps(cycles,indent=2))
        finally:
            persist()
            if len(cycles)!=repeats:
                screenshot().save(out/"macos-space-failure.png")
        results["space_cycles"]=cycles
        results["synthetic_spaces_switch"]="passed"

        # Confirm the real witness moves out of the way and the pet stays visible.
        swipe("show-desktop")
        try:
            stable_witness(False,"Show Desktop transition not observed")
            capture("macos-show-desktop")
            verify_onscreen("macos-synthetic-show-desktop")
        finally:
            gui.press("f11")
            time.sleep(.4)
            if not witness_visible():
                gui.press("escape")
        stable_witness(True,"desktop witness did not return from Show Desktop")
        results["synthetic_show_desktop"]="passed"
    finally:
        witness.destroy()
        root.update()
    verify_visible("macos-after-system-transitions")
    results["post_transition_artwork"]="passed"
    return results
