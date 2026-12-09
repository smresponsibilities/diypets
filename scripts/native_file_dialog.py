"""Exercise the real OS file picker, never replace its return value."""
import ctypes
import json
import subprocess
import sys
import time
from pathlib import Path


def active_dialog(pid,title):
    if sys.platform=="win32":
        from ctypes import wintypes as W
        u=ctypes.windll.user32
        u.GetForegroundWindow.restype=W.HWND
        hwnd=u.GetForegroundWindow()
        name=ctypes.create_unicode_buffer(512)
        cls=ctypes.create_unicode_buffer(128)
        owner=W.DWORD()
        u.GetWindowThreadProcessId(hwnd,ctypes.byref(owner))
        u.GetWindowTextW(hwnd,name,len(name))
        u.GetClassNameW(hwnd,cls,len(cls))
        return owner.value==pid and cls.value=="#32770" and title in name.value
    if sys.platform=="darwin":
        import ApplicationServices as AX
        element=AX.AXUIElementCreateApplication(pid)
        def value(obj,name):
            error,v=AX.AXUIElementCopyAttributeValue(obj,name,None)
            return v if error==0 else None
        focused=value(element,"AXFocusedWindow")
        if focused is None:
            return False
        queue=[(focused,0)]
        for _ in range(160):
            if not queue:break
            item,depth=queue.pop(0)
            role=value(item,"AXRole")
            label=value(item,"AXTitle")
            subrole=value(item,"AXSubrole")
            if role=="AXSheet" or (role=="AXWindow" and (subrole in ("AXDialog","AXSystemDialog") or title==label)):
                return True
            if depth<4:
                queue.extend((x,depth+1) for x in (value(item,"AXChildren") or []))
        return False
    from Xlib import Xatom
    from Xlib.display import Display
    d=Display()
    try:
        root=d.screen().root
        active=root.get_full_property(d.intern_atom("_NET_ACTIVE_WINDOW"),Xatom.WINDOW)
        if not active or not len(active.value):return False
        win=d.create_resource_object("window",int(active.value[0]))
        name=win.get_full_property(d.intern_atom("_NET_WM_NAME"),d.intern_atom("UTF8_STRING"))
        label=name.value if name else win.get_wm_name()
        if isinstance(label,bytes):label=label.decode(errors="replace")
        # RFD's Zenity fallback can ignore set_title (observed CI title:
        # "zenity"). Require an active mapped window and process ancestry.
        if win.get_attributes().map_state != 2:
            return False
        owner=win.get_full_property(d.intern_atom("_NET_WM_PID"),Xatom.CARDINAL)
        if not owner or not len(owner.value):
            return False
        p=int(owner.value[0])
        if p==pid:
            return isinstance(label,str) and title in label
        try:
            command=Path(f"/proc/{p}/comm").read_text().strip()
            if command not in ("zenity","kdialog"):
                return False
            for _ in range(16):
                stat=Path(f"/proc/{p}/stat").read_text()
                p=int(stat.rsplit(")",1)[1].split()[1])
                if p==pid:
                    return True
                if p<=1:
                    break
        except (OSError,ValueError,IndexError):
            return False
        return False
    finally:
        d.close()


def wait(predicate,description,timeout=20):
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        result=predicate()
        if result:return result
        time.sleep(.12)
    raise AssertionError(description)


