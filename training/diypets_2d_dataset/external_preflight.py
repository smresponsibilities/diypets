
"""Independent bounded source processes; atomic spool is the handoff boundary."""
import argparse,json,os,signal,subprocess,sys,tempfile,time
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw

def atomic_json(path,v):
    tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(v,sort_keys=True)); tmp.replace(path)

def worker(tier,spool,registry_path):
    from blender_render_cc0 import atomic_npz
    from pack_shards import validate
    spool=Path(spool); reg=json.loads(Path(registry_path).read_text())
    stats=dict(blender_version=None,tier_a_models_fetched=0,source_errors=0)
    def report(): atomic_json(spool/'stats.json',stats)
    report(); n=0
    def save(rec,a,style,v):
        nonlocal n
        if rec.get('facing')!='right' or (tier=='A' and not (rec.get('orientation_evidence') and rec.get('camera_profile') and rec.get('texture_binding',{}).get('status')=='verified')):
            print('External QA reject',tier,rec['uid'],a,'unverified orientation',flush=True); return
        try: validate(v,a,tier=='A')
        except ValueError as e:
            print('External QA reject',tier,rec['uid'],a,str(e),flush=True); return
        f,s,m,j,t=v
        kw=dict(f=f,s=s,meta=np.asarray(json.dumps(dict(record=rec,action=a,style=style))))
        if tier=='A': kw.update(m=m,j=np.asarray(j),t=t)
        atomic_npz(spool/f'{n:08d}.npz',**kw); n+=1
    if tier=='A':
        from blender_bootstrap import bootstrap
        from cc0_sources import sources
        from blender_render_cc0 import render_asset
        binary,stats['blender_version']=bootstrap(); report()
        print('Verified blender:',stats['blender_version'],flush=True)
        with tempfile.TemporaryDirectory(prefix='diypets-rigs-') as tmp:
            for path,rec in sources(Path(tmp),reg):
                stats['tier_a_models_fetched']+=1; report()
                try:
                    for a,style,v in render_asset(path,rec,binary=binary): save(rec,a,style,v)
                except Exception as e:
                    stats['source_errors']+=1; report(); print('Rig rejected',rec['uid'],str(e),flush=True)
    else:
        from tier_b_live import accepted_sources,Report
        diagnostic=Report(spool)
        try:
            for rec,a,style,v in accepted_sources(diagnostic): save(rec,a,style,v)
        finally: diagnostic.finish()
    report()

def summary(p,stats,elapsed,status):
    return dict(blender_version=stats.get('blender_version'),
                tier_a_models_fetched=int(stats.get('tier_a_models_fetched',0)),
                tier_a_sequences_rendered=p.tiers['A'],
                tier_a_identities=sum(1 for a in p.assets.values() if a['tier']=='A'),
                tier_a_views=dict(p.views),
                tier_a_packs=sorted({a.get('source',a.get('license_url','')) for a in p.assets.values() if a['tier']=='A'}),
                tier_b_sheets_ingested=sum(1 for a in p.assets.values() if a['tier']=='B'),
                tier_b_sequences_ingested=p.tiers['B'],
                tier_b_identities=len({a.get('identity') for a in p.assets.values() if a['tier']=='B' and a.get('identity')}),
                elapsed_seconds=round(elapsed,1),status=status)

