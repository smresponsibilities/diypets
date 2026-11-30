"""Visual audit: every repository mascot, raw and palette-locked cycles."""
import json,time
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from scipy.ndimage import label,binary_fill_holes,binary_erosion
import torch
from model import ACTIONS
from flow_matching import sample_animation_heun

def to_rgba(t):
    return (t.detach().float().clamp(0,1).permute(1,2,0).cpu().numpy()*255).round().astype(np.uint8)

def palette_lock(frame,reference):
    out=frame.copy(); opaque=out[:,:,3]>=128; out[:,:,3]=opaque.astype(np.uint8)*255
    colors=np.unique(reference[reference[:,:,3]>=128,:3],axis=0)
    if not len(colors): return out
    # Chunk to bound memory even for true-color sprites.
    p=out[opaque,:3].astype(np.int32); chosen=[]
    for i in range(0,len(p),256):
        q=p[i:i+256]; chosen.append(colors[((q[:,None]-colors[None].astype(np.int32))**2).sum(2).argmin(1)])
    if chosen: out[opaque,:3]=np.concatenate(chosen)
    edge=opaque&~binary_erosion(opaque); dark=colors[np.argmin(colors.astype(np.int32).sum(1))]
    out[edge,:3]=dark; out[~opaque,:3]=0
    return out

def strict_metrics(frames,reference,head):
    islands=[]; cracks=[]; bottoms=[]; smear=[]
    # Head smear proxy: minimum changed/missing reference head pixels after a
    # bounded integer translation. No predicted head => fail, never zero.
    yy,xx=np.nonzero(head&(reference[:,:,3]>=128))
    ref=reference[yy,xx,:3].astype(np.int16)
    for f in frames:
        m=f[:,:,3]>=128; labs,n=label(m); counts=np.bincount(labs.ravel())[1:]
        islands.append(int((counts>=2).sum())); cracks.append(int((binary_fill_holes(m)&~m).sum()))
        ys=np.where(m)[0]; bottoms.append(int(ys.max()) if len(ys) else -1)
        best=len(yy) if len(yy) else -1
        if len(yy):
            for dy in range(-8,9):
                for dx in range(-8,9):
                    y=yy+dy; x=xx+dx; valid=(y>=0)&(y<128)&(x>=0)&(x<128)
                    y=y[valid]; x=x[valid]
                    same=(f[y,x,3]>=128)&(f[y,x,:3].astype(np.int16)==ref[valid]).all(1)
                    best=min(best,len(yy)-int(same.sum()))
        smear.append(int(best))
    jitter=max(bottoms)-min(bottoms)
    return dict(islands=islands,crack_pixels=cracks,ground_jitter_px=jitter,head_mismatch_pixels=smear,strict_pass=all(x==1 for x in islands) and not any(cracks) and jitter==0 and all(x==0 for x in smear))

def save_gif(frames,path):
    imgs=[]
    for f in frames:
        # Composite on neutral background for portable GIF decoding on iOS.
        im=Image.new('RGBA',(128,128),(35,35,35,255)); im.alpha_composite(Image.fromarray(f)); imgs.append(im.convert('RGB'))
    imgs[0].save(path,save_all=True,append_images=imgs[1:],duration=125,loop=0,disposal=2)

@torch.no_grad()
def visual_audit(model,bridge,sprite_root,out,epoch,device,lock=True,deadline=float('inf'),early=False):
    from importlib import import_module
    sprite_frame=import_module('02_train_kaggle').sprite_frame
    paths=sorted(Path(sprite_root).glob('*.png')); out=Path(out)
    if not paths: raise RuntimeError('no real mascot sprites available')
    if early: paths=[p for p in paths if p.stem=='polar_bear']
    if epoch=='final': paths.sort(key=lambda p:(p.stem!='polar_bear',p.name))
    actions=('walk',) if early else ('walk','idle','hop'); row_height=148
    prefix='val_step_10' if early else ('val_final' if epoch=='final' else f'val_epoch_{epoch}')
    sheet=Image.new('RGBA',(8*128,row_height*len(paths)*len(actions)*(2 if lock else 1)),(35,35,35,255))
    draw=ImageDraw.Draw(sheet); model.eval(); reports={}; row=0
    for path in paths:
        ref=sprite_frame(path).to(device); reference=to_rgba(ref)
        for action in actions:
            if time.time()>=deadline:
                print('visual audit deadline; partial contact sheet',flush=True); break
            act=ACTIONS.index(action)
            with torch.autocast(device_type=device.type,dtype=torch.float16,enabled=device.type=='cuda'):
                result=sample_animation_heun(model,bridge,ref[None]*2-1,torch.tensor([act],device=device),num_steps=4 if early else 12,cfg_scale=2.5,seed=42)
            frames=[to_rgba(f) for f in result['frames_rgba_01'][0]]
            head=np.isin(result['part_logits'][0].argmax(0).cpu().numpy(),(2,3,4))
            locked=[palette_lock(f,reference) for f in frames] if lock else []
            report={'raw':strict_metrics(frames,reference,head)}
            if lock: report['palette_locked']=strict_metrics(locked,reference,head)
            reports[path.stem+'/'+action]=report
            for name,cycle in ([('raw',frames),('palette_locked',locked)] if lock else [('raw',frames)]):
                draw.text((5,row*row_height+2),f'{path.stem} | {action} | {name}',fill='white')
                for i,f in enumerate(cycle): sheet.alpha_composite(Image.fromarray(f),(i*128,row*row_height+20))
                row+=1
                if not early: save_gif(cycle,out/f'{prefix}_{path.stem}_{action}_{name}.gif')
            save_gif(locked if lock else frames,out/f'{prefix}_{path.stem}_{action}.gif')
        if time.time()>=deadline: break
        if epoch=='final' and row: sheet.crop((0,0,sheet.width,row*row_height)).save(out/f'{prefix}.png')
    if row: sheet.crop((0,0,sheet.width,row*row_height)).save(out/f'{prefix}.png')
    (out/f'{prefix}_invariants.json').write_text(json.dumps(reports,indent=2))
    print('real_mascot_audit:',json.dumps({k:{v:d['strict_pass'] for v,d in x.items()} for k,x in reports.items()}),flush=True)
    return reports

if __name__=='__main__':
    import argparse
    from model_pro import DIYPets2DPro,DIYPets2DProConfig,DINOv2SemanticBridge
    from pilot_utils import archive_previews
    p=argparse.ArgumentParser(); p.add_argument('--checkpoint',required=True); p.add_argument('--sprites',required=True); p.add_argument('--output',required=True); p.add_argument('--seconds',type=float,default=300)
    a=p.parse_args(); deadline=time.time()+a.seconds
    device=torch.device('cuda:0' if torch.cuda.is_available() else 'cpu')
    ck=torch.load(a.checkpoint,map_location='cpu',weights_only=True)
    cfg=DIYPets2DProConfig(**ck['config']); model=DIYPets2DPro(cfg).eval()
    model.load_state_dict(ck['ema']); epoch=ck['epoch']; steps=ck.get('steps'); del ck
    model.to(device); bridge=DINOv2SemanticBridge(cfg.dino_dim,True).to(device).eval()
    out=Path(a.output); out.mkdir(parents=True,exist_ok=True)
    (out/'val_final_checkpoint.json').write_text(json.dumps(dict(checkpoint=Path(a.checkpoint).name,epoch=epoch,steps=steps),indent=2))
    reports=visual_audit(model,bridge,a.sprites,out,'final',device,deadline=deadline)
    archive_previews(out,'final')
    if 'polar_bear/walk' not in reports: raise RuntimeError('final polar bear audit did not complete')
