"""JiT-style x prediction / velocity loss and circular Heun sampler."""
from __future__ import annotations
import torch
from torch import nn
import torch.nn.functional as F
from training_utils import ms_ssim_loss,gradient_magnitude

def sample_logit_normal_t(batch_size,device,mean=0.,std=1.,t_min=.05,t_max=.995):
    return (torch.randn(batch_size,device=device)*std+mean).sigmoid().clamp(t_min,t_max)

def premul(x):
    x=(x.float()+1)*.5
    return torch.cat((x[:,:3]*x[:,3:4],x[:,3:4]),1)

def sobel_edge_loss(pred,target):
    k=pred.new_tensor([[-1.,0,1],[-2,0,2],[-1,0,1]]).float()
    kernel=torch.stack((k,k.T))[:,None]
    def grad(img):
        img=premul(img); lum=.299*img[:,0:1]+.587*img[:,1:2]+.114*img[:,2:3]
        a=F.conv2d(lum,kernel,padding=1); b=F.conv2d(img[:,3:4],kernel,padding=1)
        return (a.square().sum(1)+1e-6).sqrt()+(b.square().sum(1)+1e-6).sqrt()
    return F.l1_loss(grad(pred),grad(target))

def alpha_dice_bce_loss(pred_alpha_m11,target_alpha_m11):
    p=((pred_alpha_m11.float()+1)*.5).clamp(1e-5,1-1e-5); y=((target_alpha_m11.float()+1)*.5).clamp(0,1)
    return F.binary_cross_entropy(p,y)+1-((2*(p*y).sum((1,2,3))+1e-5)/((p+y).sum((1,2,3))+1e-5)).mean()

def repa_cosine_loss(student_tokens,teacher_tokens):
    return (1-(F.normalize(student_tokens.float(),dim=-1)*F.normalize(teacher_tokens.float(),dim=-1)).sum(-1)).mean()

