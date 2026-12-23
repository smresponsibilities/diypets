from io import BytesIO
import os
from pathlib import Path
import tempfile
import unittest

from PIL import Image, ImageSequence

import rebuild


HERE = Path(__file__).resolve().parent
REFS = Path(os.getenv("DIYPETS_TRI22_REFS", rebuild.REFS))


class ArchivedCycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.walk = rebuild.pinned(REFS, "preview_walk.gif")
        cls.preview = rebuild.pinned(REFS, "preview.gif")
        cls.out, cls.old, cls.new = rebuild.one_cycle(cls.walk, cls.preview)

    def test_prefix_unchanged_at_real_gif_block_boundary(self):
        starts = rebuild.gif_frame_starts(self.walk)
        self.assertEqual(len(starts), 10)
        self.assertEqual(self.out, self.walk[:starts[8]]+b"\x3b")
        self.assertEqual(rebuild.gif_frame_starts(self.out), starts[:8])

    def test_decoder_visual_and_timing_parity(self):
        before = rebuild.decoded_pixels(self.old)
        after = rebuild.decoded_pixels(self.new)
        reference = rebuild.decoded_pixels(rebuild.decode(self.preview))
        self.assertEqual(before[:8], reference)
        self.assertEqual(before[8:], reference[:2])
        self.assertEqual(after, reference)
        self.assertEqual(len(set(after)), 8)
        with Image.open(BytesIO(self.out)) as gif:
            self.assertEqual((gif.n_frames, gif.size, gif.info["loop"]), (8,(128,128),0))
            self.assertEqual([f.info["duration"] for f in ImageSequence.Iterator(gif)], [140]*8)
        for rgb in ("#f3eddc","#232526"):
            for (before_frame,_), (after_frame,_) in zip(self.old,self.new):
                bg=Image.new("RGBA", (128,128), rgb)
                self.assertEqual(Image.alpha_composite(bg,before_frame).tobytes(),
                                 Image.alpha_composite(bg,after_frame).tobytes())

    def test_wrap_removes_replayed_prefix_only(self):
        a,b = rebuild.decoded_pixels(self.old), rebuild.decoded_pixels(self.new)
        self.assertEqual(a[-2:]+a[:3], b[:2]+b[:3])
        self.assertEqual(b[-2:]+b[:3], a[6:8]+a[:3])
        self.assertEqual(sum(delay for _,delay in self.old), 1400)
        self.assertEqual(sum(delay for _,delay in self.new), 1120)

    def test_different_suffix_not_cut(self):
        # The old frame 9 begins with a cropped image descriptor, unlike frame 8;
        # use independent full-frame source positions to modify an actual RGB value.
        starts = rebuild.gif_frame_starts(self.walk)
        mutated = bytearray(self.walk)
        desc = starts[9] + 8
        self.assertEqual(mutated[desc], 0x2C)
        self.assertTrue(mutated[desc+9] & 128)
        palette = desc + 10
        mutated[palette:palette+3*16] = bytes(v ^ 0xFF for v in mutated[palette:palette+3*16])
        with self.assertRaisesRegex(ValueError,"exact replay"):
            rebuild.one_cycle(mutated, self.preview)

    def test_bad_input_fails_before_export(self):
        with self.assertRaises(ValueError):
            rebuild.gif_frame_starts(self.walk[:-4])
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/"preview.gif").write_bytes(self.preview[:40])
            with self.assertRaisesRegex(ValueError,"source bytes changed"):
                rebuild.pinned(Path(tmp),"preview.gif")

    def test_checkout_outputs_match_clean_rebuild(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = rebuild.export(REFS, Path(tmp))
            self.assertTrue(result["keptGifPrefixBitExact"])
            self.assertFalse(result["nativeAssetOrRuntimeEvidence"])
            for name in ("walk-single-cycle.gif","receipt.json","contact-sheet.png"):
                self.assertEqual((Path(tmp)/name).read_bytes(),(HERE/name).read_bytes(),name)


if __name__ == "__main__":
    unittest.main()
