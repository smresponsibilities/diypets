import importlib, io, json, tarfile
import numpy as np
from PIL import Image
import torch
from model import DIYPets2DNet, coordinates
d=importlib.import_module('01_build_cc0_dataset')
t=importlib.import_module('02_train_kaggle')

def test_sample_contract_and_determinism():
    c=d.character(1729)
    for style in d.STYLES:
        f,s,m,j,torso=d.sample(c,'walk',style,0)
        assert f.shape==(128,128,4) and s.shape==(128,1024,4)
        assert m.shape==(128,128) and m.dtype==np.uint8 and m.max()<=9
        assert np.array_equal(f[:,:,3]>0,m>0)
        assert np.array_equal(f,d.sample(c,'walk',style,0)[0])
        assert np.asarray(j).shape==(9,2) and np.isfinite(j).all()
        assert (np.asarray(j)>=0).all() and (np.asarray(j)<=1).all()
        assert torso.shape==f.shape and torso[:,:,3].any()
        assert not np.array_equal(s[:,:128],s[:,384:512])
        assert (f[f[:,:,3]==0,:3]==0).all()

def test_dataset_manifest_and_tar(tmp_path):
    d.build(tmp_path,count=12,palettes=1)
    m=json.loads((tmp_path/'LICENSE_MANIFEST.json').read_text())
    assert len(m['assets'])==12 and all(a['license']=='CC0-1.0' and a['uid'] and a['url'] for a in m['assets'])
    assert Image.open(tmp_path/'dataset_qa_preview.png').size==(512,2560)
    with tarfile.open(tmp_path/'shard-00000.tar') as tar:
        for f in tar:
            if f.name.endswith('part_mask_0.png'):
                assert np.asarray(Image.open(io.BytesIO(tar.extractfile(f).read()))).max()<=9
    a,b=t.Sprites(tmp_path),t.Sprites(tmp_path,True)
    assert {m['uid'] for _,_,m in a.items}.isdisjoint({m['uid'] for _,_,m in b.items})
    assert len(a)+len(b)==12*len(d.ACTIONS)*len(d.STYLES)
    ref,seq,act,parts,joints,torso,flags=b[0]
    assert flags.tolist()==[True,True,True]
    assert ref.shape==(4,128,128) and seq.shape==(8,4,128,128)
    assert ref.min()>=-1 and seq.max()<=1 and torso.min()>=-1
    assert 0<=act<len(d.ACTIONS) and parts.shape==(128,128) and joints.shape==(9,128,128)

def test_invariants():
    f=torch.zeros(2,4,128,128); f[:,3,20:30,20:30]=1; f[:,3,22:25,22:25]=0
    f[:,3,50:52,50:52]=1
    a=t.invariants(f); assert a[0]==1 and a[1]==9 and a[2]==0 and a[3]==0

def test_model_contract_and_periodicity():
    torch.set_num_threads(2); torch.manual_seed(1); m=DIYPets2DNet().eval()
    assert 11_000_000<sum(p.numel() for p in m.parameters())<14_000_000
    r=coordinates(torch.rand(1,4,128,128)); a=torch.tensor([0])
    with torch.no_grad():
        x=m(r,a,torch.tensor([0.])); y=m(r,a,torch.tensor([1.]))
    assert [z.shape[1] for z in x]==[4,10,9,4]
    assert all(z.shape[-2:]==(128,128) and torch.isfinite(z).all() for z in x)
    assert all(torch.allclose(i,j,atol=2e-6,rtol=1e-5) for i,j in zip(x,y))

def test_cc0_filter_and_ambiguous_metadata():
    from cc0_sources import objaverse_eligible
    good={'license':'cc0','animationCount':2,'tags':[{'name':'animal'}]}
    assert objaverse_eligible(good)
    for license in ('by','by-sa','CC0','cc0-1.0',None,'by-nc'):
        assert not objaverse_eligible(dict(good,license=license))
    assert not objaverse_eligible(dict(good,animationCount=0))
    assert not objaverse_eligible(dict(good,tags=[]))
    assert not objaverse_eligible(dict(good,name='Pokemon fanart'))

def test_triangle_occlusion_and_hidden_torso():
    from blender_assets import raster,role
    a=np.array([[-.3,.2,0],[.3,.2,0],[0,.8,0]])
    front=a.copy(); front[:,2]=1
    f,m=raster([(a,1,np.array([1.,0,0])),(front,5,np.array([0.,1,0]))],'cel')
    t,tm=raster([(a,1,np.array([1.,0,0])),(front,5,np.array([0.,1,0]))],'cel',torso_only=True)
    assert np.all(m[m>0]==5) and np.all(tm[tm>0]==1)
    assert np.array_equal(f[:,:,3],t[:,:,3]) and np.any(t[:,:,3])
    label=role('RearLeg.L',np.array([-.2,.2,.1]),np.zeros(3),1)
    assert type(label) is int and label==7

