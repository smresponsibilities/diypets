"""Exercise the real OS file picker, never replace its return value."""
import ctypes
import json
import subprocess
import sys
import time
from pathlib import Path
from native_readiness import stable_ready, selected_exact, unique_mac_action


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


def mac_controls(pid):
    """Read the focused native panel and its accessibility descendants."""
    import ApplicationServices as AX
    element=AX.AXUIElementCreateApplication(pid)
    def value(obj,name):
        error,v=AX.AXUIElementCopyAttributeValue(obj,name,None)
        return v if error==0 else None
    focused=value(element,"AXFocusedWindow")
    if focused is None:
        return AX,value,[]
    queue=[(focused,0)]
    controls=[]
    for _ in range(600):
        if not queue:break
        item,depth=queue.pop(0)
        controls.append(item)
        if depth<12:
            queue.extend((x,depth+1) for x in (value(item,"AXChildren") or []))
    return AX,value,controls


def mac_panel_ready(pid,title,observed):
    """Use the owned focused AX dialog and its actual enabled Cancel control.

    NSWorkspace activation and the entire changing browser subtree are not
    reliable panel identifiers for an unbundled hosted executable. An Open
    button is legitimately disabled before a file is chosen.
    """
    started=time.monotonic()
    owned=active_dialog(pid,title)
    observed.clear()
    observed["owned_focused_dialog"]=owned
    if not owned:
        return None
    AX,value,items=mac_controls(pid)
    cancel=unique_mac_action(items,value,{"cancel"})
    observed["control_count"]=len(items)
    observed["buttons"]=[(str(value(item,"AXTitle") or ""),bool(value(item,"AXEnabled")))
                          for item in items if value(item,"AXRole")=="AXButton"]
    observed["unique_enabled_cancel"]=cancel is not None
    observed["sample_seconds"]=round(time.monotonic()-started,3)
    return (pid,title,"cancel-ready") if cancel is not None else None


def wait_mac_panel(pid,title):
    observed={}
    try:
        # AX traversals are synchronous cross-process calls. Permit slower
        # observations but still require fresh repeated matching samples.
        stable_ready(lambda:mac_panel_ready(pid,title,observed),timeout=25,max_gap=3.)
    except AssertionError as exc:
        raise AssertionError(f"{title}: {exc}; AX observations: {observed}") from exc


def mac_selected_path(pid,path):
    AX,value,items=mac_controls(pid)
    selected=[]
    for item in items:
        if value(item,"AXRole") not in ("AXTable","AXOutline","AXList","AXBrowser"):
            continue
        for key in ("AXSelectedRows","AXSelectedChildren"):
            for row in value(item,key) or []:
                if value(row,"AXRole") not in ("AXRow","AXCell","AXStaticText","AXUIElement"):
                    continue
                if row not in selected:
                    selected.append(row)
    records=[]
    for row in selected:
        names=[]
        url=None
        queue=[(row,0)]
        for _ in range(40):
            if not queue:
                break
            node,depth=queue.pop(0)
            for key in ("AXTitle","AXValue","AXDescription"):
                candidate=value(node,key)
                if isinstance(candidate,str) and candidate not in names:
                    names.append(candidate)
            candidate=value(node,"AXURL")
            if candidate is not None:
                url=str(candidate.absoluteString() if hasattr(candidate,"absoluteString") else candidate)
            if depth<3:
                queue.extend((child,depth+1) for child in value(node,"AXChildren") or [])
        records.append({"url":url,"names":names})
    return selected_exact(records,path)


def mac_field(pid,text,kind,selected_path=None):
    """Set and read back the actual AX text field, not the file picker result."""
    def find():
        AX,value,items=mac_controls(pid)
        explicit=[]
        fallback=[]
        for item in items:
            if value(item,"AXRole") not in ("AXTextField","AXComboBox"):
                continue
            if value(item,"AXEnabled") is False:
                continue
            label=" ".join(str(value(item,k) or "") for k in ("AXTitle","AXDescription","AXIdentifier","AXPlaceholderValue")).casefold()
            if "search" in label:
                continue
            focused=value(item,"AXFocused")
            named=("go to folder" in label) if kind=="folder" else any(key in label for key in ("save as","filename","file name"))
            if kind=="folder" and any(key in label for key in ("save as","filename","file name")):
                continue
            if named or focused:
                error,settable=AX.AXUIElementIsAttributeSettable(item,"AXValue",None)
                if error==0 and settable:
                    (explicit if named else fallback).append((item,AX,value))
        found=explicit or fallback
        if len(found)==1:
            return ("field",found[0])
        if not found and selected_path is not None and mac_selected_path(pid,selected_path):
            return ("selected",None)
        return None
    result,field=wait(find,"native Mac "+kind+" field or exact selected file not uniquely available",timeout=8)
    if result=="selected":
        return False
    item,AX,value=field
    assert AX.AXUIElementSetAttributeValue(item,"AXValue",text)==0,"native Mac field rejected text"
    wait(lambda:value(item,"AXValue")==text,"native Mac field value differs",timeout=4)
    return True


