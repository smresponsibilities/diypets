
"""Blender CLI worker: atomic pose files, CPU Cycles color + aligned semantic masks."""
import argparse,json,os,subprocess,sys,tempfile,time
from pathlib import Path
import numpy as np
ACTIONS=('idle','walk','run','hop','sit','pet_react')

sys.path.insert(0,str(Path(__file__).resolve().parent))
from action_aliases import parse_clips

def command(binary,path,record,out):
    return [str(binary),'-b','--factory-startup','--disable-autoexec','--python-exit-code','1','-t','2','--python',str(Path(__file__).resolve()),'--','--worker',str(path),json.dumps(record),str(out)]

def atomic_npz(path,**kw):
    tmp=path.with_suffix('.tmp')
    with tmp.open('wb') as h: np.savez_compressed(h,**kw)
    tmp.replace(path)

ANGLES=(0,12,-12)
STYLES=('pixel','pixel96','pixel128','cel')

def yaw(points,degrees):
    theta=np.deg2rad(degrees); c,s=np.cos(theta),np.sin(theta)
    a=np.asarray(points).copy()
    x,z=a[...,0].copy(),a[...,2].copy()
    a[...,0]=c*x+s*z; a[...,2]=-s*x+c*z
    return a

def projected_joints(points,angle):
    pts=yaw(points,angle)
    return [[float((x*72+64)/128),float((112-y*72)/128)] if np.isfinite([x,y,z]).all() else [-1.,-1.] for x,y,z in pts]

def worker(path,record,out):
    from blender_assets import BlenderRig,AnimationOnly
    from blender_cycles import Cycles
    out=Path(out)
    try: rig=BlenderRig(Path(path),record)
    except AnimationOnly as exc: print('SKIP',path,str(exc),flush=True); return
    if len(rig.rest)>18000: raise ValueError('triangle budget exceeded')
    (out/'orientation.json').write_text(json.dumps(rig.orientation,sort_keys=True))
    (out/'texture_binding.json').write_text(json.dumps(rig.texture_binding,sort_keys=True))
    renderer=Cycles()
    from camera_profile import camera_profile
    def verify(pairs,angle):
        return camera_profile({k:tuple(yaw(v,angle) for v in pair) for k,pair in pairs.items()},renderer.view)
    def pose(tr,name,angle,surfaces):
        if len(tr)>18000: raise ValueError('triangle budget exceeded')
        if len(tr)!=len(surfaces): raise ValueError('phase UV/geometry count mismatch')
        tr=[(yaw(v,angle),k,c) for v,k,c in tr]
        pts=np.concatenate([x[0] for x in tr])
        if np.max(np.abs(pts[:,0]))> .87: raise ValueError('yaw clips canonical canvas')
        target=out/(name+'.png'); renderer.render(tr,target,surfaces)
        return dict(v=np.asarray([x[0] for x in tr],np.float32),k=np.asarray([x[1] for x in tr],np.uint8),c=np.asarray([x[2] for x in tr],np.float32))
    for angle in ANGLES:
        tag=f'yaw{angle}'
        try:
            rest_profile=verify(rig.rest_landmarks,angle)
            rest=pose(rig.rest,tag+'-rest',angle,rig.rest_surfaces)
            torso=pose([x for x in rig.rest if x[1]==1],tag+'-torso',angle,[s for x,s in zip(rig.rest,rig.rest_surfaces) if x[1]==1])
            atomic_npz(out/(tag+'-rest.npz'),**rest,j=np.asarray(projected_joints(rig.joints3d,angle)))
            atomic_npz(out/(tag+'-torso.npz'),**torso)
        except Exception as exc:
            print('view rejected',angle,exc,flush=True); continue
        for action in ACTIONS:
            if action not in rig.actions: continue
            try:
                frames=rig.cycle(action)
                profiles=[verify(pair,angle) for pair in rig.phase_landmarks[action]]
                for i,tr in enumerate(frames):
                    name=f'{tag}-{action}-{i}'
                    data=pose(tr,name,angle,rig.phase_surfaces[action][i]); atomic_npz(out/(name+'.npz'),**data)
                evidence=dict(angle=angle,rest=rest_profile,phases=profiles,min_ratio=min(v['ratio'] for phase in [rest_profile,*profiles] for v in phase.values()))
                (out/(tag+'-'+action+'.texture.json')).write_text(json.dumps(rig.materials.report(),sort_keys=True))
                (out/(tag+'-'+action+'.profile.json')).write_text(json.dumps(evidence,sort_keys=True))
                (out/(tag+'-'+action+'.ready')).touch()
            except Exception as exc: print('clip rejected',angle,action,exc,flush=True)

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