def test_gap_classification_threshold_and_anatomy():
    from audit_gaps import classify_gaps
    # 12-pixel arch enclosed by two different legs, below torso center.
    mask=np.zeros((24,24),np.uint8)
    mask[10:16,5:11]=5; mask[10:16,10:12]=7
    mask[11:14,6:10]=0
    a=classify_gaps(mask,9)
    assert a['legitimate_arches']==1 and a['arch_pixels']==12
    assert a['unwanted_holes']==0
    # Area 11 is a defect regardless of limb region.
    mask[11,6]=5
    a=classify_gaps(mask,9)
    assert a['micro_pinholes']==1 and a['legitimate_arches']==0
    # Large head or torso hole is not an arch.
    for part in (1,2):
        mask=np.zeros((24,24),np.uint8); mask[4:13,4:13]=part
        mask[6:10,6:10]=0
        a=classify_gaps(mask,3)
        assert a['other_unwanted_holes']==1 and a['legitimate_arches']==0
    # Exterior-connected gap is not a hole.
    mask[6:10,:7]=0
    assert classify_gaps(mask,3)['enclosed_components']==0

def test_gap_audit_preview(tmp_path):
    from audit_gaps import audit
    report=audit(tmp_path,count=8)
    assert report['totals']['frames']==8*len(d.ACTIONS)*8
    assert report['totals']['enclosed_components']==report['totals']['legitimate_arches']+report['totals']['unwanted_holes']
    assert Image.open(tmp_path/'dataset_qa_preview.png').size==(512,2560)
    assert json.loads((tmp_path/'gap_audit.json').read_text())==report

def test_seal_defects_preserves_arch():
    from audit_gaps import seal_defects, classify_gaps
    m=np.zeros((24,24),np.uint8); m[10:16,5:12]=5; m[10:16,10:12]=7; m[11:14,6:10]=0
    m[2:8,5:12]=2; m[4,7]=0
    rgba=np.repeat((m!=0)[:,:,None].astype(np.uint8)*255,4,axis=2)
    r,labels=seal_defects(rgba,m,9)
    assert labels[4,7]==2 and r[4,7,3]==255
    assert np.array_equal(labels[11:14,6:10],m[11:14,6:10])
    assert classify_gaps(labels,9)['unwanted_holes']==0

def test_augment_and_ema():
    import random, copy
    from training_utils import augment,update_ema,ms_ssim_loss,gradient_magnitude
    r=torch.zeros(4,128,128); r[:,32:90,20:65]=1
    parts=torch.zeros(128,128,dtype=torch.long); parts[32:90,20:65]=5
    j=torch.zeros(9,128,128); j[4,50,40]=1
    x,cycle,labels,joints,torso=augment(r,r[None].repeat(8,1,1,1),parts,j,r,random.Random(1))
    assert torch.equal(x,cycle[0]) and torch.equal(x,torso)
    assert torch.equal(cycle[0],cycle[-1])
    assert set(labels.unique().tolist())=={0,6}
    assert torch.equal(x[3]>.5,labels>0)
    assert ms_ssim_loss(x[None],x[None]).abs()<1e-5
    assert torch.equal(gradient_magnitude(x[None]),gradient_magnitude(x[None]))
    model=torch.nn.Linear(2,1); ema=copy.deepcopy(model); old=ema.weight.detach().clone()
    with torch.no_grad(): model.weight.add_(1)
    update_ema(ema,model,.999)
    assert torch.allclose(ema.weight,old+.001,atol=1e-6)

def test_palette_lock_and_strict_metrics():
    from visual_audit import palette_lock,strict_metrics
    ref=np.zeros((128,128,4),np.uint8); ref[30:90,40:80]=[20,40,60,255]
    f=ref.copy(); f[40:80,45:75,:3]=[80,90,100]
    locked=palette_lock(f,ref)
    assert np.array_equal(locked,ref)
    assert strict_metrics([locked]*8,ref,ref[:,:,3]>0)['strict_pass']
    assert not strict_metrics([locked]*8,ref,np.zeros((128,128),bool))['strict_pass']

def test_pro_temporal_wrap_and_teacher():
    from model_pro import DIYPets2DProConfig,CircularTemporalAttention,DINOv2SemanticBridge
    from flow_matching import JiTFlowMatchingLoss
    torch.set_num_threads(2)
    cfg=DIYPets2DProConfig.tiny_ci()
    temporal=CircularTemporalAttention(32,4,8).eval()
    with torch.no_grad():
        temporal.proj.weight.normal_(std=.02)
        x=torch.randn(8,32,4,4); y=temporal(x,8)
        assert torch.allclose(temporal(x.roll(1,0),8),y.roll(1,0),atol=1e-5)
    bridge=DINOv2SemanticBridge(cfg.dino_dim,False)
    assert not bridge.pretrained and all(not p.requires_grad for p in bridge.parameters())
    assert bridge(torch.zeros(2,4,128,128)).shape==(2,256,128)
    loss=JiTFlowMatchingLoss()
    assert loss.compute_repa_weight(0,80)==.5
    assert loss.compute_repa_weight(80,80)==0

