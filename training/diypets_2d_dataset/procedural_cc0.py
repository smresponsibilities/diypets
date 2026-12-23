"""Deterministic orthographic parametric 3D renderer; optional Blender asset adapter.
Logical coordinates x=forward, y=up, z=near (Blender x,z,-y).
The procedural renderer is analytic, so offline generation does not require bpy.
"""
import math
import hashlib
import json
import numpy as np
from PIL import Image

PARTS=('bg','torso','head','snout','ears','near_front_leg','far_front_leg','near_back_leg','far_back_leg','tail')
ACTIONS=('idle','walk','run','hop','sit','pet_react')
STYLES=('pixel','pixel96','pixel128','cel','soft')
N=128
X,Y=np.meshgrid((np.arange(N)+.5-N/2)/72,(112-np.arange(N)-.5)/72)
PALETTE=np.array([[0,0,0],[240,160,65],[100,200,250],[245,220,160],[230,120,190],[90,240,110],[30,110,45],[250,110,95],[125,40,40],[160,100,240]],np.uint8)
CC0='CC0-1.0'

def character(seed):
    r=np.random.default_rng(seed)
    return dict(seed=seed, biped=bool(seed%3==0), body=r.uniform(.27,.48), head=r.uniform(.15,.24), ear=r.uniform(.06,.19), tail=r.uniform(.09,.25), leg=r.uniform(.13,.23), color=r.integers(65,225,3).tolist(), accent=r.integers(85,245,3).tolist(), fur=int(r.integers(0,4)), horns=int(r.integers(0,4)), ear_kind=int(r.integers(0,3)), pattern=int(r.integers(0,4)), paw=int(r.integers(0,3)), outline=int(r.integers(1,3)), colors=int(r.integers(8,25)), eye=float(r.uniform(.75,1.25)))

def geometry(c,action,phase):
    a=2*math.pi*phase; b=c['body']; h=c['head']; leg=c['leg']; bip=c['biped']; lift=.13*max(0,math.sin(a)) if action=='hop' else (.04*abs(math.sin(a)) if action=='run' else 0)
    sway=.018*math.sin(a) if action=='idle' else (.04*math.sin(a) if action=='pet_react' else 0)
    base=leg*2+.14+lift-(.15*(1-math.cos(a))/2 if action=='sit' else 0); headx=.14 if bip else b*.65; heady=base+(.20 if bip else .13)+sway
    color=np.array(c['color']); accent=np.array(c['accent']); out=[]
    def add(k,x,y,z,rx,ry,rz,co): out.append((k,np.array([x,y,z]),np.array([rx,ry,rz]),np.asarray(co)))
    add(1,0,base,0,b,.25 if bip else .23,.21,color)
    add(2,headx,heady,.025,h,h,.19,color)
    add(3,headx+h*.62,heady-.04,.065,h*.60,h*.43,.15,accent)
    add(3,headx+h*1.10,heady-.015,.14,h*.16,h*.14,.10,[44,36,38])
    for side in (-1,1):
        ek=c['ear_kind']; er=c['ear']; add(4,headx-h*.22+side*.045,heady+h*(.64 if ek==1 else .78),side*.11,h*(.53 if ek==2 else .33),er*(.65 if ek==2 else 1),.085,accent)
        if c['horns']:
            add(2,headx-h*.48+side*.035,heady+h*.78,side*.13,.04,.12,.05,[225,211,177])
            if c['horns']==3: add(2,headx-h*.56+side*.035,heady+h*.99,side*.13,.065,.055,.045,[225,211,177])
    if c['fur']:
        for i in range(5): add(2,headx+h*(i-2)*.23,heady+h*(.48-.06*(i%2)),.17,.055,.095,.067,color*.72)
    if c['seed']%5==0:
        for i in range(5):
            add(1,-b*.8+i*b*.31,base+.19,0,.075,.12+.025*(i%2),.08,accent)
    if c['pattern']:
        for i in range(1 if c['pattern']==3 else 4):
            add(1,b*(i-1.5)*.35,base+(.04 if c['pattern']!=3 else -.08),.19,.055 if c['pattern']==2 else .085,.13 if c['pattern']==2 else .08,.037,accent)
    if c['pattern']==3: add(1,.03,base-.08,.18,b*.53,.13,.055,accent)
    add(2,headx+h*.36,heady+h*.22,.19,.045*c['eye'],.048*c['eye'],.04,[245,242,230])
    add(2,headx+h*.39,heady+h*.22,.222,.024*c['eye'],.033*c['eye'],.025,[24,24,28])
    add(2,headx+h*.36,heady+h*.52,.19,.042,.012,.032,color*.48)
    add(2,headx+h*.36+.009,heady+h*.22+.012,.222,.009,.010,.009,[245,245,240])
    for k,sign,near in ((5,1,1),(6,1,-1),(7,-1,1),(8,-1,-1)):
        step=(.115 if action=='run' else .065)*math.sin(a+(0 if (sign==near) else math.pi)) if action in ('walk','run') else (.045 if action=='sit' else 0)
        foot=lift+(.045*max(0,math.cos(a+(0 if sign==near else math.pi))) if action in ('walk','run') else 0)
        shift=.045 if near<0 else -.015
        if bip and sign==1:
            add(k,b*.52+step*.45+shift,base+.005,near*.18,.085,.18,.085,color)
        else:
            x=(b*.48*sign if not bip else -.025)+step+shift
            top=base+.09; ry=(top-foot)/2
            add(k,x,foot+ry,near*.15,.108,ry,.11,color)
            add(k,x+.025,foot+.042,near*.15,.112,.042,.105,accent if c['paw']!=1 else color*.45)
            if c['paw']==2: add(k,x+.1,foot+.035,near*.15,.04,.025,.055,[230,216,185])
    add(9,-b-c['tail']*.32,base+.035+.025*math.sin(a),0,c['tail'],.09,.085,accent)
    return out

