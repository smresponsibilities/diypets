"""Fail-closed GPU submission contract; stdlib only (no GPU or torch needed)."""
import ast, json, math, re
from pathlib import Path

DATASET_RE=re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]*/[A-Za-z0-9][A-Za-z0-9_-]*')
TRAINING_SLUG='diypets-2d-cc0-dataset'

def validate_launch(config):
    training=config.get('dataset',''); resume=config.get('resume','')
    warm=config.get('warm_start',False); hours=config.get('hours')
    procedural=config.get('allow_procedural_only',False); fresh=config.get('fresh_start',False)
    for name,value in (('warm_start',warm),('allow_procedural_only',procedural),('fresh_start',fresh)):
        if type(value) is not bool: raise ValueError('invalid boolean '+name)
    for name,value in (('DIYPETS_TRAINING_DATASET',training),('DIYPETS_RESUME_DATASET',resume)):
        if not isinstance(value,str) or (value and not DATASET_RE.fullmatch(value)): raise ValueError(name+' must be owner/slug')
    if training and training.split('/')[1]!=TRAINING_SLUG: raise ValueError('DIYPETS_TRAINING_DATASET must use '+TRAINING_SLUG)
    if not training and not procedural: raise ValueError('DIYPETS_TRAINING_DATASET is required; refusing inline generator without explicit --allow-procedural-only')
    if training and procedural: raise ValueError('procedural opt-in cannot be combined with a mounted training dataset')
    if not resume and not fresh: raise ValueError('DIYPETS_RESUME_DATASET is required; use explicit --fresh-start for new weights')
    if resume and fresh: raise ValueError('fresh start cannot attach a resume dataset')
    if warm and not resume: raise ValueError('DIYPETS_WARM_START requires DIYPETS_RESUME_DATASET')
    if training and training==resume: raise ValueError('training and checkpoint datasets must be distinct')
    if isinstance(hours,bool) or not isinstance(hours,(int,float)) or not math.isfinite(hours) or not .5<=hours<=10.5: raise ValueError('MAX_SESSION_HOURS must be in [0.5,10.5]')
    return [x for x in (training,resume) if x]

def launch_report(config,metadata):
    expected=validate_launch(config)
    if metadata.get('dataset_sources')!=expected: raise ValueError('kernel metadata dataset_sources does not match baked launcher config')
    if metadata.get('enable_gpu') is not True or metadata.get('is_private') is not True or metadata.get('machine_shape')!='NvidiaTeslaT4': raise ValueError('kernel must be private and dual-T4')
    return dict(dataset_sources=expected,enable_gpu=True,is_private=True,machine_shape=metadata['machine_shape'],
                DIYPETS_TRAINING_DATASET=config.get('dataset',''),DIYPETS_RESUME_DATASET=config.get('resume',''),
                DIYPETS_WARM_START=config.get('warm_start',False),MAX_SESSION_HOURS=config['hours'],
                allow_procedural_only=config.get('allow_procedural_only',False),fresh_start=config.get('fresh_start',False))

def read_bundle(kernel):
    """Inspect actual generated Python, not a second config file that may drift."""
    kernel=Path(kernel); metadata=json.loads((kernel/'kernel-metadata.json').read_text())
    if metadata.get('code_file')!='run.py': raise ValueError('unexpected kernel entry point')
    tree=ast.parse((kernel/'run.py').read_text())
    calls=[node for node in ast.walk(tree) if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='main']
    if len(calls)!=1 or len(calls[0].args)!=2 or calls[0].keywords: raise ValueError('expected exactly one baked launcher entry point')
    payload=ast.literal_eval(calls[0].args[0]); config=ast.literal_eval(calls[0].args[1])
    if not isinstance(payload,str) or not payload or not isinstance(config,dict): raise ValueError('invalid baked kernel')
    return config,metadata

def verify_bundle(kernel,expected):
    config,metadata=read_bundle(kernel)
    report=launch_report(config,metadata)
    for key,value in expected.items():
        if config.get(key)!=value: raise ValueError('baked launcher config mismatch: '+key)
    return report

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(); p.add_argument('--kernel',required=True)
    p.add_argument('--training-dataset',required=True); p.add_argument('--resume-dataset',required=True)
    p.add_argument('--warm-start',choices=('true','false'),required=True); p.add_argument('--hours',type=float,required=True)
    p.add_argument('--allow-procedural-only',action='store_true'); p.add_argument('--fresh-start',action='store_true')
    a=p.parse_args()
    expected=dict(dataset=a.training_dataset,resume=a.resume_dataset,warm_start=a.warm_start=='true',hours=a.hours,
                  allow_procedural_only=a.allow_procedural_only,fresh_start=a.fresh_start)
    print('KAGGLE PRE-PUSH VERIFIED CONFIG '+json.dumps(verify_bundle(a.kernel,expected),sort_keys=True),flush=True)