def native_button(pid,title,labels,gui):
    """Invoke the actual native button, with readiness and visible/enabled checks."""
    if sys.platform=="win32":
        from ctypes import wintypes as W
        from pywinauto import Desktop
        u=ctypes.windll.user32
        u.GetForegroundWindow.restype=W.HWND
        from native_dialog_select import action_id, normalized_label, select_action
        u.GetDlgItem.argtypes=[W.HWND,ctypes.c_int]
        u.GetDlgItem.restype=W.HWND
        u.IsWindowVisible.argtypes=[W.HWND]
        u.IsWindowVisible.restype=W.BOOL
        u.IsWindowEnabled.argtypes=[W.HWND]
        u.IsWindowEnabled.restype=W.BOOL
        u.GetWindowTextW.argtypes=[W.HWND,W.LPWSTR,ctypes.c_int]
        u.GetClassNameW.argtypes=[W.HWND,W.LPWSTR,ctypes.c_int]
        u.PostMessageW.argtypes=[W.HWND,W.UINT,W.WPARAM,W.LPARAM]
        u.PostMessageW.restype=W.BOOL
        observed=[]
        def find():
            if not active_dialog(pid,title):return None
            hwnd=u.GetForegroundWindow()
            # Common-dialog IDOK/IDCANCEL are preferred when the actual
            # native child exists and its visible enabled label agrees.
            child=u.GetDlgItem(hwnd,int(action_id(labels)))
            if child and u.IsWindowVisible(child) and u.IsWindowEnabled(child):
                name=ctypes.create_unicode_buffer(512)
                cls=ctypes.create_unicode_buffer(128)
                u.GetWindowTextW(child,name,len(name))
                u.GetClassNameW(child,cls,len(cls))
                if cls.value.casefold()=="button" and normalized_label(name.value) in labels:
                    return ("win32",hwnd,child)
            # Explorer-style Open can be exposed as SplitButton rather than
            # Button; duplicate labels are disambiguated by AutomationId.
            buttons=[]
            for element in Desktop(backend="uia").window(handle=hwnd).descendants():
                info=element.element_info
                if info.control_type not in ("Button","SplitButton"):
                    continue
                buttons.append((element,{"name":element.window_text(),"id":str(info.automation_id or ""),
                    "type":info.control_type,"visible":element.is_visible(),"enabled":element.is_enabled()}))
            observed[:]=[record for _,record in buttons]
            index=select_action(observed,labels)
            return ("uia",hwnd,buttons[index][0]) if index is not None else None
        try:
            kind,hwnd,button=wait(find,f"native Windows dialog action not uniquely available: {labels}",timeout=10)
        except AssertionError as exc:
            raise AssertionError(f"{exc}; observed controls: {observed}") from exc
        assert active_dialog(pid,title) and u.GetForegroundWindow()==hwnd,"dialog changed before action"
        print(f"Native Windows {labels} action via {kind}; controls={observed}",flush=True)
        if kind=="win32":
            # BM_CLICK is the actual native button action; never send a
            # second action after an ambiguous or unsuccessful result.
            assert u.PostMessageW(button,0x00F5,0,0),"native dialog button click failed"
        elif button.element_info.control_type=="SplitButton":
            # Use the main half, not the drop-down arrow.
            rect=button.rectangle()
            assert rect.width()>0 and rect.height()>0,"empty split button"
            gui.click(rect.left+rect.width()//3,rect.top+rect.height()//2)
        else:
            button.invoke()
        return
    if sys.platform=="darwin":
        def find():
            if not active_dialog(pid,title):return None
            AX,value,items=mac_controls(pid)
            item=unique_mac_action(items,value,labels)
            return (AX,item) if item is not None else None
        AX,item=wait(find,f"native Mac button not ready: {labels}",timeout=10)
        assert AX.AXUIElementPerformAction(item,"AXPress")==0,"native Mac button failed"
        return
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
    if sys.platform == "win32":
        from native_input_transaction import press_dialog
        press_dialog(app, gui, key)
    else:
        app.click(key)
    def event(phase):
        try:
            record=json.loads(marker.read_text())
            return record if record["id"]==title and record["phase"]==phase else None
        except (OSError,ValueError):
            return None
    wait(lambda:event("open"),f"{title}: file picker was not invoked")
    wait(lambda:active_dialog(app.proc.pid,title),f"{title}: native file picker never became active")
    if sys.platform=="darwin":
        wait_mac_panel(app.proc.pid,title)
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
                # The real picker is initialized to the fixture directory by
                # RFD. Edit Save As directly; no nested Go to Folder overlay.
                assert path.parent==app.fixtures.resolve(),"save outside fixture directory"
                mac_field(app.proc.pid,path.name,"save")
                native_button(app.proc.pid,title,{"save"},gui)
            else:
                # The picker may already have selected the only matching file.
                # Otherwise open Go to Folder once, after the real panel settles.
                # If the requested file is selected while the nested sheet
                # closes, do not blindly send Return into the parent panel.
                assert path.parent==app.fixtures.resolve(),"open outside fixture directory"
                if not mac_selected_path(app.proc.pid,path):
                    gui.hotkey("command","shift","g")
                    if mac_field(app.proc.pid,str(path),"folder",selected_path=path):
                        gui.press("enter")
                wait_mac_panel(app.proc.pid,title)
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
