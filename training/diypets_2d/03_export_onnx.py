"""FP16 Pro denoiser export, no quantization or file-size cap.
DINO tokens and Heun integration are explicit caller responsibilities.
"""
import argparse,json
from pathlib import Path
import numpy as np
import torch
from torch import nn
from model_pro import DIYPets2DPro,DIYPets2DProConfig,DINOv2SemanticBridge

INPUTS=['noisy_rgba','flow_t','reference_rgba','action_id','dino_tokens']
OUTPUTS=['x0_pred','part_logits','joint_heatmaps','torso_rgba','flow','gate']

class ExportModel(nn.Module):
    def __init__(self,model): super().__init__(); self.model=model
    def forward(self,x,t,ref,action,ctx):
        out=self.model(x,t,ref,action,ctx)
        return tuple(out[k] for k in OUTPUTS)

def fixtures(bridge,sprites=None):
    gen=torch.Generator().manual_seed(73)
    r=torch.full((1,4,128,128),-1.); r[:,:,25:100,22:96]=.7; r[:,3,25:100,22:96]=1
    refs=[r]
    if sprites:
        from importlib import import_module
        sprite_frame=import_module('02_train_kaggle').sprite_frame
        refs.extend(sprite_frame(p)[None]*2-1 for p in sorted(Path(sprites).glob('*.png')))
    for i,ref in enumerate(refs):
        with torch.no_grad(): ctx=bridge(ref)
        t=torch.tensor([(.05,.5,.95)[i%3]])
        noise=torch.randn((1,8,4,128,128),generator=gen)
        x=(1-t[:,None,None,None,None])*ref[:,None]+t[:,None,None,None,None]*noise
        yield x,t,ref,torch.tensor([i%6]),ctx
    # Explicit CFG null action/token case.
    yield x,torch.tensor([.5]),ref,torch.tensor([6]),torch.zeros_like(ctx)

def remove_internal_identities(proto):
    # Torch's exporter aliases identical parameters (e.g. norm weights)
    # with Identity. FP16 conversion otherwise assigns inconsistent types
    # to those aliases when some consumers deliberately stay FP32.
    graph=proto.graph; outputs={x.name for x in graph.output}; aliases={}
    def root(name):
        while name in aliases: name=aliases[name]
        return name
    keep=[]
    for node in graph.node:
        for i,name in enumerate(node.input): node.input[i]=root(name)
        if node.op_type=='Identity' and node.output[0] not in outputs:
            aliases[node.output[0]]=root(node.input[0])
        else: keep.append(node)
    del graph.node[:]; graph.node.extend(keep)
    remaining=[x for x in graph.value_info if x.name not in aliases]
    del graph.value_info[:]; graph.value_info.extend(remaining)
    return proto

def export(checkpoint,output,sprites=None):
    import onnx
    import onnxruntime as ort
    from onnxconverter_common.float16 import convert_float_to_float16
    torch.set_num_threads(2); torch.manual_seed(7)
    ck=torch.load(checkpoint,map_location='cpu',weights_only=True) if checkpoint else None
    if ck and ck.get('schema_version')!=3: raise ValueError('Pro checkpoint required')
    cfg=DIYPets2DProConfig(**ck['config']) if ck else DIYPets2DProConfig.tiny_ci()
    cfg.use_grad_checkpoint=False
    model=DIYPets2DPro(cfg).eval()
    if ck: model.load_state_dict(ck['ema']); del ck
    bridge=DINOv2SemanticBridge(cfg.dino_dim,load_pretrained=bool(checkpoint)).eval()
    wrapped=ExportModel(model).eval(); out=Path(output); out.mkdir(parents=True,exist_ok=True)
    fp=out/'diypets-2d-pro-fp32.onnx'; half=out/'diypets-2d-pro-fp16.onnx'
    data=list(fixtures(bridge,sprites)); del bridge
    with torch.no_grad():
        torch.onnx.export(wrapped,data[0],str(fp),input_names=INPUTS,output_names=OUTPUTS,
            dynamic_axes={n:{0:'batch'} for n in INPUTS+OUTPUTS},opset_version=17,dynamo=False)
    onnx.checker.check_model(str(fp))
    opts=ort.SessionOptions(); opts.intra_op_num_threads=2; opts.inter_op_num_threads=1
    with torch.no_grad(): expected=[[x.numpy() for x in wrapped(*args)] for args in data]
    def measure(path):
        sess=ort.InferenceSession(str(path),sess_options=opts,providers=['CPUExecutionProvider'])
        errs=np.zeros(len(OUTPUTS))
        for args,truth in zip(data,expected):
            got=sess.run(OUTPUTS,{k:v.numpy() for k,v in zip(INPUTS,args)})
            for i,(a,b) in enumerate(zip(truth,got)):
                if a.shape!=b.shape or not np.isfinite(b).all(): raise RuntimeError('ONNX shape/finiteness mismatch')
                errs[i]=max(errs[i],float(np.max(np.abs(a-b))))
        return dict(zip(OUTPUTS,errs.tolist()))
    fp_err=measure(fp); attempts=[]; selected=None
    # FP16 weights/compute where supported; keep numerically sensitive
    # normalization, attention softmax and full-resolution warp in FP32.
    for protect in (False,True):
        try:
            proto=remove_internal_identities(onnx.load(str(fp)))
            blocked=[n.name for n in proto.graph.node if ('pixel_head' in n.name or (protect and ('norm' in n.name or 'Softmax' in n.op_type or n.op_type in ('Div','ReduceMean','Sqrt'))))]
            result=convert_float_to_float16(proto,keep_io_types=True,node_block_list=blocked)
            result=remove_internal_identities(result)
            onnx.checker.check_model(result)
            onnx.save_model(result,str(half),save_as_external_data=False)
            del result,proto
            err=measure(half); attempts.append(dict(protected=protect,max_abs_by_head=err))
            if max(err.values())<.005: selected=err; break
        except Exception as exc: attempts.append(dict(protected=protect,error=str(exc)))
    report=dict(params=sum(p.numel() for p in model.parameters()),fixture_count=len(data),fp32_bytes=fp.stat().st_size,
        fp16_bytes=half.stat().st_size if half.exists() else None,fp32_max_abs_by_head=fp_err,
        fp16_max_abs_by_head=selected,attempts=attempts,weights='ema' if checkpoint else 'tiny_ci_random',precision='FP16 with FP32 sensitive operations')
    (out/'onnx_parity.json').write_text(json.dumps(report,indent=2)); print(json.dumps(report),flush=True)
    if max(fp_err.values())>=.005 or selected is None:
        half.unlink(missing_ok=True); raise RuntimeError('Pro ONNX parity failed (<0.005 required)')

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--checkpoint'); p.add_argument('--output',default='/kaggle/working'); p.add_argument('--sprites')
    p.add_argument('--ci-smoke','--smoke-test',dest='smoke_test',action='store_true'); a=p.parse_args()
    if not a.checkpoint and not a.smoke_test: p.error('checkpoint required outside CI')
    export(a.checkpoint,a.output,a.sprites)
