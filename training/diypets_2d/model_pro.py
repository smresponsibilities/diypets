"""DIYPets2DPro: joint eight-frame pixel-space clean-image prediction."""
from __future__ import annotations
import math
from dataclasses import dataclass
import torch
from torch import nn
import torch.nn.functional as F
from torch.utils.checkpoint import checkpoint

@dataclass
class DIYPets2DProConfig:
    img_size:int=128
    num_frames:int=8
    num_actions:int=6
    num_parts:int=10
    num_joints:int=9
    channels:tuple=(128,256,512,768)
    blocks_per_stage:int=2
    attn_heads:tuple=(4,8,8,12)
    cond_dim:int=512
    dino_dim:int=768
    dropout:float=.05
    use_grad_checkpoint:bool=True
    max_flow_disp:float=.35
    @classmethod
    def tiny_ci(cls):
        return cls(channels=(32,64,96,128),blocks_per_stage=1,attn_heads=(2,4,4,4),cond_dim=128,dino_dim=128,use_grad_checkpoint=False)

def sinusoidal_embedding(values,dim,max_period=10000.):
    half=dim//2
    freqs=torch.exp(-math.log(max_period)*torch.arange(half,device=values.device,dtype=torch.float32)/max(half,1))
    args=values.float().unsqueeze(-1)*freqs.unsqueeze(0)
    return F.pad(torch.cat((args.cos(),args.sin()),-1),(0,dim%2))

def make_coord_grid(batch,h,w,device,dtype):
    ys=torch.linspace(-1,1,h,device=device,dtype=dtype); xs=torch.linspace(-1,1,w,device=device,dtype=dtype)
    yy,xx=torch.meshgrid(ys,xs,indexing='ij')
    return torch.stack((xx,yy))[None].expand(batch,-1,-1,-1)

class GroupNorm32(nn.GroupNorm):
    def forward(self,x):
        return F.group_norm(x.float(),self.num_groups,self.weight.float(),self.bias.float(),self.eps).to(x.dtype)

class FiLMResBlock(nn.Module):
    def __init__(self,in_ch,out_ch,cond_dim,dropout=.05):
        super().__init__()
        self.norm1=GroupNorm32(math.gcd(32,in_ch),in_ch); self.conv1=nn.Conv2d(in_ch,out_ch,3,padding=1)
        self.cond_proj=nn.Sequential(nn.SiLU(),nn.Linear(cond_dim,out_ch*2))
        self.norm2=GroupNorm32(math.gcd(32,out_ch),out_ch); self.drop=nn.Dropout(dropout)
        self.conv2=nn.Conv2d(out_ch,out_ch,3,padding=1)
        nn.init.zeros_(self.conv2.weight); nn.init.zeros_(self.conv2.bias)
        self.skip=nn.Conv2d(in_ch,out_ch,1) if in_ch!=out_ch else nn.Identity()
    def forward(self,x,cond):
        h=self.conv1(F.silu(self.norm1(x))); scale,shift=self.cond_proj(cond).chunk(2,-1)
        h=self.norm2(h)*(1+scale[:,:,None,None])+shift[:,:,None,None]
        return self.skip(x)+self.conv2(self.drop(F.silu(h)))

def attention(q,k,v,bias=None):
    # Explicit FP32 softmax on CPU/export; memory-efficient SDPA on CUDA.
    if q.device.type=='cuda' and not torch.onnx.is_in_onnx_export():
        return F.scaled_dot_product_attention(q,k,v,attn_mask=bias)
    scores=(q.float()@k.float().transpose(-2,-1))* (q.shape[-1]**-.5)
    if bias is not None: scores=scores+bias.float()
    return (scores.softmax(-1)@v.float()).to(q.dtype)