class JiTFlowMatchingLoss(nn.Module):
    def __init__(self,w_vflow=1.,w_x0_rgb=1.2,w_alpha=1.,w_sobel=.6,w_temporal=.4,w_repa=.5,w_part=.3,w_joint=.25,w_torso=.35,cfg_drop_prob=.1):
        super().__init__()
        self.weights=(w_vflow,w_x0_rgb,w_alpha,w_sobel,w_temporal,w_part,w_joint,w_torso)
        self.w_repa=w_repa; self.cfg_drop_prob=cfg_drop_prob
    def compute_repa_weight(self,epoch,total_epochs):
        p=epoch/max(total_epochs,1)
        return self.w_repa*max(0.,min(1.,(.80-p)/.15))
    def forward(self,model,dino_bridge,ref_rgba,target_seq,action_id,part_mask,joint_heatmaps,torso_rgba,supervision=None,epoch=0,total_epochs=80):
        b,t,_,h,w=target_seq.shape; device=target_seq.device
        time=sample_logit_normal_t(b,device); tv=time[:,None,None,None,None]; eps=torch.randn_like(target_seq)
        xt=(1-tv)*target_seq+tv*eps; vtrue=eps-target_seq
        m=getattr(model,'module',model)
        drop=(torch.rand(b,device=device)<self.cfg_drop_prob) if self.training else torch.zeros(b,device=device,dtype=torch.bool)
        act=torch.where(drop,torch.full_like(action_id,m.cfg.num_actions),action_id)
        rw=self.compute_repa_weight(epoch,total_epochs)
        with torch.no_grad():
            ref=dino_bridge(ref_rgba)
            dino=torch.where(drop[:,None,None],torch.zeros_like(ref),ref)
            teacher=dino_bridge(target_seq.flatten(0,1)).reshape(b,t,256,-1) if rw>0 else None
        # Always retain the projector graph after REPA annealing, even at epoch 64+.
        out=model(xt,time,ref_rgba,act,dino,return_repa=True)
        if not all(bool(torch.isfinite(v).all()) for v in out.values()):
            # Avoid BCE's invalid-input exception before ranks can agree to skip.
            return dict(loss=xt.new_tensor(float('nan')))
        # BCE, loss reductions, and gradient arithmetic must run in FP32 outside AMP.
        with torch.autocast(device_type=device.type,enabled=False):
            pred=out['x0_pred'].float(); tgt=target_seq.float()
            pf=pred.flatten(0,1); tf=tgt.flatten(0,1); pp=premul(pf); tp=premul(tf)
            loss_v=F.mse_loss((xt.float()-pred)/tv.float(),vtrue.float())
            rgb=((1-tv).clamp_min(.15)*(pred[:,:,:3]-tgt[:,:,:3]).abs()*((tgt[:,:,3:4]+1)*.5)).mean()
            alpha=alpha_dice_bce_loss(pf[:,3:4],tf[:,3:4]); edge=sobel_edge_loss(pf,tf)
            p=pp.reshape(b,t,4,h,w); y=tp.reshape_as(p)
            temporal=F.l1_loss(p.roll(-1,1)-p,y.roll(-1,1)-y)
            repa=repa_cosine_loss(out['repa_proj'],teacher) if teacher is not None else out['repa_proj'].float().sum()*0
            flags=torch.ones((b,3),device=device) if supervision is None else supervision.float()
            # Mean over the full microbatch, not only labelled samples: preserves
            # exact weighting under gradient accumulation and cross-rank reduction.
            # Multiplication by zero retains graph links for all-unlabelled batches.
            per_part=F.cross_entropy(out['part_logits'].float(),part_mask.long(),reduction='none').mean((1,2))*flags[:,0]
            per_joint=(out['joint_heatmaps'].float()-joint_heatmaps.float()).square().mean((1,2,3))*flags[:,1]
            per_torso=(premul(out['torso_rgba'])-premul(torso_rgba)).abs().mean((1,2,3))*flags[:,2]
            part=per_part.mean(); joint=per_joint.mean(); torso=per_torso.mean()
            terms=(loss_v,rgb,alpha,edge,temporal,part,joint,torso)
            total=sum(w*x for w,x in zip(self.weights,terms))+rw*repa+.2*ms_ssim_loss(pp,tp)+.2*F.l1_loss(gradient_magnitude(pp),gradient_magnitude(tp))
        return dict(loss=total,loss_vflow=loss_v.detach(),loss_x0_rgb=rgb.detach(),loss_alpha=alpha.detach(),loss_sobel=edge.detach(),loss_temporal=temporal.detach(),loss_repa=repa.detach(),loss_part=part.detach(),loss_joint=joint.detach(),loss_torso=torso.detach(),aux_per_sample=torch.stack((per_part,per_joint,per_torso),1).detach())

@torch.no_grad()
def sample_animation_heun(model,dino_bridge,ref_rgba,action_id,num_steps=12,cfg_scale=2.5,seed=42):
    if num_steps<2: raise ValueError('at least two Heun steps required')
    m=getattr(model,'module',model); m.eval(); b,_,h,w=ref_rgba.shape; device=ref_rgba.device
    gen=torch.Generator(device=device)
    if seed is not None: gen.manual_seed(seed)
    else: gen.seed()
    x=torch.randn((b,m.cfg.num_frames,4,h,w),device=device,generator=gen)
    ctx=dino_bridge(ref_rgba); null=torch.full_like(action_id,m.cfg.num_actions)
    ts=torch.linspace(1.,.05,num_steps+1,device=device)
    def velocity(z,t):
        times=torch.full((b,),t,device=device)
        c=m(z,times,ref_rgba,action_id,ctx)
        clean=c['x0_pred'].float()
        if cfg_scale!=1.:
            u=m(z,times,ref_rgba,null,torch.zeros_like(ctx))['x0_pred'].float()
            clean=u+cfg_scale*(clean-u)
        return (z-clean)/t,c,clean
    for i in range(num_steps):
        t=float(ts[i]); nxt=float(ts[i+1]); dt=nxt-t
        v,_,_=velocity(x,t); v2,_,_=velocity(x+dt*v,nxt)
        x=x+.5*dt*(v+v2)
    # Evaluate at the trained minimum time and use the GUIDED clean prediction.
    _,last,clean=velocity(x,.05)
    return dict(frames_rgba_01=(clean.clamp(-1,1)+1)*.5,part_logits=last['part_logits'],joint_heatmaps=last['joint_heatmaps'],torso_rgba_01=(last['torso_rgba'].float().clamp(-1,1)+1)*.5)
