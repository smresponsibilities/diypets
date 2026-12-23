"""Bounded, fail-closed Tier B mining. Inventory never trains until visual review and manifest pinning."""
import argparse,hashlib,io,json,re,time,zipfile
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from urllib.parse import urljoin,urlparse,unquote
import numpy as np
from PIL import Image,ImageSequence,ImageDraw
from cc0_sources import page_cc0
from tier_b_live import metadata_rows,fetch,image,values,sequence_hash,sha,MANIFEST
from ingest_2d_cc0 import candidate_grid,inferred_action

def action_of(name):
    a=inferred_action(name)
    if a: return a
    from action_aliases import parse_clips
    matches=parse_clips([name])
    return next(iter(matches)) if len(matches)==1 else None

def shortlist(limit=120):
    manifest=json.loads(MANIFEST.read_text())
    existing={e['url'] for e in manifest['sources']}
    seen=set(); candidates=[]
    for row in metadata_rows():
        if set(row.get('licenses') or [])!={'CC0'}: continue
        title=row.get('title',''); tags=' '.join(row.get('tags') or []); context=title+' '+tags
        if not re.search(r'\b(animal|animals|creature|creatures|monster|monsters|cat|dog|wolf|fox|rabbit|horse|bird|dino|dinosaur|dragon|slime|beast|pet|character|characters|slug|insect|rat|frog|turtle)\b',context,re.I): continue
        if not re.search(r'pixel|sprite|sidescroll|side.scrol|side.view|platformer',context,re.I): continue
        if re.search(r'top.down|isometric|fan.?art|pokemon|nintendo|disney|mario|sonic|tileset|8.direction|4.direction',context,re.I): continue
        page=row.get('url','')
        if urlparse(page).hostname!='opengameart.org': continue
        items=row.get('files') or []
        if isinstance(items,dict): items=[dict(zip(items.keys(),v)) for v in zip(*items.values())]
        for item in items:
            url=item.get('url',''); ext=Path(urlparse(url).path).suffix.lower()
            if url in seen or url in existing or ext not in ('.png','.gif','.zip') or urlparse(url).hostname!='opengameart.org': continue
            file=unquote(Path(urlparse(url).path).stem)
            action=action_of(file) or action_of(item.get('name',''))
            # Filename or explicitly single-animation title only; no guessing row semantics.
            if not action and ext!='.zip': action=action_of(title)
            if not action and ext!='.zip': continue
            seen.add(url)
            priority=0 if re.search(r'animal|creature|monster|cat|dog|wolf|fox|rabbit|horse|bird|dino|dragon|slime|pet|slug|insect|rat|frog|turtle',context,re.I) else 1
            candidates.append((priority,dict(page=page,url=url,action=action,title=title)))
    return [e for _,e in sorted(candidates,key=lambda x:(x[0],x[1]['page'],x[1]['url']))[:limit]]