def normalize(g,rest):
    lo=min(p[1][1]-p[2][1] for p in rest); hi=max(p[1][1]+p[2][1] for p in rest); s=1/(hi-lo)
    return [(k,(v-np.array([0,lo,0]))*s,r*s,c) for k,v,r,c in g]

def render(g,style,hide=False,outline=1,colors=16):
    from audit_gaps import seal_defects
    size={'pixel':64,'pixel96':96,'pixel128':128}.get(style,128)
    ix=np.minimum(127,((np.arange(size)+.5)*128/size).astype(int))
    xx,yy=X[np.ix_(ix,ix)],Y[np.ix_(ix,ix)]
    shape=xx.shape; depth=np.full(shape,-np.inf); ids=np.zeros(shape,np.uint8); rgb=np.zeros((*shape,3),np.uint8)
    for k,v,r,c in g:
        if hide and k!=1: continue
        # Rasterize only the projected ellipsoid bounding rectangle.
        cols=np.flatnonzero(abs(xx[0]-v[0])<=r[0]); rows=np.flatnonzero(abs(yy[:,0]-v[1])<=r[1])
        if not len(cols) or not len(rows): continue
        ys=slice(rows[0],rows[-1]+1); xs=slice(cols[0],cols[-1]+1)
        u=(xx[ys,xs]-v[0])/r[0]; w=(yy[ys,xs]-v[1])/r[1]; q=1-u*u-w*w; nz=np.sqrt(np.maximum(q,0)); z=v[2]+r[2]*nz
        visible=(q>=0)&(z>depth[ys,xs]); depth[ys,xs][visible]=z[visible]; ids[ys,xs][visible]=k
        light=np.clip(.68+.22*nz+.15*w-.12*u,.35,1)
        if style.startswith('pixel'): light=np.where(light>.79,1,.66)
        elif style=='cel': light=np.where(light>.84,1,np.where(light>.64,.78,.52))
        rgb[ys,xs][visible]=np.clip(light[visible,None]*c,0,255).astype(np.uint8)
    if size!=128:
        idx=np.minimum(size-1,(np.arange(128)*size/128).astype(int)); ids=ids[np.ix_(idx,idx)]; rgb=rgb[np.ix_(idx,idx)]
    fg=ids!=0
    torso=next(v for k,v,_,_ in g if k==1)
    rgba,ids=seal_defects(np.dstack((rgb,fg.astype(np.uint8)*255)),ids,112-torso[1]*72)
    fg=ids!=0; rgb=rgba[:,:,:3]
    if style.startswith('pixel') or style=='cel':
        from scipy.ndimage import binary_erosion
        if style=='cel':
            checker=(np.indices(fg.shape).sum(0)%2)*5
            rgb[fg]=np.clip(rgb[fg].astype(int)+checker[fg,None]-2,0,255)
        # Quantize visible colors only; reserve a dark outline color.
        if fg.any():
            pixels=rgb[fg]; q=Image.fromarray(pixels.reshape(1,-1,3)).quantize(colors=max(2,colors-1),dither=Image.Dither.NONE).convert('RGB')
            rgb[fg]=np.array(q).reshape(-1,3)
        rgb[fg&~binary_erosion(fg,iterations=outline)]=[25,22,28]
    return np.dstack((rgb,fg.astype(np.uint8)*255)),ids

def joints(g):
    result=[]
    for k in range(1,10):
        points=[v for j,v,_,_ in g if j==k]
        p=np.mean(points,axis=0) if k==4 else points[0]
        result.append([float((p[0]*72+64)/128),float((112-p[1]*72)/128)])
    return result

def identities(count, seed=1729):
    for i in range(count):
        c=character(seed+i)
        digest=hashlib.sha256(json.dumps(c,sort_keys=True).encode()).hexdigest()
        record=dict(uid=f'procedural-{seed+i}',url=f'urn:diypets:procedural:{seed+i}',
                    license=CC0,sha256=digest,hash_kind='canonical procedural identity recipe',
                    verification='original generated artwork dedicated under CC0-1.0',seed=seed+i)
        yield c,record

def sequences(c):
    for a in ACTIONS:
        style=STYLES[c['seed']%len(STYLES)]
        yield a,style,sample(c,a,style,0)

def sample(c,action,style,palette):
    c=dict(c)
    if palette: c['color'],c['accent']=c['accent'],c['color']
    rest=geometry(c,'idle',0); g0=normalize(rest,rest)
    kw=dict(outline=c['outline'],colors=c['colors']); frame0,mask=render(g0,style,**kw); torso,_=render(g0,style,True,**kw)
    frames=[render(normalize(geometry(c,action,i/8),rest),style,**kw)[0] for i in range(8)]
    if style.startswith('pixel') or style=='cel':
        # One exact palette shared by rest, every target phase and torso.
        colors=np.unique(frame0[frame0[:,:,3]>0,:3],axis=0).astype(np.int32)
        for img in frames+[torso]:
            fg=img[:,:,3]>0; pixels=img[fg,:3].astype(np.int32)
            if len(pixels) and len(colors): img[fg,:3]=colors[((pixels[:,None]-colors[None])**2).sum(2).argmin(1)].astype(np.uint8)
    return frame0,np.concatenate(frames,axis=1),mask,joints(g0),torso