def test_repa_annealed_zero_gradients():
    from model_pro import DIYPets2DPro,DIYPets2DProConfig,DINOv2SemanticBridge
    from flow_matching import JiTFlowMatchingLoss
    torch.set_num_threads(2); torch.manual_seed(12)
    cfg=DIYPets2DProConfig.tiny_ci()
    model=DIYPets2DPro(cfg).train(); bridge=DINOv2SemanticBridge(cfg.dino_dim,False)
    criterion=JiTFlowMatchingLoss()
    ref=torch.full((1,4,128,128),-1.)
    ref[:,:,32:96,32:96]=1
    target=ref[:,None].repeat(1,8,1,1,1)
    assert criterion.compute_repa_weight(64,80)==0
    out=criterion(model,bridge,ref,target,torch.tensor([1]),(ref[:,3]>0).long(),torch.zeros(1,9,128,128),ref,epoch=64,total_epochs=80)
    assert torch.isfinite(out['loss'])
    out['loss'].backward()
    assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters())
    assert all(torch.count_nonzero(p.grad)==0 for p in model.repa_projector.parameters())
    assert all(p.grad is None for p in bridge.parameters())

def test_pilot_archive_and_budget(tmp_path):
    import zipfile
    from pilot_utils import archive_previews,output_budget,update_nonfinite
    names=['val_epoch_1.png','val_epoch_1_polar_bear_walk.gif','val_epoch_1_dog_walk.gif','val_epoch_5.png','val_epoch_5_dog_walk.gif','val_epoch_5_dog_walk_raw.gif','val_epoch_5_dog_walk_palette_locked.gif']
    for name in names: (tmp_path/name).write_bytes(name.encode())
    archive_previews(tmp_path,5)
    with zipfile.ZipFile(tmp_path/'val_history.zip') as z:
        assert set(z.namelist())=={names[2],names[5],names[6]}
        assert z.testzip() is None
    for i in (0,1,3,4): assert (tmp_path/names[i]).is_file()
    assert output_budget(tmp_path)['files']==5
    streak=0
    for _ in range(5): streak=update_nonfinite(streak,True)
    assert streak==5 and update_nonfinite(streak,False)==0

def test_pilot_process_group_timeout(tmp_path):
    import sys,subprocess,time
    from pilot_utils import run_bounded
    start=time.monotonic()
    try: run_bounded([sys.executable,'-c','import time; time.sleep(60)'],timeout=.2)
    except subprocess.TimeoutExpired: pass
    else: raise AssertionError('timeout not enforced')
    assert time.monotonic()-start<8

def test_external_merge(tmp_path):
    from pilot_utils import merge_external
    a=tmp_path/'dataset'; b=tmp_path/'external'; a.mkdir(); b.mkdir()
    for root,uid in ((a,'procedural-1'),(b,'external-1')):
        (root/'LICENSE_MANIFEST.json').write_text(json.dumps(dict(assets=[dict(uid=uid,license='CC0-1.0')],rejected_sources=[])))
        (root/'source_counts.json').write_text(json.dumps(dict(procedural_identities=int(root==a))))
        (root/'shard-00000.tar').write_bytes(uid.encode())
    merge_external(a,b)
    assert (a/'shard-00000.tar').read_bytes()==b'procedural-1'
    assert (a/'shard-00001.tar').read_bytes()==b'external-1'
    assert len(json.loads((a/'LICENSE_MANIFEST.json').read_text())['assets'])==2

