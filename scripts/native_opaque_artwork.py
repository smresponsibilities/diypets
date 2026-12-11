"""Check opaque artwork on changing native desktops without a fixed backdrop."""
import numpy as np
from PIL import Image


def opaque_artwork(image, rect, tiles):
    x,y,w,h=rect
    if min(x,y)<0 or w<8 or h<8 or x+w>image.width or y+h>image.height:
        raise AssertionError('invalid native bounds during system transition')
    actual=np.asarray(image.crop((x,y,x+w,y+h)).convert('RGB'),dtype=np.int16)
    best=None
    for idx,tile in tiles:
        sy=np.arange(h)*tile.shape[0]//h
        sx=np.arange(w)*tile.shape[1]//w
        for mirrored in (False,True):
            tx=tile.shape[1]-1-sx if mirrored else sx
            frame=tile[sy[:,None],tx[None,:]]
            mask=frame[:,:,3]>=250
            if int(mask.sum())<64:
                continue
            expected=frame[:,:,:3][mask].astype(np.int16)
            # Require several colors: matching a uniform blank rectangle is insufficient.
            if len(np.unique(expected//32,axis=0))<4:
                continue
            error=np.abs(expected-actual[mask]).mean(axis=1)
            agreement=float((error<=38).mean())
            mae=float(error.mean())
            candidate={'frame':idx,'mirrored':mirrored,'agreement':agreement,'mean_rgb_error':mae}
            if best is None or (agreement,-mae)>(best['agreement'],-best['mean_rgb_error']):
                best=candidate
    if best is None or best['agreement']<.82 or best['mean_rgb_error']>30:
        raise AssertionError(f'no opaque source artwork in native desktop capture: {best}')
    return best


def test_controls():
    tile=np.zeros((64,64,4),dtype=np.uint8)
    for i,c in enumerate(([20,50,100,255],[220,150,20,255],[180,30,120,255],[30,180,90,255])):
        tile[12:52,12+i*10:22+i*10]=c
    bg=Image.new('RGBA',(120,100),(83,91,112,255))
    good=bg.copy()
    good.alpha_composite(Image.fromarray(tile),(20,10))
    assert opaque_artwork(good,(20,10,64,64),[(0,tile)])['agreement']==1
    bad=[bg,Image.new('RGBA',bg.size,'black'),Image.new('RGBA',bg.size,'white')]
    clipped=good.copy();clipped.paste((83,91,112,255),(20,10,52,74));bad.append(clipped)
    for img in bad:
        try: opaque_artwork(img,(20,10,64,64),[(0,tile)])
        except AssertionError: pass
        else: raise AssertionError('invalid artwork accepted')
    print('transition artwork: positive and four negative controls passed')


if __name__=='__main__':
    test_controls()
