import numpy as np
from PIL import Image
from native_drag_target import interior_grab

before=Image.new('RGB',(200,200),(224,160,92))
after=before.copy();after.paste((20,40,100),(40,80,74,120))
r=(30,40,128,128)
x,y=interior_grab(before,after,r)
assert 40+3<=r[0]+x<74-3 and 80+3<=r[1]+y<120-3
assert after.getpixel((r[0]+64,r[1]+64))==before.getpixel((r[0]+64,r[1]+64))
for img in (before,):
    try:interior_grab(before,img,r)
    except AssertionError:pass
    else:raise AssertionError('invisible target accepted')
thin=before.copy();thin.paste((20,40,100),(40,80,43,120))
try:interior_grab(before,thin,r)
except AssertionError:pass
else:raise AssertionError('thin outline accepted')
print('Drag target: transparent center, invisible and thin-outline controls passed')