def test_sharp_warp_parity(tmp_path):
    import onnxruntime as ort
    from model_pro import composite_warp
    from torch import nn
    class Warp(nn.Module):
        def forward(self,ref,flow,synth,gate): return composite_warp(ref,flow,synth,gate)
    ref=torch.full((2,4,128,128),-1.)
    ref[:,3,16:112,16:112]=1
    ref[:,:3,16:112,16:112]=torch.where(torch.arange(96)[None,None,None,:]%2==0,1.,-1.)
    # Subpixel translation, a grazing edge, and nearly transparent synthesis.
    flow=torch.zeros(2,2,128,128); flow[:,0]=.25/63.5; flow[:,1]=-1.4/63.5
    flow[1,0]=-.31
    synth=torch.full_like(ref,-1.); synth[:,0]=1; synth[:,3]=-.9998
    gate=torch.full((2,1,128,128),.999)
    inputs=(ref,flow,synth,gate); model=Warp().eval()
    with torch.no_grad():
        expected=model(*inputs)
        # The old hard cutoff flips RGB by order one around tiny alpha.
        s1=synth.clone(); s2=synth.clone()
        s1[:,3]=-.99981; s2[:,3]=-.99979
        tiny_gate=torch.zeros_like(gate)
        assert (model(ref,flow,s1,tiny_gate)-model(ref,flow,s2,tiny_gate)).abs().max()<.005
        old=lambda x: torch.where(x>1e-4,torch.ones_like(x),torch.zeros_like(x))*2-1
        assert (old((s1[:,3]+1)*.5)-old((s2[:,3]+1)*.5)).abs().max()==2
    path=tmp_path/'sharp.onnx'
    torch.onnx.export(model,inputs,str(path),opset_version=17,dynamo=False,input_names=['ref','flow','synth','gate'],output_names=['rgba'])
    sess=ort.InferenceSession(str(path),providers=['CPUExecutionProvider'])
    got=sess.run(None,{k:v.numpy() for k,v in zip(['ref','flow','synth','gate'],inputs)})[0]
    err=float(np.max(np.abs(got-expected.numpy())))
    print('sharp nonzero flow FP32 compositor max_abs',err)
    assert err<.005

def test_pr18_mounted_webdataset(tmp_path):
    import hashlib
    from pilot_utils import mounted_dataset
    # Exact PR18 schema: underscore shard names, dotted member names,
    # optional labels on Tier B; pick one UID in each split.
    uids={}
    for i in range(100):
        uid=f'asset-{i}'
        v=int(hashlib.sha256(uid.encode()).hexdigest()[:8],16)%10==0
        uids.setdefault(v,uid)
    root=tmp_path/'nested'; root.mkdir()
    ref=np.zeros((128,128,4),np.uint8); ref[30:90,30:90]=[255,0,0,255]
    strip=np.concatenate([ref]*8,axis=1)
    def png(x):
        b=io.BytesIO(); Image.fromarray(x).save(b,format='PNG'); return b.getvalue()
    tarpath=root/'shard_0000.tar'
    with tarfile.open(tarpath,'w') as tar:
        for i,uid in enumerate(uids.values()):
            supervised=uid==uids[False]
            meta=dict(uid=uid,action=1,action_name='walk',tier='C' if supervised else 'B',has_part_mask=supervised,has_joints=supervised,has_torso=supervised)
            fields={'frame_0.png':png(ref),'frames_0_to_7.png':png(strip),'meta.json':json.dumps(meta).encode()}
            if supervised: fields.update({'part_mask_0.png':png((ref[:,:,3]>0).astype(np.uint8)),'joints_0.json':json.dumps([[.5,.5]]*9).encode(),'torso_inpaint_0.png':png(ref)})
            for name,blob in fields.items():
                info=tarfile.TarInfo(f'{i:09d}.{name}'); info.size=len(blob); tar.addfile(info,io.BytesIO(blob))
    (root/'LICENSE_MANIFEST.json').write_text(json.dumps(dict(assets=[dict(uid=uid,license='CC0-1.0') for uid in uids.values()])))
    index=dict(schema_version=1,status='complete',ready_to_freeze=True,total_samples=2,shards=[dict(name=tarpath.name,bytes=tarpath.stat().st_size,sha256=hashlib.sha256(tarpath.read_bytes()).hexdigest())])
    (root/'dataset_index.json').write_text(json.dumps(index))
    assert mounted_dataset(tmp_path,expected_shards=1)==root
    a,b=t.Sprites(root),t.Sprites(root,True)
    assert a[0][-1].tolist()==[True]*3 and b[0][-1].tolist()==[False]*3
    assert a.tiers==['C'] and b.tiers==['B']
    assert b[0][1].shape==(8,4,128,128)
    assert b[0][3].count_nonzero()==0 and b[0][4].count_nonzero()==0 and b[0][5].max()==-1
    index['ready_to_freeze']=False; (root/'dataset_index.json').write_text(json.dumps(index))
    import pytest
    with pytest.raises(ValueError): mounted_dataset(tmp_path,expected_shards=1)

def test_masked_auxiliary_gradients():
    from model_pro import DIYPets2DPro,DIYPets2DProConfig,DINOv2SemanticBridge
    from flow_matching import JiTFlowMatchingLoss
    torch.set_num_threads(2); torch.manual_seed(42)
    cfg=DIYPets2DProConfig.tiny_ci(); model=DIYPets2DPro(cfg).train()
    bridge=DINOv2SemanticBridge(cfg.dino_dim,False)
    criterion=JiTFlowMatchingLoss(w_repa=0)
    ref=torch.full((1,4,128,128),-1.); ref[:,:,32:96,32:96]=1
    target=ref[:,None].repeat(1,8,1,1,1)
    args=(model,bridge,ref,target,torch.tensor([1]),(ref[:,3]>0).long(),torch.zeros(1,9,128,128),ref)
    out=criterion(*args,supervision=torch.zeros(1,3,dtype=torch.bool))
    assert all(out[k]==0 for k in ('loss_part','loss_joint','loss_torso'))
    out['loss'].backward()
    for head in (model.part_head,model.joint_head,model.torso_head):
        assert all(p.grad is not None and p.grad.count_nonzero()==0 for p in head.parameters())
    assert model.pixel_head.synth_out.weight.grad.abs().sum()>0
    model.zero_grad(set_to_none=True)
    out=criterion(*args,supervision=torch.tensor([[True,False,True]]))
    assert out['loss_part']>0 and out['loss_torso']>0 and out['loss_joint']==0
    out['loss'].backward()
    assert model.part_head.weight.grad.abs().sum()>0
    assert model.joint_head.weight.grad.count_nonzero()==0
    assert model.torso_head.weight.grad.abs().sum()>0

