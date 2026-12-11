"""Independent source-artwork oracle for Windows bottom-anchored squash/stretch.
No thresholds are relaxed: the additional transform must match more tightly.
"""
import numpy as np


def squash_frame(frame, scale_x, scale_y):
    """Nearest-neighbor inverse mapping from src/squash.rs; transparent outside."""
    h,w=frame.shape[:2]
    cx=(w-1)*.5
    bottom=h-1
    xx=np.floor(cx+(np.arange(w)-cx)/scale_x+.5).astype(int)
    yy=np.floor(bottom+(np.arange(h)-bottom)/scale_y+.5).astype(int)
    result=frame[np.clip(yy,0,h-1)[:,None],np.clip(xx,0,w-1)[None,:]].copy()
    result[(yy[:,None]<0)|(yy[:,None]>=h)|(xx[None,:]<0)|(xx[None,:]>=w)]=0
    return result


def match_squashed_artwork(before,after,rect,tiles):
    x,y,w,h=rect
    a=np.asarray(before.crop((x,y,x+w,y+h)).convert('RGB'),dtype=np.float32)
    b=np.asarray(after.crop((x,y,x+w,y+h)).convert('RGB'),dtype=np.float32)
    observed=np.max(np.abs(a-b),axis=2)>12
    oy,ox=np.where(observed)
    if not len(ox):
        raise AssertionError('no foreground for squash oracle')
    def score(frame):
        alpha=frame[:,:,3:4]/255.0
        expected=frame[:,:,:3]*alpha+a*(1-alpha)
        expected_mask=np.max(np.abs(expected-a),axis=2)>12
        union=observed|expected_mask
        count=int(union.sum())
        if not count:
            return 0.,0.,255.
        iou=float((expected_mask&observed).sum()/count)
        error=float(np.abs(expected-b)[union].mean())
        return iou-error/255,iou,error
    ranked=[]
    for idx,tile in tiles:
        sy=np.arange(h)*tile.shape[0]//h
        sx=np.arange(w)*tile.shape[1]//w
        for mirrored in (False,True):
            tx=tile.shape[1]-1-sx if mirrored else sx
            frame=tile[sy[:,None],tx[None,:]].astype(np.float32)
            ty,tx=np.where(frame[:,:,3]>12)
            if not len(tx):
                continue
            # Use observed dimensions only to propose a narrow set of scales.
            # Translation is forbidden. Springs stretch one axis while squashing
            # the other; the range comes from SquashSpring::step.
            ex=(ox.max()-ox.min()+1)/(tx.max()-tx.min()+1)
            ey=(h-1-oy.min())/max(1,h-1-ty.min())
            if not (.72<=ex<=1.33 and .72<=ey<=1.33):
                continue
            ranked.append((score(frame)[0],idx,mirrored,frame,ex,ey))
    best=None
    for _,idx,mirrored,frame,ex,ey in sorted(ranked,key=lambda v:v[0],reverse=True)[:12]:
        for sx in np.arange(max(.75,ex-.03),min(1.30,ex+.03)+.001,.01):
            for sy in np.arange(max(.75,ey-.03),min(1.30,ey+.03)+.001,.01):
                if abs(sx+sy-2)>.06:
                    continue
                value,iou,error=score(squash_frame(frame,sx,sy))
                if best is None or value>best['score']:
                    best={'frame':idx,'mirrored':mirrored,'mask_iou':iou,'mean_rgb_error':error,'score':value,'squash_scale':[float(sx),float(sy)]}
    if best is None or best['mask_iou']<.90 or best['mean_rgb_error']>20:
        raise AssertionError(f'squashed source artwork mismatch: {best}')
    return best


def test_controls():
    from PIL import Image
    tile=np.zeros((128,128,4),dtype=np.uint8)
    tile[30:112,32:96]=[20,50,110,255]
    tile[45:72,12:32]=[190,70,80,255]
    tile[55:73,96:112]=[40,210,100,255]
    tile[37:53,60:79]=[230,190,30,255]
    bg=Image.new('RGBA',(128,128),(226,176,106,255))
    good=Image.alpha_composite(bg,Image.fromarray(squash_frame(tile,1.06,.94)))
    assert match_squashed_artwork(bg,good,(0,0,128,128),[(0,tile)])['mask_iou']>=.90
    clipped=good.copy();clipped.paste((226,176,106,255),(0,0,32,128))
    wrong=good.copy();wrong.paste((250,250,250,255),(40,45,85,100))
    displaced=bg.copy();displaced.alpha_composite(Image.fromarray(squash_frame(tile,1.06,.94)),(0,-18))
    for img in (bg,clipped,wrong,displaced,Image.new('RGBA',bg.size,'black')):
        try:match_squashed_artwork(bg,img,(0,0,128,128),[(0,tile)])
        except AssertionError:pass
        else:raise AssertionError('squash oracle accepted defect')
    print('Squash oracle: positive and five negative controls passed')


if __name__=='__main__':
    test_controls()
