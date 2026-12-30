"""Single-process preparation, bounded pilot, and lean Kaggle outputs."""
import base64, io, os, shutil, subprocess, sys, zipfile, time, json
from pathlib import Path

def main(payload, config):
    # Must precede torch import and NCCL initialization.
    os.environ.update(NCCL_IB_DISABLE='1',TORCH_NCCL_ASYNC_ERROR_HANDLING='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2')
    import torch
    hours=float(config['hours'])
    if not .5<=hours<=10.5: raise ValueError('MAX_SESSION_HOURS must be in [0.5,10.5]')
    end=time.time()+hours*3600
    # Reserve at least 20 minutes (30 on the normal pilot) for full EMA export.
    deadline=end-min(1800,max(1200,hours*3600*.2))
    os.environ['DIYPETS_DEADLINE']=str(deadline)
    if torch.cuda.device_count()!=2 or any('T4' not in torch.cuda.get_device_name(i) for i in range(2)):
        raise RuntimeError('Exactly two T4 GPUs required')
    print('GPU inventory:',[torch.cuda.get_device_name(i) for i in range(2)],'session hours',hours,flush=True)
    work=Path('/kaggle/working'); work.mkdir(exist_ok=True)
    root=Path('/tmp/diypets_data'); root.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(payload))) as z:
        for member in z.infolist():
            if not (root/member.filename).resolve().is_relative_to(root.resolve()): raise ValueError('unsafe bundle path')
        z.extractall(root)
    src=root/'training/diypets_2d'; data=root/'dataset'; sprites=root/'docs/sprites'
    sys.path.insert(0,str(src))
    from launch_config import validate_launch
    validate_launch(config)
    print('KAGGLE BAKED CONFIG',json.dumps(dict(DIYPETS_TRAINING_DATASET=config['dataset'],DIYPETS_RESUME_DATASET=config['resume'],DIYPETS_WARM_START=config['warm_start'],MAX_SESSION_HOURS=config['hours'],allow_procedural_only=config['allow_procedural_only'],fresh_start=config['fresh_start'])),flush=True)
    os.environ.update(DIYPETS_TRAINING_DATASET=config['dataset'],DIYPETS_RESUME_DATASET=config['resume'],DIYPETS_WARM_START=str(config['warm_start']).lower(),MAX_SESSION_HOURS=str(hours))
    from pilot_utils import run_bounded,merge_external,output_budget,mounted_dataset,archive_previews,find_dataset_mount,resolve_checkpoint
    os.environ['TORCH_HOME']=str(root/'torch_cache')
    def run(*args,until=deadline,env=None):
        run_bounded(args,timeout=until-time.time(),cwd=root,env=env)
    # Resolve required mounts BEFORE teacher or any optional acquisition.
    input_root=Path('/kaggle/input')
    requested=config['dataset']; resume_source=config['resume']
    mount=find_dataset_mount(input_root,'diypets-2d-cc0-dataset')
    mounted=mounted_dataset(mount) if mount is not None else None
    if requested and mounted is None: raise RuntimeError('Requested training dataset not mounted; refusing procedural fallback: '+str(requested))
    if mounted is None and not config['allow_procedural_only']: raise RuntimeError('Inline generation not authorized')
    checkpoint=None if config['fresh_start'] else resolve_checkpoint(input_root,resume_source,config['warm_start'])
    if checkpoint: print('Selected attached checkpoint:',checkpoint,flush=True)
    # Complete teacher download before workers start. No CUDA context here.
    run(sys.executable,'-c',"import sys; sys.path.insert(0,"+repr(str(src))+"); from model_pro import DINOv2SemanticBridge; m=DINOv2SemanticBridge(); print('Pretrained DINOv2 cached:',sum(p.numel() for p in m.parameters()),flush=True)",until=min(deadline,time.time()+300))
    # Install export packages before training; no install may consume reserved export time.
    run(sys.executable,'-m','pip','install','--disable-pip-version-check','onnx>=1.17,<2','onnxruntime>=1.20,<2',until=min(deadline,time.time()+300))
    # External acquisition AND rendering are optional and isolated in a separate
    # process group. A timeout never forces procedural data to be regenerated.
    if mounted is not None:
        data=mounted
        print('Verified frozen PR18 dataset mounted:',data,flush=True)
        for name in ('LICENSE_MANIFEST.json','dataset_index.json','dataset_qa_preview.png'):
            if (data/name).is_file(): shutil.copy2(data/name,work/name)
    else:
        if requested or not config['allow_procedural_only']: raise RuntimeError('Inline generator not authorized; refusing procedural fallback')
        deps=root/'cc0deps'; external=root/'external'; env=dict(os.environ)
        env['PYTHONPATH']=str(deps)+os.pathsep+env.get('PYTHONPATH','')
        env['HOME']=str(root/'external_home'); Path(env['HOME']).mkdir(exist_ok=True)
        ext_end=min(deadline,time.time()+300)
        external_ok=False
        try:
            run(sys.executable,'-m','pip','install','--disable-pip-version-check','--target',deps,'bpy>=4.5,<6','objaverse==0.1.7','gdown>=5,<6','requests',until=ext_end,env=env)
            run(sys.executable,'-c',"import bpy, objaverse, gdown; print('Headless Blender',bpy.app.version_string)",until=ext_end,env=env)
            run(sys.executable,src/'01_build_cc0_dataset.py','--output',external,'--count',0,'--palettes',1,'--external','--registry',src/'asset_registry.json',until=ext_end,env=env)
            external_ok=True
        except (subprocess.SubprocessError,OSError) as exc:
            print('External stage unavailable or exceeded 300s; using procedural-only:',str(exc),flush=True)
            shutil.rmtree(external,ignore_errors=True)
        run(sys.executable,src/'01_build_cc0_dataset.py','--output',data,'--count',config['count'],'--compact','--palettes','1')
        if external_ok: merge_external(data,external)
        for name in ('LICENSE_MANIFEST.json','dataset_qa_preview.png','source_counts.json'):
            shutil.copy2(data/name,work/name)
        print('Dataset source counts:',(data/'source_counts.json').read_text(),flush=True)
    args=[sys.executable,'-m','torch.distributed.run','--standalone','--nproc_per_node=2',src/'02_train_kaggle.py','--dataset',data,'--sprites',sprites,'--output',work,'--epochs',config['epochs'],'--batch',config['batch'],'--microbatch',config.get('microbatch',8),'--workers',2,'--hours',hours,'--tier-weights',config.get('tier_weights','A=0.35,B=0.15,C=0.50'),'--tier-repeat-cap',config.get('tier_repeat_cap',20)]
    if checkpoint: args.extend(['--resume',checkpoint])
    if config['fresh_start']: args.append('--fresh-start')
    if config.get('warm_start'): args.append('--warm-start')
    # Trainer gets a bounded grace period for its final atomic checkpoint.
    try: run(*args,until=min(end,deadline+120))
    except subprocess.TimeoutExpired:
        print('Training subprocess exceeded grace; preserving last atomic checkpoint',flush=True)
        (work/'launcher_timeout.json').write_text(json.dumps({'stage':'train','reason':'deadline exceeded'}))
    best=work/'ckpt_best_ema.pt'; latest=work/'ckpt_latest.pt'
    if not latest.is_file(): raise RuntimeError('No completed training checkpoint; do not claim a successful pilot')
    ck=best if best.is_file() else latest
    # Reserve a bounded final audit BEFORE export, using the exact same EMA checkpoint.
    try:
        audit_seconds=min(300,max(0,end-time.time()-300))
        if audit_seconds<30: raise RuntimeError('insufficient time for final visual audit')
        run(sys.executable,src/'visual_audit.py','--checkpoint',ck,'--sprites',sprites,'--output',work,'--seconds',audit_seconds,until=min(end-300,time.time()+audit_seconds+30))
    except (subprocess.SubprocessError,OSError,RuntimeError) as exc:
        print('Final visual audit incomplete:',str(exc),flush=True)
        (work/'final_audit_failure.json').write_text(json.dumps({'reason':str(exc)}))
    if (work/'val_final.png').is_file(): archive_previews(work,'final')
    # FP32 is a temporary parity reference; never publish it in /kaggle/working.
    try:
        run(sys.executable,src/'03_export_onnx.py','--checkpoint',ck,'--sprites',sprites,'--output',work,'--fp32-temp',root/'diypets-2d-pro-fp32.onnx',until=end-30)
    except (subprocess.SubprocessError,OSError) as exc:
        print('Export did not complete; preserving checkpoint:',str(exc),flush=True)
        (work/'diypets-2d-pro-fp16.onnx').unlink(missing_ok=True)
        (work/'export_failure.json').write_text(json.dumps({'reason':str(exc)}))
    print('Final output budget:',output_budget(work),flush=True)
