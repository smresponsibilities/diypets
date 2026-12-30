
import argparse,base64,io,json,re,zipfile
from pathlib import Path
def bundle(username,out):
    if not re.fullmatch(r'[A-Za-z0-9_-]+',username): raise ValueError('invalid Kaggle username')
    root=Path(__file__).resolve().parents[1]; out=Path(out); out.mkdir(parents=True,exist_ok=True)
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(root.iterdir()):
            if p.is_file() and p.suffix in ('.py','.json','.txt') and not p.name.startswith('test_'): z.write(p,p.name)
    payload=base64.b64encode(buf.getvalue()).decode()
    template=(root/'kaggle/run.py').read_text()
    (out/'run.py').write_text(template+'\nif __name__ == "__main__":\n    main('+repr(payload)+')\n')
    meta=json.loads((root/'kaggle/kernel-metadata.json').read_text()); meta['id']=username+'/diypets-2d-dataset-builder'
    assert meta['enable_gpu'] is False and meta['is_private'] is True
    (out/'kernel-metadata.json').write_text(json.dumps(meta,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--username',required=True); p.add_argument('--output',required=True); a=p.parse_args(); bundle(a.username,a.output)
