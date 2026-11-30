"""Manifest-driven Tier B: pin upstream bytes, decode source layouts, QA every phase."""
import argparse,hashlib,io,json,os,re,time,zipfile
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from urllib.parse import urljoin
from cc0_sources import get,page_cc0
from ingest_2d_cc0 import union_place,slice_sheet,inferred_action,candidate_grid
from pack_shards import check_frame,validate
MANIFEST=Path(__file__).with_name('tier_b_manifest.json')
CACHE=Path(os.environ.get('DIYPETS_TIER_B_CACHE','/tmp/diypets-tier-b-cache'))
def sha(data): return hashlib.sha256(data).hexdigest()
def fetch(entry,inventory=False):
    CACHE.mkdir(parents=True,exist_ok=True)
    expected=entry.get('sha256'); url=entry['url']
    if not expected and not inventory: raise ValueError('unpinned source')
    path=CACHE/(expected or sha(url.encode()))
    if path.is_file():
        data=path.read_bytes()
        if not expected or sha(data)==expected: return data
        path.unlink()
    for attempt in range(3):
        try:
            data=get(url,30_000_000)
            actual=sha(data)
            if expected and expected!=actual: raise ValueError('SHA256 mismatch '+actual)
            tmp=path.with_suffix('.tmp'); tmp.write_bytes(data); tmp.replace(path)
            print('TIER_B_PIN',entry.get('id','metadata'),actual,flush=True)
            return data
        except Exception as e:
            if attempt==2: raise
            time.sleep(1+attempt)
def metadata_rows(inventory=False):
    import zstandard as zstd
    entry=json.loads(MANIFEST.read_text())['metadata']
    raw=fetch(entry,inventory)
    print('TIER_B_PIN metadata',sha(raw),flush=True)
    with zstd.ZstdDecompressor().stream_reader(io.BytesIO(raw)) as reader:
        with io.TextIOWrapper(reader,encoding='utf-8') as lines:
            for line in lines:
                row=json.loads(line)
                yield row.get('row',row)
def image(raw):
    im=Image.open(io.BytesIO(raw))
    if im.width*im.height>4_000_000 or ('A' not in im.getbands() and 'transparency' not in im.info): raise ValueError('missing alpha or oversized source')
    return im.convert('RGBA')
def explicit(im,w,h,row,count=None):
    frames=slice_sheet(im,w,h,row)
    if count is not None and len(frames)!=count: raise ValueError(f'expected {count} frames, got {len(frames)}')
    return frames
def values(frames,action):
    # Every original phase must pass QA, including phases skipped by 8-frame sampling.
    out,_,scale=union_place(frames,action)
    if all(np.array_equal(frames[0],f) for f in frames[1:]): raise ValueError('static repeated frames')
    for i in range(len(frames)):
        try: check_frame(union_place(frames[i:]+frames[:i],action)[0][0])
        except ValueError as e: raise ValueError(f'phase {i}: {e}') from e
    v=(out[0],np.concatenate(out,1),None,None,None)
    validate(v,action,False)
    return v
def sequence_hash(v):
    # Ignore palette and native scale; compare normalized binary silhouettes for every phase.
    strip=v[1]; masks=np.stack([strip[:,128*i:128*(i+1),3]>0 for i in range(8)])
    yy,xx=np.where(masks.any(0)); masks=masks[:,yy.min():yy.max()+1,xx.min():xx.max()+1]
    tiles=[np.asarray(Image.fromarray(m.astype(np.uint8)*255).resize((32,32),Image.Resampling.NEAREST)) for m in masks]
    # Phase-shift equivalent loops are duplicates.
    return min(sha(np.stack(tiles[i:]+tiles[:i]).tobytes()) for i in range(8))