class SpatialRefAttention(nn.Module):
    def __init__(self,dim,num_heads):
        super().__init__(); self.heads=num_heads; self.d=dim//num_heads
        assert dim%num_heads==0
        self.norm_q=nn.LayerNorm(dim); self.norm_ref=nn.LayerNorm(dim)
        self.to_q=nn.Linear(dim,dim,bias=False); self.to_kv=nn.Linear(dim,dim*2,bias=False); self.to_out=nn.Linear(dim,dim)
        nn.init.zeros_(self.to_out.weight); nn.init.zeros_(self.to_out.bias)
    def forward(self,x,ref_feat,num_frames):
        bt,c,h,w=x.shape; b=bt//num_frames; n=h*w
        q_in=self.norm_q(x.flatten(2).transpose(1,2))
        ref=self.norm_ref(ref_feat.flatten(2).transpose(1,2))[:,None].expand(b,num_frames,n,c).reshape(bt,n,c)
        q=self.to_q(q_in).reshape(bt,n,self.heads,self.d).transpose(1,2)
        k,v=self.to_kv(torch.cat((q_in,ref),1)).chunk(2,-1)
        k=k.reshape(bt,2*n,self.heads,self.d).transpose(1,2); v=v.reshape(bt,2*n,self.heads,self.d).transpose(1,2)
        z=attention(q,k,v).transpose(1,2).reshape(bt,n,c)
        return x+self.to_out(z).transpose(1,2).reshape(bt,c,h,w)

class SemanticCrossAttention(nn.Module):
    def __init__(self,dim,ctx_dim,num_heads):
        super().__init__(); self.heads=num_heads; self.d=dim//num_heads
        self.norm_q=nn.LayerNorm(dim); self.norm_ctx=nn.LayerNorm(ctx_dim)
        self.to_q=nn.Linear(dim,dim,bias=False); self.to_kv=nn.Linear(ctx_dim,dim*2,bias=False); self.to_out=nn.Linear(dim,dim)
        nn.init.zeros_(self.to_out.weight); nn.init.zeros_(self.to_out.bias)
    def forward(self,x,ctx,num_frames):
        bt,c,h,w=x.shape; b=bt//num_frames; n=ctx.shape[1]
        q=self.to_q(self.norm_q(x.flatten(2).transpose(1,2))).reshape(bt,h*w,self.heads,self.d).transpose(1,2)
        k,v=self.to_kv(self.norm_ctx(ctx)).chunk(2,-1)
        def expand(z): return z[:,None].expand(b,num_frames,n,c).reshape(bt,n,self.heads,self.d).transpose(1,2)
        z=attention(q,expand(k),expand(v)).transpose(1,2).reshape(bt,h*w,c)
        return x+self.to_out(z).transpose(1,2).reshape(bt,c,h,w)

class CircularTemporalAttention(nn.Module):
    def __init__(self,dim,num_heads,num_frames=8):
        super().__init__(); self.heads=num_heads; self.d=dim//num_heads
        self.norm=nn.LayerNorm(dim); self.qkv=nn.Linear(dim,dim*3,bias=False); self.proj=nn.Linear(dim,dim)
        nn.init.zeros_(self.proj.weight); nn.init.zeros_(self.proj.bias)
        self.rel_bias=nn.Parameter(torch.zeros(num_heads,num_frames))
        idx=torch.arange(num_frames); self.register_buffer('rel_idx',(idx[None]-idx[:,None])%num_frames,persistent=False)
    def forward(self,x,num_frames):
        bt,c,h,w=x.shape; b=bt//num_frames
        z=x.reshape(b,num_frames,c,h*w).permute(0,3,1,2).reshape(b*h*w,num_frames,c)
        q,k,v=self.qkv(self.norm(z)).chunk(3,-1)
        def heads(a): return a.reshape(b*h*w,num_frames,self.heads,self.d).transpose(1,2)
        bias=self.rel_bias[:,self.rel_idx][None].to(q.dtype)
        z=attention(heads(q),heads(k),heads(v),bias).transpose(1,2).reshape(b*h*w,num_frames,c)
        return x+self.proj(z).reshape(b,h*w,num_frames,c).permute(0,2,3,1).reshape(bt,c,h,w)

