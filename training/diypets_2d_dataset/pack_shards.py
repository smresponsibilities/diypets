
"""Streaming, bounded CPU dataset build. PNG-compressed members in seekable tar."""
import argparse, hashlib, io, json, os, random, tarfile, tempfile, time, zipfile
from collections import Counter
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import label, binary_fill_holes, generate_binary_structure
from procedural_cc0 import ACTIONS, identities, sequences
from audit_gaps import classify_gaps
CROSS=generate_binary_structure(2,1)
CAP=15_000_000_000
FLAGS=('has_part_mask','has_joints','has_torso')

def png(a):
    b=io.BytesIO(); Image.fromarray(a).save(b,format='PNG',compress_level=6); return b.getvalue()
def js(v): return json.dumps(v,sort_keys=True,separators=(',',':')).encode()
def check_frame(f):
    if f.shape!=(128,128,4) or f.dtype!=np.uint8: raise ValueError('bad RGBA shape')
    if not np.isin(f[...,3],[0,255]).all(): raise ValueError('nonbinary alpha')
    m=f[...,3]>0
    if m[0].any() or m[-1].any() or m[:,0].any() or m[:,-1].any(): raise ValueError('no transparent border')
    labs,n=label(m,structure=CROSS); sizes=np.bincount(labs.ravel())[1:]
    if n!=1 or (sizes>=2).sum()!=1: raise ValueError('fragmented or empty sprite')
    holes,n=label(binary_fill_holes(m,structure=CROSS)&~m,structure=CROSS)
    ys,xs=np.where(m); top,bottom=ys.min(),ys.max()
    # Without per-phase semantic labels, conservatively accept only substantial
    # narrow lower-body enclosed arches, not interior torso/face pinholes.
    for k in range(1,n+1):
        hy,hx=np.where(holes==k)
        if len(hy)<12 or hy.min()<top+.60*(bottom-top) or np.ptp(hy)<2:
            raise ValueError('interior hole')
    return int(bottom)

def validate(values,action,supervised):
    f,s,m,j,t=values
    if action not in ACTIONS or s.shape!=(128,1024,4): raise ValueError('invalid action/strip')
    bottoms=[check_frame(s[:,i*128:(i+1)*128]) for i in range(8)]
    check_frame(f)
    if action in ('walk','idle') and max(bottoms)-min(bottoms)>2: raise ValueError('foot baseline jitter')
    if not supervised:
        if any(x is not None for x in (m,j,t)): raise ValueError('fabricated auxiliary labels')
        return
    if m.shape!=(128,128) or m.dtype!=np.uint8 or m.max()>9 or not np.array_equal(m>0,f[...,3]>0):
        raise ValueError('part mask mismatch')
    if not (m==1).any() or not (m==2).any(): raise ValueError('missing torso/head')
    center=np.where(m==1)[0].mean()
    if classify_gaps(m,center)['unwanted_holes']: raise ValueError('rest defects')
    j=np.asarray(j,float)
    if j.shape!=(9,2) or not np.isfinite(j).all() or not (((j>=0)&(j<=1)).all(1)|(j==-1).all(1)).all(): raise ValueError('joint schema')
    if t.shape!=f.shape or not t[...,3].any() or not np.isin(t[...,3],[0,255]).all(): raise ValueError('invalid torso')

def payload(values,meta):
    f,s,m,j,t=values
    out={'frame_0.png':png(f),'frames_0_to_7.png':png(s),'meta.json':js(meta)}
    if meta['has_part_mask']: out['part_mask_0.png']=png(m)
    if meta['has_joints']: out['joints_0.json']=js(j)
    if meta['has_torso']: out['torso_inpaint_0.png']=png(t)
    return out