class Report:
    def __init__(self,root):
        self.root=Path(root); self.root.mkdir(parents=True,exist_ok=True); self.rows=[]; self.tiles=[]
    def add(self,identity,action,name,status,reason='',frames=None):
        row=dict(identity=identity,action=action,source=name,status=status,reason=reason)
        self.rows.append(row); print('TIER_B_CANDIDATE '+json.dumps(row),flush=True)
        if frames is not None and len(self.tiles)<96:
            try:
                images=[Image.fromarray(np.asarray(f,dtype=np.uint8)).convert('RGBA') for f in frames[:8]]
                self.tiles.append((row,images))
            except Exception: pass
    def finish(self):
        (self.root/'tier_b_rejections.json').write_text(json.dumps(self.rows,indent=2))
        width=800; rowh=96
        im=Image.new('RGB',(width,max(rowh,len(self.tiles)*rowh)),(35,35,35)); d=ImageDraw.Draw(im)
        for i,(row,frames) in enumerate(self.tiles):
            y=i*rowh
            d.text((6,y+2),f"{row['status']} | {row['identity']} | {row['action']} | {row['reason'][:100]}",fill='white')
            for j,f in enumerate(frames):
                f.thumbnail((78,72),Image.Resampling.NEAREST)
                bg=Image.new('RGB',(80,72),(200,200,200)); bg.paste(f,((80-f.width)//2,(72-f.height)//2),f)
                im.paste(bg,(6+j*96,y+20))
        im.save(self.root/'tier_b_qa_contact_sheet.png')
def accepted_sources(report=None,inventory=False,discover=True):
    manifest=json.loads(MANIFEST.read_text()); seen=set()
    def candidate(entry,identity,action,name,frames,source_sha,evidence):
        try:
            v=values(frames,action); digest=sha(v[1].tobytes()); shape=sequence_hash(v)
            if digest in seen or shape in seen: raise ValueError('duplicate content/silhouette')
            seen.update((digest,shape))
            rec=dict(uid='tier-b:'+sha((entry['url']+'#'+name).encode()),identity=identity,url=entry['url'],member=name,license='CC0-1.0',license_url=entry['page'],license_evidence_sha256=evidence,sha256=source_sha,sequence_sha256=digest,silhouette_sha256=shape)
            if report: report.add(identity,action,name,'accepted',frames=[v[1][:,128*i:128*(i+1)] for i in range(8)])
            yield rec,action,'native',v
        except ValueError as e:
            if report: report.add(identity,action,name,'rejected',str(e),frames)
    for e in manifest['sources']:
        try:
            if e['license']!='CC0-1.0': raise ValueError('not CC0')
            _,evidence,links=page_cc0(e['page'])
            if e['url'] not in {urljoin(e['page'],x) for x in links}: raise ValueError('URL not publisher linked')
            raw=fetch(e,inventory); digest=sha(raw); print('TIER_B_PIN',e['id'],digest,flush=True)
            if e['kind'] in ('grid','strip'):
                im=image(raw); print('TIER_B_LAYOUT',e['id'],im.size,flush=True)
                if e['kind']=='strip':
                    layouts=[(0,e['action'],e['count'])]
                    w,h=e['cell']
                else:
                    layouts=[(i,a,c) for i,(a,c) in enumerate(e['rows']) if a]
                    w,h=e.get('cell',(im.width//e.get('grid_columns',6),im.height//len(e['rows'])))
                for row,action,count in layouts:
                    name=e['id']+':row'+str(row)
                    try: frames=explicit(im,w,h,row,count)
                    except ValueError as exc:
                        if report: report.add(e['identity'],action,name,'rejected',str(exc),[np.array(im)])
                        continue
                    yield from candidate(e,e['identity'],action,name,frames,digest,evidence)
            else:
                with zipfile.ZipFile(io.BytesIO(raw)) as z:
                    infos=z.infolist()
                    if len(infos)>10000 or sum(i.file_size for i in infos)>100_000_000: raise ValueError('archive budget')
                    print('TIER_B_MEMBERS',e['id'],[i.filename for i in infos[:90]],flush=True)
                    if e['kind']=='gif_archive':
                        from PIL import ImageSequence
                        for member,action in e['animations'].items():
                            try:
                                im=Image.open(io.BytesIO(z.read(member)))
                                if im.format!='GIF' or not im.is_animated: raise ValueError('not animated GIF')
                                frames=[np.array(frame.convert('RGBA')) for frame in ImageSequence.Iterator(im)]
                                print('TIER_B_GIF_LAYOUT',member,im.size,len(frames),flush=True)
                                yield from candidate(e,e['identity'],action,member,frames,digest,evidence)
                            except Exception as exc:
                                if report: report.add(e['identity'],action,member,'rejected',str(exc))
                        continue
                    groups={}
                    for info in infos:
                        if not info.filename.lower().endswith('.png') or info.file_size>4_000_000: continue
                        path=Path(info.filename)
                        if e['kind']=='wild':
                            species=path.stem.split('_')[0]; action=inferred_action(path.stem)
                            if species not in e['cells'] or not action: continue
                            im=image(z.read(info)); w,h=e['cells'][species]
                            try: frames=explicit(im,w,h,0,e['frame_counts'][species][action])
                            except ValueError as exc:
                                if report: report.add('scratchio-'+species,action,info.filename,'rejected',str(exc),[np.array(im)])
                                continue
                            yield from candidate(e,'scratchio-'+species,action,info.filename,frames,digest,evidence)
                        else:
                            if e.get('native_only') and re.search(r'(?:x[24]|[24]x|[24]00%)',str(path),re.I): continue
                            action=inferred_action(path.stem) or inferred_action(str(path.parent))
                            if not action: continue
                            identity=e.get('identity')
                            if not identity:
                                species=next((s for s in e.get('species',[]) if s in str(path).lower()),None)
                                if not species: continue
                                identity=e['identity_prefix']+'-'+species
                            m=re.fullmatch(e.get('frame_pattern',r'^(.*?)[_ -]?(\d+)\.png$'),path.name)
                            if m: groups.setdefault((identity,action,str(path.parent),m.group(1)),[]).append((int(m.group(2)),info))
                            else:
                                im=image(z.read(info))
                                try:
                                    placed=candidate_grid(im,action)
                                    yield from candidate(e,identity,action,info.filename,list(placed),digest,evidence)
                                except ValueError as exc:
                                    if report: report.add(identity,action,info.filename,'rejected',str(exc),[np.array(im)])
                    for (identity,action,parent,stem),members in sorted(groups.items()):
                        members.sort(key=lambda x:x[0]); nums=[n for n,_ in members]
                        if len(nums)<2 or nums!=list(range(nums[0],nums[0]+len(nums))): continue
                        if e.get('frame_counts',{}).get(stem,len(nums))!=len(nums):
                            if report: report.add(identity,action,parent+'/'+stem,'rejected','incorrect frame count')
                            continue
                        frames=[np.array(image(z.read(info))) for _,info in members]
                        name=parent+'/'+stem
                        yield from candidate(e,identity,action,name,frames,digest,evidence)
        except Exception as exc:
            if report: report.add(e['id'],'',e['url'],'rejected',str(exc))
            print('TIER_B_SOURCE_ERROR',e['id'],str(exc),flush=True)
    # Metadata is independently pinned and parsed; discovered assets are not admitted
    # without a pinned explicit source manifest entry and author-verified action layout.
    if discover:
        try:
            from ingest_2d_cc0 import hf_entries
            count=sum(1 for _ in metadata_rows(inventory))
            shortlist=list(hf_entries(limit=200)) if not inventory else []
            print('TIER_B_METADATA_ROWS',count,'locally filtered candidates',len(shortlist),flush=True)
            if report: (report.root/'tier_b_discovery.json').write_text(json.dumps(shortlist,indent=2))
        except Exception as exc:
            print('TIER_B_METADATA_ERROR',str(exc),flush=True)
            if report: report.add('metadata','',manifest['metadata']['url'],'rejected',str(exc))
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--output',required=True); ap.add_argument('--inventory',action='store_true'); args=ap.parse_args()
    report=Report(args.output); rows=[]
    try:
        for rec,a,style,v in accepted_sources(report,args.inventory): rows.append(dict(identity=rec['identity'],action=a,sha256=rec['sequence_sha256'],silhouette_sha256=rec['silhouette_sha256']))
    finally: report.finish()
    ids=sorted({r['identity'] for r in rows})
    passed=len(rows)>=6 and len(ids)>=3 and not args.inventory
    summary=dict(tier_b_sequences_ingested=len(rows),tier_b_identities=len(ids),identities=ids,status='passed' if passed else 'inventory' if args.inventory else 'failed')
    (Path(args.output)/'tier_b_summary.json').write_text(json.dumps(summary,indent=2))
    print('TIER_B_SUMMARY '+json.dumps(summary),flush=True)
    if not passed: raise SystemExit(1)
if __name__=='__main__': main()
),path.name)
                            if m: groups.setdefault((identity,action,str(path.parent),m.group(1)),[]).append((int(m.group(2)),info))
                            else:
                                im=image(z.read(info))
                                try:
                                    placed=candidate_grid(im,action)
                                    yield from candidate(e,identity,action,info.filename,list(placed),digest,evidence)
                                except ValueError as exc:
                                    if report: report.add(identity,action,info.filename,'rejected',str(exc),[np.array(im)])
                    for (identity,action,parent,stem),members in sorted(groups.items()):
                        members.sort(key=lambda x:x[0]); nums=[n for n,_ in members]
                        if len(nums)<2 or nums!=list(range(nums[0],nums[0]+len(nums))): continue
                        frames=[np.array(image(z.read(info))) for _,info in members]
                        name=parent+'/'+stem
                        yield from candidate(e,identity,action,name,frames,digest,evidence)
        except Exception as exc:
            if report: report.add(e['id'],'',e['url'],'rejected',str(exc))
            print('TIER_B_SOURCE_ERROR',e['id'],str(exc),flush=True)
    # Metadata is independently pinned and parsed; discovered assets are not admitted
    # without a pinned explicit source manifest entry and author-verified action layout.
    if discover:
        try:
            count=sum(1 for _ in metadata_rows(inventory))
            print('TIER_B_METADATA_ROWS',count,flush=True)
        except Exception as exc:
            print('TIER_B_METADATA_ERROR',str(exc),flush=True)
            if report: report.add('metadata','',manifest['metadata']['url'],'rejected',str(exc))
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--output',required=True); ap.add_argument('--inventory',action='store_true'); args=ap.parse_args()
    report=Report(args.output); rows=[]
    try:
        for rec,a,style,v in accepted_sources(report,args.inventory): rows.append(dict(identity=rec['identity'],action=a,sha256=rec['sequence_sha256'],silhouette_sha256=rec['silhouette_sha256']))
    finally: report.finish()
    ids=sorted({r['identity'] for r in rows})
    passed=len(rows)>=6 and len(ids)>=3 and not args.inventory
    summary=dict(tier_b_sequences_ingested=len(rows),tier_b_identities=len(ids),identities=ids,status='passed' if passed else 'inventory' if args.inventory else 'failed')
    (Path(args.output)/'tier_b_summary.json').write_text(json.dumps(summary,indent=2))
    print('TIER_B_SUMMARY '+json.dumps(summary),flush=True)
    if not passed: raise SystemExit(1)
if __name__=='__main__': main()
