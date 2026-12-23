import os
from pathlib import Path
import tempfile
import unittest

from PIL import Image

import review

HERE = Path(__file__).resolve().parent
SOURCE = Path(os.getenv("DIYPETS_WHALE_REFS",review.REFS))


class WhaleDiagnostic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.walk=review.load(SOURCE,"walk.gif")
        cls.preview=review.load(SOURCE,"preview.gif")
        cls.frames,cls.result=review.analyze(cls.walk,cls.preview)

    def test_only_eight_gif_control_delay_bytes_differ(self):
        self.assertEqual(len(self.walk),len(self.preview))
        self.assertEqual(len(self.result["delay_byte_offsets_zero_based_and_durations_ms"]),8)
        self.assertEqual(sum(a!=b for a,b in zip(self.walk,self.preview)),8)

    def test_cross_palette_or_image_payload_change_is_rejected(self):
        changed=bytearray(self.preview)
        changed[44]^=1
        with self.assertRaisesRegex(ValueError,"outside eight"):
            review.analyze(self.walk,changed)

    def test_alpha_is_connected_in_both_clips_and_no_rectangular_matte(self):
        self.assertEqual(self.result["matching_rgba_poses"],8)
        for f in self.frames:
            pts=review.foreground(f)
            self.assertEqual(len(review.components(pts)),1)
            self.assertLess(len(pts),3000)
            self.assertNotIn((0,0),pts)
            self.assertNotIn((127,127),pts)
        self.assertEqual(review.components(review.foreground(self.frames[0])|{(0,0)}),[2600,1])

    def test_tail_kick_is_not_at_the_pixel_count_seam(self):
        self.assertEqual(self.result["rgba_pixels_changed_wrap"],3280)
        self.assertEqual(self.result["rgba_pixels_changed_largest_adjacent"],3022)
        for trace in self.result["tail_mean_y_by_minimum_column"].values():
            self.assertEqual(trace["max_step_frames_1_based"],[6,7])
            self.assertLess(trace["wrap_magnitude_y"],4)
            self.assertGreater(trace["max_step_magnitude_y"],16)
        self.assertFalse(self.result["runtime_waterline_or_atlas_verified"])

    def test_output_matches_exact_clean_rebuild(self):
        with tempfile.TemporaryDirectory() as d:
            review.export(SOURCE,Path(d))
            for n in ("whale-tail-diagnostic.png","receipt.json","swim-8x128.png","swim-playback-proof.png","swim-review-140ms.gif","swim-review-180ms.gif"):
                self.assertEqual((Path(d)/n).read_bytes(),(HERE/n).read_bytes())


    def test_full_transparent_sheet_keeps_all_original_pixels(self):
        with Image.open(HERE/"swim-8x128.png") as full:
            self.assertEqual((full.mode,full.size),("RGBA",(1024,128)))
            for i,expected in enumerate(self.frames):
                self.assertEqual(full.crop((i*128,0,(i+1)*128,128)).tobytes(),expected.tobytes())


    def test_both_regenerated_gifs_keep_every_pose_color_alpha_timing_and_wrap(self):
        expected=[f.tobytes() for f in self.frames]
        for delay,original in ((140,self.walk),(180,self.preview)):
            clip=(HERE/f"swim-review-{delay}ms.gif").read_bytes()
            self.assertNotEqual(clip,original)
            self.assertEqual([f.tobytes() for f in review.decode(clip,delay)],expected)
            self.assertEqual(review.delta(review.decode(clip,delay)[-1],review.decode(clip,delay)[0]),3280)

    def test_soft_alpha_is_rejected_instead_of_silently_requantized(self):
        im=self.frames[0].copy()
        im.putpixel((0,0),(0,0,0,128))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError,"without changing RGBA"):
                review.write_loop([im,*self.frames[1:]],140,Path(tmp)/"out.gif")


if __name__=="__main__":
    unittest.main()
