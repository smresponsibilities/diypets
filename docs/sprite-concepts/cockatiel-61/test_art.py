"""Passing and failing controls for the Cockatiel review art (not runtime tests)."""
import unittest

from PIL import ImageDraw

from render import bird, validate


def clip(name):
    return [bird(name,i) for i in range(4)]


class CockatielArtTests(unittest.TestCase):
    def test_full_clips_share_same_master(self):
        for name in ("perch", "hop", "talk"):
            frames = clip(name)
            self.assertEqual(frames[0].tobytes(), bird().tobytes())
            self.assertEqual(len(validate(name, frames)["lowest_opaque_rows"]), 4)

    def test_duplicate_holds_cannot_fake_motion(self):
        frames = clip("talk")
        frames[2] = frames[1]
        with self.assertRaises(AssertionError):
            validate("talk", frames)

    def test_small_ground_motion_is_not_a_hop(self):
        frames = clip("hop")
        frames[2] = bird("hop", 0)
        with self.assertRaisesRegex(AssertionError, "leave the rail"):
            validate("hop", frames)

    def test_fixed_perch_feet_reject_changes(self):
        frames = clip("perch")
        self.assertEqual(frames[1].getpixel((44,112))[3], 255)
        ImageDraw.Draw(frames[1]).rectangle((44,112,45,113),fill="#bc3450")
        with self.assertRaisesRegex(AssertionError, "feet moved"):
            validate("perch", frames)

    def test_detached_grid_aligned_pixel_is_rejected(self):
        frames = clip("perch")
        ImageDraw.Draw(frames[1]).rectangle((94,12,95,13),fill="#bc3450")
        with self.assertRaisesRegex(AssertionError, "detached"):
            validate("perch", frames)


if __name__ == "__main__":
    unittest.main()
