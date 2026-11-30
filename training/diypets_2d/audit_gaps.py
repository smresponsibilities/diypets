"""Reproduce procedural pixel-art QA without writing dataset shards."""
import argparse, importlib, json, random
from collections import Counter
from pathlib import Path
import numpy as np
from scipy.ndimage import binary_dilation, binary_fill_holes, label, generate_binary_structure

CROSS = generate_binary_structure(2, 1)

def classify_gaps(parts, torso_center_y, return_defects=False):
    """Four-connected holes: arches must be >=12px, below torso center,
    outside head/torso scanline interiors, and touch two distinct leg IDs.
    All other holes are conservatively classified as defects."""
    parts = np.asarray(parts)
    if parts.ndim != 2 or not np.isfinite(torso_center_y):
        raise ValueError('expected 2D labels and finite torso center')
    opaque = parts != 0
    holes = binary_fill_holes(opaque, structure=CROSS) & ~opaque
    components, n = label(holes, structure=CROSS)
    c = Counter(enclosed_components=int(n), enclosed_pixels=int(holes.sum()), legitimate_arches=0,
                unwanted_holes=0, micro_pinholes=0, other_unwanted_holes=0, arch_pixels=0, unwanted_pixels=0)
    defects=np.zeros_like(opaque)
    if n:
        core = np.zeros_like(opaque)
        for group in ((1,), (2,3,4)):
            region = np.isin(parts, group)
            for y in np.flatnonzero(region.any(axis=1)):
                xs = np.flatnonzero(region[y]); core[y,xs[0]:xs[-1]+1] = True
        for k in range(1,n+1):
            h = components == k; area = int(h.sum())
            ring = binary_dilation(h, structure=CROSS) & ~h
            legs = set(np.unique(parts[ring])).intersection((5,6,7,8))
            arch = area >= 12 and np.nonzero(h)[0].min() >= torso_center_y and not np.any(h & core) and len(legs)>=2
            if arch:
                c['legitimate_arches'] += 1; c['arch_pixels'] += area
            else:
                defects |= h
                c['unwanted_holes'] += 1; c['unwanted_pixels'] += area
                c['micro_pinholes' if area<12 else 'other_unwanted_holes'] += 1
    assert c['enclosed_components']==c['legitimate_arches']+c['unwanted_holes']
    assert c['enclosed_pixels']==c['arch_pixels']+c['unwanted_pixels']
    return (dict(c),defects) if return_defects else dict(c)

def seal_defects(rgba, parts, torso_center_y):
    """Fill only classified defects with nearest opaque color and semantic label."""
    from scipy.ndimage import distance_transform_edt
    rgba=rgba.copy(); parts=parts.copy()
    for _ in range(8):
        counts,defects=classify_gaps(parts,torso_center_y,True)
        if not counts['unwanted_holes']: return rgba,parts
        nearest=distance_transform_edt(parts==0,return_distances=False,return_indices=True)
        y,x=nearest[:,defects]
        rgba[defects]=rgba[y,x]; parts[defects]=parts[y,x]
    if classify_gaps(parts,torso_center_y)['unwanted_holes']: raise RuntimeError('unwanted_pinholes != 0')
    return rgba,parts

def audit(output, count=216, seed=1729):
    if count<1: raise ValueError('count must be positive')
    d=importlib.import_module('01_build_cc0_dataset'); output=Path(output); output.mkdir(parents=True,exist_ok=True)
    totals=Counter(); by_action={a:Counter() for a in d.ACTIONS}; previews=[]
    choices=[(i,a) for i in range(count) for a in d.ACTIONS]
    selected=set(random.Random(seed).sample(choices,min(20,len(choices))))
    for i in range(count):
        c=d.character(seed+i); rest=d.geometry(c,'idle',0)
        for action in d.ACTIONS:
            for phase in range(8):
                g=d.normalize(d.geometry(c,action,phase/8),rest); _,parts=d.render(g,'pixel',outline=c['outline'],colors=c['colors'])
                torso=next(v for k,v,_,_ in g if k==1)
                m=classify_gaps(parts,112-torso[1]*72)
                islands,_=label(parts!=0,structure=CROSS); sizes=np.bincount(islands.ravel())[1:]
                m.update(frames=1,frames_with_enclosed_gaps=int(m['enclosed_components']>0),
                         frames_with_arches=int(m['legitimate_arches']>0),frames_with_unwanted_holes=int(m['unwanted_holes']>0),
                         frames_with_multiple_opaque_islands=int((sizes>=2).sum()>1))
                totals.update(m); by_action[action].update(m)
            if (i,action) in selected: previews.append(d.sample(c,action,'pixel',0))
    totals['unwanted_pinholes']=totals['unwanted_holes']
    report=dict(identities=count,seed=seed,style='pixel',phases_per_action=8,min_arch_area_px=12,connectivity=4,
                historical_frames_with_enclosed_gaps=1129,
                totals=dict(totals),by_action={a:dict(v) for a,v in by_action.items()})
    d.qa(previews,output/'dataset_qa_preview.png')
    (output/'gap_audit.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2),flush=True)
    if totals['unwanted_holes'] != 0: raise AssertionError('unwanted_pinholes != 0')
    if totals['frames_with_multiple_opaque_islands'] != 0: raise AssertionError('multiple_islands != 0')
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--output',required=True); p.add_argument('--count',type=int,default=216); p.add_argument('--seed',type=int,default=1729)
    a=p.parse_args(); audit(a.output,a.count,a.seed)
