
import base64,io,os,subprocess,sys,tempfile,time,zipfile,importlib.util,json
from pathlib import Path
def main(payload):
    start=time.monotonic()
    os.environ.update(CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2',MKL_NUM_THREADS='2',DIYPETS_SESSION_START=str(start),HF_HUB_ETAG_TIMEOUT='10',HF_HUB_DOWNLOAD_TIMEOUT='20')
    with tempfile.TemporaryDirectory(prefix='diypets-factory-') as d:
        root=Path(d)
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(payload))) as z: z.extractall(root)
        # Kaggle already ships the scientific stack. Do not replace it or pip-install bpy.
        deps={'numpy':'numpy<2','PIL':'Pillow','scipy':'scipy','requests':'requests','gdown':'gdown>=5,<6','objaverse':'objaverse==0.1.7','datasets':'datasets>=3,<5','huggingface_hub':'huggingface_hub'}
        missing=[req for module,req in deps.items() if importlib.util.find_spec(module) is None]
        try:
            if missing: subprocess.run([sys.executable,'-m','pip','install','--disable-pip-version-check',*missing],check=True,timeout=90)
        except Exception:
            print('PREFLIGHT SUMMARY '+json.dumps(dict(blender_version=None,tier_a_models_fetched=0,tier_a_sequences_rendered=0,tier_b_sheets_ingested=0,status='dependency_setup_failed')),flush=True)
            raise
        subprocess.run([sys.executable,str(root/'pack_shards.py'),'--output','/kaggle/working','--count','2000','--shards','24','--hours','10.5'],check=True)
