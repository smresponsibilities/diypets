"""Find a robust native drag target inside visible sprite pixels."""
import numpy as np


def interior_grab(before, after, rect):
    x,y,w,h=rect
    if min(x,y)<0 or w<8 or h<8 or x+w>before.width or y+h>before.height or before.size!=after.size:
        raise AssertionError('invalid drag target bounds')
    a=np.asarray(before.crop((x,y,x+w,y+h)).convert('RGB'),dtype=np.int16)
    b=np.asarray(after.crop((x,y,x+w,y+h)).convert('RGB'),dtype=np.int16)
    mask=np.max(np.abs(a-b),axis=2)>24
    if not mask.any():
        raise AssertionError('no visible pixels for drag target')
    # Iteratively erode by one pixel. Choose the deepest interior of the
    # foreground, rather than a transparent bounding-box center or thin outline.
    depth=0
    while True:
        p=np.pad(mask,1,constant_values=False)
        eroded=(p[1:-1,1:-1]&p[:-2,1:-1]&p[2:,1:-1]&p[1:-1,:-2]&p[1:-1,2:])
        if not eroded.any():break
        mask=eroded
        depth+=1
    yy,xx=np.where(mask)
    i=int(np.argmin((xx-w/2)**2+(yy-h/2)**2))
    if depth<3:
        raise AssertionError('visible sprite has no sufficiently wide drag target')
    return int(xx[i]),int(yy[i])
