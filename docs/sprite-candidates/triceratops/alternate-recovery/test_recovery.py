import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image,ImageSequence

import rebuild_recovery as r

HERE=Path(__file__).resolve().parent
SOURCE=Path(os.environ["DIYPETS_TRI_ORIGINAL"])
ART=HERE/"generated-recovery-4up.png"
CLEANER=Path(os.environ.get("DIYPETS_TRI_CLEANER") or HERE.parents[3]/"scripts"/"validate_triceratops_candidate.py")
ROLE=Path(os.environ.get("DIYPETS_TRI_ROLE_MODULE") or HERE.parent/"motion-roles"/"rebuild.py")


class RecoveryCandidate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.role=r.motion_helper(ROLE)
        cls.module=cls.role.cleaner(CLEANER)
        a,cls.states=cls.role.gather(cls.module,SOURCE)
        cls.anchors=[a.crop(cls.module.bbox(i)) for i in (48,0)]
        with Image.open(ART) as im:
            cls.poses=r.split(im)
        cls.receipt=json.loads((HERE/"recovery-receipt.json").read_text())

    def test_four_distinct_native_png_cells_and_unchanged_originals(self):
        self.assertEqual(len({t.tobytes() for t in self.poses}),4)
        self.assertTrue(all(tuple(k.getpixel((0,0)))==(0,0,0,0) for k in self.poses))
        self.assertEqual([len(r.components(r.active(k))) for k in self.poses],[1]*4)
        self.assertEqual(self.states[6]["cells"],[49,50,51])
        with Image.open(HERE/"05-alternate-recovery-4up.png") as im:
            self.assertEqual((im.mode,im.size),("RGBA",(256,256)))
            for n,pose in enumerate(self.poses):
                x,y=n%2*128,n//2*128
                self.assertEqual(im.crop((x,y,x+128,y+128)).tobytes(),pose.tobytes())

    def test_contacts_advance_then_hold_instead_of_sliding_back_up(self):
        frames=[self.anchors[0],*self.poses,self.anchors[1]]
        self.assertEqual([max(y for x,y in r.active(f)) for f in frames],[94,106,119,119,119,119])
        toes=[r.front_toes(f) for f in frames[2:]]
        self.assertLessEqual(max(toes)-min(toes),2)
        self.assertEqual(self.receipt["contact_anchor_x"],toes)

    def test_gif_decode_exact_preview_pixels_and_anchors(self):
        frames=[self.anchors[0],*self.poses,self.anchors[1]]
        with Image.open(HERE/"alternate-recovery.gif") as im:
            self.assertEqual((im.size,im.info.get("loop"),im.n_frames),((128,128),0,6))
            for i,(actual,expected) in enumerate(zip(ImageSequence.Iterator(im),frames)):
                self.assertEqual(actual.info["duration"],r.DURATIONS[i])
                quantized=r.checker(expected).quantize(colors=256,method=Image.Quantize.FASTOCTREE,dither=Image.Dither.NONE)
                self.assertEqual(actual.convert("RGB").tobytes(),quantized.convert("RGB").tobytes())
        with Image.open(HERE/"archived-recovery-handoff.gif") as orig:
            self.assertEqual([f.info["duration"] for f in ImageSequence.Iterator(orig)],[100,150,150,150,380])

    def test_reject_generated_input_changes(self):
        with TemporaryDirectory() as d:
            out=Path(d)
            stem=out/"unknown.png"
            stem.write_bytes(b"not approved candidate")
            with self.assertRaisesRegex(ValueError,"image hash changed"):
                r.export(self.role,CLEANER,SOURCE,stem,out/"bad")

    def test_clean_room_regeneration_all_five_exports(self):
        with TemporaryDirectory() as d:
            out=Path(d)
            r.export(self.role,CLEANER,SOURCE,ART,out)
            self.assertEqual(len(list(out.iterdir())),5)
            for f in out.iterdir():
                self.assertEqual(f.read_bytes(),(HERE/f.name).read_bytes(),f.name)


if __name__=="__main__":
    unittest.main()
