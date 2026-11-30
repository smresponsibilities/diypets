"""DDP training, identity-disjoint validation, resumable epoch checkpoints."""
import argparse, hashlib, io, json, os, random, tarfile
from pathlib import Path
import numpy as np
from PIL import Image
import torch
from torch import nn
import torch.distributed as dist
import torch.nn.functional as F
from torch.utils.data import Dataset,DataLoader,DistributedSampler
from model import DIYPets2DNet,coordinates

def rgba(a): return torch.from_numpy(np.array(a,dtype=np.uint8,copy=True)).permute(2,0,1).float()/255

def heatmaps(j):
    a=(torch.arange(128)+.5)/128; y,x=torch.meshgrid(a,a,indexing='ij'); j=torch.as_tensor(j).float()
    valid=((j>=0)&(j<=1)).all(dim=1)[:,None,None]
    return torch.exp(-((x-j[:,0,None,None])**2+(y-j[:,1,None,None])**2)/(2*(2/128)**2))*valid

class Sprites(Dataset):
    def __init__(self,root,validation=False):
        self.items=[]; self.offsets={}; self.root=Path(root); self.validation=validation
        manifest=json.loads((self.root/'LICENSE_MANIFEST.json').read_text()); allowed={a['uid'] for a in manifest['assets'] if a['license']=='CC0-1.0'}
        if len(allowed)!=len(manifest['assets']): raise ValueError('non-CC0 or duplicate asset in manifest')
        for path in sorted(self.root.glob('shard-*.tar')):
            with tarfile.open(path) as t:
                for m in t:
                    if m.isfile(): self.offsets[(path,m.name)]=(m.offset_data,m.size)
                    if m.name.endswith('/meta.json'):
                        meta=json.load(t.extractfile(m)); uid=meta['uid']
                        if uid not in allowed: raise ValueError('unverified asset')
                        val=int(hashlib.sha256(uid.encode()).hexdigest()[:8],16)%10==0
                        if val==validation: self.items.append((path,m.name.rsplit('/',1)[0],meta))
        if not self.items: raise ValueError('empty split')
    def __len__(self): return len(self.items)
    def __getitem__(self,i):
        path,key,m=self.items[i]
        with path.open('rb') as t:
            def read(name):
                offset,size=self.offsets[(path,key+'/'+name)]; t.seek(offset); return t.read(size)
            def img(name): return Image.open(io.BytesIO(read(name)))
            rest=rgba(img('frame_0.png')); strip=rgba(img('frames_0_to_7.png')); parts=torch.from_numpy(np.array(img('part_mask_0.png'),copy=True)).long(); torso=rgba(img('torso_inpaint_0.png')); joints=heatmaps(json.loads(read('joints_0.json')))
        k=i%8 if self.validation else random.randrange(8); l=(k+1)%8
        return rest,torch.tensor(m['action']),torch.tensor([k/8,l/8]),torch.stack((strip[:,:,128*k:128*(k+1)],strip[:,:,128*l:128*(l+1)])),parts,joints,torso

def premul(x): return torch.cat((x[:,:3]*x[:,3:4],x[:,3:4]),1)
def sobel(x):
    k=x.new_tensor([[-1,0,1],[-2,0,2],[-1,0,1]])/4; c=x.shape[1]
    return torch.cat((F.conv2d(x,k[None,None].repeat(c,1,1,1),padding=1,groups=c),F.conv2d(x,k.T[None,None].repeat(c,1,1,1),padding=1,groups=c)),1)

def loss_fn(outputs,target,parts,joints,torso):
    frame,logits,heat,body=(x.float() for x in outputs); target=target.flatten(0,1).float(); a=frame[:,3:4]; b=target[:,3:4]
    rgb=F.l1_loss(frame[:,:3]*b,target[:,:3]*b); alpha=F.binary_cross_entropy(a.clamp(1e-6,1-1e-6),b)+(1-(2*(a*b).sum((1,2,3))+1)/((a+b).sum((1,2,3))+1)).mean()
    edge=F.l1_loss(sobel(premul(frame)),sobel(premul(target)))
    f=premul(frame).reshape(-1,2,4,128,128); t=premul(target).reshape_as(f)
    temporal=F.l1_loss(f[:,1]-f[:,0],t[:,1]-t[:,0]); ce=F.cross_entropy(logits,parts.repeat_interleave(2,0)); joint=F.mse_loss(heat,joints.repeat_interleave(2,0)); bodyloss=F.l1_loss(premul(body),premul(torso.repeat_interleave(2,0)))
    return rgb+alpha+.5*edge+.4*temporal+.3*ce+.2*joint+.3*bodyloss

