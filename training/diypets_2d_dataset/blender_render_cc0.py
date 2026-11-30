"""Isolate each untrusted rig in a bounded CPU-only subprocess."""
import argparse,json,os,subprocess,sys,tempfile
from pathlib import Path
import numpy as np
from procedural_cc0 import ACTIONS

def parse_clips(names):
    aliases={'idle':('idle','stand'),'walk':('walk',),'run':('run','gallop'),'hop':('hop','jump'),'sit':('sit',),'pet_react':('pet','react','happy')}
    return {a:min(matches,key=lambda n:(len(n),n)) for a,terms in aliases.items()
            if (matches:=[n for n in names if any(t in n.lower() for t in terms)])}

def worker(path,record,out):
    from blender_assets import BlenderRig
    rig=BlenderRig(Path(path),record)
    if len(rig.rest)>18000: raise ValueError('triangle budget exceeded')
    for a in ACTIONS:
        if a not in rig.actions: continue
        for style in ('pixel','pixel96','pixel128','cel'):
            for palette in (0,1):
                try:
                    f,s,m,j,t=rig.sample(a,style,palette)
                    np.savez_compressed(Path(out)/f'{a}-{style}-{palette}.npz',f=f,s=s,m=m,j=j,t=t)
                except Exception as exc: print('clip rejected',a,style,exc,flush=True)

def render_asset(path,record,timeout=240):
    with tempfile.TemporaryDirectory(prefix='diypets-rig-') as d:
        env=dict(os.environ,CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
        try:
            subprocess.run([sys.executable,str(Path(__file__).resolve()),'--worker',str(path),json.dumps(record),d],
                           timeout=timeout,check=True,env=env)
        except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as exc:
            print('Rig skipped',record['uid'],exc,flush=True); return
        for p in sorted(Path(d).glob('*.npz')):
            a,style,palette=p.stem.rsplit('-',2)
            with np.load(p,allow_pickle=False) as z:
                yield a,style+'-'+palette,(z['f'],z['s'],z['m'],z['j'].tolist(),z['t'])

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--worker',nargs=3,required=True); a=p.parse_args()
    path,record,out=a.worker; worker(path,json.loads(record),out)
