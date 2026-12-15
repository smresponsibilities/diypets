"""Bundle the exact checked-out revision into one Kaggle script, no repo credentials."""
import argparse,base64,io,json,os,zipfile,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from launch_config import validate_launch,launch_report

def main():
    p=argparse.ArgumentParser(); p.add_argument('--username',required=True); p.add_argument('--epochs',type=int,default=80); p.add_argument('--count',type=int,default=1200); p.add_argument('--batch',type=int,default=16); p.add_argument('--hours',type=float,default=3.0); p.add_argument('--resume-dataset',default=os.environ.get('DIYPETS_RESUME_DATASET','')); p.add_argument('--training-dataset',default=os.environ.get('DIYPETS_TRAINING_DATASET','')); p.add_argument('--microbatch',type=int,default=8); p.add_argument('--warm-start',action='store_true'); p.add_argument('--allow-procedural-only',action='store_true'); p.add_argument('--fresh-start',action='store_true'); p.add_argument('--tier-weights',default=os.environ.get('DIYPETS_TIER_WEIGHTS','A=0.35,B=0.15,C=0.50')); p.add_argument('--tier-repeat-cap',type=int,default=int(os.environ.get('DIYPETS_TIER_REPEAT_CAP','20'))); a=p.parse_args()
    # Validate before submitting a kernel (stdlib-only, no torch on launch runner).
    from fractions import Fraction
    try:
        pairs=[x.strip().split('=') for x in a.tier_weights.split(',')]
        weights={k.strip():Fraction(v.strip()) for k,v in pairs}
        if len(pairs)!=3 or set(weights)!=set('ABC') or any(v<0 for v in weights.values()) or not sum(weights.values()) or a.tier_repeat_cap<1: raise ValueError
    except (ValueError,ZeroDivisionError): p.error('invalid tier weights or repeat cap')
    if not .5<=a.hours<=10.5 or not 1<=a.epochs<=100 or not 200<=a.count<=2000 or not 1<=a.batch<=32 or not 1<=a.microbatch<=a.batch: p.error('invalid training bounds')
    if not a.username or '/' in a.username: p.error('invalid Kaggle username')
    if a.resume_dataset and (len(a.resume_dataset.split('/'))!=2 or any(not x or x in ('.','..') for x in a.resume_dataset.split('/'))): p.error('resume dataset must be owner/slug')
    if a.warm_start and not a.resume_dataset: p.error('warm start requires checkpoint dataset')
    if a.training_dataset and (len(a.training_dataset.split('/'))!=2 or not a.training_dataset.endswith('/diypets-2d-cc0-dataset')): p.error('training dataset must be owner/diypets-2d-cc0-dataset')
    config=dict(epochs=a.epochs,count=a.count,batch=a.batch,hours=a.hours,resume=a.resume_dataset,dataset=a.training_dataset,microbatch=a.microbatch,warm_start=a.warm_start,tier_weights=a.tier_weights,tier_repeat_cap=a.tier_repeat_cap,allow_procedural_only=a.allow_procedural_only,fresh_start=a.fresh_start)
    try: sources=validate_launch(config)
    except ValueError as exc: p.error(str(exc))
    kernel=Path(__file__).resolve().parent; root=kernel.parents[2]
    files=[root/'training/diypets_2d'/x for x in ('model.py','model_pro.py','flow_matching.py','01_build_cc0_dataset.py','02_train_kaggle.py','03_export_onnx.py','cc0_sources.py','blender_assets.py','asset_registry.json','audit_gaps.py','training_utils.py','visual_audit.py','pilot_utils.py','tier_sampler.py','launch_config.py')]
    sprites=sorted((root/'docs/sprites').glob('*.png'))
    if not {'dog.png','goat.png','highland_cow.png','polar_bear.png','stegosaurus.png'}.issubset({x.name for x in sprites}): raise ValueError('missing real mascot PNGs')
    files.extend(sprites)
    archive=io.BytesIO()
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for f in files: z.write(f,f.relative_to(root).as_posix())
    payload=base64.b64encode(archive.getvalue()).decode()
    template=kernel/'run.py'; text=template.read_text()
    template.write_text(text+'\nif __name__ == "__main__":\n    main('+repr(payload)+', '+repr(config)+')\n')
    meta=kernel/'kernel-metadata.json'; m=json.loads(meta.read_text()); m['id']=a.username+'/diypets-2d-train'
    m['dataset_sources']=sources
    print('KAGGLE GENERATED CONFIG '+json.dumps(launch_report(config,m),sort_keys=True),flush=True)
    meta.write_text(json.dumps(m,indent=2)+'\n')
    print('Kaggle bundle generated: '+str(len(payload))+' encoded bytes; no credentials embedded')

if __name__=='__main__': main()
