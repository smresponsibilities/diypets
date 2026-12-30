"""Fail-closed CC0 acquisition. No unverified source bytes are admitted to training.
Asset declarations are not proof: recheck exact upstream CC0 evidence before download.
"""
import hashlib, html, json, re, urllib.request, urllib.parse, zipfile
from pathlib import Path
from html.parser import HTMLParser

CC0='CC0-1.0'
QUATERNIUS='https://quaternius.com/packs/ultimateanimatedanimals.html'
KENNEY='https://kenney.nl/assets/mini-characters'
KENNEY_MIRROR='https://opengameart.org/content/mini-character-1'
LIMIT=300_000_000

class Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('a','button'):
            for k,v in attrs:
                if k in ('href','data-url','data-download','data-href') and v: self.links.append(v)
            for k,v in attrs:
                if k=='onclick' and v:
                    self.links.extend(re.findall(r'https://[^\s\x22\x27<>]+',v))

def get(url,limit=LIMIT):
    if urllib.parse.urlparse(url).scheme!='https': raise ValueError('HTTPS required')
    if urllib.parse.urlparse(url).hostname in ('drive.google.com','docs.google.com','drive.usercontent.google.com'): raise ValueError('Google Drive banned')
    import requests
    data=bytearray()
    import time
    deadline=time.monotonic()+60
    with requests.get(url,headers={'User-Agent':'DIYPets-CC0-Factory/1.0'},timeout=(10,30),stream=True) as r:
        print('HTTP RESPONSE',r.status_code,r.url.split('?')[0],r.headers.get('Content-Type',''),flush=True)
        if not r.ok:
            print('HTTP MAGIC',url,next(r.iter_content(4),b'')[:4].hex(),flush=True)
            r.raise_for_status()
        if any(urllib.parse.urlparse(x.url).scheme!='https' or urllib.parse.urlparse(x.url).hostname in ('drive.google.com','docs.google.com','drive.usercontent.google.com') for x in [*r.history,r]): raise ValueError('insecure or Drive redirect')
        for chunk in r.iter_content(65536):
            if time.monotonic()>deadline: raise TimeoutError('download wall-time limit')
            if not data: print('HTTP MAGIC',url,chunk[:4].hex(),flush=True)
            data.extend(chunk)
            if len(data)>limit: raise ValueError('download limit exceeded')
    if url.lower().endswith('.zip') and not zipfile.is_zipfile(__import__('io').BytesIO(data)): raise ValueError('non-ZIP response; magic '+bytes(data[:4]).hex())
    return bytes(data)

def page_cc0(url):
    raw=get(url,2_000_000); s=raw.decode('utf-8','replace'); parser=Links(); parser.feed(s)
    explicit_kenney=urllib.parse.urlparse(url).hostname=='kenney.nl' and urllib.parse.urlparse(url).path.startswith('/assets/') and bool(re.search(r'Creative Commons\s+CC0',re.sub(r'<[^>]*>',' ',s),re.I))
    if not explicit_kenney and not any(urllib.parse.urlparse(x).hostname in ('creativecommons.org','www.creativecommons.org') and urllib.parse.urlparse(x).path.startswith('/publicdomain/zero/1.0') for x in parser.links):
        raise ValueError('no explicit upstream CC0 1.0 license link')
    if any(urllib.parse.urlparse(x).hostname in ('creativecommons.org','www.creativecommons.org') and urllib.parse.urlparse(x).path.startswith('/licenses/') for x in parser.links):
        raise ValueError('conflicting non-CC0 license link')
    return s,hashlib.sha256(raw).hexdigest(),parser.links

def unpack(blob,root):
    import io
    root.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        if sum(i.file_size for i in z.infolist())>LIMIT: raise ValueError('archive expansion limit')
        for i in z.infolist():
            if not (root/i.filename).resolve().is_relative_to(root.resolve()) or (i.external_attr>>16)&0o170000==0o120000: raise ValueError('unsafe archive member')
        z.extractall(root)

def candidates(root):
    # Prefer self-contained GLB over FBX; never use arbitrary blend scripts.
    paths=sorted(root.rglob('*')); result={}
    for p in paths:
        if p.is_file() and p.suffix.lower() in ('.glb','.fbx','.gltf'):
            if any(x in p.stem.lower() for x in ('animation-only','animation_only','animations-only')): continue
            key=p.stem.casefold()
            if key not in result or p.suffix.lower()=='.glb': result[key]=p
    return sorted(result.values(),key=lambda p: (bool(re.search(r'(^|[ _-])(idle|walk|run|jump|animation|anim)([ _-]|$)',p.stem,re.I)),p.as_posix()))