class ReferenceNet(nn.Module):
    def __init__(self,cfg):
        super().__init__(); self.cfg=cfg; dims=cfg.channels
        self.stem=nn.Conv2d(24,dims[0],3,padding=1)
        self.stages=nn.ModuleList(nn.ModuleList(FiLMResBlock(c,c,cfg.cond_dim,cfg.dropout) for _ in range(cfg.blocks_per_stage)) for c in dims)
        self.downs=nn.ModuleList(nn.Conv2d(a,b,3,2,1) for a,b in zip(dims,dims[1:]))
    def forward(self,ref_rgba,action_cond):
        b,_,h,w=ref_rgba.shape; xy=make_coord_grid(b,h,w,ref_rgba.device,ref_rgba.dtype)
        x=self.stem(F.pixel_unshuffle(torch.cat((ref_rgba,xy),1),2)); feats=[]
        for i,blocks in enumerate(self.stages):
            for blk in blocks:
                x=checkpoint(blk,x,action_cond,use_reentrant=False) if self.training and self.cfg.use_grad_checkpoint else blk(x,action_cond)
            feats.append(x)
            if i<3: x=self.downs[i](x)
        return feats

def composite_warp(ref_rgba,flow,synth,gate,warp_mode='bilinear'):
    """FP32 premultiplied blend, stable straight RGB at near-zero alpha."""
    bt,_,h,w=ref_rgba.shape
    ref=(ref_rgba.float()+1)*.5; alpha=ref[:,3:4]
    premul=torch.cat((ref[:,:3]*alpha,alpha),1)
    grid=make_coord_grid(bt,h,w,ref.device,torch.float32).permute(0,2,3,1)+flow.float().permute(0,2,3,1)
    warp=F.grid_sample(premul,grid,mode=warp_mode,padding_mode='zeros',align_corners=True)
    direct=(synth.float()+1)*.5; direct=torch.cat((direct[:,:3]*direct[:,3:4],direct[:,3:4]),1)
    blend=gate.float()*warp+(1-gate.float())*direct; a=blend[:,3:4]
    # Limit amplification to 16x (old discontinuity amplified up to 10,000x).
    # Straight RGB is unchanged for alpha >= 1/16. Below it, fade RGB
    # continuously to black while preserving alpha, including transparent edges.
    rgb=blend[:,:3]/a.clamp_min(.0625)
    return torch.cat((rgb,a),1)*2-1

class FlowGuidedPixelHead(nn.Module):
    def __init__(self,in_ch,max_flow_disp=.35):
        super().__init__(); self.max_flow_disp=max_flow_disp
        self.pixel_net=nn.Sequential(nn.Conv2d(in_ch+6,in_ch,3,padding=1),GroupNorm32(math.gcd(16,in_ch),in_ch),nn.SiLU(),nn.Conv2d(in_ch,in_ch,3,padding=1),GroupNorm32(math.gcd(16,in_ch),in_ch),nn.SiLU())
        self.flow_out=nn.Conv2d(in_ch,2,3,padding=1); self.synth_out=nn.Conv2d(in_ch,4,3,padding=1); self.gate_out=nn.Conv2d(in_ch,1,3,padding=1)
        nn.init.zeros_(self.flow_out.weight); nn.init.zeros_(self.flow_out.bias)
    def forward(self,feat_128,ref_rgba_exp,warp_mode='bilinear'):
        bt,_,h,w=feat_128.shape; coords=make_coord_grid(bt,h,w,feat_128.device,feat_128.dtype)
        z=self.pixel_net(torch.cat((feat_128,ref_rgba_exp,coords),1))
        flow=self.flow_out(z).float().tanh()*self.max_flow_disp; synth=self.synth_out(z).float().tanh(); gate=self.gate_out(z).float().sigmoid()
        return composite_warp(ref_rgba_exp,flow,synth,gate,warp_mode),flow,gate

