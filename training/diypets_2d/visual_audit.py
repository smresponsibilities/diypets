"""Visual audit: every repository mascot, raw and palette-locked cycles."""
import json
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import label,binary_fill_holes,binary_erosion
import torch
from model import ACTIONS,coordinates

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
def visual_audit(model,sprite_root,out,epoch,device,lock=True):
    from importlib import import_module
    sprite_frame=import_module('02_train_kaggle').sprite_frame
    paths=sorted(Path(sprite_root).glob('*.png')); out=Path(out)
    if not paths: raise RuntimeError('no real mascot sprites available')
    sheet=Image.new('RGBA',(128*8,128*len(paths)*len(ACTIONS)*(2 if lock else 1)),(35,35,35,255))
    model.eval(); reports={}; row=0
    for path in paths:
        ref=sprite_frame(path).to(device); reference=to_rgba(ref)
        for act,action in enumerate(ACTIONS):
            frames=[]; head=None
            for phase in torch.arange(8,device=device).float().div(8).split(2):
                rgba,parts,_,_=model(coordinates(ref[None].expand(len(phase),-1,-1,-1)),torch.full((len(phase),),act,dtype=torch.long,device=device),phase)
                if head is None:
                    ids=parts[0].argmax(0).cpu().numpy(); head=np.isin(ids,(2,3,4))
                frames.extend(to_rgba(f) for f in rgba)
            locked=[palette_lock(f,reference) for f in frames] if lock else []
            report={'raw':strict_metrics(frames,reference,head)}
            if lock: report['palette_locked']=strict_metrics(locked,reference,head)
            reports[path.stem+'/'+action]=report
            for cycle in ([frames,locked] if lock else [frames]):
                for i,f in enumerate(cycle): sheet.alpha_composite(Image.fromarray(f),(i*128,row*128))
                row+=1
            if action=='walk':
                save_gif(frames,out/f'val_{path.stem}_walk_raw.gif')
                save_gif(locked if lock else frames,out/f'val_{path.stem}_walk.gif')
    sheet.save(out/f'val_epoch_{epoch}.png')
    (out/f'val_epoch_{epoch}_invariants.json').write_text(json.dumps(reports,indent=2))
    print('real_mascot_audit:',json.dumps({k:{v:d['strict_pass'] for v,d in x.items()} for k,x in reports.items()}),flush=True)
    return reports
