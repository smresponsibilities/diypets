import hashlib
import numpy as np
from PIL import Image
from native_capture_registration import registered_capture, RegistrationError, VisualDefect
from native_visual_oracle import motion, test_negative_controls


def art(i):
    a=np.zeros((64,64,4),dtype=np.uint8)
    a[12:50,14:50]=[20,40,100,255]
    a[22:33,5:14]=[230,15,10,255]
    a[50:55+i,18+i:30+i]=[90,200,20,255]
    a[50:59-i,35-i:44-i]=[90,200,20,255]
    return a

def scene(bg,tile,x,y):
    im=bg.convert('RGBA');im.alpha_composite(Image.fromarray(tile),(x,y));return im.convert('RGB')

bg=Image.new('RGB',(400,200),(224,160,92))
tiles=[(i,art(i)) for i in range(4)]
trace=[]
for i in range(24):
    x=20+i*7; y=80; tile=art(i%4)
    im=scene(bg,tile,x,y)
    r,s,a=registered_capture(bg,im,(x-5,y,64,64),(x+6,y,64,64),tiles)
    assert r==(x,y,64,64),(r,x)
    assert a['frame']==i%4
    trace.append({'rect':r,'artwork':a,'crop_hash':hashlib.sha256(im.crop((x,y,x+64,y+64)).tobytes()).hexdigest()})
print('24 moving synthetic captures:',motion(trace))
assert len(test_negative_controls())==10
for label,im,r1,r2 in [('missing',bg,(20,80,64,64),(32,80,64,64)),('wrong-position',scene(bg,art(0),100,80),(20,80,64,64),(32,80,64,64)),('black-rectangle',scene(bg,np.full((64,64,4),[0,0,0,255],dtype=np.uint8),25,80),(20,80,64,64),(32,80,64,64)),('offscreen',scene(bg,art(0),0,80),(-14,80,64,64),(-5,80,64,64))]:
    try: registered_capture(bg,im,r1,r2,tiles)
    except AssertionError: print('rejected',label)
    else: raise AssertionError(label)

# A conclusive opaque/offscreen frame must not be silently discarded as a timing race.
for label,im,r1,r2 in [
    ('moving-opaque',scene(bg,np.full((64,64,4),[0,0,0,255],dtype=np.uint8),25,80),(20,80,64,64),(32,80,64,64)),
    ('moving-offscreen',scene(bg,art(0),0,80),(-5,80,64,64),(2,80,64,64)),
]:
    try: registered_capture(bg,im,r1,r2,tiles)
    except VisualDefect: print('fatal defect correctly distinguished:',label)
    except RegistrationError: raise AssertionError('defect incorrectly retryable: '+label)
    else: raise AssertionError(label)
