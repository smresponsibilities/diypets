"""Export normalized 224x224 RGB -> DINOv2 patch tokens; no download in tiny mode."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np

def describe(path):
    import onnx
    m = onnx.load(str(path), load_external_data=False)
    if any(t.data_location == onnx.TensorProto.EXTERNAL for t in m.graph.initializer):
        raise ValueError("external weights are not covered by the bundle hash")
    types = {1:"f32", 10:"f16", 7:"i64"}
    def spec(values):
        return {v.name: {"dtype":types[v.type.tensor_type.elem_type],
                         "shape":[d.dim_value if d.HasField("dim_value") else -1 for d in v.type.tensor_type.shape.dim]} for v in values}
    with path.open("rb") as f:
        sha = hashlib.file_digest(f,"sha256").hexdigest()
    return {"file":path.name,"sha256":sha,"inputs":spec(m.graph.input),"outputs":spec(m.graph.output)}

def bundle(out, encoder, denoiser):
    out = Path(out)
    for p in (encoder, denoiser):
        if p.resolve().parent != out.resolve():
            raise ValueError("both models must be in the bundle directory")
    manifest = {"schema_version":1,"models":{"dinov2-vitb14":describe(encoder),"diypets-2d-pro":describe(denoiser)}}
    (out/"model_manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")

def tiny(out):
    import onnx
    from onnx import helper as h, TensorProto as T, numpy_helper
    def info(name, shape, dtype=T.FLOAT): return h.make_tensor_value_info(name,dtype,shape)
    def init(name,a): return numpy_helper.from_array(np.asarray(a),name)
    def save(name, nodes, inputs, outputs, initializers):
        m=h.make_model(h.make_graph(nodes,name,inputs,outputs,initializers),opset_imports=[h.make_opsetid("",17)],ir_version=9)
        onnx.checker.check_model(m); p=out/name; onnx.save(m,str(p)); return p
    dino=save("tiny_dino.onnx",[
        h.make_node("ReduceMean",["pixel_values"],["mean"],keepdims=0),
        h.make_node("Expand",["mean","token_shape"],["x_norm_patchtokens"])],
        [info("pixel_values",[1,3,224,224])],[info("x_norm_patchtokens",[1,256,768])],
        [init("token_shape",np.array([1,256,768],np.int64))])
    inputs=[info("noisy_rgba",[1,8,4,128,128]),info("flow_t",[1]),info("reference_rgba",[1,4,128,128]),info("action_id",[1],T.INT64),info("dino_tokens",[1,256,768])]
    shapes={"x0_pred":[1,8,4,128,128],"part_logits":[1,10,128,128],"joint_heatmaps":[1,9,128,128],"torso_rgba":[1,4,128,128],"flow":[1,8,2,128,128],"gate":[1,8,1,128,128]}
    nodes=[h.make_node("Unsqueeze",["reference_rgba","axis"],["ref"]),
           h.make_node("Mul",["noisy_rgba","noise_scale"],["noise"]),
           h.make_node("Mul",["noise","flow_t"],["time_noise"]),
           h.make_node("Cast",["action_id"],["action_float"],to=T.FLOAT),
           h.make_node("Mul",["action_float","action_scale"],["action_bias"]),
           h.make_node("ReduceMean",["dino_tokens"],["ctx"],keepdims=0),
           h.make_node("Mul",["ctx","ctx_scale"],["ctx_bias"]),
           h.make_node("Add",["ref","time_noise"],["a"]),
           h.make_node("Add",["a","action_bias"],["b"]),
           h.make_node("Add",["b","ctx_bias"],["x0_pred"]),
           h.make_node("Identity",["reference_rgba"],["torso_rgba"])]
    initializers=[init("axis",np.array([1],np.int64)),init("noise_scale",np.float32(.03)),init("action_scale",np.float32(.002)),init("ctx_scale",np.float32(.001))]
    for name in ("part_logits","joint_heatmaps","flow","gate"):
        initializers.append(init(name+"_const",np.zeros(shapes[name],np.float32)))
        nodes.append(h.make_node("Identity",[name+"_const"],[name]))
    denoiser=save("tiny_diypets_2d_pro.onnx",nodes,inputs,[info(k,v) for k,v in shapes.items()],initializers)
    bundle(out,dino,denoiser)

def export(out, precision):
    import torch
    import onnx
    import onnxruntime as ort
    from torch import nn
    class Encoder(nn.Module):
        def __init__(self):
            super().__init__()
            self.net=torch.hub.load("facebookresearch/dinov2","dinov2_vitb14",pretrained=True,trust_repo=True).eval()
        def forward(self,x):
            return self.net.forward_features(x)["x_norm_patchtokens"]
    torch.set_num_threads(2)
    model=Encoder().eval()
    g=torch.Generator().manual_seed(73)
    fixtures=[torch.randn(1,3,224,224,generator=g),torch.zeros(1,3,224,224)]
    fp=out/"dinov2-vitb14-fp32.onnx"
    with torch.no_grad():
        expected=[model(x).numpy() for x in fixtures]
        torch.onnx.export(model,fixtures[0],str(fp),input_names=["pixel_values"],output_names=["x_norm_patchtokens"],opset_version=17,dynamo=False)
    path=fp
    if precision=="fp16":
        from onnxconverter_common.float16 import convert_float_to_float16
        path=out/"dinov2-vitb14-fp16.onnx"
        onnx.save(convert_float_to_float16(onnx.load(str(fp)),keep_io_types=True),str(path))
    try:
        onnx.checker.check_model(str(path))
        sess=ort.InferenceSession(str(path),providers=["CPUExecutionProvider"])
        errors=[]
        for x,y in zip(fixtures,expected):
            z=sess.run(None,{"pixel_values":x.numpy()})[0]
            if z.shape!=(1,256,768) or not np.isfinite(z).all(): raise RuntimeError("invalid encoder output")
            errors.append(float(np.max(np.abs(z-y))))
        if max(errors)>=1e-3: raise RuntimeError(f"DINO parity failed: {errors}")
        (out/"dino_parity.json").write_text(json.dumps({"precision":precision,"max_abs":max(errors)}))
    except Exception:
        if path!=fp: path.unlink(missing_ok=True)
        raise
    return path

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True); p.add_argument("--tiny-mock",action="store_true")
    p.add_argument("--precision",choices=["fp16","fp32"],default="fp32")
    p.add_argument("--denoiser",type=Path)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    if a.tiny_mock: tiny(a.output)
    else:
        encoder=export(a.output,a.precision)
        if a.denoiser: bundle(a.output,encoder,a.denoiser)