def decode_reviewed(raw,e):
    layout=e['layout']; data=raw
    if e.get('members'):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if len(z.infolist())>10000 or sum(i.file_size for i in z.infolist())>100_000_000: raise ValueError('archive budget')
            frames=[]
            for member in e['members']:
                data=z.read(member['name'])
                if sha(data)!=member['sha256']: raise ValueError('individual frame digest mismatch')
                frames.append(np.array(image(data)))
            if len(frames)!=layout['frame_count']: raise ValueError('reviewed frame count changed')
            return frames
    if e.get('member'):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if len(z.infolist())>10000 or sum(i.file_size for i in z.infolist())>100_000_000: raise ValueError('archive budget')
            data=z.read(e['member'])
            if sha(data)!=e.get('member_sha256'): raise ValueError('member digest mismatch')
    if layout['format']=='gif':
        im=Image.open(io.BytesIO(data))
        if im.format!='GIF' or not im.is_animated: raise ValueError('not animated GIF')
        frames=[np.array(f.convert('RGBA')) for f in ImageSequence.Iterator(im)]
    else:
        im=image(data); w,h=layout['cell_width'],layout['cell_height']
        if layout.get('vertical'):
            frames=[np.array(im.crop((0,i*h,w,(i+1)*h))) for i in range(im.height//h)]
        else:
            from ingest_2d_cc0 import slice_sheet
            frames=slice_sheet(im,w,h,layout.get('row',0))
        while frames and not frames[-1][...,3].any(): frames.pop()
    if len(frames)!=layout['frame_count']: raise ValueError('reviewed frame count changed')
    return frames

def inspect_blob(data,action):
    im=Image.open(io.BytesIO(data))
    if im.width*im.height>4_000_000: raise ValueError('oversized image')
    if im.format=='GIF':
        if not im.is_animated or im.n_frames>40: raise ValueError('not bounded animated GIF')
        frames=[np.array(f.convert('RGBA')) for f in ImageSequence.Iterator(im)]
        layout=dict(format='gif',frame_count=len(frames))
    else:
        frames,layout=candidate_grid(image(data),action,return_layout=True)
        layout['format']='png'
    v=values(frames,action,'right')
    return v,layout

def inspect_source(entry):
    out=[]; errors=[]
    try:
        _,evidence,links=page_cc0(entry['page'])
        if entry['url'] not in {urljoin(entry['page'],x) for x in links}: raise ValueError('not publisher linked')
        raw=fetch(dict(entry,id='mine'),inventory=True); digest=sha(raw)
        def inspect(data,action,member=None):
            try:
                v,layout=inspect_blob(data,action)
                identity=entry['page'].rsplit('/',1)[-1]
                if member:
                    stem=re.sub(r'(?i)[ _-]*(idle|walk|run|jump|hop|sit|attack|bite|happy|march|trot)[ _-]*(?:loop)?[ _-]*\d*$','',Path(member).stem)
                    if stem: identity+='-'+stem.lower()
                pin=dict(id='mined-'+sha((entry['url']+'#'+(member or '')).encode())[:16],page=entry['page'],url=entry['url'],license='CC0-1.0',sha256=digest,kind='reviewed',identity=identity,action=action,layout=layout,facing=None,license_evidence_sha256=evidence)
                if member: pin.update(member=member,member_sha256=sha(data))
                out.append((pin,v))
            except Exception as exc: errors.append(dict(url=entry['url'],member=member,action=action,reason=str(exc)))
        def inspect_group(members,action,identity):
            try:
                ordered=sorted(members,key=lambda x:x[0])
                indexes=[n for n,_ in ordered]
                if len(indexes)<2 or len(indexes)>40 or indexes!=list(range(indexes[0],indexes[0]+len(indexes))): raise ValueError('nonconsecutive numbered sequence')
                frames=[]; pins=[]
                for _,info in ordered:
                    data=z.read(info); frames.append(np.array(image(data))); pins.append(dict(name=info.filename,sha256=sha(data)))
                v=values(frames,action,'right')
                pin=dict(id='mined-'+sha((entry['url']+'#'+pins[0]['name']).encode())[:16],page=entry['page'],url=entry['url'],license='CC0-1.0',sha256=digest,kind='reviewed',identity=entry['page'].rsplit('/',1)[-1]+'-'+identity,action=action,layout=dict(format='frames',frame_count=len(frames)),facing=None,license_evidence_sha256=evidence,members=pins)
                out.append((pin,v))
            except Exception as exc: errors.append(dict(url=entry['url'],member=identity,action=action,reason=str(exc)))
        if entry['url'].lower().endswith('.zip'):
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                infos=z.infolist()
                if len(infos)>10000 or sum(i.file_size for i in infos)>100_000_000: raise ValueError('archive budget')
                groups={}
                for info in infos[:1500]:
                    path=Path(info.filename)
                    if path.suffix.lower() not in ('.png','.gif') or info.file_size>4_000_000: continue
                    if re.search(r'(^|[/_ -])(?:x[2-9]|[2-9]x|[2-9]00%)(?:[/_ -]|$)',str(path),re.I): continue
                    action=action_of(path.stem) or action_of(path.parent.name)
                    if not action: continue
                    match=re.fullmatch(r'(.*?)[ _-]*\(?(\d+)\)?',path.stem)
                    if path.suffix.lower()=='.png' and match:
                        groups.setdefault((str(path.parent),match.group(1),action),[]).append((int(match.group(2)),info))
                    else: inspect(z.read(info),action,info.filename)
                for (parent,stem,action),members in groups.items():
                    if len(members)>1:
                        identity=re.sub(r'(?i)[ _-]*(idle|walk|run|jump|hop|sit|attack|bite|happy|march|trot)[ _-]*(?:loop)?[ _-]*\d*$','',stem).strip(' _-')
                        inspect_group(members,action,identity or parent)
                    else: inspect(z.read(members[0][1]),action,members[0][1].filename)
        else: inspect(raw,entry['action'])
    except Exception as exc: errors.append(dict(url=entry['url'],reason=str(exc)))
    return out,errors

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--output',required=True); ap.add_argument('--limit',type=int,default=120); a=ap.parse_args()
    root=Path(a.output); root.mkdir(parents=True,exist_ok=True)
    start=time.monotonic(); entries=shortlist(a.limit); print('MINING SOURCES',len(entries),flush=True)
    rows=[]; errors=[]; seen=set()
    with ThreadPoolExecutor(max_workers=6) as pool:
        for result in pool.map(inspect_source,entries):
            candidates,rejects=result; errors.extend(rejects)
            for pin,v in candidates:
                key=sequence_hash(v)
                if key in seen: continue
                seen.add(key); rows.append((pin,v))
    rows.sort(key=lambda row:(row[0]['page'],row[0].get('member',''),row[0]['url']))
    for i,(pin,v) in enumerate(rows): pin['review_index']=i
    (root/'candidate_manifest.json').write_text(json.dumps([pin for pin,_ in rows],indent=2))
    (root/'mining_rejections.json').write_text(json.dumps(errors,indent=2))
    for start_i in range(0,len(rows),24):
        page=rows[start_i:start_i+24]
        sheet=Image.new('RGB',(820,len(page)*104),(28,28,28)); d=ImageDraw.Draw(sheet)
        for j,(pin,v) in enumerate(page):
            y=j*104; d.text((4,y+3),f"{pin['review_index']} | {pin['identity'][:68]} | {pin['action']} | {pin.get('member','')[-35:]}",fill='white')
            for k in range(8):
                im=Image.fromarray(v[1][:,k*128:(k+1)*128]).resize((80,80),Image.Resampling.NEAREST)
                tile=Image.new('RGB',(80,80),(200,200,200)); tile.paste(im,mask=im.getchannel('A')); sheet.paste(tile,(5+k*100,y+20))
        sheet.save(root/f'candidate_review_{start_i//24:03d}.png')
    print('MINING SUMMARY '+json.dumps(dict(sources=len(entries),candidates=len(rows),rejections=len(errors),elapsed_seconds=round(time.monotonic()-start,1))),flush=True)
if __name__=='__main__': main()
