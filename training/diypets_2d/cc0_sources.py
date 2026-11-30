"""Fail-closed CC0 acquisition. No unverified source bytes are admitted to training.
Asset declarations are not proof: recheck exact upstream CC0 evidence before download.
"""
import hashlib, html, json, re, urllib.request, urllib.parse, zipfile
from pathlib import Path
from html.parser import HTMLParser

CC0='CC0-1.0'
QUATERNIUS='https://quaternius.com/packs/ultimateanimatedanimals.html'
QUATERNIUS_FOLDER='https://drive.google.com/drive/folders/1uJ3N5HfB7jKTseJUNQr3N4YaN0UuEtHk'
KENNEY='https://kenney.nl/assets/mini-characters'
KENNEY_MIRROR='https://opengameart.org/content/mini-character-1'
LIMIT=300_000_000

class Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag=='a':
            href=dict(attrs).get('href')
            if href: self.links.append(href)

def get(url,limit=LIMIT):
    if urllib.parse.urlparse(url).scheme!='https': raise ValueError('HTTPS required')
    import requests
    data=bytearray()
    with requests.get(url,headers={'User-Agent':'DIYPets-CC0-Factory/1.0'},timeout=(10,30),stream=True) as r:
        r.raise_for_status()
        if any(urllib.parse.urlparse(x.url).scheme!='https' for x in [*r.history,r]): raise ValueError('insecure redirect')
        for chunk in r.iter_content(65536):
            data.extend(chunk)
            if len(data)>limit: raise ValueError('download limit exceeded')
    return bytes(data)

def page_cc0(url):
    raw=get(url,2_000_000); s=raw.decode('utf-8','replace'); parser=Links(); parser.feed(s)
    if not any(urllib.parse.urlparse(x).hostname in ('creativecommons.org','www.creativecommons.org') and urllib.parse.urlparse(x).path.startswith('/publicdomain/zero/1.0') for x in parser.links):
        raise ValueError('no explicit upstream CC0 1.0 license link')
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
        if p.is_file() and p.suffix.lower() in ('.glb','.fbx'):
            key=p.stem.casefold()
            if key not in result or p.suffix.lower()=='.glb': result[key]=p
    return list(result.values())

def pack_assets(root):
    # Publisher-linked Google Drive folder; only this individually CC0 pack.
    try:
        import subprocess,sys
        s,digest,_=page_cc0(QUATERNIUS)
        if QUATERNIUS_FOLDER not in html.unescape(s): raise ValueError('publisher download link changed')
        dest=root/'quaternius'; dest.mkdir(parents=True,exist_ok=True)
        subprocess.run([sys.executable,'-m','gdown','--folder',QUATERNIUS_FOLDER,'-O',str(dest),'--quiet'],check=True,timeout=180)
        for archive in sorted(dest.rglob('*.zip')):
            if archive.stat().st_size<=LIMIT: unpack(archive.read_bytes(),archive.with_suffix(''))
        found=candidates(dest); print('Quaternius downloaded unique GLB/FBX identities:',len(found),flush=True)
        for path in found[:24]:
            yield path,dict(uid='quaternius:'+path.relative_to(dest).as_posix(),url=QUATERNIUS_FOLDER,license=CC0,license_url=QUATERNIUS,license_evidence_sha256=digest,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),source='quaternius',forward='-Y')
    except Exception as exc: print('Quaternius skipped:',str(exc),flush=True)
    # Kenney's own OpenGameArt upload; verify both pages before requesting the ZIP.
    try:
        _,digest,_=page_cc0(KENNEY)
        s,mirror_digest,links=page_cc0(KENNEY_MIRROR)
        if not re.search(r'Kenney',s,re.I): raise ValueError('missing publisher')
        urls=[urllib.parse.urljoin(KENNEY_MIRROR,x) for x in links if 'kenney_mini-characters' in x and x.lower().endswith('.zip')]
        urls=[u for u in urls if urllib.parse.urlparse(u).hostname=='opengameart.org']
        if len(set(urls))!=1: raise ValueError('publisher archive link ambiguous')
        url=urls[0]; blob=get(url); dest=root/'kenney'; unpack(blob,dest)
        found=candidates(dest); print('Kenney downloaded unique GLB/FBX identities:',len(found),flush=True)
        for path in found[:24]:
            yield path,dict(uid='kenney:'+path.relative_to(dest).as_posix(),url=url,license=CC0,license_url=KENNEY,license_evidence_sha256=digest,mirror_license_evidence_sha256=mirror_digest,archive_sha256=hashlib.sha256(blob).hexdigest(),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),source='kenney',forward='-Y')
    except Exception as exc: print('Kenney skipped:',str(exc),flush=True)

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
    return {u:'-Y' for u in sorted(uids,key=lambda x:hashlib.sha256(x.encode()).hexdigest())[:768]}

