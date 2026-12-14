"""Native X11 fixture: identify only the matching mapped process and client."""
import os, time
from Xlib import X, Xatom, display
from native_x11_window import X11Windows

conn = display.Display()
root = conn.screen().root
reader = X11Windows()
windows = []

def make(x,y,pid,title,mapped=True,override=True):
    w=root.create_window(x,y,64,48,0,conn.screen().root_depth,X.InputOutput,conn.screen().root_visual,override_redirect=override)
    windows.append(w)
    w.change_property(conn.intern_atom('_NET_WM_PID'),Xatom.CARDINAL,32,[pid])
    w.change_property(conn.intern_atom('_NET_WM_NAME'),conn.intern_atom('UTF8_STRING'),8,title.encode())
    w.set_wm_name(title)
    if mapped:w.map()
    conn.sync()
    return w

try:
    pid=os.getpid()
    target=make(35,45,pid,'diypets - fixture')
    make(160,80,pid+1,'diypets - fixture')
    make(240,90,pid,'wrong-title')
    make(300,90,pid,'diypets - fixture',False)
    assert reader.bounds(pid,'diypets - fixture')==(35,45,64,48)
    target.configure(x=80,y=120);conn.sync()
    assert reader.bounds(pid,'diypets - fixture')==(80,120,64,48)
    target.unmap();conn.sync()
    try: reader.bounds(pid,'diypets - fixture')
    except AssertionError: pass
    else: raise AssertionError('hidden target accepted')
    # Test a reparented WM client too; get_geometry alone returns frame-relative positions.
    managed=make(120,150,pid,'managed fixture',override=False)
    time.sleep(.5)
    geo=root.translate_coords(managed,0,0)
    size=managed.get_geometry()
    assert reader.bounds(pid,'managed fixture')==(geo.x,geo.y,size.width,size.height)
    print('X11 identity, wrong PID/title, hidden client, motion and WM-relative geometry: passed')
finally:
    reader.close()
    for w in windows:w.destroy()
    conn.sync();conn.close()
