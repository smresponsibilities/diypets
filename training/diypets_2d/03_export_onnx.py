"""Opset-17 export and strict CPU ONNX Runtime parity gate."""
import argparse, json
from pathlib import Path
import numpy as np
import torch
from model import DIYPets2DNet,coordinates

def cases(sprites=None):
    generator=torch.Generator().manual_seed(42)
    for batch in (1,2):
        r=torch.rand(batch,4,128,128,generator=generator)
        r[:,3]=(r[:,3]>.7).float()
        yield coordinates(r),torch.arange(batch)%3,torch.linspace(0,.875,batch)
    r=torch.zeros(3,4,128,128); r[:,:,22:108,20:105]=1
    yield coordinates(r),torch.arange(3),torch.tensor([0.,.375,.875])
    if sprites:
        import importlib
        sprite_frame=importlib.import_module('02_train_kaggle').sprite_frame
        for name in ('polar_bear','highland_cow'):
            r=sprite_frame(Path(sprites)/(name+'.png'))[None].repeat(3,1,1,1)
            yield coordinates(r),torch.arange(3),torch.tensor([0.,.375,.875])

def export(checkpoint,output,sprites=None):
    import onnx
    import onnxruntime as ort
    from onnxruntime.quantization import quantize_dynamic,QuantType
    torch.set_num_threads(2); torch.manual_seed(7)
    m=DIYPets2DNet().eval()
    if checkpoint: m.load_state_dict(torch.load(checkpoint,map_location='cpu',weights_only=True)['model'])
    out=Path(output); out.mkdir(parents=True,exist_ok=True)
    fp=out/'diypets-2d-v1.onnx'; quant=out/'diypets-2d-v1-int8.onnx'
    names=['sprite','action_id','phase']; outputs=['frame_rgba','part_logits','joint_heatmaps','torso_rgba']
    args=next(cases())
    with torch.no_grad():
        torch.onnx.export(m,args,str(fp),input_names=names,output_names=outputs,dynamic_axes={n:{0:'batch'} for n in names+outputs},opset_version=17,dynamo=False)
    onnx.checker.check_model(str(fp))
    # ConvInteger lacks portable CPU kernels; the ConvNeXt pointwise matrices carry most weights.
    quantize_dynamic(str(fp),str(quant),per_channel=True,weight_type=QuantType.QInt8,op_types_to_quantize=['MatMul','Gemm'],extra_options={'MatMulConstBOnly':True})
    onnx.checker.check_model(str(quant))
    options=ort.SessionOptions(); options.intra_op_num_threads=2; options.inter_op_num_threads=1
    sessions=[ort.InferenceSession(str(x),sess_options=options,providers=['CPUExecutionProvider']) for x in (fp,quant)]
    diffs=np.zeros((2,4))
    with torch.no_grad():
        for args in cases(sprites):
            expected=[x.numpy() for x in m(*args)]; feed={n:x.numpy() for n,x in zip(names,args)}
            for i,session in enumerate(sessions):
                actual=session.run(outputs,feed)
                for j,(a,b) in enumerate(zip(expected,actual)):
                    if a.shape!=b.shape or not np.isfinite(b).all(): raise RuntimeError('invalid ONNX result')
                    diffs[i,j]=max(diffs[i,j],float(np.max(np.abs(a-b))))
    report={'params':sum(p.numel() for p in m.parameters()),'fp32_bytes':fp.stat().st_size,'int8_bytes':quant.stat().st_size,'fp32_max_abs_by_head':dict(zip(outputs,diffs[0].tolist())),'int8_max_abs_by_head':dict(zip(outputs,diffs[1].tolist()))}
    (out/'onnx_parity.json').write_text(json.dumps(report,indent=2)); print(json.dumps(report),flush=True)
    if diffs[0].max()>=1e-4 or diffs[1].max()>=1e-2 or quant.stat().st_size>=30_000_000:
        raise RuntimeError('ONNX parity or size target failed; do not release these weights')

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--checkpoint'); p.add_argument('--output',default='/kaggle/working'); p.add_argument('--sprites'); p.add_argument('--smoke-test',action='store_true'); a=p.parse_args()
    if not a.checkpoint and not a.smoke_test: p.error('checkpoint required outside smoke mode')
    export(a.checkpoint,a.output,a.sprites)
