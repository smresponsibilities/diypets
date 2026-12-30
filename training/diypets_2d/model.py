"""Lossless pixel-space, phase-conditioned sprite animation (NCHW, straight RGBA)."""
import math
import torch
from torch import nn
import torch.nn.functional as F

CLASSES = ('bg','torso','head','snout','ears','near_front_leg','far_front_leg','near_back_leg','far_back_leg','tail')
ACTIONS = ('idle','walk','run','hop','sit','pet_react')
SIZE = 128

def coordinates(rgba):
    axis = torch.linspace(-1, 1, SIZE, device=rgba.device, dtype=rgba.dtype)
    y, x = torch.meshgrid(axis, axis, indexing='ij')
    return torch.cat((rgba, torch.stack((x,y))[None].expand(rgba.shape[0],-1,-1,-1)), 1)

class Block(nn.Module):
    def __init__(self, c):
        super().__init__()
        self.dw = nn.Conv2d(c,c,7,padding=3,groups=c)
        self.norm = nn.LayerNorm(c)
        self.film = nn.Linear(128,2*c)
        self.up = nn.Linear(c,4*c)
        self.down = nn.Linear(4*c,c)
        self.scale = nn.Parameter(torch.full((c,),0.1))
    def forward(self,x,cond):
        z = self.norm(self.dw(x).permute(0,2,3,1))
        a,b = self.film(cond).chunk(2,-1)
        z = z*(1+a[:,None,None,:])+b[:,None,None,:]
        return x+(self.down(F.gelu(self.up(z)))*self.scale).permute(0,3,1,2)

class Attention(nn.Module):
    def __init__(self,c,heads=8):
        super().__init__()
        self.heads,self.d = heads,c//heads
        self.norm = nn.LayerNorm(c)
        self.qkv = nn.Linear(c,3*c)
        self.out = nn.Linear(c,c)
    def forward(self,x):
        b,c,h,w = x.shape
        z = x.flatten(2).transpose(1,2)
        q,k,v = self.qkv(self.norm(z)).reshape(b,h*w,3,self.heads,self.d).permute(2,0,3,1,4).unbind(0)
        p = (q @ k.transpose(-2,-1) * self.d**-0.5).softmax(-1)
        return x+self.out((p @ v).transpose(1,2).reshape(b,h*w,c)).transpose(1,2).reshape(b,c,h,w)

class DIYPets2DNet(nn.Module):
    def __init__(self):
        super().__init__()
        widths=(64,128,256,432)
        self.action=nn.Embedding(len(ACTIONS),64)
        self.condition=nn.Sequential(nn.Linear(68,128),nn.SiLU(),nn.Linear(128,128))
        self.stem=nn.Conv2d(24,widths[0],1)
        self.enc=nn.ModuleList(nn.ModuleList(Block(c) for _ in range(n)) for c,n in zip(widths,(2,2,4,4)))
        self.down=nn.ModuleList(nn.Conv2d(a,b,2,stride=2) for a,b in zip(widths,widths[1:]))
        self.attn=Attention(widths[2])
        self.up=nn.ModuleList(nn.Conv2d(b,a,1) for a,b in zip(widths[:-1],widths[1:]))
        self.fuse=nn.ModuleList(nn.Conv2d(2*a,a,1) for a in widths[:-1])
        self.dec=nn.ModuleList(nn.ModuleList(Block(c) for _ in range(2)) for c in widths[:-1])
        self.frame_head=nn.Conv2d(widths[0],7*4,1)
        self.parts_head=nn.Conv2d(widths[0],19*4,1)
        self.torso_head=nn.Conv2d(widths[0],4*4,1)
    def forward(self, sprite, action_id, phase):
        t=phase.reshape(-1).remainder(1.0)* (2*math.pi)
        cond=self.condition(torch.cat((self.action(action_id),torch.stack((t.sin(),t.cos(),(2*t).sin(),(2*t).cos()),-1)), -1))
        x=self.stem(F.pixel_unshuffle(sprite,2)); skips=[]
        for i,blocks in enumerate(self.enc):
            for block in blocks: x=block(x,cond)
            if i==2: x=self.attn(x)
            if i<3:
                skips.append(x); x=self.down[i](x)
        for i in (2,1,0):
            x=F.interpolate(self.up[i](x),scale_factor=2,mode='nearest')
            x=self.fuse[i](torch.cat((x,skips[i]),1))
            for block in self.dec[i]: x=block(x,cond)
        raw=F.pixel_shuffle(self.frame_head(x),2)
        grid=sprite[:,4:6].permute(0,2,3,1)+raw[:,:2].tanh().permute(0,2,3,1)*0.5
        src=sprite[:,:4]; premul=torch.cat((src[:,:3]*src[:,3:4],src[:,3:4]),1)
        warp=F.grid_sample(premul.float(),grid.float(),align_corners=True,padding_mode='zeros')
        direct=raw[:,2:6].sigmoid(); direct=torch.cat((direct[:,:3]*direct[:,3:4],direct[:,3:4]),1)
        gate=raw[:,6:7].sigmoid(); blend=warp*(1-gate)+direct*gate
        alpha=blend[:,3:4]; frame=torch.cat((blend[:,:3]/alpha.clamp_min(1e-5),alpha),1)
        parts=F.pixel_shuffle(self.parts_head(x),2)
        torso=F.pixel_shuffle(self.torso_head(x),2).sigmoid()
        return frame,parts[:,:10],parts[:,10:].sigmoid(),torso
