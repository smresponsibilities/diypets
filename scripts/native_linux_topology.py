#!/usr/bin/env python3
"""Run the packaged DIYPets on two genuine virtual Xorg RandR outputs."""
import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path
import tkinter as tk
from Xlib import X
from Xlib.display import Display
from Xlib.ext import xtest
from PIL import Image
import mss
from native_randr_topology import DummyTopology
from native_x11_window import X11Windows
from native_visual_oracle import sprite_tiles
from native_capture_registration import registered_capture, RegistrationError
from native_drag_target import registered_grab
from native_monitor_route import contains, source_output, cross_display_route


def inside(rect, bounds):
    x,y,w,h=rect
    l,t,r,b=bounds
    return w>0 and h>0 and l<=x and t<=y and x+w<=r and y+h<=b


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--installed',type=Path,required=True)
    ap.add_argument('--built',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--commit',required=True)
    a=ap.parse_args()
    out=a.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    report={'status':'failed','commit':a.commit,'cases':[]}
    proc=None
    root=None
    windows=None
    d=None
    log=None
    topology=None
    try:
        exe=a.installed.resolve()
        report['installed_sha256']=hashlib.sha256(exe.read_bytes()).hexdigest()
        assert report['installed_sha256']==hashlib.sha256(a.built.read_bytes()).hexdigest()
        d=Display()
        topology=DummyTopology(d)
        atom=d.intern_atom('_NET_WM_CM_S'+str(d.get_default_screen()))
        assert d.get_selection_owner(atom), 'real X11 compositor required'
        windows=X11Windows()
        root=tk.Tk()
        root.overrideredirect(True)
        root.configure(background='#e2b06a')
        title='diypets - highland_cow'
        tiles=sprite_tiles(exe.parent/'assets'/'highland_cow'/'deskpet.xml')
        def shot():
            with mss.MSS() as screen:
                width,height=topology.size()
                im=screen.grab({'left':0,'top':0,'width':width,'height':height})
                return Image.frombytes('RGB',im.size,im.rgb)
        def paint():
            w,h=topology.size()
            root.geometry(f'{w}x{h}+0+0')
            root.update()
            root.lower()
            root.update()
            time.sleep(.6)
            return shot()
        baseline={}
        for pos in (None,(800,0),(0,600)):
            if topology.output(topology.secondary).crtc:
                topology.set_secondary(None)
            if pos is not None:
                topology.set_secondary(pos)
            baseline[pos]=paint()
        topology.set_secondary(None)
        paint()
        (exe.parent/'settings.toml').write_text(
            'pet_pack = "highland_cow"\npet_size = 128\nwalk_speed = 2\n'
            'always_on_top = true\nclick_through = false\nclimb_windows = false\n'
            'auto_hide_fullscreen = false\n',encoding='utf-8')
        log=(out/'topology-runner.log').open('wb')
        proc=subprocess.Popen([str(exe)],cwd=exe.parent,stdout=log,stderr=subprocess.STDOUT)
        report['pid']=proc.pid
        def bounds():
            if proc.poll() is not None:
                raise AssertionError(f'runner exited: {proc.returncode}')
            return windows.bounds(proc.pid,title)
        def wait_bounds(region,timeout=8):
            until=time.monotonic()+timeout
            while time.monotonic()<until:
                root.update()
                try:
                    r=bounds()
                except AssertionError:
                    if proc.poll() is not None: raise
                    time.sleep(.1)
                    continue
                if inside(r,region):
                    return r
                time.sleep(.1)
            raise AssertionError(f'pet did not enter {region}; last native bounds {bounds()}')
        def sample(bg,label):
            for _ in range(40):
                r1=bounds()
                im=shot()
                r2=bounds()
                try:
                    rect,stats,art=registered_capture(bg,im,r1,r2,tiles)
                except RegistrationError:
                    time.sleep(.05)
                    continue
                im.save(out/(label+'.png'))
                return rect,im,stats,art
            raise AssertionError('no valid registered artwork for '+label)
        def move(x,y):
            # XTEST motion and the compositor/WM event queues can settle after
            # a synchronous protocol round trip, especially after RandR resize.
            # Confirm the exact requested position before sending the next step.
            x,y=int(x),int(y)
            root_xid=d.screen().root.id
            deadline=time.monotonic()+.8
            for _ in range(2):
                xtest.fake_input(d,X.MotionNotify,root=root_xid,x=x,y=y)
                d.sync()
                for _ in range(20):
                    pointer=d.screen().root.query_pointer()
                    if abs(pointer.root_x-x)<=1 and abs(pointer.root_y-y)<=1:
                        return
                    if time.monotonic()>=deadline:break
                    time.sleep(.02)
            raise AssertionError(f"XTEST pointer never reached requested {(x,y)}, actual {(pointer.root_x,pointer.root_y)}")
        def drag_to(layout,source,pos,label):
            assert source != pos, 'same-monitor drag cannot prove cross-display movement'
            target=(pos[0]+400,pos[1]+300)
            region=(pos[0],pos[1],pos[0]+800,pos[1]+600)
            root.lower();root.update()
            for attempt in range(3):
                # Keep the full artwork oracle, but do not use its now-stale
                # screenshot to select the click point. A walking pet can move
                # several pixels while matching its complete frame library.
                sample(baseline[layout],label+f'-pre-drag-{attempt+1}')
                source_region=(source[0],source[1],source[0]+800,source[1]+600)
                deadline=time.monotonic()+8
                rejected={}
                grab=None
                while time.monotonic()<deadline:
                    r1=bounds()
                    im=shot()
                    r2=bounds()
                    try:
                        gx,gy=registered_grab(baseline[layout],im,r1,r2,source_region)
                        move(gx,gy)
                        current=bounds()
                        if not contains(current,source) or current[2:]!=r2[2:] or max(abs(current[0]-r2[0]),abs(current[1]-r2[1]))>4:
                            raise AssertionError('grab window moved before input')
                    except AssertionError as e:
                        reason=str(e)
                        rejected[reason]=rejected.get(reason,0)+1
                        time.sleep(.03)
                        continue
                    grab=(gx,gy)
                    break
                report.setdefault("grab_registration",[]).append({"layout":label,"attempt":attempt+1,"rejected":rejected,"point":grab})
                if grab is None:
                    raise AssertionError(f'no registered native drag start on {source}: {rejected}')
                gx,gy=grab
                xtest.fake_input(d,X.ButtonPress,1);d.sync()
                try:
                    for i in range(1,13):
                        move(gx+(target[0]-gx)*i/12,gy+(target[1]-gy)*i/12)
                        time.sleep(.04)
                    time.sleep(.4)
                    dragged=bounds()
                    shot().save(out/(label+f"-drag-attempt-{attempt+1}.png"))
                    report.setdefault("drag_attempts",[]).append({"layout":label,"attempt":attempt+1,"start":[gx,gy],"target":list(target),"bounds":list(dragged)})
                    followed=inside(dragged,region) and inside((target[0],target[1],1,1),
                        (dragged[0],dragged[1],dragged[0]+dragged[2],dragged[1]+dragged[3]))
                    if followed:
                        shot().save(out/(label+'-dragged.png'))
                finally:
                    xtest.fake_input(d,X.ButtonRelease,1);d.sync()
                if followed:
                    return dragged
            raise AssertionError(f'pet did not follow native pointer into second output: {bounds()}')
        for pos,label in [((800,0),'horizontal'),((0,600),'vertical')]:
            # The pet must start on the sole attached display; do not assume
            # that an already-dual-output desktop spawns on DUMMY0.
            wait_bounds((0,0,800,600))
            topology.set_secondary(pos)
            paint()
            (out/(label+"-randr.txt")).write_text(subprocess.check_output(["xrandr","--verbose"],text=True))
            # Attaching an output may relocate a native window. Establish
            # its observed source after attach, then prove primary -> secondary
            # with real pointer input (drag back first if it is on DUMMY1).
            time.sleep(1.2)
            until=time.monotonic()+8
            initial=None
            while time.monotonic()<until:
                root.update()
                observed=bounds()
                if source_output(observed,pos) is not None:
                    initial=observed
                    break
                time.sleep(.1)
            assert initial is not None, 'pet not contained in either attached output'
            route=cross_display_route(initial,pos)
            report.setdefault('attach_observations',[]).append({'layout':label,'bounds':list(initial),'route':route})
            for source,target in route:
                stage=label if target==pos else label+'-return-primary'
                dragged=drag_to(pos,source,target,stage)
            # Remove the active output, not just an arbitrary framebuffer edge.
            before=bounds()
            assert inside(before,(pos[0],pos[1],pos[0]+800,pos[1]+600)), 'pet left secondary before removal'
            topology.set_secondary(None)
            paint()
            recovered=wait_bounds((0,0,800,600))
            for _ in range(5):
                assert inside(bounds(),(0,0,800,600)), 'pet escaped remaining monitor'
                time.sleep(.15)
            _,_,stats,art=sample(baseline[None],label+'-recovered')
            report['cases'].append({'layout':label,'dragged':list(dragged),
                                    'before_removal':list(before),'recovered':list(recovered),
                                    'source_artwork':art,'pixel_stats':stats,'status':'passed'})
        report['status']='passed'
    except Exception as e:
        report['error']=str(e)
        if root is not None and topology is not None:
            try:
                shot().save(out/'topology-failure.png')
            except Exception as capture_error:
                report['capture_error']=str(capture_error)
        raise
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=5)
            except subprocess.TimeoutExpired: proc.kill();proc.wait(timeout=5)
        if log: log.close()
        if topology is not None and topology.output(topology.secondary).crtc:
            topology.set_secondary(None)
        if root is not None: root.destroy()
        if windows is not None: windows.close()
        if d is not None: d.close()
        (out/'topology-report.json').write_text(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
