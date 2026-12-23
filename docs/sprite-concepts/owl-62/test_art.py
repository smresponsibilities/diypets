"""Failing controls for the review art validator (not a DIYPets runtime test)."""
import unittest
from PIL import ImageDraw
from render import owl, validate


class OwlArtControls(unittest.TestCase):
    def test_real_clips(self):
        for clip in ("blink", "hoot"):
            self.assertEqual(len(validate([owl(clip, i) for i in range(4)], owl())), 4)

    def test_duplicate_poses_do_not_pass_as_motion(self):
        master = owl()
        with self.assertRaises(AssertionError):
            validate([master, master, owl("blink", 2), owl("blink", 3)], master)

    def test_off_grid_pixel_does_not_pass(self):
        frame = owl()
        frame.putpixel((4, 4), (1, 2, 3, 255))
        with self.assertRaises(AssertionError):
            validate([frame, owl("blink", 1), owl("blink", 2), owl("blink", 3)], owl())

    def test_detached_art_does_not_pass_even_when_grid_aligned(self):
        frame = owl()
        ImageDraw.Draw(frame).rectangle((52, 8, 53, 9), fill=(1, 2, 3, 255))
        with self.assertRaises(AssertionError):
            validate([frame, owl("blink", 1), owl("blink", 2), owl("blink", 3)], owl())


if __name__ == "__main__":
    unittest.main()
