"""DDP training, identity-disjoint validation, resumable epoch checkpoints."""
import argparse, hashlib, io, json, os, random, tarfile, math, time, copy
from pathlib import Path
import numpy as np
from PIL import Image
import torch
from torch import nn
import torch.distributed as dist
import torch.nn.functional as F
from torch.utils.data import Dataset,DataLoader
from tier_sampler import TierBalancedSampler,TIERS,DEFAULT_WEIGHTS,DEFAULT_CAP,tier_for_meta,resume_compatible
from model import ACTIONS
from model_pro import DIYPets2DPro,DIYPets2DProConfig,DINOv2SemanticBridge
from flow_matching import JiTFlowMatchingLoss,sample_animation_heun
from dataclasses import asdict
from datetime import timedelta
from pilot_utils import archive_previews,output_budget,update_nonfinite,indexed_shards,resolve_checkpoint
from training_utils import augment,ms_ssim_loss,gradient_magnitude,update_ema

def rgba(a): return torch.from_numpy(np.array(a,dtype=np.uint8,copy=True)).permute(2,0,1).float()/255

def heatmaps(j):
    a=(torch.arange(128)+.5)/128; y,x=torch.meshgrid(a,a,indexing='ij'); j=torch.as_tensor(j).float()
    valid=((j>=0)&(j<=1)).all(dim=1)[:,None,None]
    return torch.exp(-((x-j[:,0,None,None])**2+(y-j[:,1,None,None])**2)/(2*(2/128)**2))*valid

