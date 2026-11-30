"""Kaggle entry script; build_kernel.py appends a self-contained code payload."""
import base64, io, os, shutil, subprocess, sys, zipfile, time
from pathlib import Path

def main(payload, config):
    import torch
    deadline=time.time()+10.5*3600
    os.environ['DIYPETS_DEADLINE']=str(deadline)
    if torch.cuda.device_count()!=2 or any('T4' not in torch.cuda.get_device_name(i) for i in range(2)):
        raise RuntimeError('This run requires exactly two T4 GPUs; refusing to silently train on another accelerator')
    work=Path('/kaggle/working'); work.mkdir(exist_ok=True)
    root=Path('/kaggle/temp/diypets'); root.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(payload))) as z:
        for member in z.infolist():
            if not (root/member.filename).resolve().is_relative_to(root.resolve()): raise ValueError('unsafe bundle path')
        z.extractall(root)
    src=root/'training/diypets_2d'; data=root/'dataset'; sprites=root/'docs/sprites'
    def run(*args): subprocess.run([str(x) for x in args],cwd=root,check=True)
    # Optional acquisition dependencies isolated from PyTorch's environment.
    deps=root/'cc0deps'; env=dict(os.environ); env['PYTHONPATH']=str(deps)+os.pathsep+env.get('PYTHONPATH','')
    generator=[sys.executable,src/'01_build_cc0_dataset.py','--output',data,'--count',config['count'],'--compact','--palettes','1']
    try:
        subprocess.run([sys.executable,'-m','pip','install','--disable-pip-version-check','--target',str(deps),'bpy>=4.5,<6','objaverse==0.1.7','gdown>=5,<6'],check=True,timeout=360)
        subprocess.run([sys.executable,'-c',"import bpy, objaverse, gdown; print(\'Headless Blender\', bpy.app.version_string)"],env=env,check=True,timeout=60)
        generator.extend(['--external','--registry',src/'asset_registry.json'])
    except (subprocess.SubprocessError,OSError) as exc:
        print('Optional Blender/acquisition dependencies unavailable; original procedural dataset only:',str(exc),flush=True)
    try:
        subprocess.run([str(x) for x in generator],cwd=root,env=env if '--external' in generator else None,check=True,timeout=7200)
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
        if '--external' not in generator: raise
        print('External factory failed; rebuild clean procedural dataset',flush=True)
        shutil.rmtree(data,ignore_errors=True)
        run(sys.executable,src/'01_build_cc0_dataset.py','--output',data,'--count',config['count'],'--compact','--palettes','1')
    for name in ('LICENSE_MANIFEST.json','dataset_qa_preview.png','source_counts.json'):
        shutil.copy2(data/name,work/name)
    args=[sys.executable,'-m','torch.distributed.run','--standalone','--nproc_per_node=2',src/'02_train_kaggle.py','--dataset',data,'--sprites',sprites,'--output',work,'--epochs',config['epochs'],'--batch',config['batch']]
    auto=Path('/kaggle/input/diypets-2d-train/ckpt_latest.pt')
    if auto.is_file(): args.extend(['--resume',auto])
    elif config['resume']:
        matches=list(Path('/kaggle/input').rglob('ckpt_latest.pt'))
        if len(matches)!=1: raise RuntimeError('resume requires exactly one attached ckpt_latest.pt')
        args.extend(['--resume',matches[0]])
    # Install export dependencies before training so the time guard reserves export time.
    run(sys.executable,'-m','pip','install','--disable-pip-version-check','onnx>=1.17,<2','onnxruntime>=1.20,<2','onnxconverter-common>=1.14,<2')
    run(*args)
    # Prefer independently validated EMA, otherwise export the latest EMA.
    best=work/'ckpt_best_ema.pt'; ck=best if best.is_file() else work/'ckpt_latest.pt'
    print('Exporting Pro EMA from',ck,flush=True)
    run(sys.executable,src/'03_export_onnx.py','--checkpoint',ck,'--sprites',sprites,'--output',work)
