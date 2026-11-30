"""Compare actual web rig and both AI variants on the five bundled sprites.

Quality checks are strict when --strict is passed; mock output is not evidence
of trained model quality. Neutral pockets and eye contrast are conservative
proxies, not semantic ground truth.
"""
import argparse
import base64
from collections import deque
import io
import json
import os
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
import numpy as np
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[1]
PETS=("polar_bear","highland_cow","dog","goat","stegosaurus")
ACTIONS=("idle","walk","run","hop","sit","pet_react")
RIG_ACTION={"idle":"breathe","walk":"walk","run":"run","hop":"hop","sit":"sleep","pet_react":"pet"}

def tile0(pet):
    im=ET.parse(ROOT/"assets"/pet/"deskpet.xml").getroot().find("./Image")
    sheet=Image.open(io.BytesIO(base64.b64decode("".join(im.findtext("Png").split())))).convert("RGBA")
    return sheet.crop((0,0,sheet.width//int(im.findtext("TilesX") or 1),sheet.height//int(im.findtext("TilesY") or 1)))

def fit(im, scale=None):
    box=im.getchannel("A").getbbox()
    if not box:raise ValueError("empty sprite")
    im=im.crop(box)
    if scale is None:
        scale=max(1,min(4,120//im.width,108//im.height))
    if im.width*scale>128 or im.height*scale>112:
        # Already-upscaled tiles may be reduced by an exact integer block scale.
        g=grid(im)
        if g>1 and im.width%g==0 and im.height%g==0:
            smaller=im.resize((im.width//g,im.height//g),Image.Resampling.NEAREST)
            if smaller.resize(im.size,Image.Resampling.NEAREST).tobytes()==im.tobytes():return fit(smaller)
        # A 128px authored tile is already valid model input. Use an integral
        # placement with no resizing if there is not enough baseline margin.
        if im.width<=128 and im.height<=128:scale=1
        else:raise ValueError(f"native tile cannot fit without fractional resizing: {im.size}")
    im=im.resize((im.width*scale,im.height*scale),Image.Resampling.NEAREST)
    out=Image.new("RGBA",(128,128))
    out.paste(im,((128-im.width)//2,max(0,112-im.height)));return out

def grid(im):
    a=np.array(im);a[a[:,:,3]==0]=0
    h=np.any(a[:,1:]!=a[:,:-1],axis=2);v=np.any(a[1:]!=a[:-1],axis=2)
    xs=np.nonzero(h)[1]+1;ys=np.nonzero(v)[0]+1
    for s in (4,3,2):
        if len(xs)+len(ys)>=8 and len(set(xs%s))<=1 and len(set(ys%s))<=1:
            return s
    return 1

def components(mask):
    seen=np.zeros_like(mask,bool);out=[];h,w=mask.shape
    for y,x in zip(*np.nonzero(mask)):
        if seen[y,x]:continue
        q=deque([(y,x)]);seen[y,x]=True;pts=[]
        while q:
            a,b=q.popleft();pts.append((a,b))
            for c,d in ((a-1,b),(a+1,b),(a,b-1),(a,b+1)):
                if 0<=c<h and 0<=d<w and mask[c,d] and not seen[c,d]:
                    seen[c,d]=True;q.append((c,d))
        out.append(pts)
    return out

def enclosed(mask):
    return [c for c in components(mask) if not any(y in (0,127) or x in (0,127) for y,x in c)]

def eye_proxy(a, reference):
    # Upper-body high-contrast pairs. A proxy, not an eye detector.
    def score(z):
        ys,xs=np.nonzero(z[:,:,3]>=128)
        if not len(xs):return 0
        y0,y1=ys.min(),ys.min()+max(1,(ys.max()-ys.min())//2)
        v=z[y0:y1,:,:3].astype(np.float32).mean(2)
        opaque=z[y0:y1,:,3]>=128
        return int(((np.abs(v[:,1:]-v[:,:-1])>=100)&opaque[:,1:]&opaque[:,:-1]).sum())
    original=score(reference);actual=score(a)
    return {"source_pairs":original,"frame_pairs":actual,"pass":original==0 or actual>=max(1,int(original*.5))}

def inspect(im,reference):
    a=np.array(im);r=np.array(reference);fg=a[:,:,3]>=128
    islands=components(fg)
    holes=enclosed(~fg)
    rgb=a[:,:,:3].astype(np.int16)
    neutral=(rgb.max(2)-rgb.min(2)<=8)&(rgb.mean(2)>=115)&(rgb.mean(2)<=250)&fg
    # Only count enclosed neutral components (surrounded by foreground).
    # White fur is legitimate; exclude colors already present in reference.
    colors={tuple(c) for c in r[r[:,:,3]>=128,:3]}
    novel=neutral.copy()
    for y,x in zip(*np.nonzero(neutral)):
        if tuple(a[y,x,:3]) in colors:novel[y,x]=False
    pockets=0
    for c in components(novel):
        if all(0<y<127 and 0<x<127 and fg[y-1,x] and fg[y+1,x] and fg[y,x-1] and fg[y,x+1] for y,x in c):
            pockets+=1
    yy=np.nonzero(fg)[0]
    return {"grid_scale":grid(im),"grid_ok":grid(im)==grid(reference),
            "corners_clear":all(a[y,x,3]==0 for y,x in ((0,0),(0,127),(127,0),(127,127))),
            "neutral_pocket_proxy_count":pockets,"opaque_islands_ge2":sum(len(c)>=2 for c in islands),
            "opaque_specks":sum(len(c)==1 for c in islands),"micro_pinholes":sum(len(c)<=4 for c in holes),
            "foot_y":int(yy.max()) if len(yy) else None,"eye_contrast_proxy":eye_proxy(a,r)}

def metrics(frames,ref,action):
    rows=[inspect(f,ref) for f in frames]
    feet=[r["foot_y"] for r in rows if r["foot_y"] is not None]
    jitter=max(feet)-min(feet) if len(feet)==8 else None
    passed=all(r["grid_ok"] and r["corners_clear"] and r["neutral_pocket_proxy_count"]==0 and r["opaque_islands_ge2"]==1 and r["opaque_specks"]==0 and r["micro_pinholes"]==0 and r["eye_contrast_proxy"]["pass"] for r in rows)
    if action in ("walk","idle"):passed=passed and jitter is not None and jitter<=2
    return {"pass":passed,"foot_variance_px":jitter,"frames":rows}

def rig_frames(im,action):
    # Use the actual repository's pure-math engine, not a hand-coded imitation.
    code="""const fs=require('fs');const {buildAutoRig,renderRiggedFrame}=require('./docs/gif_maker.js');
const raw=new Uint8ClampedArray(Buffer.from(fs.readFileSync(0,'utf8'),'base64'));
const rig=buildAutoRig(raw,128,128,false,'auto');
const frames=Array.from({length:8},(_,i)=>Buffer.from(renderRiggedFrame(rig,process.argv[1],i,8)).toString('base64'));
console.log(JSON.stringify({w:rig.w,h:rig.h,scale:rig.blockScale||1,frames}));"""
    raw=subprocess.run(["node","-e",code,RIG_ACTION[action]],cwd=ROOT,input=base64.b64encode(im.tobytes()).decode(),capture_output=True,text=True,check=True)
    data=json.loads(raw.stdout);frames=[]
    # Keep the same common placement for all frames; never re-center each
    # frame independently (would hide real baseline jitter).
    native=[Image.frombytes("RGBA",(data["w"],data["h"]),base64.b64decode(f)) for f in data["frames"]]
    scale=min(grid(im),128//data["w"],128//data["h"])
    if scale<1:raise ValueError("rig cannot fit at integer scale")
    ref_bottom=im.getchannel("A").getbbox()[3]
    first=native[0].getchannel("A").getbbox()
    offset=(128-data["w"]*scale)//2,ref_bottom-first[3]*scale
    for f in native:
        out=Image.new("RGBA",(128,128))
        out.paste(f.resize((f.width*scale,f.height*scale),Image.Resampling.NEAREST),offset)
        frames.append(out)
    return frames

def strip(path):
    im=Image.open(path).convert("RGBA")
    if im.size!=(1024,128):raise ValueError("bad sprite strip")
    return [im.crop((128*i,0,128*(i+1),128)) for i in range(8)]

def checker(w,h):
    y,x=np.indices((h,w));a=np.where(((x//8+y//8)%2)[...,None],np.array([26,30,40,255]),np.array([40,45,56,255])).astype(np.uint8)
    return Image.fromarray(a,"RGBA")

def visuals(out,pet,action,variants):
    rows=[]
    for label,frames in variants.items():
        row=checker(1024,146)
        ImageDraw.Draw(row).text((4,2),label+" / "+action,fill="white")
        for i,f in enumerate(frames):row.alpha_composite(f,(128*i,18))
        rows.append(row)
    sheet=Image.new("RGBA",(1024,146*len(rows)))
    for i,r in enumerate(rows):sheet.paste(r,(0,146*i))
    gif=[]
    for i in range(8):
        frame=checker(384,146)
        for j,(name,frames) in enumerate(variants.items()):
            ImageDraw.Draw(frame).text((j*128+3,2),name,fill="white")
            frame.alpha_composite(frames[i],(j*128,18))
        gif.append(frame.convert("RGB").quantize(colors=256))
    gif[0].save(out/f"preview_{pet}_{action}.gif",save_all=True,append_images=gif[1:],duration=140,loop=0,disposal=2,optimize=False)
    return sheet

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--creator",type=Path,required=True);p.add_argument("--model-dir",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--actions",nargs="+",choices=ACTIONS,default=list(ACTIONS));p.add_argument("--strict",action="store_true")
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((a.model_dir/"model_manifest.json").read_text())
    mock=manifest["models"]["diypets-2d-pro"]["file"].startswith("tiny_")
    report={"mock":mock,"quality_proxies":["neutral pockets","eye contrast"],"mascots":{}}
    for pet in PETS:
        ref=fit(tile0(pet));path=a.out/f"{pet}_input.png";ref.save(path)
        records={};sheets=[]
        for action in a.actions:
            run=a.out/pet/action
            subprocess.run([str(a.creator.resolve()),"animate-ai","--input",str(path),"--model-dir",str(a.model_dir),"--action",action,"--palette-lock","--grid-lock","--outline-lock","--baseline-lock","--out-dir",str(run)],check=True)
            variants={"Pure math":rig_frames(ref,action),"Raw AI":strip(run/"raw_strip.png"),"Palette AI":strip(run/"sprite_strip.png")}
            records[action]={k:metrics(v,ref,action) for k,v in variants.items()}
            sheets.append(visuals(a.out,pet,action,variants))
        report["mascots"][pet]=records
        full=Image.new("RGBA",(1024,sum(s.height for s in sheets)));y=0
        for s in sheets:full.paste(s,(0,y));y+=s.height
        full.resize((full.width*4,full.height*4),Image.Resampling.NEAREST).save(a.out/f"contact_sheet_{pet}.png")
    (a.out/"summary.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    lines=["# DIYPets 2D benchmark",f"Mock bundle: {mock}","", "| Mascot | Action | Pure math | Raw AI | Palette AI |","|---|---|---|---|---|"]
    for pet,actions in report["mascots"].items():
        for action,variants in actions.items():lines.append("| "+" | ".join([pet,action]+["PASS" if x["pass"] else "FAIL" for x in variants.values()])+" |")
    (a.out/"summary.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    if a.strict:
        if mock:raise SystemExit("mock models cannot certify trained quality")
        if not all(v["pass"] for actions in report["mascots"].values() for variants in actions.values() for v in variants.values()):raise SystemExit("quality gate failed")
if __name__=="__main__":main()
