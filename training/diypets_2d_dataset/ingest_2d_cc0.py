"""Lossless shared-grid strip ingest. No fabricated supervision or action labels."""
import hashlib,io,re
from pathlib import Path
from urllib.parse import urlparse
import numpy as np
from PIL import Image
from cc0_sources import verified_file
from procedural_cc0 import ACTIONS

def union_place(frames):
    a=np.asarray(frames,dtype=np.uint8).copy()
    if a.ndim!=4 or a.shape[-1]!=4 or len(a)<2: raise ValueError('invalid frames')
    if np.any(~np.isin(a[...,3],[0,255])): raise ValueError('nonbinary alpha')
    a[a[...,3]==0]=0
    if any(not f[...,3].any() or f[...,3].all() for f in a): raise ValueError('empty or opaque frame')
    yy,xx=np.where(np.any(a[...,3]>0,axis=0))
    x0,x1,y0,y1=xx.min(),xx.max()+1,yy.min(),yy.max()+1
    a=a[:,y0:y1,x0:x1]; h,w=a.shape[1:3]
    native=1
    for k in (4,3,2):
        if h%k or w%k: continue
        low=a[:,::k,::k]
        if np.array_equal(a,np.repeat(np.repeat(low,k,1),k,2)):
            native=k; a=low; break
    h,w=a.shape[1:3]; scale=min(4,126//h,126//w)
    if scale<1: raise ValueError('union foreground exceeds 126px on native grid')
    a=np.repeat(np.repeat(a,scale,1),scale,2)
    out=np.zeros((8,128,128,4),np.uint8)
    h,w=a.shape[1:3]; x=(128-w)//2; y=127-h
    out[:,y:y+h,x:x+w]=a[np.arange(8)*len(a)//8]
    return out,native,scale

def slice_sheet(im,width=None,height=None,row=0):
    if 'A' not in im.getbands() and 'transparency' not in im.info: raise ValueError('no alpha channel')
    im=im.convert('RGBA'); w,h=im.size
    if width is None:
        # Only infer unambiguous horizontal square strips; explicit grids for all others.
        if w%h or not 2<=w//h<=16: raise ValueError('ambiguous sprite grid')
        width=height=h
    if not width or not height or w%width or h%height or not 0<=row<h//height: raise ValueError('bad cell grid')
    return [np.array(im.crop((x,row*height,x+width,(row+1)*height))) for x in range(0,w,width)]

def from_png(data,entry):
    im=Image.open(io.BytesIO(data))
    if im.width*im.height>4_000_000: raise ValueError('sheet too large')
    frames,grid,scale=union_place(slice_sheet(im,entry.get('cell_width'),entry.get('cell_height'),entry.get('row',0)))
    return frames[0],np.concatenate(frames,axis=1),None,None,None

def inferred_action(name):
    tokens=set(re.findall(r'[a-z]+',name.lower()))
    found=[a for a in ACTIONS if a in tokens]
    if 'jump' in tokens: found.append('hop')
    if 'react' in tokens: found.append('pet_react')
    return found[0] if len(set(found))==1 else None

def hf_entries(limit=200):
    from datasets import load_dataset
    ds=load_dataset('nyuuzyou/OpenGameArt-CC0',split='2d_art',streaming=True)
    n=0
    for row in ds:
        if set(row.get('licenses') or [])!={'CC0'}: continue
        tags=' '.join([row.get('title',''),*(row.get('tags') or [])]).lower()
        if not re.search(r'animal|creature|character|cat|dog|monster|quadruped|pet',tags): continue
        if re.search(r'fan.?art|pokemon|nintendo|disney|mario|sonic|tileset|top.?down',tags): continue
        for item in row.get('files') or []:
            if not item['url'].lower().endswith('.png'): continue
            action=inferred_action(item.get('name','')) or inferred_action(row.get('title',''))
            if action and urlparse(row['url']).hostname=='opengameart.org':
                yield dict(page=row['url'],url=item['url'],action=action)
                n+=1
                if n>=limit: return

def sources(registry):
    def ingest(entries):
        for e in entries:
            try:
                if e['action'] not in ACTIONS: raise ValueError('unknown action')
                data,evidence=verified_file(e['page'],e['url'])
                digest=hashlib.sha256(data).hexdigest()
                if e.get('sha256',digest)!=digest: raise ValueError('hash mismatch')
                v=from_png(data,e)
                rec=dict(uid='sprite-'+hashlib.sha256((e['page']+'|'+e['url']).encode()).hexdigest(),url=e['url'],
                         license='CC0-1.0',license_url=e['page'],license_evidence_sha256=evidence,sha256=digest)
                yield rec,e['action'],'native',v
            except Exception as exc: print('Sprite skipped',e.get('url'),exc,flush=True)
    yield from ingest(registry.get('sprite_packs',[]))
    try: yield from ingest(hf_entries())
    except Exception as exc: print('HF discovery skipped',exc,flush=True)
