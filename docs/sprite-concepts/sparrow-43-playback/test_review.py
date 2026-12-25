from io import BytesIO
import os
from pathlib import Path
import tempfile
import unittest

from PIL import Image

import rebuild

HERE = Path(__file__).resolve().parent
SOURCE = Path(os.getenv("DIYPETS_SPARROW_REFS", rebuild.REFS))


class PlaybackSheet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = rebuild.pinned(SOURCE)
        cls.walk = rebuild.decode(cls.archive["walk.gif"])
        cls.preview = rebuild.decode(cls.archive["preview.gif"])
        with Image.open(BytesIO(cls.archive["contact_sheet.png"])) as contact:
            cls.receipt = rebuild.inspect(cls.walk, cls.preview, contact)

    def test_archive_montage_is_not_gif_playback(self):
        self.assertEqual(self.receipt["archive_montage_cells"], 10)
        self.assertEqual(self.receipt["archive_montage_identical_cell_pairs_1_based"], [[1, 7], [2, 8]])
        self.assertEqual(self.receipt["playback_indices"], list(range(1,9)))

    def test_same_frames_with_authored_timing_and_real_wrap(self):
        self.assertEqual(self.receipt["playback_durations_ms"], {"walk": [140]*8,"preview": [200]*8})
        self.assertEqual(len(set(self.receipt["rgba_hashes"])), 8)
        self.assertEqual((max(self.receipt["rgba_adjacent_pixels"]), self.receipt["rgba_wrap_pixels"]),
                         (5783, 6231))
        self.assertFalse(self.receipt["ground_lock_established"])

    def test_both_gifs_have_no_disconnected_opaque_islands(self):
        for clip in (self.walk, self.preview):
            for im, _ in clip:
                for xy in ((0,0),(127,0),(0,127),(127,127)):
                    self.assertEqual(im.getpixel(xy)[3], 0)
                self.assertEqual(len(rebuild.component_sizes(im)), 1)

    def test_component_detector_flags_detached_pixel(self):
        im = self.walk[0][0].copy()
        im.putpixel((0,0), (200,20,20,255))
        self.assertEqual(rebuild.component_sizes(im), [4286,1])

    def test_mismatching_motion_or_files_fail_closed(self):
        with Image.open(BytesIO(self.archive["contact_sheet.png"])) as contact:
            reversed_poses = list(reversed(self.preview))
            with self.assertRaisesRegex(ValueError, "same unique pose sequence"):
                rebuild.inspect(self.walk, reversed_poses, contact)
        with tempfile.TemporaryDirectory() as p:
            (Path(p)/"contact_sheet.png").write_bytes(b"unverified derivative")
            with self.assertRaisesRegex(ValueError, "archive file changed"):
                rebuild.pinned(Path(p))

    def test_checked_in_sheet_exactly_shows_decoded_frames(self):
        with tempfile.TemporaryDirectory() as p:
            rebuild.export(SOURCE, Path(p))
            for name in ("playback-sheet.png", "receipt.json"):
                self.assertEqual((Path(p)/name).read_bytes(), (HERE/name).read_bytes())
            with Image.open(Path(p)/"playback-sheet.png") as sheet:
                for dark in (False, True):
                    top = 22 + (172 if dark else 0)
                    for i, (frame, _) in enumerate(self.walk):
                        left = i * 128
                        self.assertEqual(
                            sheet.crop((left,top,left+128,top+128)).tobytes(),
                            rebuild.composite(frame,dark).tobytes(),
                        )


if __name__ == "__main__":
    unittest.main()