def objaverse_assets(root,approved_uids):
    """Only manually reviewed UID candidates; exact license filter BEFORE load_objects."""
    if not approved_uids: return
    import objaverse
    annotations=objaverse.load_annotations(uids=list(approved_uids))
    accepted={u:a for u,a in annotations.items() if u in approved_uids and objaverse_eligible(a)}
    if not accepted: return
    accepted=dict(list(sorted(accepted.items()))[:12])
    paths=objaverse.load_objects(uids=sorted(accepted),download_processes=2)
    print('Objaverse verified CC0 selected:',len(accepted),'downloaded:',len(paths),flush=True)
    for uid,p in paths.items():
        if uid not in accepted: raise ValueError('unexpected downloaded UID')
        path=Path(p)
        if path.suffix.lower()!='.glb' or path.stat().st_size>LIMIT: continue
        a=accepted[uid]
        yield path,dict(uid='objaverse:'+uid,url='https://sketchfab.com/models/'+uid,license=CC0,verified_source_license=a['license'],license_url='https://sketchfab.com/models/'+uid,annotation_sha256=hashlib.sha256(json.dumps(a,sort_keys=True).encode()).hexdigest(),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),source='objaverse',forward=approved_uids[uid] if isinstance(approved_uids,dict) else '-Y')

def local_assets(registry):
    """Pinned local GLB/FBX from verified sources, never arbitrary local folders."""
    if not registry: return
    for e in json.loads(Path(registry).read_text()).get('local_assets',[]):
        try:
            url=e['license_url']; path=Path(e['path'])
            if url not in (QUATERNIUS,KENNEY,KENNEY_MIRROR): raise ValueError('unsupported license authority')
            _,digest,_=page_cc0(url)
            if e.get('license')!=CC0 or path.suffix.lower() not in ('.glb','.fbx') or hashlib.sha256(path.read_bytes()).hexdigest()!=e['sha256']: raise ValueError('invalid local asset declaration')
            if e.get('forward') not in ('+X','-X','+Y','-Y'): raise ValueError('missing orientation')
            # Require a reviewed asset-specific source URL and digest; no generic unknown sources.
            if urllib.parse.urlparse(e['url']).scheme!='https': raise ValueError('invalid source URL')
            page,_,links=page_cc0(url)
            if e['url'] not in [urllib.parse.urljoin(url,x) for x in links]: raise ValueError('asset URL not linked by license authority')
            if hashlib.sha256(get(e['url'])).hexdigest()!=e['sha256']: raise ValueError('local bytes do not match licensed upstream file')
            yield path,dict(e,license_evidence_sha256=digest)
        except Exception as exc: print('Local asset skipped:',str(exc),flush=True)

def sources(root,registry=None):
    root=Path(root); root.mkdir(parents=True,exist_ok=True)
    yield from pack_assets(root)
    yield from local_assets(registry)
    data=json.loads(Path(registry).read_text()) if registry else {}
    try:
        selected=discover_objaverse() if data.get('auto_discover_objaverse',False) else {}
        selected.update(data.get('objaverse_approved',{}))
        yield from objaverse_assets(root,selected)
    except Exception as exc: print('Objaverse skipped:',str(exc),flush=True)