class DINOv2SemanticBridge(nn.Module):
    """Original Apache-2.0 DINOv2 ViT-B/14, not the noncommercial variants."""
    def __init__(self,target_dim=768,load_pretrained=True):
        super().__init__(); self.target_dim=target_dim; self.pretrained=load_pretrained
        if load_pretrained:
            if target_dim!=768: raise ValueError('DINOv2 Base has 768 channels')
            # Fail closed in training. CI alone may use a deterministic stub.
            self.backbone=torch.hub.load('facebookresearch/dinov2','dinov2_vitb14',pretrained=True,trust_repo=True)
        else:
            with torch.random.fork_rng(devices=[]):
                torch.manual_seed(123)
                self.backbone=nn.Sequential(nn.Conv2d(3,128,4,4),nn.GELU(),nn.Conv2d(128,target_dim,2,2))
        self.backbone.eval().requires_grad_(False)
        self.register_buffer('mean',torch.tensor([.485,.456,.406])[None,:,None,None],persistent=False)
        self.register_buffer('std',torch.tensor([.229,.224,.225])[None,:,None,None],persistent=False)
    @torch.no_grad()
    def forward(self,rgba_m11):
        rgba=(rgba_m11.float()+1)*.5; rgb=rgba[:,:3]*rgba[:,3:4]+.5*(1-rgba[:,3:4])
        self.backbone.eval(); output=[]
        # Bound teacher memory when extracting eight target frames.
        for im in rgb.split(2):
            if self.pretrained:
                x=F.interpolate(im,size=(224,224),mode='bilinear',align_corners=False)
                tokens=self.backbone.forward_features((x-self.mean)/self.std)['x_norm_patchtokens']
            else:
                tokens=self.backbone(im).flatten(2).transpose(1,2)
            output.append(tokens.float())
        return torch.cat(output,0)

