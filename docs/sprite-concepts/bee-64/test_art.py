import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image, ImageSequence

from render import ROOT, ZOOM, checkboard, render, sprite

class ParcelTests(unittest.TestCase):
    def test_locked_anatomy_and_alpha(self):
        for mode in ("hover","comb"):
            for k in range(4):
                im=sprite(mode,k)
                self.assertEqual(im.size,(32,32))
                self.assertEqual(set(im.getchannel("A").tobytes()),{0,255})
                l,t,r,b=im.getbbox()
                self.assertTrue(0<l<r<32 and 0<t<b<32)
                self.assertEqual(im.getpixel((7,14)),(229,242,230,255))
                self.assertEqual(im.crop((8,15,27,18)).tobytes(),
                                 sprite("hover",0).crop((8,15,27,18)).tobytes())

    def test_distinct_actions_not_whole_sprite_translation(self):
        for mode in ("hover","comb"):
            frames=[sprite(mode,k) for k in range(4)]
            self.assertEqual(len({f.tobytes() for f in frames}),4)
            motionbox=(0,0,32,12) if mode=="hover" else (0,19,32,32)
            self.assertEqual(len({f.crop(motionbox).tobytes() for f in frames}),4)
        self.assertEqual(len({sprite("hover",k).crop((0,18,32,32)).tobytes() for k in range(4)}),1)
        # Idle body stays level; the second action explicitly lifts its hind leg.
        bottoms=[sprite("hover",k).getbbox()[3] for k in range(4)]
        self.assertEqual(max(bottoms)-min(bottoms),0)

    def test_checked_in_master_and_exact_strips(self):
        with Image.open(ROOT/"master-32.png") as im:
            self.assertEqual(im.convert("RGBA").tobytes(),sprite("hover",0).tobytes())
        with Image.open(ROOT/"master-128.png") as im:
            self.assertEqual(im.convert("RGBA").tobytes(),sprite("hover",0).resize((128,128),ZOOM).tobytes())
        for mode in ("hover","comb"):
            with Image.open(ROOT/(mode+"-strip.png")) as strip:
                self.assertEqual(strip.size,(128,32))
                for k in range(4):
                    self.assertEqual(strip.crop((k*32,0,k*32+32,32)).tobytes(),sprite(mode,k).tobytes())

    def test_files_play_in_order_and_at_review_speed(self):
        for mode in ("hover","comb"):
            for scale in (1,4):
                with Image.open(ROOT/f"{mode}-{scale*32}px.gif") as im:
                    self.assertEqual((im.n_frames, im.info["loop"]),(4,0))
                    for k, frame in enumerate(ImageSequence.Iterator(im)):
                        self.assertEqual(frame.info["duration"],140)
                        self.assertEqual(frame.convert("RGB").tobytes(),
                                         checkboard(sprite(mode,k),scale).tobytes())

    def test_regeneration_matches_all_decoded_assets(self):
        # Compare pixels rather than compressed bytes across Pillow versions.
        with TemporaryDirectory() as folder:
            path=Path(folder); render(path)
            self.assertEqual(len(list(path.iterdir())),9)
            for f in path.iterdir():
                with Image.open(ROOT/f.name) as saved, Image.open(f) as rebuilt:
                    self.assertEqual(saved.size, rebuilt.size)
                    self.assertEqual(saved.n_frames,rebuilt.n_frames)
                    for k in range(saved.n_frames):
                        saved.seek(k); rebuilt.seek(k)
                        self.assertEqual(saved.convert("RGBA").tobytes(),rebuilt.convert("RGBA").tobytes())

if __name__=="__main__":
    unittest.main()
