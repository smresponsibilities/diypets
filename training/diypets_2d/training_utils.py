"""Synchronized nearest-neighbor sprite augmentations and crispness losses."""
import random
import torch
import torch.nn.functional as F

def augment(rest,targets,parts,joints,torso,rng=random):
    # One spatial and palette transform for the entire cycle and all supervision.
    frames=torch.cat((rest[None],targets,torso[None]),0)
    if rng.random()<.5:
        frames=frames.flip(-1); parts=parts.flip(-1)
        lut=torch.tensor([0,1,2,3,4,6,5,8,7,9],device=parts.device)
        parts=lut[parts]; joints=joints[[0,1,2,3,5,4,7,6,8]].flip(-1)
    if rng.random()<.8:
        # Hue rotation by cyclic RGB channel permutation plus saturation/value jitter.
        order=rng.choice(((0,1,2),(1,2,0),(2,0,1)))
        rgb=frames[:,:3][:,list(order)]; grey=rgb.mean(1,keepdim=True)
        rgb=(grey+(rgb-grey)*rng.uniform(.85,1.15))*rng.uniform(.85,1.15)
        frames=torch.cat((rgb.clamp(0,1)* (frames[:,3:4]>0),frames[:,3:4]),1)
    if rng.random()<.7:
        scale=rng.uniform(.94,1.06); tx=rng.uniform(-.06,.06); ty=rng.uniform(-.06,.06)
        theta=frames.new_tensor([[1/scale,0,tx],[0,1/scale,ty]])[None]
        grid=F.affine_grid(theta,(1,1,128,128),align_corners=False)
        frames=F.grid_sample(frames,grid.expand(len(frames),-1,-1,-1),mode='nearest',align_corners=False)
        parts=F.grid_sample(parts[None,None].float(),grid,mode='nearest',align_corners=False)[0,0].long()
        joints=F.grid_sample(joints[None],grid,mode='bilinear',align_corners=False)[0]
    if rng.random()<.5:
        opaque=frames[:,3:4]>.5
        # Exactly one inner pixel of the four-neighbor silhouette.
        p=F.pad(opaque,(1,1,1,1),value=False)
        inner=p[:,:,0:128,1:129]&p[:,:,2:130,1:129]&p[:,:,1:129,0:128]&p[:,:,1:129,2:130]
        frames[:,:3]=torch.where((opaque&~inner).expand(-1,3,-1,-1),frames[:,:3]*.65,frames[:,:3])
    return frames[0],frames[1:-1],parts,joints,frames[-1]

def ms_ssim_loss(x,y):
    """Three-scale local SSIM, stable for transparent and flat regions."""
    scores=[]
    for i in range(3):
        mx=F.avg_pool2d(x,3,1,1); my=F.avg_pool2d(y,3,1,1)
        vx=(F.avg_pool2d(x*x,3,1,1)-mx*mx).clamp_min(0)
        vy=(F.avg_pool2d(y*y,3,1,1)-my*my).clamp_min(0)
        cov=F.avg_pool2d(x*y,3,1,1)-mx*my
        s=((2*mx*my+.01**2)*(2*cov+.03**2))/((mx*mx+my*my+.01**2)*(vx+vy+.03**2))
        scores.append(s.mean().clamp(0,1))
        if i<2: x=F.avg_pool2d(x,2); y=F.avg_pool2d(y,2)
    return 1-torch.stack(scores).mean()

def gradient_magnitude(x):
    dx=F.pad(x[:,:,:,1:]-x[:,:,:,:-1],(0,1,0,0))
    dy=F.pad(x[:,:,1:,:]-x[:,:,:-1,:],(0,0,0,1))
    return (dx.square()+dy.square()+1e-8).sqrt()

@torch.no_grad()
def update_ema(ema,model,decay=.999):
    for e,p in zip(ema.parameters(),model.parameters()): e.lerp_(p.detach(),1-decay)
    for e,p in zip(ema.buffers(),model.buffers()): e.copy_(p)