class DIYPets2DPro(nn.Module):
    def __init__(self,cfg):
        super().__init__(); self.cfg=cfg; dims=cfg.channels; c0,c1,c2,c3=dims
        self.action_emb=nn.Embedding(cfg.num_actions+1,cfg.cond_dim)
        self.time_mlp=nn.Sequential(nn.Linear(cfg.cond_dim,cfg.cond_dim),nn.SiLU(),nn.Linear(cfg.cond_dim,cfg.cond_dim))
        self.phase_mlp=nn.Sequential(nn.Linear(8,cfg.cond_dim),nn.SiLU(),nn.Linear(cfg.cond_dim,cfg.cond_dim))
        self.ref_net=ReferenceNet(cfg); self.stem=nn.Conv2d(40,c0,3,padding=1)
        def blocks(c,in_c=None): return nn.ModuleList(FiLMResBlock(in_c if i==0 and in_c else c,c,cfg.cond_dim,cfg.dropout) for i in range(cfg.blocks_per_stage))
        self.enc=nn.ModuleList(blocks(c) for c in dims[:3])
        self.down=nn.ModuleList(nn.Conv2d(a,b,3,2,1) for a,b in zip(dims,dims[1:]))
        self.enc_ref=nn.ModuleDict({str(i):SpatialRefAttention(dims[i],cfg.attn_heads[i]) for i in (1,2,3)})
        self.enc_temp=nn.ModuleDict({str(i):CircularTemporalAttention(dims[i],cfg.attn_heads[i],cfg.num_frames) for i in (1,2,3)})
        self.enc_dino=nn.ModuleDict({str(i):SemanticCrossAttention(dims[i],cfg.dino_dim,cfg.attn_heads[i]) for i in (2,3)})
        self.repa_projector=nn.Sequential(nn.Linear(c2,cfg.dino_dim),nn.SiLU(),nn.Linear(cfg.dino_dim,cfg.dino_dim),nn.SiLU(),nn.Linear(cfg.dino_dim,cfg.dino_dim))
        self.mid1=FiLMResBlock(c3,c3,cfg.cond_dim,cfg.dropout); self.mid2=FiLMResBlock(c3,c3,cfg.cond_dim,cfg.dropout)
        self.up=nn.ModuleList(nn.ConvTranspose2d(b,a,2,2) for a,b in zip(dims,dims[1:]))
        self.dec=nn.ModuleList(blocks(c,c*2) for c in dims[:3])
        self.dec_ref=nn.ModuleDict({str(i):SpatialRefAttention(dims[i],cfg.attn_heads[i]) for i in (1,2)})
        self.dec_temp=nn.ModuleDict({str(i):CircularTemporalAttention(dims[i],cfg.attn_heads[i],cfg.num_frames) for i in (1,2)})
        self.dec_dino=nn.ModuleDict({'2':SemanticCrossAttention(c2,cfg.dino_dim,cfg.attn_heads[2])})
        self.pre_shuffle=nn.Conv2d(c0,c0*2,3,padding=1); pix=c0//2
        self.pixel_head=FlowGuidedPixelHead(pix,cfg.max_flow_disp)
        self.aux_fuse=nn.Sequential(nn.Conv2d(c0+c1,c0,3,padding=1),GroupNorm32(math.gcd(32,c0),c0),nn.SiLU(),nn.Conv2d(c0,c0*2,3,padding=1),nn.PixelShuffle(2),nn.SiLU())
        self.part_head=nn.Conv2d(pix,cfg.num_parts,3,padding=1); self.joint_head=nn.Conv2d(pix,cfg.num_joints,3,padding=1); self.torso_head=nn.Conv2d(pix,4,3,padding=1)
    def _run_ckpt(self,fn,*args):
        return checkpoint(fn,*args,use_reentrant=False) if self.cfg.use_grad_checkpoint and self.training else fn(*args)
    def _frame_phase_features(self,num_frames,device,dtype):
        phi=torch.arange(num_frames,device=device,dtype=torch.float32)/num_frames
        return torch.stack([f(2*math.pi*k*phi) for k in (1,2,3,4) for f in (torch.sin,torch.cos)],-1).to(dtype)
    def _attn(self,x,ref,dino,i,decoder=False):
        key=str(i); t=self.cfg.num_frames
        rs,ts,ds=(self.dec_ref,self.dec_temp,self.dec_dino) if decoder else (self.enc_ref,self.enc_temp,self.enc_dino)
        if key in rs: x=self._run_ckpt(rs[key],x,ref,t)
        if key in ds: x=self._run_ckpt(ds[key],x,dino,t)
        if key in ts: x=self._run_ckpt(ts[key],x,t)
        return x
    def forward(self,x_t,t_flow,ref_rgba,action_id,dino_tokens,warp_mode='bilinear',return_repa=False):
        b,t,_,h,w=x_t.shape; bt=b*t
        ac=self.action_emb(action_id); tc=self.time_mlp(sinusoidal_embedding(t_flow*1000,self.cfg.cond_dim).to(ac.dtype))
        pc=self.phase_mlp(self._frame_phase_features(t,x_t.device,ac.dtype)); cond=((ac+tc)[:,None]+pc[None]).reshape(bt,-1)
        refs=self.ref_net(ref_rgba,ac)
        ref=ref_rgba[:,None].expand(b,t,4,h,w).reshape(bt,4,h,w)
        xy=make_coord_grid(bt,h,w,x_t.device,x_t.dtype)
        x=self.stem(F.pixel_unshuffle(torch.cat((x_t.reshape(bt,4,h,w),ref,xy),1),2)); skips=[]
        for i,blocks in enumerate(self.enc):
            for blk in blocks: x=self._run_ckpt(blk,x,cond)
            x=self._attn(x,refs[i],dino_tokens,i); skips.append(x)
            x=self.down[i](x)
        # Always compute REPA when requested, including zero-weight late epochs,
        # so every rank has the same parameter/gradient contract.
        repa=self.repa_projector(skips[2].flatten(2).transpose(1,2)) if return_repa else None
        x=self._run_ckpt(self.mid1,x,cond); x=self._attn(x,refs[3],dino_tokens,3); x=self._run_ckpt(self.mid2,x,cond)
        for i in (2,1,0):
            x=torch.cat((self.up[i](x),skips[i]),1)
            for blk in self.dec[i]: x=self._run_ckpt(blk,x,cond)
            x=self._attn(x,refs[i],dino_tokens,i,True)
        pix=F.pixel_shuffle(self.pre_shuffle(x),2)
        clean,flow,gate=self._run_ckpt(self.pixel_head,pix,ref,warp_mode)
        aux=self.aux_fuse(torch.cat((refs[0],F.interpolate(refs[1],size=refs[0].shape[-2:],mode='bilinear',align_corners=False)),1))
        out=dict(x0_pred=clean.reshape(b,t,4,h,w),flow=flow.reshape(b,t,2,h,w),gate=gate.reshape(b,t,1,h,w),part_logits=self.part_head(aux),joint_heatmaps=self.joint_head(aux).sigmoid(),torso_rgba=self.torso_head(aux).tanh())
        if repa is not None: out['repa_proj']=repa.reshape(b,t,repa.shape[1],self.cfg.dino_dim)
        return out
