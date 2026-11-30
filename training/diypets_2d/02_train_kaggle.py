"""DDP training, identity-disjoint validation, resumable epoch checkpoints."""
import argparse, hashlib, io, json, os, random, tarfile, math, time, copy
from pathlib import Path
import numpy as np
from PIL import Image
import torch
from torch import nn
import torch.distributed as dist
import torch.nn.functional as F
from torch.utils.data import Dataset,DataLoader,DistributedSampler
from model import ACTIONS
from model_pro import DIYPets2DPro,DIYPets2DProConfig,DINOv2SemanticBridge
from flow_matching import JiTFlowMatchingLoss,sample_animation_heun
from dataclasses import asdict
from datetime import timedelta
from training_utils import augment,ms_ssim_loss,gradient_magnitude,update_ema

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
        frames=torch.stack([strip[:,:,128*k:128*(k+1)] for k in range(8)])
        if not self.validation: rest,frames,parts,joints,torso=augment(rest,frames,parts,joints,torso)
        return rest*2-1,frames*2-1,torch.tensor(m['action']),parts,joints,torso*2-1

def forward(model,batch,device,bridge,criterion,epoch,total_epochs):
    return criterion(model,bridge,*(v.to(device,non_blocking=True) for v in batch),epoch=epoch,total_epochs=total_epochs)['loss']

def smoke():
    torch.set_num_threads(2); torch.manual_seed(7); cfg=DIYPets2DProConfig.tiny_ci()
    m=DIYPets2DPro(cfg); bridge=DINOv2SemanticBridge(cfg.dino_dim,False)
    opt=torch.optim.AdamW(m.parameters(),lr=1e-4); criterion=JiTFlowMatchingLoss()
    r=torch.full((1,4,128,128),-1.); r[:,:,32:100,30:98]=.8; r[:,3,32:100,30:98]=1
    parts=(r[:,3]>0).long(); joints=torch.zeros(1,9,128,128)
    target=torch.stack([r.roll(i%3,3) for i in range(8)],1)
    for i in range(5):
        opt.zero_grad(set_to_none=True); m.train()
        loss=forward(m,(r,target,torch.tensor([i%len(ACTIONS)]),parts,joints,r),torch.device('cpu'),bridge,criterion,0,80)
        assert torch.isfinite(loss); loss.backward()
        assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in m.parameters())
        assert all(p.grad is None for p in bridge.parameters())
        opt.step(); print(f'pro smoke {i+1}/5 loss={loss.item():.6f}',flush=True)
    result=sample_animation_heun(m,bridge,r,torch.tensor([1]),num_steps=4,cfg_scale=2.5)
    frames=result['frames_rgba_01']; assert frames.shape==(1,8,4,128,128) and torch.isfinite(frames).all() and frames.min()>=0 and frames.max()<=1
    print('4-step Heun CFG shape/range PASS',flush=True)
    with torch.device('meta'):
        full=DIYPets2DPro(DIYPets2DProConfig()).eval()
        params=sum(p.numel() for p in full.parameters()); assert params>80_000_000
        o=full(torch.empty(1,8,4,128,128),torch.empty(1),torch.empty(1,4,128,128),torch.zeros(1,dtype=torch.long),torch.empty(1,256,768),return_repa=True)
        assert o['x0_pred'].shape==(1,8,4,128,128) and o['repa_proj'].shape==(1,8,256,768)
    print('full_trainable_params',params,'tiny_trainable_params',sum(p.numel() for p in m.parameters()),'meta dry run PASS',flush=True)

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

