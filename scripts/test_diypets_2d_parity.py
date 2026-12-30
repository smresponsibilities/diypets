"""Independent NumPy reference using the same ONNX pair, not a Rust mock."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import numpy as np
from PIL import Image
import onnxruntime as ort

def reference(sprite, model_dir, noise, shifted=False):
    rgba=np.asarray(sprite,dtype=np.float32)/255
    comp=rgba[:,:,:3]*rgba[:,:,3:4]+.5*(1-rgba[:,:,3:4])
    rgb=np.stack([np.asarray(Image.fromarray(comp[:,:,i]).resize((224,224),Image.Resampling.BILINEAR)) for i in range(3)])
    rgb=(rgb-np.array([.485,.456,.406],np.float32)[:,None,None])/np.array([.229,.224,.225],np.float32)[:,None,None]
    sess=lambda name:ort.InferenceSession(str(model_dir/name),providers=["CPUExecutionProvider"])
    ctx=sess("tiny_dino.onnx").run(None,{"pixel_values":rgb[None]})[0]
    model=sess("tiny_diypets_2d_pro.onnx")
    r=rgba.transpose(2,0,1)[None]*2-1
    x=noise.copy()
    def clean(z,t):
        def pred(a,c):
            return model.run(["x0_pred"],{"noisy_rgba":z,"flow_t":np.array([t],np.float32),"reference_rgba":r,"action_id":np.array([1 if a else 6],np.int64),"dino_tokens":c})[0]
        c=pred(True,ctx); u=pred(False,np.zeros_like(ctx)); return u+np.float32(2.5)*(c-u)
    ts=np.linspace(1.,0. if shifted else .05,13,dtype=np.float32)
    if shifted: ts=ts**np.float32(1.25)
    for i,(t,n) in enumerate(zip(ts,ts[1:])):
        c=clean(x,t)
        if shifted and i==11:return c
        dt=n-t; v=(x-c)/max(t,np.float32(.05)); e=x+dt*v
        v2=(e-clean(e,n))/max(n,np.float32(.05)); x=x+np.float32(.5)*dt*(v+v2)
    return clean(x,np.float32(.05))

def main():
    p=argparse.ArgumentParser(); p.add_argument("--creator",required=True,type=Path);p.add_argument("--model-dir",required=True,type=Path);p.add_argument("--out",required=True,type=Path)
    a=p.parse_args(); a.out.mkdir(parents=True,exist_ok=True)
    sprite=Image.new("RGBA",(128,128)); sprite.paste((85,120,210,255),(24,36,104,108)); sprite.save(a.out/"input.png")
    noise=np.random.default_rng(73).normal(size=(1,8,4,128,128)).astype("<f4"); noise.tofile(a.out/"noise.f32")
    results={}
    for shifted in (False,True):
        out=a.out/("shifted" if shifted else "linear")
        cmd=[str(a.creator.resolve()),"animate-ai","--input",str(a.out/"input.png"),"--model-dir",str(a.model_dir),"--action","walk","--noise-f32",str(a.out/"noise.f32"),"--clean-f32","--out-dir",str(out)]
        if shifted:cmd.append("--shifted-schedule")
        subprocess.run(cmd,check=True,env={**os.environ,"DIYPETS_EP":"cpu"})
        got=np.fromfile(out/"clean.f32",dtype="<f4").reshape(noise.shape)
        want=reference(sprite,a.model_dir,noise,shifted)
        error=float(np.max(np.abs(got-want))); results[out.name]=error
        assert np.isfinite(error) and error<1e-3,results
    (a.out/"parity.json").write_text(json.dumps(results,indent=2))
    print(results)
if __name__=="__main__":main()