def forward(model,batch,device):
    rest,act,phase,target,parts,joints,torso=(v.to(device) for v in batch)
    out=model(coordinates(rest.repeat_interleave(2,0)),act.repeat_interleave(2),phase.flatten())
    # BCE and geometry losses must run outside AMP.
    with torch.autocast(device_type=device.type,enabled=False):
        loss=loss_fn(out,target,parts,joints,torso)
    return loss,out[0]

def smoke():
    torch.set_num_threads(2); torch.manual_seed(7); m=DIYPets2DNet(); opt=torch.optim.AdamW(m.parameters(),lr=1e-4)
    r=torch.zeros(1,4,128,128); r[:,:,32:100,30:98]=.8; r[:,3,32:100,30:98]=1; parts=(r[:,3]>0).long(); j=torch.zeros(1,9,128,128); target=r[:,None].repeat(1,2,1,1,1)
    for i in range(5):
        opt.zero_grad(set_to_none=True); loss,_=forward(m,(r,torch.tensor([i%3]),torch.tensor([[i/8,(i+1)/8]]),target,parts,j,r),torch.device('cpu')); assert torch.isfinite(loss); loss.backward(); assert all(p.grad is None or torch.isfinite(p.grad).all() for p in m.parameters()); opt.step(); print(f'smoke {i+1}/5 loss={loss.item():.6f}',flush=True)
    print('params',sum(p.numel() for p in m.parameters()),flush=True)

def invariants(frames):
    from scipy.ndimage import label,binary_fill_holes
    masks=frames[:,3].detach().cpu().numpy()>=.5; islands=[]; cracks=[]; bottoms=[]
    for m in masks:
        labels,n=label(m); counts=np.bincount(labels.ravel())[1:]; islands.append(int((counts>=2).sum())); cracks.append(int((binary_fill_holes(m)&~m).sum())); ys=np.where(m)[0]; bottoms.append(int(ys.max()) if len(ys) else -1)
    return np.array([np.mean(np.array(islands)>1),np.mean(cracks),np.std(bottoms),np.mean(np.array(bottoms)<0),np.mean(islands)])

