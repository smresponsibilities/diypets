
"""Blender CLI worker: atomic pose files, CPU Cycles color + aligned semantic masks."""
import argparse,json,os,subprocess,sys,tempfile,time
from pathlib import Path
import numpy as np
ACTIONS=('idle','walk','run','hop','sit','pet_react')

def parse_clips(names):
    aliases={'idle':('idle','stand'),'walk':('walk',),'run':('run','gallop'),'hop':('hop','jump'),'sit':('sit',),'pet_react':('pet','react','happy')}
    return {a:min(matches,key=lambda n:(len(n),n)) for a,terms in aliases.items()
            if (matches:=[n for n in names if any(t in n.lower() for t in terms)])}

def command(binary,path,record,out):
    return [str(binary),'-b','--factory-startup','--disable-autoexec','--python-exit-code','1','-t','2','--python',str(Path(__file__).resolve()),'--','--worker',str(path),json.dumps(record),str(out)]

def atomic_npz(path,**kw):
    tmp=path.with_suffix('.tmp')
    with tmp.open('wb') as h: np.savez_compressed(h,**kw)
    tmp.replace(path)

def worker(path,record,out):
    from blender_assets import BlenderRig
    from blender_cycles import Cycles
    out=Path(out); rig=BlenderRig(Path(path),record)
    if len(rig.rest)>18000: raise ValueError('triangle budget exceeded')
    renderer=Cycles()
    def pose(tr,name):
        if len(tr)>18000: raise ValueError('triangle budget exceeded')
        target=out/(name+'.png'); renderer.render(tr,target)
        return dict(v=np.asarray([x[0] for x in tr],np.float32),k=np.asarray([x[1] for x in tr],np.uint8),c=np.asarray([x[2] for x in tr],np.float32))
    rest=pose(rig.rest,'rest'); torso=pose([x for x in rig.rest if x[1]==1],'torso')
    atomic_npz(out/'rest.npz',**rest,j=np.asarray(rig.joints))
    atomic_npz(out/'torso.npz',**torso)
    for action in ACTIONS:
        if action not in rig.actions: continue
        try:
            for i,tr in enumerate(rig.cycle(action)):
                data=pose(tr,f'{action}-{i}'); atomic_npz(out/f'{action}-{i}.npz',**data)
            (out/(action+'.ready')).touch()
        except Exception as exc: print('clip rejected',action,exc,flush=True)


def base_pose(root,name):
    from blender_assets import raster
    from PIL import Image
    with np.load(root/(name+'.npz'),allow_pickle=False) as z:
        tr=list(zip(z['v'],z['k'],z['c']))
    rgba,parts=raster(tr,'raw',0)
    beauty=np.asarray(Image.open(root/(name+'.png')).convert('RGBA'))
    fg=parts>0; visible=fg&(beauty[...,3]>=128)
    if not fg.any() or visible.sum()<.75*fg.sum(): raise ValueError('Cycles beauty/semantic mask mismatch')
    rgba[visible,:3]=beauty[visible,:3]
    torso=np.asarray([v for v,k,c in tr if k==1])
    if not len(torso): raise ValueError('missing torso')
    return rgba,parts,112-torso[...,1].mean()*72

def style_pose(base,style,palette):
    from audit_gaps import seal_defects
    from scipy.ndimage import binary_erosion
    from PIL import Image
    rgba,parts,center=base
    size={'pixel':64,'pixel96':96}.get(style,128)
    if size!=128:
        ix=np.minimum(127,((np.arange(size)+.5)*128/size).astype(int))
        rgba=rgba[np.ix_(ix,ix)]; parts=parts[np.ix_(ix,ix)]
        ix=np.arange(128)*size//128; rgba=rgba[np.ix_(ix,ix)]; parts=parts[np.ix_(ix,ix)]
    else: rgba=rgba.copy(); parts=parts.copy()
    fg=parts>0
    if fg.any():
        pix=rgba[fg,:3][:,[2,0,1] if palette else [0,1,2]]
        if style=='cel': pix=np.minimum(255,((pix.astype(np.int16)+16)//32)*32).astype(np.uint8)
        rgba[fg,:3]=np.asarray(Image.fromarray(pix.reshape(1,-1,3)).quantize(colors=7+8*palette,dither=Image.Dither.NONE).convert('RGB')).reshape(-1,3)
        rgba[fg&~binary_erosion(fg,iterations=1+palette%2),:3]=[25,22,28]
    return seal_defects(rgba,parts,center)
def render_asset(path,record,timeout=210,binary=None):
    if not binary: raise ValueError('verified Blender CLI required')
    with tempfile.TemporaryDirectory(prefix='diypets-rig-') as d:
        root=Path(d); env=dict(os.environ,CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
        child=subprocess.Popen(command(binary,path,record,root),env=env)
        end=time.monotonic()+timeout; done=set(); rest=None; torso=None
        try:
            while True:
                for action in ACTIONS:
                    if action in done or not (root/(action+'.ready')).exists(): continue
                    done.add(action)
                    with np.load(root/'rest.npz',allow_pickle=False) as z: joints=z['j'].tolist()
                    # Rasterize each pose once; style variants reuse exact aligned buffers.
                    try:
                        if rest is None: rest=base_pose(root,'rest'); torso=base_pose(root,'torso')
                        poses=[base_pose(root,f'{action}-{i}') for i in range(8)]
                    except Exception as exc: print('pose rejected',action,exc,flush=True); continue
                    for style in ('pixel','pixel96','pixel128','cel'):
                        for palette in (0,1):
                            try:
                                f,m=style_pose(rest,style,palette); t,_=style_pose(torso,style,palette)
                                frames=[style_pose(pose,style,palette)[0] for pose in poses]
                                yield action,style+'-'+str(palette),(f,np.concatenate(frames,1),m,joints,t)
                            except Exception as exc: print('sample rejected',action,style,exc,flush=True)
                if child.poll() is not None: break
                if time.monotonic()>=end: print('Rig timeout',record['uid'],flush=True); break
                time.sleep(.15)
        finally:
            if child.poll() is None:
                child.kill(); child.wait(timeout=10)

if __name__=='__main__':
    # Blender's embedded Python lacks third-party SciPy/Pillow: all styling and QA
    # happen in the host process; only geometry and Cycles run here.
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    p=argparse.ArgumentParser(); p.add_argument('--worker',nargs=3,required=True)
    a=p.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else None)
    path,record,out=a.worker; worker(path,json.loads(record),out)