def test_tier_sampler_rank_partition_and_cap():
    from tier_sampler import TierBalancedSampler,resume_compatible
    from collections import Counter
    tiers=['A']*112+['B']*9+['C']*12000
    a=TierBalancedSampler(tiers,2,0,seed=37); b=TierBalancedSampler(tiers,2,1,seed=37)
    assert a.counts=={'A':2240,'B':180,'C':9702}
    assert len(a)==len(b)==6061
    for epoch in (0,1,7):
        a.set_epoch(epoch); b.set_epoch(epoch)
        p,q=list(a),list(b)
        draw=[i for pair in zip(p,q) for i in pair]
        assert tuple(draw)==a.global_indices()==b.global_indices()
        assert Counter(tiers[i] for i in draw)==a.counts
        repeats=Counter(draw)
        assert max(repeats.values())<=20
        assert all(repeats[i]==20 for i in range(112,121))
        # Equal full and partial batch shapes on both ranks.
        assert [len(p[i:i+16]) for i in range(0,len(p),16)]==[len(q[i:i+16]) for i in range(0,len(q),16)]
        same=TierBalancedSampler(tiers,2,0,seed=37); same.set_epoch(epoch)
        assert list(same)==p
    a.set_epoch(0); first=list(a); a.set_epoch(1); assert first!=list(a)
    assert resume_compatible(a.contract,b.contract,False)
    assert not resume_compatible(None,a.contract,False)
    assert not resume_compatible(a.contract,TierBalancedSampler(tiers,2,0,cap=10).contract,False)

def test_tier_sampler_missing_tiers_and_legacy():
    import pytest
    from collections import Counter
    from torch.utils.data import DistributedSampler
    from tier_sampler import TierBalancedSampler,parse_weights,resume_compatible
    for rank in (0,1):
        tiers=['C']*101
        a=TierBalancedSampler(tiers,2,rank,seed=19)
        legacy=DistributedSampler(tiers,num_replicas=2,rank=rank,seed=19)
        for epoch in (0,4):
            a.set_epoch(epoch); legacy.set_epoch(epoch)
            assert list(a)==list(legacy)
        assert a.counts=={'A':0,'B':0,'C':102} and resume_compatible(None,a.contract,a.legacy)
    tiers=['A']*100+['C']*100
    a=TierBalancedSampler(tiers,2,0)
    assert a.counts=={'A':82,'B':0,'C':118}
    assert TierBalancedSampler(tiers,2,0,weights='A=1,B=1,C=0').counts=={'A':100,'B':0,'C':0}
    a=TierBalancedSampler(['B']*3,2,0,cap=1)
    assert len(a)==1 and max(Counter(a.global_indices()).values())==1
    for bad in ('A=1,B=2','A=1,A=2,C=3','A=-1,B=1,C=1','A=0,B=0,C=0','A=nan,B=1,C=1'):
        with pytest.raises(ValueError): parse_weights(bad)
    with pytest.raises(ValueError): TierBalancedSampler(['C'],2,0,cap=1)

def test_mixed_tier_backward():
    from model_pro import DIYPets2DPro,DIYPets2DProConfig,DINOv2SemanticBridge
    from flow_matching import JiTFlowMatchingLoss
    torch.set_num_threads(2); torch.manual_seed(321)
    # Reduced attention heads keep a real three-sequence CPU minibatch bounded.
    cfg=DIYPets2DProConfig(channels=(8,16,32,64),attn_heads=(1,1,1,2),blocks_per_stage=1,cond_dim=32,dino_dim=32,use_grad_checkpoint=False)
    model=DIYPets2DPro(cfg); bridge=DINOv2SemanticBridge(cfg.dino_dim,False); loss=JiTFlowMatchingLoss(w_repa=0)
    r=torch.full((3,4,128,128),-1.); r[:,:,32:96,32:96]=1
    seq=r[:,None].repeat(1,8,1,1,1); parts=(r[:,3]>0).long(); joints=torch.zeros(3,9,128,128)
    for flags in (torch.tensor([[True]*3,[False]*3,[True]*3]),torch.zeros(3,3,dtype=torch.bool)):
        model.zero_grad(set_to_none=True)
        out=loss(model,bridge,r,seq,torch.tensor([0,1,2]),parts,joints,r,supervision=flags,epoch=64,total_epochs=80)
        assert torch.isfinite(out['loss']) and torch.count_nonzero(out['aux_per_sample'][~flags])==0
        out['loss'].backward()
        assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters())
        for head in (model.part_head,model.joint_head,model.torso_head):
            assert bool(head.weight.grad.count_nonzero())==bool(flags.any())
        assert model.pixel_head.synth_out.weight.grad.abs().sum()>0
        assert all(p.grad is None for p in bridge.parameters())

