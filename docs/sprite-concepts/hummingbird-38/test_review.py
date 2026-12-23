import io
import os
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageSequence
import rebuild as m

HERE = Path(__file__).resolve().parent
SOURCE = Path(os.getenv("DIYPETS_38_REFS", HERE.parents[1] / "sprite-references" / "38"))


class HoverReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        cls.native, cls.r = m.export(SOURCE,cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_existing_gif_not_a_transparent_sprite(self):
        with Image.open(SOURCE / "walk.gif") as im:
            self.assertEqual(im.n_frames,8)
            for frame in ImageSequence.Iterator(im):
                rgba=frame.convert("RGBA")
                self.assertEqual(rgba.getpixel((0,0)), (0,0,0,255))
                self.assertGreater(rgba.getchannel("A").histogram()[255], 16370)
        repaired=(self.out/"walk-repaired.gif").read_bytes()
        source=(SOURCE/"walk.gif").read_bytes()
        self.assertEqual(sum(a!=b for a,b in zip(repaired,source)),8)
        with Image.open(io.BytesIO(repaired)) as r, Image.open(SOURCE/"preview.gif") as ref:
            self.assertEqual(r.n_frames,ref.n_frames)
            for i in range(8):
                r.seek(i);ref.seek(i)
                self.assertEqual(r.convert("RGBA").tobytes(),ref.convert("RGBA").tobytes())
                self.assertEqual((r.info["duration"],ref.info["duration"]),(140,150))

    def test_rebuilt_playback_including_seam(self):
        seen=set(); measured=[]
        with Image.open(self.out / "hover-review.gif") as im:
            self.assertEqual((im.n_frames,im.size,im.info.get("loop")), (8,(128,128),0))
            for n,frame in enumerate(ImageSequence.Iterator(im)):
                rgba=frame.convert("RGBA"); self.assertEqual(frame.info["duration"],140)
                self.assertEqual(frame.disposal_method,2)
                self.assertEqual(rgba.getchannel("A").tobytes(), self.native[n].getchannel("A").tobytes())
                # Compare as displayed on contrasting backgrounds, ignore RGB under alpha=0.
                expected=m.palette_frame(self.native[n]); expected.info["transparency"]=255
                for dark in (True,False):
                    l=m.checker(m.SIZE,dark); r=l.copy()
                    l.paste(rgba,mask=rgba.getchannel("A"))
                    e=expected.convert("RGBA");r.paste(e,mask=e.getchannel("A"))
                    self.assertEqual(l.tobytes(),r.tobytes())
                self.assertTrue(all(rgba.getpixel(p)[3] == 0 for p in ((0,0),(127,127),(0,127),(127,0))))
                measured.append(m.iris(rgba,(39,47,46,57)))
                seen.add(rgba.tobytes())
        self.assertEqual(len(seen),8)
        self.assertEqual(max(m.steps(measured)),1)
        self.assertEqual(m.steps(measured)[0],0)
        self.assertEqual(max(self.r["originalStepsManhattanIncludingWrap"]),12)
        self.assertEqual(self.r["originalStepsManhattanIncludingWrap"][0],11)

    def test_color_and_alpha_survive_translation(self):
        for i,src in enumerate(m.decode((SOURCE/"preview.gif").read_bytes())):
            x,y=m.iris(src,m.IRIS_WINDOWS[i]);dx,dy=42-x,m.HOVER_Y[i]-y
            expected=Image.new("RGBA",m.SIZE);expected.paste(src,(dx,dy))
            self.assertEqual(expected.tobytes(),self.native[i].tobytes())

    def test_one_reference_pose_is_bounded_not_exact(self):
        stats=self.r["firstPoseAlphaComparison"]
        self.assertGreater(stats["intersection"]/stats["union"],.92)
        self.assertGreater(stats["maskOnly"],0)
        self.assertFalse(self.r["originalAtlasRecovered"])

    def test_rejected_wrong_or_cropped_sources(self):
        with tempfile.TemporaryDirectory() as scratch:
            (Path(scratch)/"icon.png").write_bytes(b"wrong reference")
            with self.assertRaises(ValueError):m.get_inputs(Path(scratch))
        src=bytearray((SOURCE/"walk.gif").read_bytes())
        # GIF descriptor after the first frame's preceding graphic control block.
        offset=src.index(b"\x21\xf9\x04")
        idx=src.index(b"\x2c",offset+8); src[idx+1]=1
        with self.assertRaisesRegex(ValueError,"delta tile"):m.gce_slots(src)
        ref=bytearray((SOURCE/"preview.gif").read_bytes());ref[15]^=1
        with self.assertRaisesRegex(ValueError,"artwork differs"):
            m.repair((SOURCE/"walk.gif").read_bytes(),ref)

    def test_checked_in_assets(self):
        for f in ("receipt.json","hover-review.gif","walk-repaired.gif","contact-sheet.png"):
            self.assertEqual((self.out/f).read_bytes(),(HERE/f).read_bytes(), f)


if __name__ == "__main__":
    unittest.main()
