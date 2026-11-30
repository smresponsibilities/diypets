"""ONNX export: strict measured parity, mixed-precision INT8 candidates."""
import argparse, json, hashlib
from pathlib import Path
import numpy as np
import torch
from model import DIYPets2DNet,coordinates,ACTIONS

def cases(sprites=None):
    generator=torch.Generator().manual_seed(42)
    for batch in (1,2):
        r=torch.rand(batch,4,128,128,generator=generator)
        r[:,3]=(r[:,3]>.7).float()
        yield coordinates(r),torch.arange(batch)%len(ACTIONS),torch.linspace(0,.875,batch)
    r=torch.zeros(3,4,128,128); r[:,:,22:108,20:105]=1
    yield coordinates(r),torch.arange(3),torch.tensor([0.,.375,.875])
    if sprites:
        import importlib
        sprite_frame=importlib.import_module('02_train_kaggle').sprite_frame
        for path in sorted(Path(sprites).glob('*.png')):
            r=sprite_frame(path)[None].repeat(len(ACTIONS),1,1,1)
            yield coordinates(r),torch.arange(len(ACTIONS)),torch.linspace(0,.875,len(ACTIONS))

def weight_qdq(src,dst,mode):
    """Actual per-output-channel INT8 stored weights; FP32 activations.
    Keeping activation quantization out of flow reconstruction avoids error
    amplification through grid sampling. This is not full integer inference."""
    import onnx
    from onnx import numpy_helper,helper
    m=onnx.load(str(src)); inits={x.name:x for x in m.graph.initializer}
    selected={}; half_selected={}
    for n in m.graph.node:
        if n.op_type not in ('MatMul','Gemm','Conv') or len(n.input)<2: continue
        w=n.input[1]
        if w not in inits: continue
        a=numpy_helper.to_array(inits[w])
        if a.dtype!=np.float32 or a.size<4096: continue
        if any(x in n.name for x in ('frame_head','parts_head','torso_head','film','condition','attn')): continue
        # The legacy exporter names nested ModuleList blocks /enc.3.0/...,
        # not /enc.3/...; select the actual stage prefixes.
        deep3=('/enc.3.' in n.name or '/enc.3/' in n.name) and n.op_type in ('MatMul','Gemm')
        deep2=('/enc.2.' in n.name or '/enc.2/' in n.name) and n.op_type in ('MatMul','Gemm')
        dec2=('/dec.2.' in n.name or '/dec.2/' in n.name) and n.op_type in ('MatMul','Gemm')
        use_int8=(mode=='all_weight_qdq' or deep3 or (mode in ('deep23_weight_qdq','deep23_mixed','deep23dec_mixed') and deep2) or (mode=='deep23dec_mixed' and dec2))
        if not use_int8:
            if mode.endswith('_mixed') and n.op_type in ('MatMul','Gemm'):
                half_selected[w]=True
            continue
        axis=1 if n.op_type=='MatMul' else 0
        if n.op_type=='Gemm' and not any(x.name=='transB' and x.i for x in n.attribute): axis=1
        if w in selected and selected[w]!=axis: continue
        selected[w]=axis
    prefix=[]
    for name,axis in selected.items():
        a=numpy_helper.to_array(inits[name]); axes=tuple(i for i in range(a.ndim) if i!=axis)
        scale=np.maximum(np.max(np.abs(a),axis=axes)/127,1e-12).astype(np.float32)
        shape=[1]*a.ndim; shape[axis]=len(scale)
        q=np.clip(np.rint(a/scale.reshape(shape)),-127,127).astype(np.int8)
        m.graph.initializer.remove(inits[name])
        m.graph.initializer.extend([numpy_helper.from_array(q,name+'.int8'),numpy_helper.from_array(scale,name+'.scale'),numpy_helper.from_array(np.zeros_like(scale,dtype=np.int8),name+'.zero')])
        prefix.append(helper.make_node('DequantizeLinear',[name+'.int8',name+'.scale',name+'.zero'],[name],axis=axis,name=name+'.dequant'))
    for name in half_selected:
        if name in selected: continue
        a=numpy_helper.to_array(inits[name]); m.graph.initializer.remove(inits[name])
        m.graph.initializer.append(numpy_helper.from_array(a.astype(np.float16),name+'.fp16'))
        prefix.append(helper.make_node('Cast',[name+'.fp16'],[name],to=onnx.TensorProto.FLOAT,name=name+'.cast_fp32'))
    old=list(m.graph.node); del m.graph.node[:]; m.graph.node.extend(prefix+old)
    onnx.checker.check_model(m); onnx.save(m,str(dst))
    return dict(int8_tensors=len(selected),fp16_tensors=len(set(half_selected)-set(selected)),int8_parameters=sum(int(np.prod(inits[x].dims)) for x in selected),fp16_parameters=sum(int(np.prod(inits[x].dims)) for x in half_selected if x not in selected))