def test_two_rank_tier_gradient_collective():
    # Real CPU process-group smoke: one rank has only Tier B and the other
    # supervised data; exercise the same ordered all-reduce as the trainer.
    import subprocess,sys
    from pathlib import Path
    subprocess.run([sys.executable,'-m','torch.distributed.run','--standalone','--nproc_per_node=2',str(Path(__file__).resolve()),'--tier-gloo-worker'],check=True,timeout=120)

def _tier_gloo_worker():
    import os
    import torch.distributed as dist
    from datetime import timedelta
    from model_pro import DIYPets2DPro,DIYPets2DProConfig,DINOv2SemanticBridge
    from flow_matching import JiTFlowMatchingLoss
    torch.set_num_threads(1); torch.manual_seed(123)
    dist.init_process_group('gloo',timeout=timedelta(seconds=45))
    try:
        rank=dist.get_rank()
        cfg=DIYPets2DProConfig(channels=(8,16,32,64),attn_heads=(1,1,1,2),blocks_per_stage=1,cond_dim=32,dino_dim=32,use_grad_checkpoint=False)
        model=DIYPets2DPro(cfg); bridge=DINOv2SemanticBridge(cfg.dino_dim,False)
        r=torch.full((1,4,128,128),-1.); r[:,:,32:96,32:96]=1
        flags=torch.full((1,3),rank==0,dtype=torch.bool)
        result=JiTFlowMatchingLoss(w_repa=0)(model,bridge,r,r[:,None].repeat(1,8,1,1,1),torch.tensor([rank]),(r[:,3]>0).long(),torch.zeros(1,9,128,128),r,supervision=flags,epoch=64,total_epochs=80)
        result['loss'].backward()
        assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters())
        if rank==1: assert model.part_head.weight.grad.count_nonzero()==0
        for p in model.parameters(): dist.all_reduce(p.grad); p.grad.div_(2)
        assert model.part_head.weight.grad.abs().sum()>0
        check=model.part_head.weight.grad.clone(); dist.broadcast(check,src=0); assert torch.equal(check,model.part_head.weight.grad)
        print('Gloo rank',rank,'mixed supervision gradient reduction PASS',flush=True)
    finally: dist.destroy_process_group()


