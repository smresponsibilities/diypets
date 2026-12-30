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
    sharp=r.clone(); sharp[:,:3,25:100,22:96]=torch.where((torch.arange(74)[None,None,None,:]%2)==0,1.,-1.)
    sharp[:,3,24,22:96]=.02*2-1
    refs=[r,sharp]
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

def fp16_weight_graph(proto,compute_half=False,protect_pixel=True):
    """Explicit typed FP16 storage and optional FP16 Conv/MatMul compute.
    Original FP32 graph boundaries remain intact. This avoids the generic
    converter's incorrect rewriting of explicit FP32 Cast output types.
    """
    import onnx
    from onnx import helper,numpy_helper,TensorProto
    graph=proto.graph
    initializers={x.name:x for x in graph.initializer}
    nodes=list(graph.node); new=[]; half_names={}; count=0
    for node in nodes:
        eligible=node.op_type in ('Conv','ConvTranspose','MatMul','Gemm') and len(node.input)>1 and node.input[1] in initializers
        if protect_pixel and 'pixel_head' in node.name: eligible=False
        if eligible:
            # Validate every initializer input (weights and bias) before casting to FP16.
            for name in node.input:
                if name and name in initializers:
                    arr=numpy_helper.to_array(initializers[name])
                    if arr.dtype!=np.float32 or not np.isfinite(arr).all() or np.max(np.abs(arr))>65504:
                        eligible=False
                        break
        if not eligible:
            new.append(node); continue
        for i,name in enumerate(list(node.input)):
            if not name: continue
            if name in initializers:
                arr=numpy_helper.to_array(initializers[name])
                if arr.dtype!=np.float32: continue
                if name not in half_names:
                    alias=name+'.storage_fp16'
                    graph.initializer.append(numpy_helper.from_array(arr.astype(np.float16),alias))
                    half_names[name]=alias; count+=arr.size
                cast_input=half_names[name]
                if compute_half: node.input[i]=cast_input
                else:
                    alias=cast_input+'.as_float.'+str(len(new))
                    new.append(helper.make_node('Cast',[cast_input],[alias],to=TensorProto.FLOAT))
                    node.input[i]=alias
            elif compute_half:
                alias=name+'.as_half.'+str(len(new))
                new.append(helper.make_node('Cast',[name],[alias],to=TensorProto.FLOAT16))
                node.input[i]=alias
        if compute_half:
            old=list(node.output)
            for i,name in enumerate(old): node.output[i]=name+'.compute_fp16'
            new.append(node)
            for i,name in enumerate(old):
                new.append(helper.make_node('Cast',[node.output[i]],[name],to=TensorProto.FLOAT))
        else: new.append(node)
    del graph.node[:]; graph.node.extend(new)
    used={n for node in graph.node for n in node.input}|{o.name for o in graph.output}|{i.name for i in graph.input}
    retained=[i for i in graph.initializer if i.name in used]
    del graph.initializer[:]; graph.initializer.extend(retained)
    del graph.value_info[:]
    return proto,count