class Packer:
    def __init__(self,out,shards=24,seed=1729):
        self.out=Path(out); self.out.mkdir(parents=True,exist_ok=True)
        if any(self.out.iterdir()): raise ValueError('output directory must be empty')
        if not 1<=shards<=35: raise ValueError('shard count')
        self.shards=shards; self.tars={}; self.bytes=0; self.n=0; self.assets={}
        self.tiers=Counter(); self.views=Counter(); self.actions=Counter(); self.flags=Counter(); self.rejected=Counter()
        self.a_identity_frames={}; self.previews={x:[] for x in 'ABC'}; self.first_external={x:[] for x in 'AB'}; self.rng=random.Random(seed)
    def emit(self,tier,rec,a,style,v):
        if tier not in 'ABC' or len(tier)!=1: raise ValueError('tier')
        if rec.get('license')!='CC0-1.0' or not rec.get('url') or not rec.get('uid') or len(rec.get('sha256',''))!=64: raise ValueError('unverified provenance')
        if tier!='C' and not (rec.get('license_evidence_sha256') or rec.get('annotation_sha256')): raise ValueError('missing upstream evidence')
        try: validate(v,a,tier!='B')
        except ValueError as e:
            self.rejected[tier+': '+str(e)]+=1; return False
        if tier=='B' and rec.get('identity') and rec.get('facing')!='right': raise ValueError('Tier B facing must be canonical right')
        if tier=='A' and (rec.get('camera_profile',{}).get('min_ratio',0)<=1.8 or rec.get('texture_binding',{}).get('status')!='verified' or rec.get('facing')!='right'): raise ValueError('Tier A unverified camera/material')
        rec=dict(rec,facing='right')
        uid=rec['uid']
        old=self.assets.get(uid)
        if old is not None and any(old.get(k)!=rec.get(k) for k in ('sha256','url','license')): raise ValueError('UID collision')
        meta=dict(uid=uid,tier=tier,facing='right',action=ACTIONS.index(a),action_name=a,style=style,**{k:tier!='B' for k in FLAGS})
        members=payload(v,meta)
        size=sum(512+((len(b)+511)//512)*512 for b in members.values())
        if self.bytes+size+10_000_000>=CAP: raise RuntimeError('15GB output budget exceeded')
        ix=self.n%self.shards
        if ix not in self.tars: self.tars[ix]=tarfile.open(self.out/f'shard_{ix:04d}.tar','w')
        tar=self.tars[ix]
        for name,b in members.items():
            info=tarfile.TarInfo(f'{self.n:09d}.{name}'); info.size=len(b); info.mtime=0
            tar.addfile(info,io.BytesIO(b))
        self.bytes+=size; self.n+=1
        self.assets.setdefault(uid,dict(rec,tier=tier,sample_count=0))['sample_count']+=1
        self.tiers[tier]+=1; self.actions[a]+=1
        if tier=='A':
            angle=rec['camera_profile']['angle']; self.views[f'yaw{angle}']+=1
            asset=self.assets[uid]; profiles=asset.setdefault('camera_profiles',{})
            profiles[f'{angle}:{a}']=rec['camera_profile']
            score=(angle==0,'coat0' in style,'pixel128' in style)
            if uid not in self.a_identity_frames or score>self.a_identity_frames[uid][0]:
                self.a_identity_frames[uid]=(score,v[1][:,:128].copy(),rec['camera_profile'],a)
        for k in FLAGS: self.flags[k+('=true' if meta[k] else '=false')]+=1
        pool=self.previews[tier]; item=(a,v[1].copy())
        if tier in 'AB' and len(self.first_external[tier])<6: self.first_external[tier].append(item)
        if len(pool)<20: pool.append(item)
        else:
            j=self.rng.randrange(self.tiers[tier])
            if j<20: pool[j]=item
        return True
    def close(self):
        for t in self.tars.values(): t.close()
        self.tars.clear()
    def finish(self,strict=True,status='complete',preflight=None):
        self.close()
        if strict and (any(self.tiers[t]==0 for t in 'ABC') or len(list(self.out.glob('shard_*.tar')))<20):
            raise RuntimeError('missing required tier or insufficient shards; do not freeze')
        if not self.n and status=='complete': raise RuntimeError('no accepted samples')
        self.preview()
        self.identity_sheet()
        (self.out/'LICENSE_MANIFEST.json').write_bytes(js(dict(license='CC0-1.0',assets=list(self.assets.values()))))
        index=dict(schema_version=1,dataset_version=2,status=status,preflight=preflight,ready_to_freeze=status=='complete' and strict,total_samples=self.n,tiers={t:self.tiers[t] for t in 'ABC'},actions={a:self.actions[a] for a in ACTIONS},supervision_flags=dict(self.flags),rejections=dict(self.rejected),shards=[])
        for p in sorted(self.out.glob('shard_*.tar')):
            with p.open('rb') as h: digest=hashlib.file_digest(h,'sha256').hexdigest()
            index['shards'].append(dict(name=p.name,bytes=p.stat().st_size,sha256=digest))
        (self.out/'dataset_index.json').write_bytes(js(index))
        paths=list(self.out.iterdir())
        if len(paths)>=50 or sum(p.stat().st_size for p in paths)>=CAP: raise RuntimeError('output limit')
        print(json.dumps({k:v for k,v in index.items() if k!='shards'},indent=2),flush=True)
        return index
    def identity_sheet(self):
        if not self.a_identity_frames: return
        expected={uid for uid,a in self.assets.items() if a['tier']=='A'}
        if expected!=set(self.a_identity_frames): raise RuntimeError('identity QA coverage mismatch')
        cols=5; w=264; h=210
        sheet=Image.new('RGB',(cols*w,((len(expected)+cols-1)//cols)*h),(30,30,30)); d=ImageDraw.Draw(sheet)
        for i,uid in enumerate(sorted(expected,key=lambda u:(self.assets[u].get('source',''),self.assets[u].get('model_name',''),u))):
            _,frame,profile,action=self.a_identity_frames[uid]; rec=self.assets[uid]
            x=i%cols*w; y=i//cols*h
            im=Image.fromarray(frame).resize((144,144),Image.Resampling.NEAREST)
            bg=Image.new('RGB',(144,144),(200,200,200)); bg.paste(im,mask=im.getchannel('A')); sheet.paste(bg,(x+60,y+4))
            d.text((x+5,y+151),str(rec.get('model_name',uid))[:39],fill='white')
            d.text((x+5,y+165),str(rec.get('source',rec.get('license_url',''))).rsplit('/',1)[-1][:41],fill='white')
            d.text((x+5,y+179),f"axis {rec['orientation_evidence']['axis']} | yaw {profile['angle']} | ratio {profile['min_ratio']:.2f}",fill='white')
            d.text((x+5,y+193),f"{action} | textures {rec['texture_binding']['textured_materials']} | {uid[:8]}",fill='white')
        sheet.save(self.out/'tier_a_identities_qa.png')
    def preview(self):
        def tile(f):
            f=Image.fromarray(f).resize((512,512),Image.Resampling.NEAREST)
            bg=Image.new('RGB',(512,512)); d=ImageDraw.Draw(bg)
            for y in range(0,512,32):
                for x in range(0,512,32):
                    d.rectangle((x,y,x+31,y+31),fill=(185,185,185) if (x//32+y//32)%2 else (225,225,225))
            bg.paste(f,mask=f.getchannel('A')); return bg
        sheet=Image.new('RGB',(3*512,3*540),(31,31,31)); d=ImageDraw.Draw(sheet)
        chosen=[]
        for col,t in enumerate('ABC'):
            pool=self.previews[t]
            if t=='A' and self.a_identity_frames:
                pool=[(a,np.concatenate([f]*8,1)) for _,f,_,a in self.a_identity_frames.values()]
            if t=='C' and not pool and self.tiers['A'] and self.tiers['B']:
                pool=[]
                for c,_ in identities(32):
                    for a,style,v in sequences(c):
                        try: validate(v,a,True)
                        except ValueError: continue
                        pool.append((a,v[1])); break
                    if len(pool)>=3: break
            for row,(a,s) in enumerate(pool[:3]):
                sheet.paste(tile(s[:,512:640]),(col*512,row*540+28))
                d.text((col*512+8,row*540+7),f'Tier {t} | {a} | +X (right)' + (' | preview only' if t=='C' and not self.tiers['C'] else ''),fill='white')
            chosen.extend((t,a,s) for a,s in (self.previews[t] if t=='A' else pool))
        sheet.save(self.out/'dataset_qa_preview.png')
        with zipfile.ZipFile(self.out/'dataset_qa_gifs.zip','w',zipfile.ZIP_DEFLATED) as z:
            # Stratify across all populated tiers before filling the remaining slots.
            selected=[]
            for t in 'ABC':
                pool=[v for v in chosen if v[0]==t]; self.rng.shuffle(pool); selected.extend(pool[:6])
            remaining=[v for v in chosen if not any(v[2] is x[2] for x in selected)]
            self.rng.shuffle(remaining); selected.extend(remaining[:max(0,20-len(selected))])
            for i,(t,a,s) in enumerate(selected[:20]):
                frames=[tile(s[:,k*128:(k+1)*128]) for k in range(8)]
                b=io.BytesIO(); frames[0].save(b,format='GIF',save_all=True,append_images=frames[1:],duration=140,loop=0,disposal=2)
                z.writestr(f'{i:02d}_{t}_{a}.gif',b.getvalue())


def build(out,count=2000,shards=24,offline=False,registry_path=None,live_preflight=False,hours=10.5):
    registry_path=Path(registry_path or Path(__file__).with_name('asset_registry.json'))
    # Kaggle launcher starts the monotonic clock before installing dependencies.
    start=float(os.environ.get('DIYPETS_SESSION_START',time.monotonic()))
    deadline=start+hours*3600
    p=Packer(out,shards); preflight=None; accepted=0
    try:
        if not offline:
            from external_preflight import run
            # Preflight absolute limit includes dependency setup.
            remaining=max(0,start+600-time.monotonic())
            ok,preflight=run(p,registry_path,deadline,preflight_seconds=min(540,remaining),preflight_only=live_preflight)
            if not ok:
                p.finish(strict=False,status='external_preflight_failed',preflight=preflight)
                raise RuntimeError('PREFLIGHT FAILED: external tiers did not both reach six QA-valid samples; no procedural fallback')
            if live_preflight: return p.finish(strict=False,status='preflight_only',preflight=preflight)
        for c,rec in identities(count*4):
            if time.monotonic()>=deadline: break
            pending=[]
            for a,style,v in sequences(c):
                try: validate(v,a,True)
                except ValueError as e: p.rejected['C: '+str(e)]+=1; break
                pending.append((a,style,v))
                if time.monotonic()>=deadline: break
            if len(pending)!=len(ACTIONS): continue
            for a,style,v in pending: p.emit('C',rec,a,style,v)
            accepted+=1
            if accepted==count: break
        if accepted!=count:
            status='deadline_partial' if time.monotonic()>=deadline else 'procedural_qa_incomplete'
            index=p.finish(strict=False,status=status,preflight=preflight)
            if status=='procedural_qa_incomplete': raise RuntimeError(f'only {accepted}/{count} procedural identities passed QA')
            print('SESSION TIME GUARD: partial dataset finalized; inspect index before freeze',flush=True)
            return index
        if not offline and (p.tiers['A']<1500 or p.tiers['B']<60):
            p.finish(strict=False,status='external_scale_shortfall',preflight=preflight)
            raise RuntimeError('Dataset v2 external scale target not met: inspect partial index; do not freeze')
        return p.finish(strict=not offline,status='complete',preflight=preflight)
    except Exception:
        # Preserve all complete samples and provenance even on source failures.
        if not (p.out/'dataset_index.json').exists():
            p.finish(strict=False,status='error_partial',preflight=preflight)
        raise
    finally: p.close()

if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--output',required=True); ap.add_argument('--count',type=int,default=2000); ap.add_argument('--shards',type=int,default=24); ap.add_argument('--offline',action='store_true'); ap.add_argument('--registry'); ap.add_argument('--live-preflight',action='store_true'); ap.add_argument('--hours',type=float,default=10.5); a=ap.parse_args()
    if a.count<1 or not 0<a.hours<=10.5 or (not a.offline and (a.count!=2000 or not 20<=a.shards<=35)): ap.error('production requires 2000 identities and 20-35 shards, maximum 10.5 hours')
    build(a.output,a.count,a.shards,a.offline,a.registry,a.live_preflight,a.hours)
