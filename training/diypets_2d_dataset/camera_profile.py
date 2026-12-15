"""Anatomical forward and camera-space evidence; pure NumPy for CPU regression."""
import re
import numpy as np

def landmark_pairs(world_bones,required=None):
    named=[(re.sub(r'[^a-z0-9]','',n.lower()),np.asarray(v,dtype=float)) for n,v in world_bones.items()]
    named=[(n,v) for n,v in named if not n.endswith('end')]
    def mean(pattern):
        selected=[v for n,v in named if re.search(pattern,n)]
        return np.mean(selected,axis=0) if selected else None
    head=mean(r'head|skull')
    if head is None: head=mean(r'neck')
    rear=mean(r'hip|pelvis')
    if rear is None: rear=mean(r'tail')
    if rear is None: rear=mean(r'body|torso|chest|spine')
    front=mean(r'front(?:up|low)?(?:leg|foot)|ikfront|foreleg|forefoot')
    hind=mean(r'back(?:up|low)?(?:leg|foot)|ikback|hindleg|hindfoot|rearleg|rearfoot')
    face=mean(r'eye|eyebrow|snout|muzzle|nose|beak|mouth|jaw')
    pairs={}
    if head is not None and rear is not None: pairs['head-rear']=(head,rear)
    if front is not None and hind is not None: pairs['front-hind']=(front,hind)
    if face is not None and rear is not None: pairs['face-rear']=(face,rear)
    if face is not None and head is not None: pairs['face-head']=(face,head)
    if required is not None:
        if not set(required).issubset(pairs): raise ValueError('missing fixed reference landmarks')
        return {k:pairs[k] for k in required}
    extent=max(float(np.ptp(np.array([v for _,v in named]),axis=0).max()),1e-8) if named else 1e-8
    def has_horizontal(k):
        return k in pairs and np.linalg.norm((pairs[k][0]-pairs[k][1])[:2])>=.035*extent
    chosen=[]
    if has_horizontal('head-rear'): chosen.append('head-rear')
    elif has_horizontal('face-rear'): chosen.append('face-rear')
    if 'front-hind' in pairs: chosen.append('front-hind')
    if not chosen and has_horizontal('face-head'): chosen.append('face-head')
    if not chosen: raise ValueError('missing camera-space anatomical landmark pair')
    return {k:pairs[k] for k in chosen}

def exact_forward(pairs):
    vectors=[(a-b)[:2] for a,b in pairs.values()]
    usable=[v/np.linalg.norm(v) for v in vectors if np.linalg.norm(v)>1e-6]
    if not usable: raise ValueError('ambiguous horizontal forward')
    f=np.sum(usable,axis=0)
    if np.linalg.norm(f)<.5: raise ValueError('contradictory forward axes')
    f=f/np.linalg.norm(f)
    if any(float(v@f)<.87 for v in usable): raise ValueError('inconsistent anatomical horizontal axes')
    return f

def camera_profile(pairs,view,margin=.025):
    """Use actual world-to-camera matrix; camera local +X is image right.
    Equal units on all axes (orthographic). Positive local Z is toward camera.
    """
    view=np.asarray(view,dtype=float)
    if view.shape!=(4,4) or not np.isfinite(view).all(): raise ValueError('invalid camera matrix')
    result={}
    for name,(head,rear) in pairs.items():
        a,b=(view@np.r_[v,1.] for v in (head,rear))
        dx=float(a[0]-b[0]); dz=float(abs(a[2]-b[2]))
        if not np.isfinite([dx,dz]).all() or dx<=margin or dx<=1.8*dz:
            raise ValueError(f'camera side-profile rejected {name}: dx={dx:.5f}, dz={dz:.5f}')
        result[name]={'dx_screen':round(dx,6),'dz_depth':round(dz,6),'ratio':round(dx/max(dz,1e-8),4)}
    if not result: raise ValueError('missing camera profile')
    return result
