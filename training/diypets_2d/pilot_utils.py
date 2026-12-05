"""Pilot guardrails shared by the launcher, trainer, and tests."""
import json, os, signal, subprocess, time, zipfile, shutil, hashlib
from pathlib import Path

def run_bounded(args,timeout,**kwargs):
    """Kill the entire subprocess group on expiry, including downloader workers."""
    if timeout<=0: raise subprocess.TimeoutExpired(args,timeout)
    with subprocess.Popen([str(x) for x in args],start_new_session=True,**kwargs) as proc:
        try: code=proc.wait(timeout=timeout)
        except BaseException:
            try: os.killpg(proc.pid,signal.SIGTERM)
            except ProcessLookupError: pass
            try: proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL); proc.wait()
            # A child can outlive its parent after SIGTERM.
            try: os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError: pass
            raise
        if code: raise subprocess.CalledProcessError(code,args)

def merge_external(data,external):
    """Merge only completed, validated external-only shards; never partial output."""
    data,external=Path(data),Path(external)
    manifest=json.loads((data/'LICENSE_MANIFEST.json').read_text())
    extra=json.loads((external/'LICENSE_MANIFEST.json').read_text())
    seen={x['uid'] for x in manifest['assets']}
    for x in extra['assets']:
        if x['license']!='CC0-1.0' or x['uid'] in seen: raise ValueError('invalid external identity')
        seen.add(x['uid'])
    shards=sorted(data.glob('shard-*.tar')); new=sorted(external.glob('shard-*.tar'))
    if bool(new)!=bool(extra['assets']): raise ValueError('external shard/manifest mismatch')
    if sum(p.stat().st_size for p in shards+new)>=15_000_000_000: raise ValueError('combined dataset too large')
    for i,p in enumerate(new,len(shards)): shutil.move(str(p),data/f'shard-{i:05d}.tar')
    manifest['assets']+=extra['assets']; manifest['rejected_sources']+=extra['rejected_sources']
    (data/'LICENSE_MANIFEST.json').write_text(json.dumps(manifest,indent=2))
    summary=json.loads((external/'source_counts.json').read_text()); summary['procedural_identities']=json.loads((data/'source_counts.json').read_text())['procedural_identities']
    (data/'source_counts.json').write_text(json.dumps(summary,indent=2))

def indexed_shards(data,index,verify_hashes=False,expected_shards=None):
    """Resolve every indexed tar or its Kaggle-extracted directory, in shard order."""
    import re
    data=Path(data)
    if index.get('schema_version')!=1 or index.get('status')!='complete' or index.get('ready_to_freeze') is not True:
        raise ValueError('dataset is not a complete frozen PR18 build')
    records=index['shards']; names=[r['name'] for r in records]
    if not names or len(set(names))!=len(names) or any(not re.fullmatch(r'shard_[0-9]{4}\.tar',n) for n in names):
        raise ValueError('invalid indexed shard names')
    if expected_shards is not None and (len(names)!=expected_shards or set(names)!={f'shard_{i:04d}.tar' for i in range(expected_shards)}):
        raise ValueError(f'expected all {expected_shards} indexed shards')
    actual={p.name if p.name.endswith('.tar') else p.name+'.tar' for p in data.iterdir() if re.fullmatch(r'shard_[0-9]{4}(\.tar)?',p.name)}
    if actual!=set(names): raise ValueError(f'shard inventory mismatch: missing={sorted(set(names)-actual)}, extra={sorted(actual-set(names))}')
    resolved=[]
    for rec in sorted(records,key=lambda r:r['name']):
        tar=data/rec['name']; directory=tar.with_suffix('')
        if tar.is_file():
            if tar.stat().st_size!=rec['bytes']: raise ValueError('shard size mismatch: '+tar.name)
            if verify_hashes:
                with tar.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
                if digest!=rec['sha256']: raise ValueError('shard checksum mismatch: '+tar.name)
            resolved.append(tar)
        elif directory.is_dir():
            if verify_hashes: print('Kaggle auto-unpacked shard directory:',directory.name,'(original TAR bytes/SHA256 unavailable; checking indexed samples and metadata)',flush=True)
            resolved.append(directory)
        else: raise ValueError('missing indexed shard: '+rec['name'])
    return resolved