def sprite_frame(path):
    im=Image.open(path).convert('RGBA'); w,h=im.size
    if w==9*h: im=im.crop((0,0,h,h))
    bounds=im.getchannel('A').getbbox()
    if not bounds: raise ValueError('empty audit sprite')
    im=im.crop(bounds); scale=min(72/im.height,120/im.width)
    im=im.resize((max(1,round(im.width*scale)),max(1,round(im.height*scale))),Image.Resampling.NEAREST)
    canvas=Image.new('RGBA',(128,128)); canvas.paste(im,((128-im.width)//2,112-im.height)); return rgba(canvas)

@torch.no_grad()
def audit(model,root,out,epoch,device):
    sheet=Image.new('RGBA',(8*128,6*128),(35,35,35,255)); model.eval()
    for i,name in enumerate(('polar_bear','highland_cow')):
        r=sprite_frame(Path(root)/(name+'.png')).to(device)
        for act in range(3):
            frames=model(coordinates(r[None].expand(8,-1,-1,-1)),torch.full((8,),act,device=device,dtype=torch.long),torch.arange(8,device=device)/8)[0]
            for k,f in enumerate(frames):
                im=Image.fromarray((f.clamp(0,1).permute(1,2,0).cpu().numpy()*255).astype(np.uint8)); sheet.alpha_composite(im,(k*128,(i*3+act)*128))
    sheet.save(Path(out)/f'val_epoch_{epoch}.png')

def train(a):
    world=int(os.environ.get('WORLD_SIZE','1')); rank=int(os.environ.get('RANK','0')); local=int(os.environ.get('LOCAL_RANK','0')); cuda=torch.cuda.is_available(); device=torch.device('cuda',local) if cuda else torch.device('cpu')
    if cuda: torch.cuda.set_device(local)
    if world>1: dist.init_process_group('nccl' if cuda else 'gloo')
    torch.manual_seed(a.seed+rank); random.seed(a.seed+rank); np.random.seed(a.seed+rank)
    m=DIYPets2DNet().to(device); opt=torch.optim.AdamW(m.parameters(),lr=a.lr); scaler=torch.amp.GradScaler('cuda',enabled=cuda); start=0
    if a.resume:
        ck=torch.load(a.resume,map_location=device,weights_only=True); m.load_state_dict(ck['model']); opt.load_state_dict(ck['optimizer']); scaler.load_state_dict(ck['scaler']); start=ck['epoch']
    raw=m; m=nn.parallel.DistributedDataParallel(m,device_ids=[local] if cuda else None) if world>1 else m
    ds=Sprites(a.dataset); val=Sprites(a.dataset,True); sampler=DistributedSampler(ds,shuffle=True,seed=a.seed) if world>1 else None; dl=DataLoader(ds,batch_size=a.batch,sampler=sampler,shuffle=sampler is None,num_workers=a.workers,pin_memory=cuda); vl=DataLoader(val,batch_size=a.batch,num_workers=0)
    out=Path(a.output); out.mkdir(parents=True,exist_ok=True)
    for epoch in range(start,a.epochs):
        m.train(); totals=torch.zeros(2,device=device)
        if sampler: sampler.set_epoch(epoch)
        for batch in dl:
            opt.zero_grad(set_to_none=True)
            with torch.autocast(device_type=device.type,dtype=torch.float16,enabled=cuda): loss,_=forward(m,batch,device)
            if not torch.isfinite(loss): raise RuntimeError('nonfinite loss')
            scaler.scale(loss).backward(); scaler.unscale_(opt); torch.nn.utils.clip_grad_norm_(m.parameters(),1); scaler.step(opt); scaler.update(); totals+=torch.stack((loss.detach(),loss.new_tensor(1)))
        if world>1: dist.all_reduce(totals)
        if rank==0:
            raw.eval(); metrics=[]; losses=[]
            with torch.no_grad():
                for i,batch in enumerate(vl):
                    loss,f=forward(raw,batch,device); losses.append(loss.item())
                    # Audit complete 8-phase cycles, not just adjacent training pairs.
                    if i<min(8,a.val_batches):
                        rests,acts=batch[0].to(device),batch[1].to(device)
                        for rest,act in zip(rests,acts):
                            cycle=[]
                            for phases in torch.arange(8,device=device).float().div(8).split(4):
                                cycle.append(raw(coordinates(rest[None].expand(len(phases),-1,-1,-1)),act.expand(len(phases)),phases)[0])
                            metrics.append(invariants(torch.cat(cycle)))
                    if i+1>=a.val_batches: break
            mean=np.mean(metrics,axis=0); report=dict(epoch=epoch+1,train_loss=(totals[0]/totals[1]).item(),val_loss=float(np.mean(losses)),multi_island_rate=float(mean[0]),crack_pixels=float(mean[1]),baseline_jitter_px=float(mean[2]),empty_rate=float(mean[3]),mean_opaque_island_count=float(mean[4])); print(json.dumps(report),flush=True)
            with (out/'metrics.jsonl').open('a') as f: f.write(json.dumps(report)+'\n')
            tmp=out/'ckpt_latest.tmp'; torch.save(dict(epoch=epoch+1,model=raw.state_dict(),optimizer=opt.state_dict(),scaler=scaler.state_dict()),tmp); os.replace(tmp,out/'ckpt_latest.pt')
            if (epoch+1)%5==0: audit(raw,a.sprites,out,epoch+1,device)
        if world>1: dist.barrier()
    if world>1: dist.destroy_process_group()

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--smoke-test',action='store_true'); p.add_argument('--dataset',default='dataset'); p.add_argument('--output',default='/kaggle/working'); p.add_argument('--sprites',default='docs/sprites'); p.add_argument('--resume'); p.add_argument('--epochs',type=int,default=20); p.add_argument('--batch',type=int,default=4); p.add_argument('--workers',type=int,default=2); p.add_argument('--val-batches',type=int,default=32); p.add_argument('--lr',type=float,default=2e-4); p.add_argument('--seed',type=int,default=1729); a=p.parse_args(); smoke() if a.smoke_test else train(a)