def native_button(pid,title,labels,gui):
    """Act on a visible native dialog button, not a guessed keystroke."""
    if sys.platform=="win32":
        from ctypes import wintypes as W
        u=ctypes.windll.user32
        u.GetForegroundWindow.restype=W.HWND
        hwnd=u.GetForegroundWindow()
        assert active_dialog(pid,title),"native Windows dialog lost focus"
        candidates=[]
        @ctypes.WINFUNCTYPE(W.BOOL,W.HWND,W.LPARAM)
        def visit(child,_):
            label=ctypes.create_unicode_buffer(256)
            cls=ctypes.create_unicode_buffer(64)
            u.GetWindowTextW(child,label,len(label))
            u.GetClassNameW(child,cls,len(cls))
            if cls.value=="Button" and label.value.replace("&","").strip().casefold() in labels and u.IsWindowVisible(child) and u.IsWindowEnabled(child):
                r=W.RECT()
                if u.GetWindowRect(child,ctypes.byref(r)):
                    candidates.append(((r.left+r.right)//2,(r.top+r.bottom)//2))
            return True
        u.EnumChildWindows(hwnd,visit,0)
        assert len(candidates)==1,f"expected one native button {labels}: {candidates}"
        gui.moveTo(*candidates[0])
        time.sleep(.12)
        gui.mouseDown()
        time.sleep(.10)
        gui.mouseUp()
        return
    if sys.platform=="darwin":
        import ApplicationServices as AX
        element=AX.AXUIElementCreateApplication(pid)
        def value(obj,name):
            error,v=AX.AXUIElementCopyAttributeValue(obj,name,None)
            return v if error==0 else None
        focused=value(element,"AXFocusedWindow")
        assert focused is not None and active_dialog(pid,title),"native Mac dialog lost focus"
        queue=[(focused,0)]
        for _ in range(320):
            if not queue:break
            item,depth=queue.pop(0)
            role=value(item,"AXRole")
            label=value(item,"AXTitle")
            if role=="AXButton" and isinstance(label,str) and label.casefold() in labels and value(item,"AXEnabled"):
                assert AX.AXUIElementPerformAction(item,"AXPress")==0,"native Mac button failed"
                return
            if depth<8:
                queue.extend((x,depth+1) for x in (value(item,"AXChildren") or []))
        raise AssertionError(f"native Mac button not found: {labels}")
    raise AssertionError("native_button is only for Windows and macOS")


def paste_text(gui,text):
    # Paste the path as one edit. Character-by-character entry races GTK
    # completion and produced a real "...jsonme/" pathname in CI.
    if sys.platform=="darwin":
        subprocess.run(["pbcopy"],input=text.encode(),check=True,timeout=5)
        gui.hotkey("command","v")
    elif sys.platform=="win32":
        subprocess.run(["clip.exe"],input=text.encode("utf-16le"),check=True,timeout=5)
        gui.hotkey("ctrl","v")
    else:
        subprocess.run(["xclip","-selection","clipboard","-i"],input=text.encode(),check=True,timeout=5,
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        gui.hotkey("ctrl","v")
    time.sleep(.35)


def exercise(app,key,title,gui,path=None,save=False):
    from PIL import Image
    import mss
    marker=app.out/(str(app.proc.pid)+"-dialog.json")
    marker.unlink(missing_ok=True)
    app.click(key)
    def event(phase):
        try:
            record=json.loads(marker.read_text())
            return record if record["id"]==title and record["phase"]==phase else None
        except (OSError,ValueError):
            return None
    wait(lambda:event("open"),f"{title}: file picker was not invoked")
    wait(lambda:active_dialog(app.proc.pid,title),f"{title}: native file picker never became active")
    with mss.MSS() as screen:
        im=screen.grab(screen.monitors[1])
        Image.frombytes("RGB",im.size,im.rgb).save(app.out/(app.prefix+"-"+key.replace(":","-")+"-dialog.png"))
    if path is None:
        if sys.platform in ("win32","darwin"):
            native_button(app.proc.pid,title,{"cancel"},gui)
        else:
            gui.press("esc")
    else:
        path=Path(path).resolve()
        if sys.platform=="darwin":
            if save:
                gui.hotkey("command","shift","g")
                time.sleep(.6)
                gui.hotkey("command","a")
                paste_text(gui,str(path.parent))
                gui.press("enter");time.sleep(.8)
                gui.hotkey("command","a")
                gui.press("backspace")
                paste_text(gui,path.name)
                native_button(app.proc.pid,title,{"save"},gui)
            else:
                gui.hotkey("command","shift","g")
                time.sleep(.6)
                gui.hotkey("command","a")
                paste_text(gui,str(path))
                gui.press("enter");time.sleep(.8)
                native_button(app.proc.pid,title,{"open"},gui)
        elif sys.platform=="win32":
            gui.hotkey("alt","n")
            time.sleep(.35)
            gui.hotkey("ctrl","a")
            gui.press("backspace")
            paste_text(gui,str(path))
            native_button(app.proc.pid,title,{"save"} if save else {"open"},gui)
        else:
            if not save:
                gui.hotkey("ctrl","l")
                time.sleep(.7)
            gui.press("home")
            gui.keyDown("shift")
            try: gui.press("end")
            finally: gui.keyUp("shift")
            gui.press("backspace")
            paste_text(gui,str(path))
            gui.press("enter")
    closed=wait(lambda:event("closed"),f"{title}: picker did not return")
    selected=closed["selected"]
    if path is None:
        assert selected is None, f"{title}: cancellation selected a file"
    else:
        assert selected is not None and Path(selected).resolve()==path, f"{title}: wrong file {selected!r}"
    app.wait(lambda s:s["frame"]>closed["frame"],f"{title}: app did not resume after native dialog")
    return closed


def native_close(app,gui):
    if sys.platform=="darwin":
        import ApplicationServices as AX
        element=AX.AXUIElementCreateApplication(app.proc.pid)
        def value(obj,name):
            error,v=AX.AXUIElementCopyAttributeValue(obj,name,None)
            return v if error==0 else None
        window=value(element,"AXFocusedWindow")
        assert window is not None,"no focused macOS window"
        close=value(window,"AXCloseButton")
        assert close is not None and AX.AXUIElementPerformAction(close,"AXPress")==0,"native close button failed"
    else:
        gui.hotkey("alt","f4")
