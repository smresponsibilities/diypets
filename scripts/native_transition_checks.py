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


def macos_transitions(root, gui, proc, capture, screenshot, verify_visible, out):
    """Use actual WindowServer transitions; do not call simulated gestures hardware tests."""
    import tkinter as tk
    from AppKit import NSWorkspace, NSRunningApplication, NSApplicationActivateIgnoringOtherApps
    import numpy as np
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
    try:
        root.update()
        wait_for(witness_visible,"controlled witness not visible before Mission Control")
        capture("macos-before-mission-control")
        # Open the real system Mission Control application. A witness moving
        # away from its original position is required; command exit alone is not proof.
        subprocess.run(["open","-a","Mission Control"],check=True,timeout=10)
        try:
            wait_for(lambda:not witness_visible(),"Mission Control transition not observed")
            capture("macos-mission-control")
        finally:
            gui.press("escape")
        wait_for(witness_visible,"desktop witness did not return from Mission Control")
        capture("macos-after-mission-control")
        results["mission_control"]="passed"
        # F11 is only accepted as Show Desktop if the real witness disappears
        # and returns. Runner shortcuts can be disabled; report that as blocked.
        gui.press("f11")
        try:
            wait_for(lambda:not witness_visible(),"Show Desktop transition not observed")
            capture("macos-show-desktop")
        finally:
            gui.press("f11")
        wait_for(witness_visible,"desktop witness did not return from Show Desktop")
        results["show_desktop"]="passed"
    finally:
        witness.destroy()
        root.update()
    verify_visible("macos-after-system-transitions")
    results["post_transition_artwork"]="passed"
    return results