def test_kaggle_extracted_shards_end_to_end(tmp_path):
    import hashlib, shutil, pytest
    from pilot_utils import mounted_dataset,find_dataset_mount
    from tier_sampler import TierBalancedSampler
    from model_pro import DIYPets2DPro,DIYPets2DProConfig,DINOv2SemanticBridge
    from flow_matching import JiTFlowMatchingLoss
    from torch.utils.data import DataLoader
    root=tmp_path/'datasets'/'mahajanshivam'/'diypets-2d-cc0-dataset'/'output'
    root.mkdir(parents=True)
    # Three training identities and a held-out identity for each tier.
    uids={False:[],True:[]}
    for i in range(200):
        uid=f'fixture-{i}'; v=int(hashlib.sha256(uid.encode()).hexdigest()[:8],16)%10==0
        uids[v].append(uid)
        if min(map(len,uids.values()))>=3: break
    r=np.zeros((128,128,4),np.uint8); r[30:90,30:90]=[255,0,0,255]
    def png(x):
        buf=io.BytesIO(); Image.fromarray(x).save(buf,format='PNG'); return buf.getvalue()
    image=png(r); strip=png(np.concatenate([r]*8,1)); mask=png((r[:,:,3]>0).astype(np.uint8))
    assets={}; records=[]; counts=dict.fromkeys('ABC',0)
    for i in range(24):
        path=root/f'shard_{i:04d}.tar'
        with tarfile.open(path,'w') as tar:
            for j in range(3 if i==0 else 1):
                k=i+24*j; tier='ABC'[k%3]; uid=uids[i>=21]['ABC'.index(tier)]
                # Include all tiers in training; the held-out shards use different IDs.
                assets[uid]=dict(uid=uid,license='CC0-1.0'); counts[tier]+=1
                supervised=tier!='B'
                meta=dict(uid=uid,tier=tier,action=1,action_name='walk',has_part_mask=supervised,has_joints=supervised,has_torso=supervised)
                fields={'frame_0.png':image,'frames_0_to_7.png':strip,'meta.json':json.dumps(meta).encode()}
                if supervised: fields.update({'part_mask_0.png':mask,'joints_0.json':json.dumps([[.5,.5]]*9).encode(),'torso_inpaint_0.png':image})
                for name,blob in fields.items():
                    info=tarfile.TarInfo(f'{k:09d}.{name}'); info.size=len(blob); tar.addfile(info,io.BytesIO(blob))
        records.append(dict(name=path.name,bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    (root/'LICENSE_MANIFEST.json').write_text(json.dumps(dict(assets=list(assets.values()))))
    index=dict(schema_version=1,status='complete',ready_to_freeze=True,total_samples=sum(counts.values()),tiers=counts,shards=records)
    (root/'dataset_index.json').write_text(json.dumps(index))
    mount=find_dataset_mount(tmp_path,'diypets-2d-cc0-dataset')
    assert mounted_dataset(mount)==root
    before=t.Sprites(root); val_before=t.Sprites(root,True)
    before_order=[(k,m) for _,k,m in before.items]; fingerprint=before.fingerprint()
    initial=TierBalancedSampler(before.tiers,2,0); initial.set_epoch(7)
    original_draw=list(initial)
    def unpack(i):
        path=root/f'shard_{i:04d}.tar'; folder=path.with_suffix(''); folder.mkdir()
        # Simulate Kaggle adding a nested prefix, and reverse filesystem insertion.
        with tarfile.open(path) as tar:
            for member in reversed(tar.getmembers()):
                out=folder/'nested'/'prefix'/member.name; out.parent.mkdir(parents=True,exist_ok=True)
                out.write_bytes(tar.extractfile(member).read())
        path.unlink()
    unpack(0)
    assert mounted_dataset(mount)==root
    mixed=t.Sprites(root); assert mixed.fingerprint()==fingerprint
    for i in range(1,24): unpack(i)
    assert not list(root.glob('*.tar'))
    assert mounted_dataset(mount)==root
    after=t.Sprites(root); val_after=t.Sprites(root,True)
    assert [(k,m) for _,k,m in after.items]==before_order
    assert after.fingerprint()==fingerprint and val_after.fingerprint()==val_before.fingerprint()
    assert after.tiers==before.tiers and set(after.tiers)==set('ABC')
    sampler=TierBalancedSampler(after.tiers,2,0); sampler.set_epoch(7)
    other=TierBalancedSampler(after.tiers,2,1); other.set_epoch(7)
    assert list(sampler)==original_draw and len(sampler)==len(other)
    # Use the actual extracted loader and balanced sampler to train one batch.
    batch=next(iter(DataLoader(after,batch_size=3,sampler=sampler,num_workers=0)))
    torch.set_num_threads(2); torch.manual_seed(12)
    cfg=DIYPets2DProConfig(channels=(8,16,32,64),attn_heads=(1,1,1,2),blocks_per_stage=1,cond_dim=32,dino_dim=32,use_grad_checkpoint=False)
    model=DIYPets2DPro(cfg); bridge=DINOv2SemanticBridge(cfg.dino_dim,False)
    result=t.forward(model,batch,torch.device('cpu'),bridge,JiTFlowMatchingLoss(w_repa=0),0,80,details=True)
    assert torch.isfinite(result['loss'])
    assert torch.count_nonzero(result['aux_per_sample'][~batch[-1]])==0
    result['loss'].backward()
    assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters())
    # Missing directory and missing member must fail, not fall back.
    missing=root/'shard_0023'; moved=root/'saved'; missing.rename(moved)
    with pytest.raises(ValueError): mounted_dataset(mount)
    moved.rename(missing)
    member=next((root/'shard_0000').rglob('*.frame_0.png')); member.unlink()
    with pytest.raises(ValueError): t.Sprites(root)

def test_scoped_kaggle_checkpoint_lookup(tmp_path):
    import pytest
    from pilot_utils import resolve_checkpoint,find_dataset_mount
    root=tmp_path/'datasets'/'mahajanshivam'/'diypets-2d-pilot-v1'; root.mkdir(parents=True)
    latest=root/'ckpt_latest.pt'; latest.write_bytes(b'latest')
    nested=root/'output'; nested.mkdir()
    best=nested/'ckpt_best_ema.pt'; best.write_bytes(b'best')
    unrelated=tmp_path/'diypets-2d-train'; unrelated.mkdir()
    (unrelated/'ckpt_latest.pt').write_bytes(b'unrelated')
    name='mahajanshivam/diypets-2d-pilot-v1'
    assert resolve_checkpoint(tmp_path,name,True)==best
    assert resolve_checkpoint(tmp_path,name,False)==latest
    best.unlink(); assert resolve_checkpoint(tmp_path,name,True)==latest
    latest.unlink(); best.write_bytes(b'best')
    assert resolve_checkpoint(tmp_path,name,True)==best
    with pytest.raises(ValueError): resolve_checkpoint(tmp_path,name,False)
    with pytest.raises(ValueError): resolve_checkpoint(tmp_path,'owner/missing',True)
    assert find_dataset_mount(tmp_path,'diypets-2d-cc0-dataset') is None
    (root/'ckpt_best_ema.pt').write_bytes(b'duplicate')
    with pytest.raises(ValueError): resolve_checkpoint(tmp_path,name,True)


def test_gpu_launch_contract_rejects_empty_and_invalid_inputs():
    import pytest
    from launch_config import validate_launch
    good=dict(dataset='ci-test/diypets-2d-cc0-dataset',resume='ci-test/diypets-2d-pilot-v1',warm_start=True,hours=10.5,allow_procedural_only=False,fresh_start=False)
    assert validate_launch(good)==[good['dataset'],good['resume']]
    for change in (
        dict(dataset='',resume='',warm_start=False,hours=3),
        dict(dataset=''),dict(resume=''),dict(dataset='https://kaggle.com/diypets-2d-cc0-dataset'),
        dict(dataset='/diypets-2d-cc0-dataset'),dict(dataset='owner/other'),
        dict(resume='owner/'),dict(resume='owner/a b'),dict(resume=good['dataset']),
        dict(hours=float('nan')),dict(hours=0),dict(hours=11),dict(warm_start='true'),
        dict(allow_procedural_only=True),dict(fresh_start=True),
    ):
        with pytest.raises(ValueError): validate_launch(dict(good,**change))
    assert validate_launch(dict(good,resume='',warm_start=False,fresh_start=True))==[good['dataset']]
    assert validate_launch(dict(good,dataset='',resume='',warm_start=False,fresh_start=True,allow_procedural_only=True))==[]
    with pytest.raises(ValueError): validate_launch(dict(good,dataset='',resume='',warm_start=False,fresh_start=True))

def test_gpu_pre_push_checks_actual_baked_script(tmp_path):
    import pytest
    from launch_config import verify_bundle
    cfg=dict(dataset='ci-test/diypets-2d-cc0-dataset',resume='ci-test/diypets-2d-pilot-v1',warm_start=True,hours=10.5,allow_procedural_only=False,fresh_start=False)
    meta=dict(code_file='run.py',dataset_sources=[cfg['dataset'],cfg['resume']],enable_gpu=True,is_private=True,machine_shape='NvidiaTeslaT4')
    def write(config=cfg,metadata=meta):
        (tmp_path/'run.py').write_text('def main(payload,config): pass\\nif __name__ == "__main__":\\n    main('+repr('encoded-fixture')+', '+repr(config)+')\\n')
        (tmp_path/'kernel-metadata.json').write_text(json.dumps(metadata))
    write()
    report=verify_bundle(tmp_path,cfg)
    assert report['DIYPETS_TRAINING_DATASET']==cfg['dataset'] and report['DIYPETS_RESUME_DATASET']==cfg['resume']
    assert report['DIYPETS_WARM_START'] is True and report['MAX_SESSION_HOURS']==10.5
    for changed in (dict(dataset_sources=[]),dict(dataset_sources=[cfg['dataset']]),dict(is_private=False),dict(enable_gpu=False)):
        write(metadata=dict(meta,**changed))
        with pytest.raises(ValueError): verify_bundle(tmp_path,cfg)
    write(config=dict(cfg,hours=3))
    with pytest.raises(ValueError): verify_bundle(tmp_path,cfg)
    write(config=dict(cfg,warm_start=False))
    with pytest.raises(ValueError): verify_bundle(tmp_path,cfg)
    write(config=dict(cfg,dataset='',resume='',warm_start=False,hours=3),metadata=dict(meta,dataset_sources=[]))
    with pytest.raises(ValueError): verify_bundle(tmp_path,cfg)

def test_packager_missing_datasets_fails_before_mutation():
    import os, subprocess, sys
    from pathlib import Path
    kernel=Path(__file__).resolve().parent/'kaggle'
    paths=[kernel/'run.py',kernel/'kernel-metadata.json']
    original=[p.read_bytes() for p in paths]
    env=dict(os.environ)
    for name in ('DIYPETS_TRAINING_DATASET','DIYPETS_RESUME_DATASET'): env.pop(name,None)
    result=subprocess.run([sys.executable,str(kernel/'build_kernel.py'),'--username','ci-test'],env=env,capture_output=True,text=True)
    assert result.returncode!=0 and 'DIYPETS_TRAINING_DATASET is required' in result.stderr
    assert [p.read_bytes() for p in paths]==original

if __name__=='__main__':
    import sys
    if '--tier-gloo-worker' in sys.argv: _tier_gloo_worker()