def mounted_dataset(root,expected_shards=24):
    """Resolve a complete frozen PR18 dataset; invalid mounts fail closed."""
    root=Path(root)
    if not root.exists(): return None
    candidates=[p.parent for p in root.rglob('dataset_index.json')]
    if len(candidates)!=1: raise ValueError('expected exactly one mounted dataset index')
    data=candidates[0]; index=json.loads((data/'dataset_index.json').read_text())
    if not (data/'LICENSE_MANIFEST.json').is_file(): raise ValueError('missing license manifest')
    indexed_shards(data,index,verify_hashes=True,expected_shards=expected_shards)
    return data

def find_dataset_mount(input_root,slug):
    """Support both flat and nested Kaggle input mount layouts."""
    root=Path(input_root)
    if not slug or '/' in slug or slug in ('.','..'): raise ValueError('invalid dataset slug')
    if not root.exists(): return None
    paths=sorted({p for p in root.rglob(slug) if p.is_dir() and p.name==slug})
    if len(paths)>1: raise ValueError('ambiguous dataset mount: '+slug)
    return paths[0] if paths else None

def resolve_checkpoint(input_root,dataset='',warm_start=False):
    """Explicit named dataset wins; never search unrelated mounts."""
    slug=dataset.rsplit('/',1)[-1] if dataset else 'diypets-2d-train'
    root=find_dataset_mount(input_root,slug)
    if root is None:
        if dataset or warm_start: raise ValueError('checkpoint dataset not mounted: '+slug)
        return None
    names=('ckpt_best_ema.pt','ckpt_latest.pt') if warm_start else ('ckpt_latest.pt',)
    for name in names:
        matches=sorted(p for p in root.rglob(name) if p.is_file())
        if len(matches)>1: raise ValueError('ambiguous checkpoint: '+name)
        if matches: return matches[0]
    if dataset or warm_start: raise ValueError('required checkpoint missing: '+slug)
    return None

def archive_previews(out,epoch):
    """Keep newest canonical GIFs and contact sheet; archive raw/older previews."""
    out=Path(out); prefix='val_final' if epoch=='final' else f'val_epoch_{epoch}'
    files=[]
    for p in list(out.glob('val_epoch_*'))+list(out.glob('val_final_*')):
        if not p.is_file() or p.suffix not in ('.gif','.png','.json'): continue
        if p.name in ('val_epoch_1.png','val_epoch_1_polar_bear_walk.gif'): continue
        current=p.name.startswith(prefix+'_') or p.name==prefix+'.png'
        redundant=p.name.endswith(('_raw.gif','_palette_locked.gif'))
        if not current or redundant: files.append(p)
    if not files: return
    archive=out/'val_history.zip'; temp=out/'val_history.zip.tmp'
    # Rebuild atomically and verify every entry before deleting source files.
    if archive.exists(): shutil.copy2(archive,temp)
    else: temp.unlink(missing_ok=True)
    with zipfile.ZipFile(temp,'a',compression=zipfile.ZIP_DEFLATED) as z:
        names=set(z.namelist())
        for p in files:
            if p.name not in names: z.write(p,p.name)
    with zipfile.ZipFile(temp) as z:
        if z.testzip() is not None: raise RuntimeError('preview archive corrupt')
        for p in files:
            if z.read(p.name)!=p.read_bytes(): raise RuntimeError('preview archive name collision')
    os.replace(temp,archive)
    for p in files: p.unlink()

def output_budget(out,max_bytes=4_000_000_000,max_files=39):
    files=[p for p in Path(out).rglob('*') if p.is_file()]
    report=dict(files=len(files),bytes=sum(p.stat().st_size for p in files))
    if report['files']>max_files or report['bytes']>=max_bytes: raise RuntimeError(f'output budget exceeded: {report}')
    return report

def update_nonfinite(streak,bad):
    return streak+1 if bad else 0