def objaverse_eligible(a):
    if a.get('license')!='cc0': return False
    try: animated=int(a.get('animationCount',0))>0
    except (TypeError,ValueError): return False
    tags=' '.join(str(x.get('name','')) if isinstance(x,dict) else str(x) for x in (a.get('tags') or [])+(a.get('categories') or []))
    description=' '.join(str(a.get(x,'')) for x in ('name','description'))+' '+tags
    if re.search(r'fan.?art|pokemon|disney|marvel|minecraft|sonic|nintendo|fnaf',description,re.I): return False
    return animated and bool(re.search(r'\b(animal|animals|character|characters|creature|creatures|quadruped|mascot|dog|cat|cow|horse|bear|rabbit|sheep|pig|fox|deer|wolf|lion|tiger|panda)\b',tags,re.I))

def discover_objaverse():
    import objaverse
    categories=objaverse.load_lvis_annotations()
    species={'dog','cat','cow','horse','bear','rabbit','sheep','pig','elephant','giraffe','lion','tiger','fox','deer','goat','monkey','zebra','wolf','panda'}
    uids={u for category,values in categories.items() if category.lower().split('(')[0].strip() in species for u in values}
    # Fixed, bounded metadata discovery; no object download before the exact CC0 filter.
    return {u:'-Y' for u in sorted(uids,key=lambda x:hashlib.sha256(x.encode()).hexdigest())[:2500]}

def objaverse_assets(root,approved_uids):
    """Only manually reviewed UID candidates; exact license filter BEFORE load_objects."""
    if not approved_uids: return
    import objaverse
    annotations=objaverse.load_annotations(uids=list(approved_uids))
    accepted={u:a for u,a in annotations.items() if u in approved_uids and objaverse_eligible(a)}
    if not accepted: return
    accepted=dict(list(sorted(accepted.items()))[:80])
    print('Objaverse verified CC0 selected:',len(accepted),flush=True)
    for uid in sorted(accepted):
        try: paths=objaverse.load_objects(uids=[uid],download_processes=1)
        except Exception as exc: print('Objaverse object skipped',uid,str(exc),flush=True); continue
        if uid not in paths: continue
        p=paths[uid]
        if uid not in accepted: raise ValueError('unexpected downloaded UID')
        path=Path(p)
        if path.suffix.lower()!='.glb' or path.stat().st_size>LIMIT: continue
        a=accepted[uid]
        yield path,dict(uid='objaverse:'+uid,url='https://sketchfab.com/models/'+uid,license=CC0,verified_source_license=a['license'],license_url='https://sketchfab.com/models/'+uid,annotation_sha256=hashlib.sha256(json.dumps(a,sort_keys=True).encode()).hexdigest(),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),source='objaverse',forward=approved_uids[uid] if isinstance(approved_uids,dict) else '-Y')

def verified_file(page,url):
    from urllib.parse import urljoin
    _,digest,links=page_cc0(page)
    if url not in {urljoin(page,x) for x in links}: raise ValueError('download not linked by license authority')
    data=get(url)
    return data,digest