def train(a):
    world=int(os.environ.get('WORLD_SIZE','1')); rank=int(os.environ.get('RANK','0')); local=int(os.environ.get('LOCAL_RANK','0')); cuda=torch.cuda.is_available(); device=torch.device('cuda',local) if cuda else torch.device('cpu')
    if cuda: torch.cuda.set_device(local)
    if world>1: dist.init_process_group('nccl' if cuda else 'gloo',timeout=timedelta(hours=2))
    torch.manual_seed(a.seed); random.seed(a.seed+rank); np.random.seed(a.seed+rank)
    cfg=DIYPets2DProConfig(); raw=DIYPets2DPro(cfg).to(device); ema=copy.deepcopy(raw).eval().requires_grad_(False) if rank==0 else None
    if world>1 and rank!=0: dist.barrier()
    bridge=DINOv2SemanticBridge(cfg.dino_dim,True).to(device).eval()
    if world>1 and rank==0: dist.barrier()
    criterion=JiTFlowMatchingLoss().to(device)
    # Fixed validation objective: annealing REPA must not make best-EMA comparisons artificially easier.
    val_criterion=JiTFlowMatchingLoss(w_repa=0.,cfg_drop_prob=0.).to(device).eval()
    print('rank',rank,'student parameters',sum(p.numel() for p in raw.parameters()),'frozen teacher parameters',sum(p.numel() for p in bridge.parameters()),flush=True)
    opt=torch.optim.AdamW(raw.parameters(),lr=a.lr,betas=(.9,.95),weight_decay=.01); scaler=torch.amp.GradScaler('cuda',enabled=cuda); start=0; offset=0; best=float('inf')
    resume=a.resume or ('/kaggle/input/diypets-2d-train/ckpt_latest.pt' if Path('/kaggle/input/diypets-2d-train/ckpt_latest.pt').is_file() else None)
    if resume:
        ck=torch.load(resume,map_location='cpu',weights_only=True)
        if ck.get('schema_version')!=3: raise ValueError('checkpoint is not a Pro schema-3 checkpoint')
        best=ck.get('best_val',float('inf'))
        raw.load_state_dict(ck['model']); opt.load_state_dict(ck['optimizer']); scaler.load_state_dict(ck['scaler']); start=ck['epoch']; offset=ck.get('batch_offset',0)
        if ema is not None: ema.load_state_dict(ck.get('ema',ck['model']))
        print('Resume:',resume,'epoch',start,'batch',offset,flush=True)
    # Manual DDP gradient reduction after local accumulation avoids deadlock
    # if one rank hits OOM before the other rank enters a gradient collective.
    ds=Sprites(a.dataset); val=Sprites(a.dataset,True); sampler=DistributedSampler(ds,num_replicas=world,rank=rank,shuffle=True,seed=a.seed)
    out=Path(a.output); out.mkdir(parents=True,exist_ok=True)
    deadline=float(os.environ.get('DIYPETS_DEADLINE',time.time()+a.hours*3600))
    effective=min(a.batch,int(ck.get('effective_batch',a.batch))) if resume else a.batch; micro=min(a.microbatch,effective)
    if resume: del ck
    def any_rank(flag):
        t=torch.tensor(int(flag),device=device)
        if world>1: dist.all_reduce(t,op=dist.ReduceOp.MAX)
        return bool(t.item())
    def save(epoch,batch_offset=0,name='ckpt_latest.pt'):
        if rank!=0: return
        tmp=out/(name+'.tmp')
        torch.save(dict(epoch=epoch,batch_offset=batch_offset,model=raw.state_dict(),ema=ema.state_dict(),optimizer=opt.state_dict(),scaler=scaler.state_dict(),effective_batch=effective,actions=list(ACTIONS),schema_version=3,config=asdict(cfg),best_val=best),tmp); os.replace(tmp,out/name)
    stopped=False
    for epoch in range(start,a.epochs):
        raw.train(); totals=torch.zeros(2,device=device); sampler.set_epoch(epoch)
        warm=max(1,math.ceil(a.epochs*.05)); lr=a.lr*((epoch+1)/warm if epoch<warm else .5*(1+math.cos(math.pi*(epoch-warm)/max(1,a.epochs-warm))))
        criterion.train()
        for g in opt.param_groups: g['lr']=lr
        # Keep the physical loader batch fixed so resume offsets remain stable.
        dl=DataLoader(ds,batch_size=a.batch,sampler=sampler,num_workers=a.workers,pin_memory=cuda,drop_last=False,generator=torch.Generator().manual_seed(a.seed+epoch*world+rank))
        for bi,batch in enumerate(dl):
            if epoch==start and bi<offset: continue
            if any_rank(time.time()>=deadline):
                save(epoch,bi); stopped=True; break
            begin=0
            while begin<len(batch[0]):
                opt.zero_grad(set_to_none=True); failed=False; local_loss=0.
                n=min(effective,len(batch[0])-begin)
                try:
                    # Effective batch 16 sequences/GPU, memory-bounded microbatches.
                    for lo in range(begin,begin+n,micro):
                        sub=tuple(v[lo:min(lo+micro,begin+n)] for v in batch)
                        with torch.autocast(device_type=device.type,dtype=torch.float16,enabled=cuda): loss=forward(raw,sub,device,bridge,criterion,epoch,a.epochs)
                        if not torch.isfinite(loss): raise FloatingPointError('nonfinite loss')
                        weight=len(sub[0])/n; scaler.scale(loss*weight).backward(); local_loss+=float(loss.detach())*weight
                except torch.cuda.OutOfMemoryError:
                    failed=True
                if any_rank(failed):
                    opt.zero_grad(set_to_none=True)
                    if cuda: torch.cuda.empty_cache()
                    if micro>1: micro=max(1,micro//2)
                    elif effective>8: effective=8
                    else: raise RuntimeError('OOM at minimum microbatch')
                    print('Coordinated OOM backoff:',effective,micro,flush=True); continue
                # All ranks successfully completed backward. Synchronize gradients.
                if world>1:
                    # Bounded collectives avoid an extra full-size gradient allocation.
                    for p in raw.parameters():
                        if p.grad is None: raise RuntimeError('missing gradient')
                        dist.all_reduce(p.grad); p.grad.div_(world)
                scaler.unscale_(opt); torch.nn.utils.clip_grad_norm_(raw.parameters(),1)
                old_scale=scaler.get_scale(); scaler.step(opt); scaler.update()
                if ema is not None and scaler.get_scale()>=old_scale: update_ema(ema,raw)
                totals+=torch.tensor([local_loss,1],device=device)
                begin+=n
            if bi%25==0 and rank==0: print('epoch',epoch+1,'batch',bi,'loss',local_loss,'lr',lr,flush=True)
        if stopped:
            print('Graceful time guard reached; checkpoint saved',flush=True); break
        if world>1: dist.all_reduce(totals)
        if rank==0:
            save(epoch+1)
            ema.eval(); losses=[]
            vl=DataLoader(val,batch_size=1,num_workers=0,pin_memory=cuda)
            with torch.no_grad(),torch.random.fork_rng(devices=[local] if cuda else []):
                torch.manual_seed(4242)
                for i,batch in enumerate(vl):
                    if time.time()>=deadline: break
                    with torch.autocast(device_type=device.type,dtype=torch.float16,enabled=cuda):
                        loss=forward(ema,batch,device,bridge,val_criterion,epoch,a.epochs)
                    losses.append(float(loss))
                    if i+1>=a.val_batches: break
            if losses:
                score=float(np.mean(losses)); report=dict(epoch=epoch+1,train_loss=(totals[0]/totals[1].clamp_min(1)).item(),val_loss=score,lr=lr,effective_batch_per_gpu=effective,microbatch=micro,peak_vram_bytes=torch.cuda.max_memory_allocated(device) if cuda else 0); print(json.dumps(report),flush=True)
                with (out/'metrics.jsonl').open('a') as f: f.write(json.dumps(report)+'\n')
                if len(losses)==min(a.val_batches,len(vl)) and score<best:
                    best=score; save(epoch+1,name='ckpt_best_ema.pt')
                save(epoch+1)
            if (epoch+1)%5==0 and time.time()<deadline:
                from visual_audit import visual_audit
                visual_audit(ema,bridge,a.sprites,out,epoch+1,device,lock=not a.no_palette_lock,deadline=deadline)
        if world>1: dist.barrier()
        if any_rank(time.time()>=deadline): stopped=True; break
    if rank==0 and not (out/'ckpt_latest.pt').exists(): save(start,offset)
    if rank==0 and not (out/'ckpt_best_ema.pt').exists():
        # No completed validation in this session; latest is not a validated best.
        print('No validated best EMA checkpoint in this session; exporting latest EMA',flush=True)
    if world>1: dist.destroy_process_group()

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--ci-smoke','--smoke-test',dest='smoke_test',action='store_true'); p.add_argument('--dataset',default='dataset'); p.add_argument('--output',default='/kaggle/working'); p.add_argument('--sprites',default='docs/sprites'); p.add_argument('--resume'); p.add_argument('--epochs',type=int,default=80); p.add_argument('--batch',type=int,default=16); p.add_argument('--microbatch',type=int,default=2); p.add_argument('--workers',type=int,default=4); p.add_argument('--val-batches',type=int,default=32); p.add_argument('--lr',type=float,default=1.5e-4); p.add_argument('--seed',type=int,default=1729); p.add_argument('--hours',type=float,default=10.5); p.add_argument('--no-palette-lock',action='store_true'); a=p.parse_args(); smoke() if a.smoke_test else train(a)
