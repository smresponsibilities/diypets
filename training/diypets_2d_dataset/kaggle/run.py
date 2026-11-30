
import base64,io,os,subprocess,sys,tempfile,zipfile
from pathlib import Path
def main(payload):
    os.environ.update(CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2',MKL_NUM_THREADS='2')
    with tempfile.TemporaryDirectory(prefix='diypets-factory-') as d:
        root=Path(d)
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(payload))) as z: z.extractall(root)
        subprocess.run([sys.executable,'-m','pip','install','-r',str(root/'requirements.txt'),'bpy==4.3.0','objaverse==0.1.7','gdown>=5,<6','datasets>=3,<5'],check=True,timeout=900)
        subprocess.run([sys.executable,str(root/'pack_shards.py'),'--output','/kaggle/working','--count','2000','--shards','24'],check=True)
