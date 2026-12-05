
import io,json,tempfile,tarfile,unittest,zipfile,subprocess,hashlib
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
from procedural_cc0 import identities,sequences,ACTIONS
from ingest_2d_cc0 import union_place,slice_sheet,from_png,archive_sources
from blender_render_cc0 import parse_clips,render_asset,command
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
        self.assertEqual(n,2); self.assertEqual(s,14)
        self.assertEqual(np.where(f[1,:,:,3])[1].min()-np.where(f[0,:,:,3])[1].min(),14)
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
        from unittest.mock import MagicMock
        proc=MagicMock(); proc.poll.return_value=1
        with patch('blender_render_cc0.subprocess.Popen',return_value=proc):
            self.assertEqual(list(render_asset('rig.glb',rec(),timeout=1,binary='/mock/blender')),[])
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
    def test_bootstrap_download(self):
        from blender_bootstrap import bootstrap,ARCHIVE,VERSION,BASE
        with tempfile.TemporaryDirectory() as d:
            raw=b'archive'
            def fetch(url,path,timeout):
                self.assertTrue(url.startswith(BASE))
                path.write_bytes((hashlib.sha256(raw).hexdigest()+'  '+ARCHIVE+'\n').encode() if url.endswith('.sha256') else raw)
            def extract(cmd,**kw):
                self.assertEqual(cmd[0],'tar')
                dest=Path(cmd[cmd.index('-C')+1])/f'blender-{VERSION}-linux-x64'; dest.mkdir(); (dest/'blender').touch()
            with patch('blender_bootstrap.shutil.which',return_value=None),patch('blender_bootstrap.download',side_effect=fetch),patch('blender_bootstrap.subprocess.run',side_effect=extract),patch('blender_bootstrap.version',return_value='Blender 4.2.17'):
                binary,ver=bootstrap(d)
            self.assertTrue(Path(binary).exists()); self.assertEqual(ver,'Blender 4.2.17')
    def test_cycles_cli(self):
        from blender_cycles import configure
        from types import SimpleNamespace as NS
        scene=NS(render=NS(image_settings=NS()),cycles=NS(),view_settings=NS())
        configure(scene)
        self.assertEqual((scene.render.engine,scene.cycles.device,scene.cycles.samples,scene.cycles.use_denoising,scene.render.film_transparent),('CYCLES','CPU',4,False,True))
        cmd=command('/tmp/blender/blender','x.glb',rec(),'/tmp/out')
        self.assertEqual(cmd[:2],['/tmp/blender/blender','-b']); self.assertIn('--disable-autoexec',cmd); self.assertIn('--python-exit-code',cmd)
    def test_preflight_summary(self):
        from external_preflight import summary,write_preview
        from types import SimpleNamespace as NS
        with tempfile.TemporaryDirectory() as d:
            p=Packer(d,2); p.emit('B',rec(),'walk','native',fixture())
            p.tiers['A']=6
            p.first_external['A']=[('idle',fixture()[1])]*6
            v=summary(p,dict(blender_version='Blender 4.2.17',tier_a_models_fetched=2),7,'passed')
            self.assertEqual((v['tier_a_models_fetched'],v['tier_a_sequences_rendered'],v['tier_b_sheets_ingested']),(2,6,1))
            write_preview(p); self.assertTrue((Path(d)/'preflight_external_qa.png').is_file())
            p.close()
    def test_publisher_links(self):
        from cc0_sources import Links,pack_links
        p=Links(); p.feed('<button onclick="window.open(\'https://drive.google.com/drive/folders/abc?usp=sharing\')">Download</button><a href="https://evil.example/pack.zip">bad</a>')
        self.assertEqual(pack_links('https://quaternius.com/packs/x.html',p.links),[])
    def test_gltf_dependencies(self):
        from cc0_sources import gltf_dependencies
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'tex.png').write_bytes(b'abc'); p=root/'x.gltf'
            p.write_text(json.dumps(dict(images=[dict(uri='tex.png')])))
            self.assertEqual(gltf_dependencies(p,root)[0]['sha256'],hashlib.sha256(b'abc').hexdigest())
            p.write_text(json.dumps(dict(images=[dict(uri='../other.png')])))
            with self.assertRaises(ValueError): gltf_dependencies(p,root)
    def test_padding_and_json(self):
        a=np.zeros((16,96,4),np.uint8)
        for i in range(4): a[3:13,16*i+3:16*i+13]=255
        frames=slice_sheet(Image.fromarray(a))
        self.assertEqual(len(frames),4)
        self.assertEqual(union_place(frames)[0].shape,(8,128,128,4))
        from ingest_2d_cc0 import hf_entries,raw_alpha_check
        row=dict(licenses=['CC0'],title='cat walk',tags=['animal'],url='https://opengameart.org/content/cat',files=[dict(url='https://opengameart.org/sites/default/files/cat.png',name='walk')])
        with patch('tier_b_live.metadata_rows',return_value=iter([row])):
            self.assertEqual(len(list(hf_entries(limit=1))),1)
        with self.assertRaises(ValueError): raw_alpha_check(np.full((16,16,4),255,np.uint8))
        tight=np.zeros((16,16,4),np.uint8); tight[:8,:8]=255
        raw_alpha_check(tight)
    def test_rectangular_strip(self):
        from ingest_2d_cc0 import candidate_grid
        a=np.zeros((24,80,4),np.uint8)
        for k in range(4): a[7:20,k*20+4+k%2:k*20+16+k%2]=255
        v=candidate_grid(Image.fromarray(a),'walk')
        self.assertEqual(v.shape,(8,128,128,4))
        self.assertEqual(np.where(v[2,:,:,3])[1].min()-np.where(v[0,:,:,3])[1].min(),9)
        with self.assertRaises(ValueError): candidate_grid(Image.fromarray(np.full((24,80,4),255,np.uint8)),'walk')
    def test_tier_b_manifest(self):
        from tier_b_live import MANIFEST,sequence_hash
        from ingest_2d_cc0 import raw_alpha_check
        m=json.loads(MANIFEST.read_text())
        self.assertTrue(all(len(e['sha256'])==64 and e['license']=='CC0-1.0' for e in m['sources']))
        self.assertEqual(len(m['metadata']['sha256']),64)
        v=fixture(); recolor=v[1].copy(); recolor[recolor[...,3]>0,:3]=[0,0,255]
        self.assertEqual(sequence_hash(v),sequence_hash((recolor[:,:128],recolor,None,None,None)))
        a=np.full((32,32,4),255,np.uint8); a[16,16]=0
        with self.assertRaises(ValueError): raw_alpha_check(a)
    def test_canonical_facing_and_yaw(self):
        from tier_b_live import canonical_frames,values
        from blender_render_cc0 import yaw,projected_joints
        a=np.zeros((4,16,20,4),np.uint8)
        for i in range(4):
            a[i,5:13,3+i%2:12+i%2]=[170,90,60,255]
            a[i,4:7,3+i%2:6+i%2]=[220,190,130,255]
        orig=[f.copy() for f in a]
        flipped=canonical_frames(orig,'left')
        np.testing.assert_array_equal(flipped[0],orig[0][:,::-1])
        left=values(orig,'walk','left'); right=values(flipped,'walk','right')
        np.testing.assert_array_equal(left[1],right[1])
        self.assertEqual([int(np.where(left[1][:,128*i:128*(i+1),3])[0].max()) for i in range(8)],[126]*8)
        with self.assertRaises(ValueError): canonical_frames(orig,None)
        v=np.array([[1.,.5,0.]])
        self.assertAlmostEqual(yaw(v,12)[0,1],.5)
        self.assertGreater(projected_joints(v,12)[0][0],.5)
    def test_anatomical_forward(self):
        from blender_assets import infer_forward,canonical
        bones={'Head':np.array([0.,-2.,2.]),'Body':np.array([0.,0.,1.]),'FrontLeg.L':np.array([1.,-1.,.5]),'FrontLeg.R':np.array([-1.,-1.,.5]),'BackLeg.L':np.array([1.,1.,.5]),'BackLeg.R':np.array([-1.,1.,.5])}
        axis,evidence=infer_forward(bones)
        self.assertEqual(axis,'-Y')
        self.assertGreater(canonical(bones['Head'],axis)[0],0)
        swapped={k:v[[1,0,2]] for k,v in bones.items()}
        self.assertEqual(infer_forward(swapped)[0],'-X')
        with self.assertRaises(ValueError): infer_forward({'Bone':np.array([0.,0.,0.]),'Bone.001':np.array([0.,0.,1.])})
        self.assertEqual(infer_forward({'Head':np.array([0.,0.,2.]),'Eye.L':np.array([.2,1.,2.]),'Eye.R':np.array([-.2,1.,2.]),'Body':np.array([0.,0.,0.])})[0],'+Y')
    def test_camera_space_side_gate(self):
        from camera_profile import camera_profile,exact_forward
        from blender_render_cc0 import yaw
        pair={'head-rear':(np.array([.6,.8,0]),np.array([-.4,.4,0]))}
        for angle in (0,12,-12):
            result=camera_profile({k:tuple(yaw(v,angle) for v in p) for k,p in pair.items()},np.eye(4))
            self.assertGreater(result['head-rear']['ratio'],1.8)
        for angle in (90,-90,180):
            with self.assertRaises(ValueError): camera_profile({k:tuple(yaw(v,angle) for v in p) for k,p in pair.items()},np.eye(4))
        # A correct rig with an incorrectly rotated camera must also fail.
        view=np.eye(4); view[:3,:3]=np.array([[0,0,1],[0,1,0],[-1,0,0]])
        with self.assertRaises(ValueError): camera_profile(pair,view)
        np.testing.assert_allclose(exact_forward({'front-hind':(np.array([0.,-1.,0]),np.zeros(3))}),[0,-1])
    def test_worker_phase_surfaces(self):
        from blender_render_cc0 import worker
        from types import SimpleNamespace as NS
        from unittest.mock import MagicMock
        tr=[(np.array([[-.5,.2,0],[.5,.2,0],[0,.8,0]]),1,np.ones(3))]
        landmarks={'head-rear':(np.array([.5,.8,0]),np.array([-.5,.4,0]))}
        rest_surface=['rest']; phases=[[f'phase{i}'] for i in range(8)]
        rig=NS(rest=tr,rest_surfaces=rest_surface,rest_landmarks=landmarks,joints3d=np.ones((9,3)),
               orientation={'axis':'+X'},texture_binding={'status':'verified'},materials=NS(report=lambda:{'status':'verified'}),
               actions={'idle':True},cycle=lambda action:[tr]*8,phase_landmarks={'idle':[landmarks]*8},phase_surfaces={'idle':phases})
        renderer=NS(view=np.eye(4),render=MagicMock())
        with tempfile.TemporaryDirectory() as d,patch('blender_assets.BlenderRig',return_value=rig),patch('blender_cycles.Cycles',return_value=renderer):
            worker('fixture.fbx',{},d)
            for angle in (0,12,-12):
                self.assertTrue((Path(d)/f'yaw{angle}-idle.ready').exists())
            self.assertEqual(renderer.render.call_count,30)
            self.assertEqual(renderer.render.call_args_list[2].args[2],phases[0])
            self.assertEqual(renderer.render.call_args_list[9].args[2],phases[7])
    def test_fixed_anterior_landmarks(self):
        from camera_profile import landmark_pairs,camera_profile
        bones={'Head':np.array([0.,0.,2.]),'Body':np.array([0.,0.,1.]),'Mouth':np.array([.5,0.,1.8])}
        pairs=landmark_pairs(bones)
        self.assertEqual(list(pairs),['face-rear'])
        # In canonical coordinates +X is right, +Y up and +Z depth.
        canon=lambda v:v[[0,2,1]]
        camera_profile({k:tuple(canon(v) for v in pair) for k,pair in pairs.items()},np.eye(4))
        bones['Mouth']=np.array([0.,.5,1.8])
        with self.assertRaises(ValueError):
            camera_profile({k:tuple(canon(v) for v in pair) for k,pair in landmark_pairs(bones,tuple(pairs)).items()},np.eye(4))
    def test_publisher_atlas_and_white_placeholder(self):
        from blender_materials import pack_color_texture,meaningful_vertex_colors
        self.assertFalse(meaningful_vertex_colors(np.ones((8,3))))
        self.assertFalse(meaningful_vertex_colors(np.full((8,3),.8)))
        self.assertTrue(meaningful_vertex_colors([[1,0,0],[1,1,1]]))
        self.assertTrue(meaningful_vertex_colors([[0,0,0],[1,1,1]]))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); model=root/'FBX'/'Alien_Tall.fbx'; model.parent.mkdir(); model.touch()
            tex=root/'Textures'/'Alien_Tall_Texture.png'; tex.parent.mkdir(); tex.write_bytes(b'original')
            record={'source':'https://opengameart.org/content/textured-cute-monster-pack'}
            self.assertEqual(pack_color_texture(root,model,record,'Texture'),tex)
            self.assertIsNone(pack_color_texture(root,model,{},'Texture'))
            self.assertIsNone(pack_color_texture(root,model,record,'Other'))
            with self.assertRaises(ValueError): pack_color_texture(root,model.with_name('Bat.fbx'),record,'Texture')
    def test_texture_resolution(self):
        from blender_materials import resolve_texture,pack_root
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); model=root/'FBX'/'animal.fbx'; model.parent.mkdir(); model.touch()
            tex=root/'Textures'/'coat.png'; tex.parent.mkdir(); tex.write_bytes(b'asset')
            self.assertEqual(pack_root(model,{'member':'FBX/animal.fbx'}),root)
            self.assertEqual(resolve_texture(root,model,'C:/old/coat.png'),tex)
            with self.assertRaises(ValueError): resolve_texture(root,model,'missing.png')
    def test_role_fallback(self):
        from blender_assets import resolve_roles
        bones={'Root':np.array([0,0,0]),'Head':np.array([0,1,0]),'Accessory':np.array([0,1,0]),'DEF-FL_01':np.array([1,-1,1]),'Mystery':np.array([0,0,0])}
        roles=resolve_roles(bones,{'Accessory':'Head'},np.zeros(3),2)
        self.assertEqual(roles,dict(Root=1,Head=2,Accessory=2,**{'DEF-FL_01':5},Mystery=1))
        self.assertEqual(parse_clips(['Trot','Breathe','Dash','Leap','Crouch','Nod']),dict(zip(ACTIONS,['Breathe','Trot','Dash','Leap','Crouch','Nod'])))
    def test_time_guard(self):
        import time
        with tempfile.TemporaryDirectory() as d,patch.dict('os.environ',{'DIYPETS_SESSION_START':str(time.monotonic()-60)}):
            v=build(d,count=2,shards=2,offline=True,hours=.001)
            self.assertEqual(v['status'],'deadline_partial'); self.assertFalse(v['ready_to_freeze']); self.assertEqual(v['total_samples'],0)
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