def additional_packs(root,registry):
    for entry in registry.get('rig_packs',[]):
        page=entry['page']
        try:
            _,evidence,links=page_cc0(page)
            links=[urllib.parse.urljoin(page,x) for x in links]
            dest=root/hashlib.sha256(page.encode()).hexdigest()[:16]; dest.mkdir(parents=True,exist_ok=True)
            urls=pack_links(page,links)
            if entry.get('url'): urls=[u for u in urls if u==entry['url']]
            if entry.get('filename'):
                urls=[u for u in urls if urllib.parse.unquote(urllib.parse.urlparse(u).path).rsplit('/',1)[-1]==entry['filename']]
            if len(urls)>1 and (entry.get('filename') or entry.get('expected_path')): raise ValueError('ambiguous pinned download')
            if not urls and entry.get('url') and kenney_pinned(page,entry['url']): urls=[entry['url']]
            if not urls: raise ValueError('no directly licensed download link')
            for url in sorted(set(urls))[:2]:
                blob=get(url); archive_sha=hashlib.sha256(blob).hexdigest()
                embedded_license=verify_kenney_archive(blob) if kenney_pinned(page,url) else None
                unpack(blob,dest)
                for z in sorted(dest.rglob('*.zip'))[:8]:
                    if z.stat().st_size<=LIMIT: unpack(z.read_bytes(),z.with_suffix(''))
                for path in candidates(dest)[:int(entry.get('max_models',80))]:
                    if path.stat().st_size>LIMIT: continue
                    if page.endswith('/prototype-kit') and not path.stem.startswith('animal-'): continue
                    try: dependencies=gltf_dependencies(path,dest)
                    except ValueError as exc: print('Unsafe glTF rejected',path,exc,flush=True); continue
                    print('RIG CANDIDATE',page,path.relative_to(dest).as_posix(),flush=True)
                    yield path,dict(uid=hashlib.sha256((page+path.relative_to(dest).as_posix()).encode()).hexdigest(),url=url,member=path.relative_to(dest).as_posix(),license=CC0,license_url=page,license_evidence_sha256=evidence,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),archive_sha256=archive_sha,embedded_license_sha256=embedded_license,dependencies=dependencies,source=page,forward=entry.get('forward','-Y'))
                if candidates(dest): break
        except Exception as exc: print('Pack rejected',page,exc,flush=True)

def sources(root,registry):
    root=Path(root); root.mkdir(parents=True,exist_ok=True)
    yield from additional_packs(root,registry)
    try:
        selected=discover_objaverse() if registry.get('auto_discover_objaverse',False) else {}
        selected.update(registry.get('objaverse_approved',{}))
        yield from objaverse_assets(root,selected)
    except Exception as exc: print('Objaverse skipped:',str(exc),flush=True)

def pack_links(page,links):
    from urllib.parse import urljoin,urlparse
    host=urlparse(page).hostname
    approved={'quaternius.com':{'quaternius.com'},'kenney.nl':{'kenney.nl','www.kenney.nl','cdn.kenney.nl'},'opengameart.org':{'opengameart.org'}}
    result=[]
    for value in links:
        url=urljoin(page,value); u=urlparse(url)
        if u.scheme!='https' or u.hostname not in approved.get(host,set()): continue
        if u.path.lower().endswith('.zip'): result.append(url)
    return sorted(set(result))

def gltf_dependencies(path,root):
    if path.suffix.lower()!='.gltf': return []
    obj=json.loads(path.read_text()); found=[]
    for row in obj.get('buffers',[])+obj.get('images',[]):
        uri=row.get('uri')
        if not uri or uri.startswith('data:'): continue
        u=urllib.parse.urlparse(uri)
        candidate=(path.parent/urllib.parse.unquote(u.path)).resolve()
        if u.scheme or u.netloc or u.query or u.fragment or not candidate.is_relative_to(root.resolve()) or not candidate.is_file(): raise ValueError('external or missing glTF dependency')
        if candidate.stat().st_size>LIMIT: raise ValueError('oversized glTF dependency')
        with candidate.open('rb') as h: digest=hashlib.file_digest(h,'sha256').hexdigest()
        found.append(dict(path=candidate.relative_to(root.resolve()).as_posix(),sha256=digest))
    return found

def kenney_pinned(page,url):
    p=urllib.parse.urlparse(page); u=urllib.parse.urlparse(url)
    slug=p.path.removeprefix('/assets/')
    return (p.scheme==u.scheme=='https' and p.hostname==u.hostname=='kenney.nl' and
            bool(re.fullmatch(r'[a-z0-9-]+',slug)) and p.path=='/assets/'+slug and
            bool(re.fullmatch(r'/media/pages/assets/'+re.escape(slug)+r'/[a-f0-9]+-\d+/kenney_'+re.escape(slug)+r'\.zip',u.path)) and not u.query and not u.fragment)

def verify_kenney_archive(blob):
    import io
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        files=[i for i in z.infolist() if re.fullmatch(r'license(?:\.txt|\.md)?',Path(i.filename).name,re.I) and i.file_size<100000]
        if not files: raise ValueError('Kenney archive missing license')
        for i in files:
            s=z.read(i).decode('utf-8','replace')
            if re.search(r'CC0|Creative Commons Zero',s,re.I) and not re.search(r'CC[- ]BY|GPL|non.commercial',s,re.I): return hashlib.sha256(z.read(i)).hexdigest()
    raise ValueError('Kenney archive license is not CC0')