class Sprites(Dataset):
    FLAGS=('has_part_mask','has_joints','has_torso')
    AUX=('part_mask_0.png','joints_0.json','torso_inpaint_0.png')
    def __init__(self,root,validation=False):
        self.items=[]; self.offsets={}; self.root=Path(root); self.validation=validation
        manifest=json.loads((self.root/'LICENSE_MANIFEST.json').read_text()); allowed={a['uid'] for a in manifest['assets'] if a['license']=='CC0-1.0'}
        if len(allowed)!=len(manifest['assets']): raise ValueError('non-CC0 or duplicate asset in manifest')
        legacy=sorted(self.root.glob('shard-*.tar'))
        modern=(self.root/'dataset_index.json').is_file()
        if legacy and modern: raise ValueError('mixed shard layouts')
        if not modern and any(self.root.glob('shard_*')): raise ValueError('missing modern dataset index')
        self.separator='.' if modern else '/'
        if modern:
            index=json.loads((self.root/'dataset_index.json').read_text())
            shards=indexed_shards(self.root,index)
        else: shards=legacy
        count=0; tier_counts=dict.fromkeys(TIERS,0); self.tiers=[]; seen_keys=set()
        for path in shards:
            records=[]
            suffix=self.separator+'meta.json'
            def register(name,location,metadata=None):
                # PR18 emits unique, zero-padded numerical sample keys. Kaggle
                # may add an extraction prefix; canonicalize only modern keys.
                if modern: name=Path(name).name
                if (path,name) in self.offsets: raise ValueError('duplicate shard member: '+name)
                self.offsets[(path,name)]=location
                if not name.endswith(suffix): return
                meta=metadata; uid=meta['uid']; key=name[:-len(suffix)]
                if modern:
                    if key in seen_keys: raise ValueError('duplicate sample key: '+key)
                    seen_keys.add(key)
                if uid not in allowed: raise ValueError('unverified asset')
                act=meta['action']
                if type(act) is not int or not 0<=act<len(ACTIONS) or ('action_name' in meta and meta['action_name']!=ACTIONS[act]): raise ValueError('action schema mismatch')
                if modern and any(type(meta.get(k)) is not bool for k in self.FLAGS): raise ValueError('missing supervision flags')
                records.append((path,key,meta))
            if path.is_dir():
                for member in sorted(path.rglob('*')):
                    if not member.is_file(): continue
                    if not member.resolve().is_relative_to(path.resolve()): raise ValueError('extracted member escapes shard')
                    register(member.name,member,json.loads(member.read_text()) if member.name.endswith(suffix) else None)
            else:
                with tarfile.open(path,'r:') as t:
                    for m in t:
                        if not m.isfile(): continue
                        register(m.name,(m.offset_data,m.size),json.load(t.extractfile(m)) if m.name.endswith(suffix) else None)
            if modern: records.sort(key=lambda row:row[1])
            if not records: raise ValueError('empty shard: '+path.name)
            for path,key,meta in records:
                def exists(name): return (path,key+self.separator+name) in self.offsets
                if not all(exists(n) for n in ('frame_0.png','frames_0_to_7.png')): raise ValueError('missing sprite sequence')
                for flag,name in zip(self.FLAGS,self.AUX):
                    if meta.get(flag,True)!=exists(name): raise ValueError('auxiliary flag/member mismatch')
                tier=tier_for_meta(meta,bool(modern)); tier_counts[tier]+=1; count+=1
                val=int(hashlib.sha256(meta['uid'].encode()).hexdigest()[:8],16)%10==0
                if val==validation:
                    self.items.append((path,key,meta)); self.tiers.append(tier)
        if modern and count!=index['total_samples']: raise ValueError('sample count mismatch')
        if modern and 'tiers' in index and tier_counts!=index['tiers']: raise ValueError('tier count mismatch')
        if not self.items: raise ValueError('empty split')
    def fingerprint(self):
        digest=hashlib.sha256()
        for path,key,m in self.items:
            name=path.name+'.tar' if path.is_dir() else path.name
            digest.update(json.dumps([name,key,m],sort_keys=True).encode())
        return digest.hexdigest()
    def __len__(self): return len(self.items)
    def __getitem__(self,i):
        path,key,m=self.items[i]; flags=[m.get(k,True) for k in self.FLAGS]
        from contextlib import nullcontext
        with (nullcontext(None) if path.is_dir() else path.open('rb')) as t:
            def read(name):
                location=self.offsets[(path,key+self.separator+name)]
                if t is None: return location.read_bytes()
                offset,size=location; t.seek(offset); blob=t.read(size)
                if len(blob)!=size: raise ValueError('truncated shard member: '+name)
                return blob
            def img(name): return Image.open(io.BytesIO(read(name)))
            rest=rgba(img('frame_0.png').convert('RGBA')); strip=rgba(img('frames_0_to_7.png').convert('RGBA'))
            parts=torch.from_numpy(np.array(img('part_mask_0.png'),copy=True)).long() if flags[0] else torch.zeros(128,128,dtype=torch.long)
            joints=heatmaps(json.loads(read('joints_0.json'))) if flags[1] else torch.zeros(9,128,128)
            torso=rgba(img('torso_inpaint_0.png').convert('RGBA')) if flags[2] else torch.zeros(4,128,128)
        if rest.shape!=(4,128,128) or strip.shape!=(4,128,1024) or parts.shape!=(128,128) or joints.shape!=(9,128,128) or torso.shape!=(4,128,128): raise ValueError('sample shape mismatch')
        frames=torch.stack([strip[:,:,128*k:128*(k+1)] for k in range(8)])
        if not self.validation: rest,frames,parts,joints,torso=augment(rest,frames,parts,joints,torso)
        return rest*2-1,frames*2-1,torch.tensor(m['action']),parts,joints,torso*2-1,torch.tensor(flags,dtype=torch.bool)

def forward(model,batch,device,bridge,criterion,epoch,total_epochs,details=False):
    out=criterion(model,bridge,*(v.to(device,non_blocking=True) for v in batch),epoch=epoch,total_epochs=total_epochs)
    return out if details else out['loss']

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
    os.environ.setdefault('NCCL_IB_DISABLE','1')
    os.environ.setdefault('TORCH_NCCL_ASYNC_ERROR_HANDLING','1')
    os.environ.setdefault('OMP_NUM_THREADS','2')
    world=int(os.environ.get('WORLD_SIZE','1')); rank=int(os.environ.get('RANK','0')); local=int(os.environ.get('LOCAL_RANK','0'))
    cuda=torch.cuda.is_available(); device=torch.device('cuda',local) if cuda else torch.device('cpu')
    if cuda: torch.cuda.set_device(local)
    torch.set_num_threads(2)
    try:
        if world>1: dist.init_process_group('nccl' if cuda else 'gloo',timeout=timedelta(minutes=20),**({'device_id':device} if cuda else {}))
        _train(a,world,rank,local,cuda,device)
        if cuda: torch.cuda.synchronize(device)
    finally:
        if dist.is_initialized(): dist.destroy_process_group()

