
import io,json,tempfile,tarfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
from procedural_cc0 import identities,sequences,ACTIONS
from ingest_2d_cc0 import union_place,slice_sheet,from_png,archive_sources
from blender_render_cc0 import parse_clips,render_asset
from pack_shards import Packer,validate,check_frame,build
from cc0_sources import objaverse_eligible,page_cc0

def fixture():
    a=np.zeros((8,24,24,4),np.uint8)
    for i in range(8): a[i,6:20,5+i%2:16+i%2]=[200,150,80,255]
    frames,_,_=union_place(a)
    return frames[0],np.concatenate(frames,1),None,None,None
def rec(uid='fixture'):
    return dict(uid=uid,url='https://example.invalid/fixture',license='CC0-1.0',sha256='a'*64,license_evidence_sha256='b'*64)
class Tests(unittest.TestCase):
    def test_grid(self):
        a=np.zeros((8,32,40,4),np.uint8)
        for i in range(8): a[i,8:24,8+2*(i%2):24+2*(i%2)]=255
        f,n,s=union_place(a)
        self.assertEqual(n,2); self.assertEqual(s,4)
        self.assertEqual(np.where(f[1,:,:,3])[1].min()-np.where(f[0,:,:,3])[1].min(),4)
        self.assertEqual(np.where(f[0,:,:,3])[0].max(),126)
    def test_slicer(self):
        a=np.zeros((16,128,4),np.uint8); a.reshape(16,8,16,4)[3:13,:,3:13]=255
        im=Image.fromarray(a); self.assertEqual(len(slice_sheet(im)),8)
        b=io.BytesIO(); im.save(b,format='PNG'); v=from_png(b.getvalue(),{})
        validate(v,'walk',False); self.assertTrue(all(x is None for x in v[2:]))
    def test_reject(self):
        f=fixture()[0].copy(); f[0,0]=255
        with self.assertRaises(ValueError): check_frame(f)
        f=fixture()[0].copy(); y,x=np.where(f[...,3]); f[y[len(y)//2],x[len(x)//2]]=0
        # Explicit central hole.
        f[(y.min()+y.max())//2,(x.min()+x.max())//2]=0
        with self.assertRaises(ValueError): check_frame(f)
        f=fixture()[0].copy(); f[5,5:7]=255
        with self.assertRaises(ValueError): check_frame(f)
    def test_clips(self):
        self.assertEqual(parse_clips(['Idle','Walk_Loop','Gallop','Jump','Sit','Happy']),dict(zip(ACTIONS,['Idle','Walk_Loop','Gallop','Jump','Sit','Happy'])))
        self.assertTrue(objaverse_eligible({'license':'cc0','animationCount':1,'tags':['animal']}))
        self.assertFalse(objaverse_eligible({'license':'cc-by','animationCount':1,'tags':['animal']}))
        import subprocess
        with patch('blender_render_cc0.subprocess.run',side_effect=subprocess.TimeoutExpired('mock',1)):
            self.assertEqual(list(render_asset('rig.glb',rec(),timeout=1)),[])
    def test_license(self):
        with patch('cc0_sources.get',return_value=b'<a href="https://creativecommons.org/publicdomain/zero/1.0/">CC0</a><a href="https://creativecommons.org/licenses/by/4.0/">BY</a>'):
            with self.assertRaises(ValueError): page_cc0('https://example.invalid')
        with patch('cc0_sources.get',return_value=b'<a href="https://creativecommons.org/publicdomain/zero/1.0/">CC0</a>'):
            self.assertEqual(len(page_cc0('https://example.invalid')[1]),64)
    def test_archive(self):
        frames=fixture()[1]
        png=io.BytesIO(); Image.fromarray(frames).save(png,format='PNG')
        blob=io.BytesIO()
        with zipfile.ZipFile(blob,'w') as z: z.writestr('fox_walk.png',png.getvalue())
        with patch('ingest_2d_cc0.page_cc0',return_value=('', 'b'*64, ['/pack.zip'])),patch('ingest_2d_cc0.get',return_value=blob.getvalue()):
            rows=list(archive_sources([dict(page='https://example.invalid/page',filename='pack.zip')]))
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0][1],'walk')
        validate(rows[0][3],'walk',False)
    def test_packing(self):
        with tempfile.TemporaryDirectory() as d:
            p=Packer(d,2)
            self.assertTrue(p.emit('B',rec(),'walk','native',fixture()))
            self.assertTrue(p.emit('B',rec(),'idle','native',fixture()))
            index=p.finish(strict=False)
            self.assertEqual(index['total_samples'],2); self.assertEqual(index['supervision_flags']['has_joints=false'],2)
            self.assertLess(len(list(Path(d).iterdir())),50)
            with tarfile.open(Path(d)/'shard_0000.tar') as t:
                self.assertEqual(len(t.getnames()),3)
                meta=json.load(t.extractfile('000000000.meta.json'))
                self.assertFalse(meta['has_torso'])
            self.assertEqual(json.loads((Path(d)/'LICENSE_MANIFEST.json').read_text())['assets'][0]['sample_count'],2)
    def test_procedural(self):
        valid=0
        for c,r in identities(24):
            for a,style,v in sequences(c):
                try: validate(v,a,True)
                except ValueError: continue
                valid+=1; break
            if valid: break
        self.assertGreater(valid,0)
if __name__=='__main__': unittest.main()
