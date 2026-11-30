"""Lossless shared-grid strip ingest. No fabricated supervision or action labels."""
import hashlib,io,re,zipfile
from pathlib import Path
from urllib.parse import urlparse,urljoin,unquote
import numpy as np
from PIL import Image
from cc0_sources import verified_file,page_cc0,get,pack_links,kenney_pinned,verify_kenney_archive
from procedural_cc0 import ACTIONS

def union_place(frames,action=None):
    a=np.asarray(frames,dtype=np.uint8).copy()
    if a.ndim!=4 or a.shape[-1]!=4 or len(a)<2: raise ValueError('invalid frames')
    if np.any(~np.isin(a[...,3],[0,255])): raise ValueError('nonbinary alpha')
    a[a[...,3]==0]=0
    if any(not f[...,3].any() or f[...,3].all() or any(f[y,x,3] for y,x in ((0,0),(0,-1),(-1,0),(-1,-1))) for f in a): raise ValueError('empty or opaque frame/corner')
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
    if action in ('idle','walk'):
        bottoms=[int(np.where(f[...,3])[0].max()) for f in a]
        jitter=max(bottoms)-min(bottoms)
        if jitter: scale=min(scale,2//jitter)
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
    frames=[np.array(im.crop((x,row*height,x+width,(row+1)*height))) for x in range(0,w,width)]
    while frames and not frames[-1][...,3].any(): frames.pop()
    if len(frames)<2 or any(not f[...,3].any() for f in frames): raise ValueError('empty or interior blank frame')
    return frames

def candidate_grid(im,action):
    """A single-action strip may have rectangular cells, or be vertical.
    Evaluate all original phases, never crop around each frame independently.
    Refuse grids with foreground touching an internal cut or multiple islands.
    """
    from scipy.ndimage import label
    from pack_shards import check_frame
    arr=np.array(im.convert('RGBA')); h,w=arr.shape[:2]
    if 'A' not in im.getbands() and 'transparency' not in im.info: raise ValueError('no alpha channel')
    candidates=[]
    for vertical in (False,True):
        length=h if vertical else w
        other=w if vertical else h
        for n in range(2,25):
            if length%n: continue
            cell=length//n
            if cell<4 or other<4: continue
            # Internal cuts must not sever an opaque 4-connected foreground.
            axis=arr.swapaxes(0,1) if vertical else arr
            if any(np.any((axis[:,cut-1,3]>0)&(axis[:,cut,3]>0)) for cut in range(cell,length,cell)): continue
            frames=[arr[k*cell:(k+1)*cell,:] if vertical else arr[:,k*cell:(k+1)*cell] for k in range(n)]
            while frames and not frames[-1][...,3].any(): frames.pop()
            if len(frames)<2: continue
            try:
                if any(label(f[...,3]>0)[1]!=1 for f in frames): continue
                placed,_,_=union_place(frames,action)
                for f in placed: check_frame(f)
                # All original frames must pass at native grid, even if downsampled
                # in phase. Equal cells with one silhouette each are required.
                if len(frames)>8:
                    for k in range(len(frames)):
                        rotated=frames[k:]+frames[:k]
                        check_frame(union_place(rotated,action)[0][0])
                bottoms=[np.where(f[...,3])[0].max() for f in placed]
                if action in ('idle','walk') and max(bottoms)-min(bottoms)>2: continue
            except ValueError: continue
            candidates.append((vertical,cell,frames,placed))
    if len(candidates)!=1: raise ValueError(f'ambiguous/invalid rectangular grid {w}x{h}: {[(v,c,len(f)) for v,c,f,_ in candidates]}')
    vertical,cell,frames,placed=candidates[0]
    print('Verified rectangular sprite grid',w,h,'vertical' if vertical else 'horizontal','cell',cell,'phases',len(frames),flush=True)
    return placed

def from_png(data,entry):
    im=Image.open(io.BytesIO(data))
    if im.width*im.height>4_000_000: raise ValueError('sheet too large')
    action=entry.get('action')
    if entry.get('cell_width') is not None:
        frames,grid,scale=union_place(slice_sheet(im,entry['cell_width'],entry['cell_height'],entry.get('row',0)),action)
    else:
        frames=candidate_grid(im,action)
    return frames[0],np.concatenate(frames,axis=1),None,None,None

def inferred_action(name):
    tokens=set(re.findall(r'[a-z]+',re.sub(r'([a-z])([A-Z])',r'\1 \2',name).lower()))
    found=[a for a in ACTIONS if a in tokens]
    if 'walking' in tokens: found.append('walk')
    if 'running' in tokens: found.append('run')
    if 'standing' in tokens: found.append('idle')
    if 'jump' in tokens: found.append('hop')
    if 'react' in tokens or 'howl' in tokens: found.append('pet_react')
    return found[0] if len(set(found))==1 else None

def hf_entries(limit=200,max_pages=74):
    import requests
    repo='nyuuzyou/OpenGameArt-CC0'
    n=0
    for page in range(max_pages):
        response=requests.get('https://datasets-server.huggingface.co/rows',params=dict(dataset=repo,config='default',split='2d_art',offset=page*100,length=100),timeout=(10,20))
        response.raise_for_status()
        rows=response.json().get('rows',[])
        if not rows: break
        for item_row in rows:
            row=item_row['row']
            if set(row.get('licenses') or [])!={'CC0'}: continue
            tags=' '.join([row.get('title',''),*(row.get('tags') or [])]).lower()
            if not re.search(r'animal|creature|character|cat|dog|monster|quadruped|pet',tags): continue
            if re.search(r'fan.?art|pokemon|nintendo|disney|mario|sonic|tileset|top.?down',tags): continue
            items=row.get('files') or []
            if isinstance(items,dict): items=[dict(zip(items.keys(),v)) for v in zip(*items.values())]
            for item in items:
                url=item.get('url','')
                if not url.lower().endswith('.png'): continue
                action=inferred_action(item.get('name','')) or inferred_action(row.get('title',''))
                if action and urlparse(row.get('url','')).hostname=='opengameart.org':
                    yield dict(page=row['url'],url=url,action=action)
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
    yield from archive_sources(registry.get('sprite_archives',[]))
    try: yield from ingest(hf_entries())
    except Exception as exc: print('HF discovery skipped',exc,flush=True)

def archive_sources(entries):
    """Recheck a publisher's exact CC0 page and linked archive; use explicitly
    named action strips or consecutively numbered separate frames only."""
    for entry in entries:
        try:
            page=entry['page']; _,evidence,links=page_cc0(page)
            urls={urljoin(page,x) for x in links if urljoin(page,x)==entry['url']} if entry.get('url') else {urljoin(page,x) for x in links if unquote(urlparse(x).path).rsplit('/',1)[-1]==entry['filename']}
            if not urls and entry.get('url') and kenney_pinned(page,entry['url']): urls={entry['url']}
            if len(urls)!=1: raise ValueError('ambiguous archive URL')
            url=urls.pop(); data=get(url); archive_sha=hashlib.sha256(data).hexdigest()
            embedded_license=verify_kenney_archive(data) if kenney_pinned(page,url) else None
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                infos=z.infolist()
                if len(infos)>10000 or sum(x.file_size for x in infos)>100_000_000: raise ValueError('archive budget')
                groups={}
                print('Sprite archive members',url,[i.filename for i in infos[:45]],flush=True)
                for info in infos:
                    if not info.filename.lower().endswith('.png') or info.file_size>4_000_000: continue
                    path=Path(info.filename); action=inferred_action(path.stem) or inferred_action(str(path.parent))
                    if not action: continue
                    b=z.read(info)
                    digest=hashlib.sha256(b).hexdigest()
                    record=dict(uid='archive-'+hashlib.sha256((url+'#'+info.filename).encode()).hexdigest(),url=url,member=info.filename,license='CC0-1.0',license_url=page,license_evidence_sha256=evidence,sha256=digest,archive_sha256=archive_sha,embedded_license_sha256=embedded_license)
                    try:
                        width=entry.get('action_widths',{}).get(action)
                        v=from_png(b,dict(action=action,cell_width=width,cell_height=entry.get('cell_height')) if width else dict(action=action))
                    except (ValueError,OSError) as exc:
                        print('Sprite member rejected',info.filename,str(exc),flush=True)
                        match=re.match(r'^(.*?)[_ -]?(\d+)$',path.stem)
                        if match:
                            key=(str(path.parent),match.group(1),action)
                            groups.setdefault(key,[]).append((int(match.group(2)),info.filename,b))
                        continue
                    yield record,action,'native',v
                for (parent,stem,action),members in sorted(groups.items()):
                    try:
                        members.sort(); nums=[m[0] for m in members]
                        if not 2<=len(nums)<=32 or nums!=list(range(nums[0],nums[0]+len(nums))): continue
                        frames=[]
                        for _,_,b in members:
                            im=Image.open(io.BytesIO(b))
                            if im.width*im.height>4_000_000 or ('A' not in im.getbands() and 'transparency' not in im.info): raise ValueError('invalid frame')
                            frames.append(np.array(im.convert('RGBA')))
                        f,_,_=union_place(frames,action)
                        hashes=[dict(member=n,sha256=hashlib.sha256(b).hexdigest()) for _,n,b in members]
                        digest=hashlib.sha256(''.join(x['sha256'] for x in hashes).encode()).hexdigest()
                        rec=dict(uid='archive-'+hashlib.sha256((url+'#'+parent+'/'+stem).encode()).hexdigest(),url=url,license='CC0-1.0',license_url=page,license_evidence_sha256=evidence,sha256=digest,hash_kind='ordered member digests',members=hashes,archive_sha256=archive_sha,embedded_license_sha256=embedded_license)
                        yield rec,action,'native',(f[0],np.concatenate(f,1),None,None,None)
                    except (ValueError,OSError) as exc: print('Archive animation rejected',stem,exc,flush=True)
        except Exception as exc: print('Sprite archive skipped',entry.get('page'),exc,flush=True)
