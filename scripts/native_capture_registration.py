"""Register real desktop captures to a moving native window without relaxing the pixel oracle."""
import sys
import numpy as np
from native_visual_oracle import compare_crop, match_artwork


class RegistrationError(AssertionError):
    """Capture timing could not establish a trustworthy native window rectangle."""


class VisualDefect(AssertionError):
    """Conclusive visual defect; unlike registration races, never retry it away."""


def reject_opaque_rectangle(observed, origin, r1, r2, margin=2):
    """Detect a near-solid native-sized rectangle anywhere in the bounded sweep."""
    lx, ly = origin
    w, h = r1[2:]
    if w < 8 or h < 8 or w > observed.shape[1] or h > observed.shape[0]:
        return
    integral = np.pad(observed.astype(np.int32), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    count = integral[h:, w:] - integral[:-h, w:] - integral[h:, :-w] + integral[:-h, :-w]
    # Restrict candidates to the native bounds sweep, not unrelated screen pixels.
    x0 = max(0, min(r1[0], r2[0]) - margin - lx)
    y0 = max(0, min(r1[1], r2[1]) - margin - ly)
    x1 = min(count.shape[1], max(r1[0], r2[0]) + margin - lx + 1)
    y1 = min(count.shape[0], max(r1[1], r2[1]) + margin - ly + 1)
    if x0 < x1 and y0 < y1 and np.any(count[y0:y1, x0:x1] >= .94 * w * h):
        raise VisualDefect("near-opaque rectangle in moving native window sweep")


def registered_capture(before, after, r1, r2, tiles):
    """Return (pixel rect, pixel statistics, matched source frame).

    Bracket each capture with two native bounds reads. When moving, infer the
    position from captured pixels and source-mask bounds, constrained to the
    native sweep plus a two-pixel compositor rounding allowance. The existing
    alpha/corner/artwork thresholds remain unchanged.
    """
    r1, r2 = tuple(r1), tuple(r2)
    if r1[2:] != r2[2:] or before.size != after.size:
        raise RegistrationError("size changed during capture")
    sw, sh = after.size
    for x, y, w, h in (r1, r2):
        if min(x, y) < 0 or x + w > sw or y + h > sh:
            raise VisualDefect(f"native window offscreen: {(x, y, w, h)} on {(sw, sh)}")
    if r1 == r2:
        stats=compare_crop(before,after,r1)
        try:
            art=match_artwork(before,after,r1,tiles)
        except AssertionError:
            if sys.platform!="win32":
                raise
            # Actual Windows runner applies a bottom-anchored squash after
            # scaling. Keep original alpha/bounds checks and stricter fallback.
            from native_squash_oracle import match_squashed_artwork
            art=match_squashed_artwork(before,after,r1,tiles)
        return r1,stats,art
    w, h = r1[2:]
    if max(abs(r1[0]-r2[0]), abs(r1[1]-r2[1])) > min(w, h)//2:
        raise RegistrationError("native bounds moved too far during capture")
    margin = 2
    lx, ly = max(0, min(r1[0],r2[0])-margin), max(0,min(r1[1],r2[1])-margin)
    rx, ry = min(sw,max(r1[0],r2[0])+w+margin), min(sh,max(r1[1],r2[1])+h+margin)
    a = np.asarray(before.crop((lx,ly,rx,ry)).convert('RGB'),dtype=np.int16)
    b = np.asarray(after.crop((lx,ly,rx,ry)).convert('RGB'),dtype=np.int16)
    observed = np.max(np.abs(a-b),axis=2)>12
    reject_opaque_rectangle(observed, (lx, ly), r1, r2, margin)
    yy,xx = np.where(observed)
    if not len(xx):
        raise RegistrationError('no foreground in native swept region')
    ox,oy = lx+int(xx.min()),ly+int(yy.min())
    # Bounds-based proposals, then exact existing artwork comparison. Do not
    # search unrelated desktop regions or accept a foreground outside the window.
    proposals = {r1: dict(tiles), r2: dict(tiles)}
    for idx, tile in tiles:
        sy = np.arange(h)*tile.shape[0]//h
        sx = np.arange(w)*tile.shape[1]//w
        for mx in (sx, tile.shape[1]-1-sx):
            frame=tile[sy[:,None],mx[None,:]]
            fy,fx=np.where(frame[:,:,3]>12)
            if len(fx):
                rect=(ox-int(fx.min()),oy-int(fy.min()),w,h)
                proposals.setdefault(rect,{})[idx]=tile
    ranked=[]
    for rect,candidates in proposals.items():
        x,y,_,_=rect
        if not (min(r1[0],r2[0])-margin <= x <= max(r1[0],r2[0])+margin and min(r1[1],r2[1])-margin <= y <= max(r1[1],r2[1])+margin):
            continue
        if min(x,y)<0 or x+w>sw or y+h>sh:
            continue
        # Reject crops leaving captured foreground outside their window.
        ix,iy=x-lx,y-ly
        if ix<0 or iy<0 or ix+w>observed.shape[1] or iy+h>observed.shape[0]:
            continue
        outside=int(observed.sum())-int(observed[iy:iy+h,ix:ix+w].sum())
        if outside>2:
            continue
        try:
            stats=compare_crop(before,after,rect)
            art=match_artwork(before,after,rect,list(candidates.items()))
        except AssertionError:
            continue
        ranked.append((art['score'],rect,stats,art))
    if not ranked:
        raise RegistrationError('no source-artwork match inside the native swept region')
    _,rect,stats,art=max(ranked,key=lambda item:item[0])
    return rect,stats,art
