"""Kaggle entry script; build_kernel.py appends a self-contained code payload."""
import base64, io, os, shutil, subprocess, sys, zipfile
from pathlib import Path

def main(payload, config):
    import torch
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
    run(sys.executable,src/'01_build_cc0_dataset.py','--output',data,'--count',config['count'])
    for name in ('LICENSE_MANIFEST.json','dataset_qa_preview.png'):
        shutil.copy2(data/name,work/name)
    args=[sys.executable,'-m','torch.distributed.run','--standalone','--nproc_per_node=2',src/'02_train_kaggle.py','--dataset',data,'--sprites',sprites,'--output',work,'--epochs',config['epochs'],'--batch',config['batch']]
    if config['resume']:
        matches=list(Path('/kaggle/input').rglob('ckpt_latest.pt'))
        if len(matches)!=1: raise RuntimeError('resume requires exactly one attached ckpt_latest.pt')
        args.extend(['--resume',matches[0]])
    run(*args)
    run(sys.executable,'-m','pip','install','--disable-pip-version-check','onnx>=1.17,<2','onnxruntime>=1.20,<2')
    run(sys.executable,src/'03_export_onnx.py','--checkpoint',work/'ckpt_latest.pt','--sprites',sprites,'--output',work)
