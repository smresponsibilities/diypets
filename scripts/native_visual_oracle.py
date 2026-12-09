#!/usr/bin/env python3
"""Pixel oracles shared by the actual desktop test and isolated negative controls."""
import base64, io, xml.etree.ElementTree as ET
import numpy as np
from PIL import Image

def compare_crop(before, after, rect):
    x,y,w,h=rect
    if min(x,y)<0 or w<8 or h<8 or x+w>before.width or y+h>before.height:
        raise AssertionError(f"invalid/offscreen native bounds {rect}")
    if before.size != after.size:
        raise AssertionError("capture dimensions changed")
    a=np.asarray(before.crop((x,y,x+w,y+h)).convert("RGB"),dtype=np.int16)
    b=np.asarray(after.crop((x,y,x+w,y+h)).convert("RGB"),dtype=np.int16)
    d=np.max(np.abs(a-b),axis=2)>12
    coverage=float(d.mean())
    k=max(2,min(w,h)//24)
    corners=[float(c.mean()) for c in (d[:k,:k],d[:k,-k:],d[-k:,:k],d[-k:,-k:])]
    if not .015<coverage<.94:
        raise AssertionError(f"invisible or rectangular foreground: {coverage:.4f}")
    if max(corners)>.20:
        raise AssertionError(f"opaque corner(s): {corners}")
    yy,xx=np.where(d)
    return {"coverage":coverage,"corners":corners,"visible_bounds":[int(xx.min()),int(yy.min()),int(xx.max()+1),int(yy.max()+1)]}


def sprite_tiles(xml_path):
    root=ET.parse(xml_path).getroot()
    def value(name):
        return next(n.text for n in root.iter() if n.tag.lower()==name)
    png=Image.open(io.BytesIO(base64.b64decode(value("png")))).convert("RGBA")
    sheet=np.array(png)
    tx,ty=int(value("tilesx")),int(value("tilesy"))
    h,w=sheet.shape[0]//ty,sheet.shape[1]//tx
    tiles=[]
    for y in range(ty):
        for x in range(tx):
            tile=sheet[y*h:(y+1)*h,x*w:(x+1)*w].copy()
            rgb=tile[:,:,:3]
            keyed=((rgb==[255,0,255]).all(2)|(rgb==[0,0,255]).all(2))
            tile[keyed,3]=0
            if np.any(tile[:,:,3]):
                tiles.append((y*tx+x,tile))
    if not tiles:
        raise AssertionError("sprite pack contains no visible frames")
    return tiles

def match_artwork(before,after,rect,tiles):
    """Match captured native pixels to the decoded artwork and actual background.
    This is deliberately tolerant of compositor color rounding and small animation
    deformations; it is not a pixel-perfect test of every source animation.
    """
    x,y,w,h=rect
    a=np.asarray(before.crop((x,y,x+w,y+h)).convert("RGB"),dtype=np.float32)
    b=np.asarray(after.crop((x,y,x+w,y+h)).convert("RGB"),dtype=np.float32)
    observed=np.max(np.abs(a-b),axis=2)>12
    best=None
    for idx,tile in tiles:
        sy=np.arange(h)*tile.shape[0]//h
        sx=np.arange(w)*tile.shape[1]//w
        for mirrored in (False,True):
            tx=(tile.shape[1]-1-sx) if mirrored else sx
            frame=tile[sy[:,None],tx[None,:]].astype(np.float32)
            alpha=frame[:,:,3:4]/255.0
            expected=frame[:,:,:3]*alpha+a*(1-alpha)
            expected_mask=np.max(np.abs(expected-a),axis=2)>12
            union=np.logical_or(observed,expected_mask)
            n=int(union.sum())
            if not n: continue
            iou=float(np.logical_and(observed,expected_mask).sum()/n)
            error=float(np.abs(expected-b)[union].mean())
            score=iou-error/255
            if best is None or score>best["score"]:
                best={"frame":idx,"mirrored":mirrored,"mask_iou":iou,"mean_rgb_error":error,"score":score}
    if best is None or best["mask_iou"]<.68 or best["mean_rgb_error"]>38:
        raise AssertionError(f"captured sprite does not match source artwork: {best}")
    return best

def motion(trace):
    if len(trace)<8:
        raise AssertionError("insufficient temporal evidence")
    xy=[tuple(t["rect"][:2]) for t in trace]
    if max(x for x,y in xy)-min(x for x,y in xy)<8 and max(y for x,y in xy)-min(y for x,y in xy)<8:
        raise AssertionError("native window did not move")
    if len({t["crop_hash"] for t in trace})<3:
        raise AssertionError("sprite animation frozen")
    if all("artwork" in t for t in trace) and len({t["artwork"]["frame"] for t in trace})<2:
        raise AssertionError("captured movement did not demonstrate distinct source animation frames")
    return {"distinct_positions":len(set(xy)),"distinct_crops":len({t["crop_hash"] for t in trace})}

def test_negative_controls():
    bg=Image.new("RGB",(80,80),(224,160,92))
    good=bg.copy()
    good.paste((20,40,100),(25,25,55,55))
    compare_crop(bg,good,(10,10,60,60))
    rejected=[]
    for name,after,rect in [
        ("missing",bg,(10,10,60,60)),
        ("opaque_black",Image.new("RGB",(80,80)),(10,10,60,60)),
        ("opaque_white",Image.new("RGB",(80,80),"white"),(10,10,60,60)),
        ("offscreen",good,(-1,10,60,60)),
        ("clipped_corner",good,(25,25,30,30)),
    ]:
        try: compare_crop(bg,after,rect)
        except AssertionError: rejected.append(name)
        else: raise AssertionError(f"negative control accepted: {name}")
    good_trace=[{"rect":[i*3,0,60,60],"crop_hash":str(i%4)} for i in range(12)]
    motion(good_trace)
    for name,trace in [("stationary",[dict(t,rect=[0,0,60,60]) for t in good_trace]),("frozen",[dict(t,crop_hash="same") for t in good_trace])]:
        try: motion(trace)
        except AssertionError: rejected.append(name)
        else: raise AssertionError(f"negative control accepted: {name}")
    # A real mask with a missing extremity still has transparent corners:
    # compare to artwork, not just the bounding rectangle.
    bg2=Image.new("RGB",(60,60),(224,160,92))
    tile=np.zeros((60,60,4),dtype=np.uint8)
    tile[15:45,15:45]=[20,40,100,255]
    tile[25:35,5:15]=[20,40,100,255]
    tile[25:35,45:55]=[20,40,100,255]
    good2=Image.alpha_composite(bg2.convert("RGBA"),Image.fromarray(tile)).convert("RGB")
    match_artwork(bg2,good2,(0,0,60,60),[(0,tile)])
    clipped=good2.copy()
    clipped.paste((224,160,92),(0,0,18,60))
    clipped.paste((224,160,92),(42,0,60,60))
    wrong=Image.new("RGBA",(60,60))
    wrong.paste((255,255,255,255),(15,15,45,45))
    wrong=Image.alpha_composite(bg2.convert("RGBA"),wrong).convert("RGB")
    for name,img in [("missing_extremities",clipped),("wrong_artwork",wrong)]:
        try: match_artwork(bg2,img,(0,0,60,60),[(0,tile)])
        except AssertionError: rejected.append(name)
        else: raise AssertionError(f"artwork negative control accepted: {name}")
    # Half-alpha foreground over a different color must match the predicted blend.
    partial=np.zeros((60,60,4),dtype=np.uint8)
    partial[10:50,10:50]=[240,20,30,128]
    correct=Image.alpha_composite(bg2.convert("RGBA"),Image.fromarray(partial)).convert("RGB")
    match_artwork(bg2,correct,(0,0,60,60),[(0,partial)])
    opaque=bg2.copy()
    opaque.paste((240,20,30),(10,10,50,50))
    try: match_artwork(bg2,opaque,(0,0,60,60),[(0,partial)])
    except AssertionError: rejected.append("incorrect_alpha")
    else: raise AssertionError("incorrect alpha control accepted")
    return rejected

if __name__=="__main__":
    print("Rejected negative controls:",test_negative_controls())
