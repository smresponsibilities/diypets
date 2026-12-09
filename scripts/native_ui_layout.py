"""Assert visible navigation and resize the real OS-managed application window."""
import ctypes
import subprocess
import sys
import time


def resize(app, width, height):
    """Request real native window geometry; never change egui state directly."""
    if sys.platform=="win32":
        from ctypes import wintypes as W
        u=ctypes.windll.user32
        found=[]
        @ctypes.WINFUNCTYPE(W.BOOL,W.HWND,W.LPARAM)
        def visit(hwnd,_):
            pid=W.DWORD()
            u.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
            name=ctypes.create_unicode_buffer(512)
            u.GetWindowTextW(hwnd,name,len(name))
            if pid.value==app.proc.pid and name.value==app.title and u.IsWindowVisible(hwnd):
                found.append(hwnd)
            return True
        u.EnumWindows(visit,0)
        assert len(found)==1,"expected one native window to resize"
        if u.IsZoomed(found[0]) or u.IsIconic(found[0]):
            u.ShowWindow(found[0],9)  # SW_RESTORE
            time.sleep(.3)
        outer=W.RECT();client=W.RECT()
        assert u.GetWindowRect(found[0],ctypes.byref(outer))
        assert u.GetClientRect(found[0],ctypes.byref(client))
        snap=app.wait(lambda s:True,"missing resize state")
        import pyautogui as gui
        sw,sh=gui.size();mw,mh=snap["monitor"]
        px,py=sw/mw,sh/mh
        dx=(outer.right-outer.left)-(client.right-client.left)
        dy=(outer.bottom-outer.top)-(client.bottom-client.top)
        w=round(width*px)+dx;h=round(height*py)+dy
        u.SetWindowPos.argtypes=[W.HWND,W.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_uint]
        assert u.SetWindowPos(found[0],None,12,12,w,h,0x0004|0x0010),"SetWindowPos failed"
    elif sys.platform=="darwin":
        import ApplicationServices as AX
        import Quartz as Q
        element=AX.AXUIElementCreateApplication(app.proc.pid)
        error,window=AX.AXUIElementCopyAttributeValue(element,"AXFocusedWindow",None)
        assert error==0 and window is not None,"missing focused native window"
        # AXSize includes the title bar; reserve room for it.
        size=AX.AXValueCreate(AX.kAXValueCGSizeType,Q.CGSizeMake(width,height+28))
        point=AX.AXValueCreate(AX.kAXValueCGPointType,Q.CGPointMake(12,35))
        assert AX.AXUIElementSetAttributeValue(window,"AXPosition",point)==0,"AX position failed"
        assert AX.AXUIElementSetAttributeValue(window,"AXSize",size)==0,"AX resize failed"
    else:
        # Openbox supports the actual EWMH moveresize request.
        subprocess.run(["wmctrl","-r",app.title,"-b","remove,maximized_vert,maximized_horz"],check=True,timeout=5)
        time.sleep(.3)
        subprocess.run(["wmctrl","-r",app.title,"-e",f"0,12,12,{width},{height}"],check=True,timeout=5)


def navigation_layout(snapshot,keys):
    l,t,r,b=snapshot["inner"]
    w,h=r-l,b-t
    assert w>0 and h>0
    visible=[]
    for key in keys:
        widget=snapshot["widgets"].get(key)
        assert widget and widget["enabled"],f"navigation missing: {key}"
        x0,y0,x1,y1=widget["rect"]
        assert x1-x0>=12 and y1-y0>=12,f"navigation clipped: {key} {widget}"
        assert -.5<=x0<x1<=w+.5 and -.5<=y0<y1<=h+.5,f"navigation outside viewport: {key}"
        for prev,other in visible:
            a,c,d,e=other
            assert max(a,x0)>=min(d,x1)-.5 or max(c,y0)>=min(e,y1)-.5,f"navigation overlap: {prev}, {key}"
        visible.append((key,widget["rect"]))
    return {"width":w,"height":h,"navigation":len(visible)}


def layout_case(app,keys,width,height,label):
    before=app.wait(lambda s:True,"missing original viewport")
    resize(app,width,height)
    def resized(s):
        l,t,r,b=s["inner"]
        return abs(r-l-width)<=45 and abs(b-t-height)<=65 and s["frame"]>before["frame"]
    snap=app.wait(resized,"OS resize did not reach requested geometry")
    result=navigation_layout(snap,keys)
    app.capture(label)
    app.report["cases"][-1]["layout"]=result