def export(checkpoint,output,sprites=None,fp32_temp=None):
    import onnx
    import onnxruntime as ort
    torch.set_num_threads(2); torch.manual_seed(7)
    ck=torch.load(checkpoint,map_location='cpu',weights_only=True) if checkpoint else None
    if ck and ck.get('schema_version')!=3: raise ValueError('Pro checkpoint required')
    cfg=DIYPets2DProConfig(**ck['config']) if ck else DIYPets2DProConfig.tiny_ci()
    cfg.use_grad_checkpoint=False
    model=DIYPets2DPro(cfg).eval()
    if ck: model.load_state_dict(ck['ema']); del ck
    else:
        # Exercise nonzero learned-style flow, confident gate, and nearly transparent synthesis.
        with torch.no_grad():
            model.pixel_head.flow_out.weight.normal_(std=.002)
            model.pixel_head.flow_out.bias.copy_(torch.tensor([.037,-.023]))
            model.pixel_head.gate_out.bias.fill_(3.)
            model.pixel_head.synth_out.bias[3]=-3.5
    bridge=DINOv2SemanticBridge(cfg.dino_dim,load_pretrained=bool(checkpoint)).eval()
    wrapped=ExportModel(model).eval(); out=Path(output); out.mkdir(parents=True,exist_ok=True)
    fp=Path(fp32_temp) if fp32_temp else out/'diypets-2d-pro-fp32.onnx'; half=out/'diypets-2d-pro-fp16.onnx'
    data=list(fixtures(bridge,sprites)); del bridge
    with torch.no_grad():
        torch.onnx.export(wrapped,data[0],str(fp),input_names=INPUTS,output_names=OUTPUTS,
            dynamic_axes={n:{0:'batch'} for n in INPUTS+OUTPUTS},opset_version=17,dynamo=False)
    onnx.checker.check_model(str(fp))
    graph=onnx.load(str(fp)); grids=[n for n in graph.graph.node if n.op_type=='GridSample']
    for n in grids:
        attrs={a.name:onnx.helper.get_attribute_value(a) for a in n.attribute}
        assert attrs.get('align_corners')==1 and attrs.get('padding_mode')==b'zeros' and attrs.get('mode')==b'bilinear', attrs
    del graph
    opts=ort.SessionOptions(); opts.intra_op_num_threads=2; opts.inter_op_num_threads=1
    with torch.no_grad(): expected=[[x.numpy() for x in wrapped(*args)] for args in data]
    diagnostics={}
    def measure(path):
        sess=ort.InferenceSession(str(path),sess_options=opts,providers=['CPUExecutionProvider'])
        errs=np.zeros(len(OUTPUTS)); details={}; alpha_err={'alpha':0.,'rgb_alpha_below_1pct':0.,'rgb_alpha_1_to_50pct':0.,'rgb_alpha_at_least_50pct':0.}
        for fixture,(args,truth) in enumerate(zip(data,expected)):
            got=sess.run(OUTPUTS,{k:v.numpy() for k,v in zip(INPUTS,args)})
            for i,(a,b) in enumerate(zip(truth,got)):
                if a.shape!=b.shape or not np.isfinite(b).all(): raise RuntimeError('ONNX shape/finiteness mismatch')
                delta=np.abs(a-b); err=float(delta.max())
                if OUTPUTS[i] not in details or err>errs[i]:
                    ix=np.unravel_index(delta.argmax(),delta.shape)
                    details[OUTPUTS[i]]=dict(fixture=fixture,index=list(map(int,ix)),expected=float(a[ix]),actual=float(b[ix]),error=err)
                errs[i]=max(errs[i],err)
                if i==0:
                    alpha=(a[:,:,3:4]+1)*.5
                    alpha_err['alpha']=max(alpha_err['alpha'],float(delta[:,:,3:4].max()))
                    for name,mask in [('rgb_alpha_below_1pct',alpha<.01),('rgb_alpha_1_to_50pct',(alpha>=.01)&(alpha<.5)),('rgb_alpha_at_least_50pct',alpha>=.5)]:
                        alpha_err[name]=max(alpha_err[name],float(np.where(mask,delta[:,:,:3],0).max()))
        diagnostics[path.name]=dict(worst_by_head=details,rgba_error_by_alpha=alpha_err)
        return dict(zip(OUTPUTS,errs.tolist()))
    fp_err=measure(fp); attempts=[]; selected=None; precision=None
    # Direct typed conversion; do not retry the known broken generic converter.
    for compute_half in (True,False):
        try:
            result,n=fp16_weight_graph(remove_internal_identities(onnx.load(str(fp))),compute_half)
            if n==0: raise RuntimeError('no FP16 parameters')
            onnx.checker.check_model(result); onnx.save_model(result,str(half),save_as_external_data=False); del result
            err=measure(half)
            mode='explicit FP16 linear operators with FP32 boundaries' if compute_half else 'FP16 parameter storage with FP32 compute'
            attempts.append(dict(mode=mode,fp16_parameters=n,max_abs_by_head=err))
            if max(err.values())<.005: selected=err; precision=mode; break
        except Exception as exc: attempts.append(dict(compute_half=compute_half,error=str(exc)))
    report=dict(params=sum(p.numel() for p in model.parameters()),fixture_count=len(data),fp32_bytes=fp.stat().st_size,
        fp16_bytes=half.stat().st_size if half.exists() else None,fp32_max_abs_by_head=fp_err,
        fp16_max_abs_by_head=selected,attempts=attempts,diagnostics=diagnostics,weights='ema' if checkpoint else 'tiny_ci_nonzero_flow',precision=precision)
    (out/'onnx_parity.json').write_text(json.dumps(report,indent=2)); print(json.dumps(report),flush=True)
    if max(fp_err.values())>=.005 or selected is None:
        half.unlink(missing_ok=True); raise RuntimeError('Pro ONNX parity failed (<0.005 required)')

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--checkpoint'); p.add_argument('--output',default='/kaggle/working'); p.add_argument('--sprites'); p.add_argument('--fp32-temp')
    p.add_argument('--ci-smoke','--smoke-test',dest='smoke_test',action='store_true'); a=p.parse_args()
    if not a.checkpoint and not a.smoke_test: p.error('checkpoint required outside CI')
    export(a.checkpoint,a.output,a.sprites,a.fp32_temp)
