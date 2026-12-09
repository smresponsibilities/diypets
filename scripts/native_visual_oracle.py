#!/usr/bin/env python3
"""Pixel oracles shared by the actual desktop test and isolated negative controls."""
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

def motion(trace):
    if len(trace)<8:
        raise AssertionError("insufficient temporal evidence")
    xy=[tuple(t["rect"][:2]) for t in trace]
    if max(x for x,y in xy)-min(x for x,y in xy)<8 and max(y for x,y in xy)-min(y for x,y in xy)<8:
        raise AssertionError("native window did not move")
    if len({t["crop_hash"] for t in trace})<3:
        raise AssertionError("sprite animation frozen")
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
    return rejected

if __name__=="__main__":
    print("Rejected negative controls:",test_negative_controls())
