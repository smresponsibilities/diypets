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