def export(checkpoint,output,sprites=None):
    import onnx
    import onnxruntime as ort
    from onnxruntime.quantization import quantize_dynamic,QuantType
    from onnxconverter_common.float16 import convert_float_to_float16
    torch.set_num_threads(2); torch.manual_seed(7)
    m=DIYPets2DNet().eval()
    if checkpoint:
        ck=torch.load(checkpoint,map_location='cpu',weights_only=True); m.load_state_dict(ck.get('ema',ck['model']))
    out=Path(output); out.mkdir(parents=True,exist_ok=True)
    fp=out/'diypets-2d-v1.onnx'; half=out/'diypets-2d-v1-fp16.onnx'; quant=out/'diypets-2d-v1-int8.onnx'
    names=['sprite','action_id','phase']; outputs=['frame_rgba','part_logits','joint_heatmaps','torso_rgba']
    args=next(cases())
    with torch.no_grad():
        torch.onnx.export(m,args,str(fp),input_names=names,output_names=outputs,dynamic_axes={n:{0:'batch'} for n in names+outputs},opset_version=17,dynamo=False)
    onnx.checker.check_model(str(fp))
    fp16=convert_float_to_float16(onnx.load(str(fp)),keep_io_types=True)
    onnx.checker.check_model(fp16); onnx.save(fp16,str(half))
    options=ort.SessionOptions(); options.intra_op_num_threads=2; options.inter_op_num_threads=1
    fixtures=[]
    with torch.no_grad():
        for args in cases(sprites):
            fixtures.append(({n:x.numpy() for n,x in zip(names,args)},[x.numpy() for x in m(*args)]))
    def measure(path):
        session=ort.InferenceSession(str(path),sess_options=options,providers=['CPUExecutionProvider']); diffs=np.zeros(4)
        for feed,expected in fixtures:
            for j,(a,b) in enumerate(zip(expected,session.run(outputs,feed))):
                if a.shape!=b.shape or not np.isfinite(b).all(): raise RuntimeError('invalid ONNX result')
                diffs[j]=max(diffs[j],float(np.max(np.abs(a-b))))
        return dict(zip(outputs,diffs.tolist()))
    fp_error=measure(fp); attempts=[]; selected=None
    # The original run met size but failed RGBA parity. Test dynamic first,
    # then weight-only QDQ with protected shallow/flow-sensitive layers.
    for mode in ('dynamic','deep23_weight_qdq','deep23dec_mixed','deep23_mixed','deep3_mixed','all_weight_qdq'):
        candidate=out/('candidate-'+mode+'.onnx')
        try:
            if mode=='dynamic':
                quantize_dynamic(str(fp),str(candidate),per_channel=True,weight_type=QuantType.QInt8,op_types_to_quantize=['MatMul','Gemm'],extra_options={'MatMulConstBOnly':True})
                n=None
            else: n=weight_qdq(fp,candidate,mode)
            onnx.checker.check_model(str(candidate)); error=measure(candidate); size=candidate.stat().st_size
            entry=dict(mode=mode,bytes=size,max_abs_by_head=error,quantized_weight_tensors=n); attempts.append(entry); print(json.dumps(entry),flush=True)
            if max(error.values())<1e-2 and size<30_000_000:
                candidate.replace(quant); selected=entry; break
        except Exception as exc:
            attempts.append(dict(mode=mode,error=str(exc))); print(mode,str(exc),flush=True)
        finally: candidate.unlink(missing_ok=True)
    report=dict(params=sum(p.numel() for p in m.parameters()),fp32_bytes=fp.stat().st_size,fp16_bytes=half.stat().st_size,fp32_max_abs_by_head=fp_error,int8=selected,attempts=attempts,weights='ema' if checkpoint else 'random_smoke')
    (out/'onnx_parity.json').write_text(json.dumps(report,indent=2)); print(json.dumps(report),flush=True)
    if max(fp_error.values())>=1e-4 or selected is None: raise RuntimeError('ONNX parity or size target failed; do not release these weights')

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--checkpoint'); p.add_argument('--output',default='/kaggle/working'); p.add_argument('--sprites'); p.add_argument('--smoke-test',action='store_true'); a=p.parse_args()
    if not a.checkpoint and not a.smoke_test: p.error('checkpoint required outside smoke mode')
    export(a.checkpoint,a.output,a.sprites)