def _train(a,world,rank,local,cuda,device):
    torch.manual_seed(a.seed); random.seed(a.seed+rank); np.random.seed(a.seed+rank)
    cfg=DIYPets2DProConfig(); raw=DIYPets2DPro(cfg).to(device)
    ema=copy.deepcopy(raw).eval().requires_grad_(False) if rank==0 else None
    # The launcher pre-caches DINO; sequential rank loading also protects
    # direct torchrun invocations from a shared cache download race.
    if world>1 and rank!=0: dist.barrier()
    bridge=DINOv2SemanticBridge(cfg.dino_dim,True).to(device).eval()
    if world>1 and rank==0: dist.barrier()
    criterion=JiTFlowMatchingLoss().to(device)
    val_criterion=JiTFlowMatchingLoss(w_repa=0.,cfg_drop_prob=0.).to(device).eval()
    print('rank',rank,'student parameters',sum(p.numel() for p in raw.parameters()),'frozen teacher parameters',sum(p.numel() for p in bridge.parameters()),flush=True)
    opt=torch.optim.AdamW(raw.parameters(),lr=a.lr,betas=(.9,.95),weight_decay=.01)
    scaler=torch.amp.GradScaler('cuda',enabled=cuda,init_scale=8192.0)
    ds=Sprites(a.dataset); val=Sprites(a.dataset,True)
    sampler=TierBalancedSampler(ds.tiers,num_replicas=world,rank=rank,seed=a.seed,weights=a.tier_weights,cap=a.tier_repeat_cap)
    if rank==0: print('TIER SAMPLER STARTUP',json.dumps(sampler.summary()),flush=True)
    # A changed external dataset can change offsets; never silently resume
    # into a different sample order.
    fingerprint=ds.fingerprint()
    if world>1:
        contracts=[None]*world
        dist.all_gather_object(contracts,(fingerprint,sampler.contract,sampler.counts))
        if any(c!=contracts[0] for c in contracts): raise RuntimeError('rank dataset/sampler mismatch before training')
    out=Path(a.output); out.mkdir(parents=True,exist_ok=True)
    deadline=float(os.environ.get('DIYPETS_DEADLINE',time.time()+a.hours*3600))
    start=offset=steps=0; best=float('inf'); micro=min(a.microbatch,a.batch)
    if a.fresh_start and (a.resume or a.warm_start): raise ValueError('fresh start conflicts with checkpoint resume')
    resume=None if a.fresh_start else (a.resume or resolve_checkpoint('/kaggle/input',os.environ.get('DIYPETS_RESUME_DATASET',''),a.warm_start))
    if a.warm_start and not resume: raise ValueError('warm start requires attached checkpoint')
    if resume:
        ck=torch.load(resume,map_location='cpu',weights_only=True)
        if ck.get('schema_version')!=3: raise ValueError('Pro schema-3 checkpoint required')
        if a.warm_start:
            # Deliberate transfer to a new dataset: reset optimizer, scaler, epoch and best score.
            raw.load_state_dict(ck['ema']); print('Explicit EMA warm start; new dataset and schedule',flush=True)
        else:
            if 'optimizer' not in ck: raise ValueError('resumable Pro checkpoint required')
            if ck.get('dataset_fingerprint') not in (None,fingerprint) or ck.get('effective_batch',a.batch)!=a.batch: raise ValueError('resume dataset/batch mismatch; use explicit --warm-start for a new dataset')
            if not resume_compatible(ck.get('sampler_contract'),sampler.contract,sampler.legacy): raise ValueError('resume sampler mismatch; use explicit --warm-start')
            raw.load_state_dict(ck['model']); opt.load_state_dict(ck['optimizer']); scaler.load_state_dict(ck['scaler'])
            start=ck['epoch']; offset=ck.get('batch_offset',0); best=ck.get('best_val',float('inf')); steps=ck.get('steps',0)
        # Re-probe the requested microbatch on resume; old pilot used 2.
        micro=min(a.microbatch,a.batch)
        if ema is not None: ema.load_state_dict(ck['ema'])
        del ck
        print('Resume',resume,'epoch',start,'batch',offset,flush=True)
    def any_rank(flag):
        t=torch.tensor(int(flag),device=device)
        if world>1: dist.all_reduce(t,op=dist.ReduceOp.MAX)
        return bool(t.item())
    def save(epoch,batch_offset=0,name='ckpt_latest.pt'):
        if rank!=0: return
        tmp=out/(name+'.tmp')
        common=dict(epoch=epoch,ema=ema.state_dict(),actions=list(ACTIONS),schema_version=3,config=asdict(cfg),best_val=best,steps=steps)
        # Best is inference-only FP32 EMA, not a second ~2GB optimizer checkpoint.
        if name=='ckpt_latest.pt':
            common.update(batch_offset=batch_offset,model=raw.state_dict(),optimizer=opt.state_dict(),scaler=scaler.state_dict(),effective_batch=a.batch,microbatch=micro,dataset_fingerprint=fingerprint,sampler_contract=sampler.contract)
        try: torch.save(common,tmp); os.replace(tmp,out/name)
        finally: tmp.unlink(missing_ok=True)
    def diag(reason,epoch,batch,streak):
        if rank==0:
            (out/'training_diagnostic.json').write_text(json.dumps(dict(reason=reason,epoch=epoch,batch=batch,nonfinite_streak=streak,successful_steps=steps),indent=2))
    def audit(epoch,early=False):
        if rank!=0 or time.time()>=deadline: return
        from visual_audit import visual_audit
        # Rank 1 is waiting at a collective: reserve <20min for audit.
        opt.zero_grad(set_to_none=True)
        if cuda: torch.cuda.empty_cache()
        visual_audit(ema,bridge,a.sprites,out,epoch,device,lock=not a.no_palette_lock,deadline=min(deadline,time.time()+480),early=early)
        if not early: archive_previews(out,epoch)
        print('output budget',output_budget(out),flush=True)
    streak=0; stopped=False; last_save=time.time(); session_steps=0; pilot_logged=False; session_start=time.monotonic()
    for epoch in range(start,a.epochs):
        raw.train(); criterion.train(); sampler.set_epoch(epoch); epoch_start=time.monotonic()
        totals=torch.zeros(2,device=device)
        # Rank-local successful sample counts, supervised counts and masked loss sums.
        tier_stats=torch.zeros(3,7,dtype=torch.float64)
        rank_indices=list(sampler)
        if rank==0: print('TIER EPOCH PLAN',json.dumps(dict(epoch=epoch+1,**sampler.summary())),flush=True)
        warm=max(1,math.ceil(a.epochs*.05)); lr=a.lr*((epoch+1)/warm if epoch<warm else .5*(1+math.cos(math.pi*(epoch-warm)/max(1,a.epochs-warm))))
        for g in opt.param_groups: g['lr']=lr
        dl=DataLoader(ds,batch_size=a.batch,sampler=sampler,num_workers=a.workers,pin_memory=cuda,drop_last=False,generator=torch.Generator().manual_seed(a.seed+epoch*world+rank))
        for bi,batch in enumerate(dl):
            if epoch==start and bi<offset: continue
            if any_rank(time.time()>=deadline):
                if steps: save(epoch,bi)
                diag('session_deadline',epoch,bi,streak); stopped=True; break
            step_start=time.monotonic()
            while True:
                opt.zero_grad(set_to_none=True); oom=False; bad=False; local_loss=0.; n=len(batch[0]); aux_rows=[]
                try:
                    for lo in range(0,n,micro):
                        sub=tuple(v[lo:min(lo+micro,n)] for v in batch)
                        with torch.autocast(device_type=device.type,dtype=torch.float16,enabled=cuda): result=forward(raw,sub,device,bridge,criterion,epoch,a.epochs,details=True)
                        loss=result['loss']
                        if not torch.isfinite(loss): bad=True; break
                        weight=len(sub[0])/n; scaler.scale(loss*weight).backward(); local_loss+=float(loss.detach())*weight
                        aux_rows.append(result['aux_per_sample'].cpu())
                except torch.cuda.OutOfMemoryError: oom=True
                if any_rank(oom):
                    opt.zero_grad(set_to_none=True)
                    if cuda: torch.cuda.empty_cache()
                    if micro>1: micro=max(1,micro//2); print('Coordinated OOM backoff: microbatch',micro,flush=True); continue
                    diag('OOM at microbatch 1',epoch,bi,streak)
                    if steps: save(epoch,bi)
                    stopped=True; break
                # All ranks agree before entering gradient collectives.
                bad=any_rank(bad)
                if not bad:
                    missing=any_rank(any(p.grad is None for p in raw.parameters()))
                    if missing: raise RuntimeError('missing gradient; abort before reduction')
                    if world>1:
                        for p in raw.parameters(): dist.all_reduce(p.grad); p.grad.div_(world)
                    scaler.unscale_(opt)
                    norm=torch.nn.utils.clip_grad_norm_(raw.parameters(),1)
                    bad=any_rank(not bool(torch.isfinite(norm)))
                    if bad and cuda: scaler.update(new_scale=max(scaler.get_scale()/2,1.))
                if bad:
                    opt.zero_grad(set_to_none=True); streak=update_nonfinite(streak,True)
                    if rank==0: print('nonfinite optimizer attempt',streak,'epoch',epoch+1,'batch',bi,flush=True)
                    if streak>=5:
                        diag('five_consecutive_nonfinite_attempts',epoch,bi,streak)
                        if steps: save(epoch,bi)
                        stopped=True
                    break
                scaler.step(opt); scaler.update(); streak=update_nonfinite(streak,False)
                if ema is not None: update_ema(ema,raw)
                steps+=1; session_steps+=1; totals+=torch.tensor([local_loss,1],device=device)
                flags=batch[-1].to(torch.float64); aux=torch.cat(aux_rows).to(torch.float64)
                for i,idx in enumerate(rank_indices[bi*a.batch:bi*a.batch+n]):
                    k=TIERS.index(ds.tiers[idx]); tier_stats[k,0]+=1; tier_stats[k,1:4]+=flags[i]; tier_stats[k,4:7]+=aux[i]
                break
            if stopped: break
            if session_steps==10 and streak==0 and not pilot_logged:
                pilot_logged=True
                peak=torch.tensor(torch.cuda.max_memory_allocated(device) if cuda else 0,device=device,dtype=torch.int64)
                if world>1: dist.all_reduce(peak,op=dist.ReduceOp.MAX)
                elapsed=time.monotonic()-session_start; sec=elapsed/session_steps
                if rank==0: print(json.dumps(dict(pilot_step=10,step_seconds=time.monotonic()-step_start,mean_step_seconds=sec,peak_vram_bytes=int(peak),projected_minutes_per_epoch=sec*len(dl)/60,projected_hours_80_epochs=sec*len(dl)*80/3600)),flush=True)
                save(epoch,bi+1); last_save=time.time()
                if start==0 and epoch==0: audit(1,early=True)
                if world>1: dist.barrier()
            if any_rank(time.time()-last_save>=1200):
                if steps: save(epoch,bi+1)
                last_save=time.time()
            if bi%25==0 and rank==0: print('epoch',epoch+1,'batch',bi,'loss',local_loss,'lr',lr,flush=True)
        stats=tier_stats.to(device)
        if world>1: dist.all_reduce(stats)
        if rank==0:
            by_tier={}
            for t,row in zip(TIERS,stats.cpu().tolist()):
                n=int(row[0]); by_tier[t]=dict(samples=n,supervised=dict(zip(('part','joints','torso'),map(int,row[1:4]))),masked=dict(zip(('part','joints','torso'),(n-int(x) for x in row[1:4]))),mean_masked_aux_loss=dict(zip(('part','joints','torso'),(x/max(n,1) for x in row[4:7]))))
            report=dict(epoch=epoch+1,partial=stopped or (epoch==start and offset>0),successful_samples_by_tier=by_tier)
            print('TIER EPOCH ACTUAL',json.dumps(report),flush=True)
            with (out/'metrics.jsonl').open('a') as f: f.write(json.dumps(dict(kind='tier_sampling',**report))+'\\n')
        if stopped: break
        if world>1: dist.all_reduce(totals)
        if rank==0:
            if not steps: raise RuntimeError('No finite optimizer steps')
            save(epoch+1); last_save=time.time()
            ema.eval(); losses=[]
            val_deadline=min(deadline,time.time()+300)
            vl=DataLoader(val,batch_size=1,num_workers=0,pin_memory=cuda)
            with torch.no_grad(),torch.random.fork_rng(devices=[local] if cuda else []):
                torch.manual_seed(4242)
                for i,batch in enumerate(vl):
                    if time.time()>=val_deadline: break
                    with torch.autocast(device_type=device.type,dtype=torch.float16,enabled=cuda):
                        loss=forward(ema,batch,device,bridge,val_criterion,epoch,a.epochs)
                    if not torch.isfinite(loss): diag('nonfinite_validation',epoch,i,streak); break
                    losses.append(float(loss))
                    if i+1>=a.val_batches: break
            if losses:
                score=float(np.mean(losses)); report=dict(epoch=epoch+1,train_loss=(totals[0]/totals[1].clamp_min(1)).item(),val_loss=score,lr=lr,effective_batch_per_gpu=a.batch,microbatch=micro,minutes_per_epoch=(time.monotonic()-epoch_start)/60,peak_vram_bytes=torch.cuda.max_memory_allocated(device) if cuda else 0)
                print(json.dumps(report),flush=True)
                with (out/'metrics.jsonl').open('a') as f: f.write(json.dumps(report)+'\n')
                if len(losses)==min(a.val_batches,len(vl)) and score<best:
                    best=score; save(epoch+1,name='ckpt_best_ema.pt')
                save(epoch+1)
            if epoch==0 or (epoch+1)%5==0: audit(epoch+1)
        if world>1: dist.barrier()
        last_save=time.time()
        if any_rank(time.time()>=deadline): break
    if rank==0 and steps and not (out/'ckpt_latest.pt').exists(): save(start,offset)
    if rank==0: print('Training stopped; successful optimizer steps:',steps,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--ci-smoke','--smoke-test',dest='smoke_test',action='store_true'); p.add_argument('--dataset',default='dataset'); p.add_argument('--output',default='/kaggle/working'); p.add_argument('--sprites',default='docs/sprites'); p.add_argument('--resume'); p.add_argument('--warm-start',action='store_true'); p.add_argument('--fresh-start',action='store_true'); p.add_argument('--epochs',type=int,default=80); p.add_argument('--batch',type=int,default=16); p.add_argument('--microbatch',type=int,default=8); p.add_argument('--workers',type=int,default=2); p.add_argument('--val-batches',type=int,default=32); p.add_argument('--lr',type=float,default=1.5e-4); p.add_argument('--seed',type=int,default=1729); p.add_argument('--hours',type=float,default=float(os.environ.get('MAX_SESSION_HOURS','3.0'))); p.add_argument('--tier-weights',default=os.environ.get('DIYPETS_TIER_WEIGHTS',DEFAULT_WEIGHTS)); p.add_argument('--tier-repeat-cap',type=int,default=int(os.environ.get('DIYPETS_TIER_REPEAT_CAP',DEFAULT_CAP))); p.add_argument('--no-palette-lock',action='store_true'); a=p.parse_args(); smoke() if a.smoke_test else train(a)
