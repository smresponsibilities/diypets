"""Canvas regressions against the actual bundled mascots and web rig."""
import argparse
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

from benchmark_diypets_2d import (
    PETS, crop_union, fit, foreground_union, frame_bounds, grid,
    place_rig_frames, render_native_rig, save_contact_sheet, tile0, visuals,
)

def verify_sheet(path,action_count=1):
    with Image.open(path) as im:
        im.verify()
    with Image.open(path) as im:
        im.load()
        assert im.size==(4096,1752*action_count),(path,im.size)
        a=np.array(im.convert("RGBA"))
        # 4x nearest-neighbor exactly, and original dark checkerboard colors.
        assert np.array_equal(a,a[::4,::4].repeat(4,0).repeat(4,1)),path
        colors={tuple(a[y,x]) for y,x in ((72,0),(72,32))}
        assert colors=={(26,30,40,255),(40,45,56,255)},(path,colors)

def verify_gif(path):
    with Image.open(path) as im:
        assert im.format=="GIF" and im.size==(384,146),path
        assert im.n_frames==8 and im.info.get("loop")==0,(path,im.n_frames,im.info)
        for i in range(8):
            im.seek(i)
            im.convert("RGB").load()
            assert im.info.get("duration")==140,(path,i,im.info.get("duration"))

def verify_artifacts(directory,actions):
    report=json.loads((directory/"summary.json").read_text(encoding="utf-8"))
    markdown=(directory/"summary.md").read_text(encoding="utf-8")
    assert set(report["mascots"])==set(PETS)
    assert "| Mascot | Action | Pure math | Raw AI | Palette AI |" in markdown
    for pet in PETS:
        assert set(report["mascots"][pet])==set(actions)
        verify_sheet(directory/f"contact_sheet_{pet}.png",len(actions))
        for action in actions:
            verify_gif(directory/f"preview_{pet}_{action}.gif")
            record=report["mascots"][pet][action]
            assert set(record)=={"Pure math","Raw AI","Palette AI"}
            assert all(len(v["frames"])==8 for v in record.values())
            assert "placement" in record["Pure math"]
            assert f"| {pet} | {action} |" in markdown
    print(f"Verified {len(PETS)} contact sheets, {len(PETS)*len(actions)} GIFs, JSON and Markdown",flush=True)

def deltas(boxes):
    return [(b[0]-boxes[0][0],b[3]-boxes[0][3]) for b in boxes]

class CanvasTests(unittest.TestCase):
    def check_placement(self,native,ref,pet):
        cropped,box=crop_union(native)
        original=frame_bounds(native)
        self.assertEqual(deltas(original),deltas(frame_bounds(cropped)))
        self.assertEqual(box,foreground_union(native))
        for before,after in zip(native,cropped):
            # Crop retains every visible pixel, not just its bounds.
            self.assertEqual(sum(np.asarray(before)[:,:,3].ravel()!=0),sum(np.asarray(after)[:,:,3].ravel()!=0))
        frames,meta=place_rig_frames(native,ref,label=pet)
        self.assertEqual(len(frames),8)
        for f in frames:
            a=np.asarray(f)[:,:,3]
            self.assertEqual(f.size,(128,128))
            self.assertFalse(a[0,:].any() or a[-1,:].any() or a[:,0].any() or a[:,-1].any())
        if meta["integer_divisor"]==1:
            k=meta["integer_multiplier"]
            self.assertEqual([(x*k,y*k) for x,y in deltas(original)],deltas(frame_bounds(frames)))
            # Assert all RGBA pixels are retained after the common transform.
            x,y=meta["shared_offset"]
            w,h=cropped[0].size
            for f,c in zip(frames,cropped):
                self.assertEqual(f.crop((x,y,x+w*k,y+h*k)).tobytes(),c.resize((w*k,h*k),Image.Resampling.NEAREST).tobytes())
        else:
            self.assertGreaterEqual(meta["integer_divisor"],2)
            self.assertLessEqual(max(meta["union_size"]),126*meta["integer_divisor"])
        return frames,meta

    def test_all_five_actual_mascots(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            for pet in PETS:
                with self.subTest(pet=pet):
                    ref=fit(tile0(pet))
                    self.assertIn(grid(ref),(1,2,3,4))
                    native,_=render_native_rig(ref,"walk")
                    frames,_=self.check_placement(native,ref,pet)
                    # Test writers independently of real/mock inference.
                    rows=visuals(out,pet,"walk",{"Pure math":frames,"Raw AI":[ref]*8,"Palette AI":[ref]*8})
                    verify_sheet(save_contact_sheet(out,pet,[rows]))
                    verify_gif(out/f"preview_{pet}_walk.gif")

    def test_shared_translation_preserves_hop_and_stride(self):
        native=[]
        for i in range(8):
            f=Image.new("RGBA",(180,180))
            f.paste((70,120,190,255),(30+i,40+i%4,90+i,95+i%4))
            f.putpixel((30+i,40+i%4),(255,255,255,255))
            native.append(f)
        ref=Image.new("RGBA",(128,128));ref.paste(native[0].crop((30,40,90,95)),(30,57))
        _,meta=self.check_placement(native,ref,"synthetic hop")
        self.assertEqual(meta["integer_multiplier"],1)
        self.assertEqual(meta["integer_divisor"],1)

    def test_integer_divisor_fallback(self):
        native=[]
        for i in range(8):
            f=Image.new("RGBA",(200,170))
            f.paste((90,140,200,255),(4+i*2,4,164+i*2,164))
            native.append(f)
        ref=Image.new("RGBA",(128,128));ref.paste((90,140,200,255),(20,20,100,112))
        frames,meta=self.check_placement(native,ref,"oversized")
        self.assertEqual(meta["integer_divisor"],2)
        self.assertTrue(meta["downscale_lossless"])
        self.assertEqual(deltas(frame_bounds(frames)),[(i,0) for i in range(8)])

    def test_native_grid_scales(self):
        for scale in (1,2,3,4):
            ref=Image.new("RGBA",(128,128))
            for x in range(8):
                for y in range(8):
                    ref.paste((x*23,y*23,128,255),(8+x*scale,8+y*scale,8+(x+1)*scale,8+(y+1)*scale))
            self.assertEqual(grid(ref),scale)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--verify-artifacts",type=Path)
    p.add_argument("--actions",nargs="+",default=["walk"])
    args=p.parse_args()
    if args.verify_artifacts:
        verify_artifacts(args.verify_artifacts,args.actions)
    else:
        unittest.main(argv=[__file__],verbosity=2)
