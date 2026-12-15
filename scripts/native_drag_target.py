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


def registered_grab(before, after, r1, r2, region):
    """Find a fresh visible interior point in a tightly bracketed capture.

    The separate artwork oracle still validates the sprite. This helper only
    registers the grab, avoiding expensive artwork matching between capture
    and input. Reject moving or off-output bounds rather than guessing.
    """
    l,t,r,b=region
    for x,y,w,h in (r1,r2):
        if not (w>0 and h>0 and l<=x and t<=y and x+w<=r and y+h<=b):
            raise AssertionError('grab window not fully on source output')
    if r1[2:]!=r2[2:] or max(abs(r1[0]-r2[0]),abs(r1[1]-r2[1]))>4:
        raise AssertionError('grab window moved during capture')
    ox,oy=interior_grab(before,after,r2)
    return r2[0]+ox,r2[1]+oy
