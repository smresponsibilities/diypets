"""Pilot guardrails shared by the launcher, trainer, and tests."""
import json, os, signal, subprocess, time, zipfile, shutil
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

def archive_previews(out,epoch):
    """Keep newest canonical GIFs and contact sheet; archive raw/older previews."""
    out=Path(out); prefix=f'val_epoch_{epoch}'
    files=[]
    for p in out.glob('val_epoch_*'):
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
