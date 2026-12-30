"""Deterministic, capped global tier draws, sliced by distributed rank.

An epoch stays approximately the size of the active dataset, not an inflated
oversampling epoch. Counts are constrained by a strict per-index repeat cap.
"""
from collections import Counter
from fractions import Fraction
import random
from torch.utils.data import Sampler, DistributedSampler

TIERS=('A','B','C')
DEFAULT_WEIGHTS='A=0.35,B=0.15,C=0.50'
DEFAULT_CAP=20

def parse_weights(value):
    try:
        pairs=[x.strip().split('=') for x in value.split(',')]
        if len(pairs)!=3 or {p[0].strip() for p in pairs}!=set(TIERS): raise ValueError
        weights={k.strip():Fraction(v.strip()) for k,v in pairs}
        if any(w<0 for w in weights.values()) or not sum(weights.values()): raise ValueError
    except (ValueError,ZeroDivisionError,TypeError,AttributeError) as exc:
        raise ValueError('tier weights must be A=<nonnegative>,B=<nonnegative>,C=<nonnegative> with positive sum') from exc
    return weights

def allocate_counts(sizes,weights,world,cap):
    if world<1 or cap<1: raise ValueError('world and cap must be positive')
    active={t for t in TIERS if sizes[t] and weights[t]>0}
    if not active: raise ValueError('no nonempty positively weighted tiers')
    capacity={t:sizes[t]*cap for t in TIERS}
    n=sum(sizes[t] for t in active)
    target=min(((n+world-1)//world)*world,(sum(capacity[t] for t in active)//world)*world)
    if not target: raise ValueError('repeat cap cannot supply one sample per rank')
    remaining=target; counts=dict.fromkeys(TIERS,0)
    # Water-fill: saturate capped tiers, then redistribute to unsaturated ones.
    while active:
        total=sum(weights[t] for t in active)
        ideals={t:remaining*weights[t]/total for t in active}
        saturated=[t for t in sorted(active) if ideals[t]>=capacity[t]]
        if not saturated:
            for t in active: counts[t]=int(ideals[t])
            remainder=remaining-sum(counts[t] for t in active)
            for t in sorted(active,key=lambda t:(-(ideals[t]-counts[t]),t))[:remainder]: counts[t]+=1
            break
        for t in saturated:
            counts[t]=capacity[t]; remaining-=counts[t]; active.remove(t)
    assert sum(counts.values())==target and all(counts[t]<=capacity[t] for t in TIERS)
    return counts

class TierBalancedSampler(Sampler):
    def __init__(self,tiers,num_replicas=1,rank=0,seed=1729,weights=DEFAULT_WEIGHTS,cap=DEFAULT_CAP):
        if not 0<=rank<num_replicas or cap<1: raise ValueError('invalid rank or repeat cap')
        self.tiers=tuple(tiers); self.world=num_replicas; self.rank=rank; self.seed=seed; self.cap=cap
        self.weights=parse_weights(weights); self.epoch=0
        if not self.tiers or any(t not in TIERS for t in self.tiers): raise ValueError('invalid or empty tier metadata')
        self.groups={t:[i for i,v in enumerate(self.tiers) if v==t] for t in TIERS}
        self.sizes={t:len(self.groups[t]) for t in TIERS}
        self.counts=allocate_counts(self.sizes,self.weights,self.world,self.cap)
        # Preserve legacy DistributedSampler order and padding for a single tier
        # (including procedural-only exact resumes), unless strict cap forbids it.
        self.legacy=sum(v>0 for v in self.sizes.values())==1 and sum(self.counts.values())==((len(self.tiers)+self.world-1)//self.world)*self.world and (len(self.tiers)+self.world-1)//len(self.tiers)<=cap
        self._cache=None
    @property
    def contract(self):
        return dict(version=1,mode='distributed' if self.legacy else 'tier_balanced',seed=self.seed,world=self.world,weights={t:str(self.weights[t]/sum(self.weights.values())) for t in TIERS},cap=self.cap)
    def set_epoch(self,epoch):
        self.epoch=epoch; self._cache=None
    def global_indices(self):
        if self._cache is not None: return self._cache
        if self.legacy:
            # Re-interleave the original rank partitions exactly.
            parts=[]
            for rank in range(self.world):
                s=DistributedSampler(self.tiers,num_replicas=self.world,rank=rank,shuffle=True,seed=self.seed)
                s.set_epoch(self.epoch); parts.append(list(s))
            draw=[i for row in zip(*parts) for i in row]
        else:
            rng=random.Random(self.seed+self.epoch); draw=[]
            for t in TIERS:
                group=self.groups[t]; count=self.counts[t]
                if not count: continue
                full,rest=divmod(count,len(group))
                # Each index appears either floor(count/size) or ceil(count/size)
                # times, never more than cap, and remainder selection rotates.
                for _ in range(full):
                    block=group.copy(); rng.shuffle(block); draw.extend(block)
                draw.extend(rng.sample(group,rest))
            rng.shuffle(draw)
        assert len(draw)==sum(self.counts.values()) and len(draw)%self.world==0
        self._cache=tuple(draw)
        return self._cache
    def __iter__(self): return iter(self.global_indices()[self.rank::self.world])
    def __len__(self): return sum(self.counts.values())//self.world
    def summary(self):
        n=sum(self.counts.values())
        return dict(unique_by_tier=self.sizes,draws_by_tier=self.counts,
                    resolved_mix={t:self.counts[t]/n for t in TIERS},
                    repeat_cap=self.cap,samples_per_rank=len(self),sampler=self.contract)

def resume_compatible(saved,current,legacy):
    # Pre-tier-sampler checkpoints used DistributedSampler. Only the unchanged
    # single-tier path can safely resume those offsets.
    if saved is None: return legacy
    return saved==current

def tier_for_meta(meta,modern):
    if modern:
        tier=meta.get('tier')
        if tier not in TIERS: raise ValueError('missing or invalid mounted sample tier')
        if tier=='B' and any(meta[k] for k in ('has_part_mask','has_joints','has_torso')): raise ValueError('Tier B cannot claim auxiliary labels')
        return tier
    return 'C' if meta['uid'].startswith('procedural-') else 'A'