def style_pose(base,style,palette,outline=None):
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
        pix=rgba[fg,:3].astype(np.float32)
        if palette==1: pix=np.clip(pix*np.array([1.13,.93,.76])+np.array([10,5,0]),0,255)
        if palette==2: pix=np.clip(pix*.76+np.array([14,18,23]),0,255)
        pix=pix.astype(np.uint8)
        if style=='cel': pix=np.minimum(255,((pix.astype(np.int16)+16)//32)*32).astype(np.uint8)
        rgba[fg,:3]=np.asarray(Image.fromarray(pix.reshape(1,-1,3)).quantize(colors=(10,16,24)[palette]-1,dither=Image.Dither.NONE).convert('RGB')).reshape(-1,3)
        rgba[fg&~binary_erosion(fg,iterations=outline if outline is not None else 1+palette%2),:3]=[25,22,28]
    return seal_defects(rgba,parts,center)
def render_asset(path,record,timeout=600,binary=None):
    if not binary: raise ValueError('verified Blender CLI required')
    with tempfile.TemporaryDirectory(prefix='diypets-rig-') as d:
        root=Path(d); env=dict(os.environ,CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
        child=subprocess.Popen(command(binary,path,record,root),env=env)
        end=time.monotonic()+timeout; done=set(); cache={}; seen=set()
        try:
            while True:
                for angle in ANGLES:
                    tag=f'yaw{angle}'
                    for action in ACTIONS:
                        key=(angle,action)
                        if key in done or not (root/(tag+'-'+action+'.ready')).exists(): continue
                        done.add(key)
                        record['orientation_evidence']=json.loads((root/'orientation.json').read_text())
                        record['facing']='right'
                        record['texture_binding']=json.loads((root/(tag+'-'+action+'.texture.json')).read_text())
                        record['camera_profile']=json.loads((root/(tag+'-'+action+'.profile.json')).read_text())
                        record['model_name']=Path(path).stem
                        with np.load(root/(tag+'-rest.npz'),allow_pickle=False) as z: joints=z['j'].tolist()
                        try:
                            if angle not in cache: cache[angle]=(base_pose(root,tag+'-rest'),base_pose(root,tag+'-torso'))
                            rest,torso=cache[angle]
                            poses=[base_pose(root,f'{tag}-{action}-{i}') for i in range(8)]
                        except Exception as exc: print('pose rejected',angle,action,exc,flush=True); continue
                        for style in STYLES:
                            for palette in (0,1,2):
                                for outline in (1,2):
                                    try:
                                        f,m=style_pose(rest,style,palette,outline); t,_=style_pose(torso,style,palette,outline)
                                        frames=[style_pose(pose,style,palette,outline)[0] for pose in poses]
                                        strip=np.concatenate(frames,1)
                                        import hashlib
                                        digest=hashlib.sha256(strip.tobytes()+m.tobytes()+f.tobytes()).digest()
                                        if digest in seen: continue
                                        seen.add(digest)
                                        yield action,f'{tag}-{style}-coat{palette}-ink{outline}',(f,strip,m,joints,t)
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