def write_preview(p):
    sheet=Image.new('RGB',(2*3*260,2*284),(30,30,30)); d=ImageDraw.Draw(sheet)
    for row,tier in enumerate('AB'):
        for col,(a,s) in enumerate(p.first_external[tier][:6]):
            x=(col%6)*260; y=row*284
            f=Image.fromarray(s[:,384:512]).resize((256,256),Image.Resampling.NEAREST)
            bg=Image.new('RGB',(256,256)); b=ImageDraw.Draw(bg)
            for yy in range(0,256,16):
                for xx in range(0,256,16): b.rectangle((xx,yy,xx+15,yy+15),fill=(180,180,180) if (xx//16+yy//16)%2 else (225,225,225))
            bg.paste(f,mask=f.getchannel('A')); sheet.paste(bg,(x,y+24)); d.text((x+4,y+4),f'Tier {tier} | {a}',fill='white')
    target=p.out/'preflight_external_qa.png'; tmp=target.with_suffix('.tmp')
    sheet.save(tmp,format='PNG'); tmp.replace(target)

def publish(p,stats,start,status):
    v=summary(p,stats,time.monotonic()-start,status)
    write_preview(p)
    print('PREFLIGHT SUMMARY '+json.dumps(v,sort_keys=True),flush=True)
    return v

def stop(child):
    # Include any nested Blender, Objaverse download subprocesses.
    try: os.killpg(child.pid,signal.SIGTERM)
    except ProcessLookupError: pass
    try: child.wait(timeout=3)
    except subprocess.TimeoutExpired: pass
    try: os.killpg(child.pid,signal.SIGKILL)
    except ProcessLookupError: pass
    child.wait(timeout=5)

def run(p,registry_path,deadline,preflight_seconds=540,external_seconds=14400,preflight_only=False):
    start=time.monotonic(); cutoff=min(deadline,start+preflight_seconds)
    audit_seconds=int(os.environ.get('DIYPETS_LIVE_AUDIT_SECONDS','0')) if preflight_only else 0
    stats={}; children={}; passed=False; result=None
    def gate():
        return (len({a['uid'] for a in p.assets.values() if a['tier']=='A'})>=6 and p.tiers['A']>=6 and p.tiers['B']>=6 and len({a.get('identity') for a in p.assets.values() if a['tier']=='B' and a.get('identity')})>=3 and stats.get('blender_version'))
    with tempfile.TemporaryDirectory(prefix='diypets-external-') as tmp:
        root=Path(tmp)
        def drain():
            for tier in 'AB':
                folder=root/tier
                if tier=='A' and (folder/'stats.json').exists():
                    stats.update(json.loads((folder/'stats.json').read_text()))
                for path in sorted(folder.glob('*.npz')):
                    with np.load(path,allow_pickle=False) as z:
                        m=json.loads(z['meta'].item())
                        v=(z['f'],z['s'],z['m'] if tier=='A' else None,z['j'].tolist() if tier=='A' else None,z['t'] if tier=='A' else None)
                        p.emit(tier,m['record'],m['action'],m['style'],v)
                    path.unlink()
        try:
            for tier in 'AB':
                folder=root/tier; folder.mkdir()
                children[tier]=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'--worker',tier,str(folder),str(Path(registry_path).resolve())],start_new_session=True)
            print('PREFLIGHT START '+json.dumps(dict(deadline_seconds=round(cutoff-start),required_per_tier=6,required_tier_a_identities=6)),flush=True)
            while True:
                drain()
                if not passed and gate():
                    passed=True; result=publish(p,stats,start,'passed')
                    if preflight_only and not audit_seconds: break
                now=time.monotonic()
                if not passed and (now>=cutoff or all(c.poll() is not None for c in children.values())):
                    break
                if passed and preflight_only and audit_seconds and now>=min(deadline,start+audit_seconds): break
                if passed and (now>=min(deadline,start+external_seconds) or all(c.poll() is not None for c in children.values()) or (p.tiers['A']>=3000 and p.tiers['B']>=150)): break
                time.sleep(.25)
        finally:
            for c in children.values(): stop(c)
            if len(children)==2: drain()
        if not passed and gate():
            passed=True
        if not result: result=publish(p,stats,start,'passed' if passed else 'failed')
        import shutil
        for name in ('tier_b_rejections.json','tier_b_qa_contact_sheet.png','tier_b_discovery.json'):
            src=root/'B'/name
            if src.is_file(): shutil.copyfile(src,p.out/name)
        final=summary(p,stats,time.monotonic()-start,'passed' if passed else 'failed')
        final['initial_gate']=result
        print('EXTERNAL FINAL '+json.dumps(final,sort_keys=True),flush=True)
        return passed,final

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--worker',nargs=3,required=True); a=p.parse_args(); worker(*a.worker)
