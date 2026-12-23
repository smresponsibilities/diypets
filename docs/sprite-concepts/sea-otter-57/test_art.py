"""Review-art controls; these do not exercise the runtime or accept a pack."""
import unittest

from PIL import ImageDraw

from render import otter, validate


def cycle(name):
    return [otter(name, i) for i in range(4)]


class SeaOtterArtTests(unittest.TestCase):
    def test_valid_two_clips(self):
        for clip in ("swim", "float"):
            self.assertEqual(len(validate(clip, cycle(clip))["bounds"]), 4)

    def test_duplicate_pose_cannot_fake_articulation(self):
        frames = cycle("swim")
        frames[2] = frames[1]
        with self.assertRaises(AssertionError):
            validate("swim", frames)

    def test_head_patch_is_fixed_even_when_canvas_geometry_stays_valid(self):
        frames = cycle("float")
        p = (16, 60)
        self.assertEqual(frames[1].getpixel(p)[3], 255)
        ImageDraw.Draw(frames[1]).rectangle((16,60,17,61), fill="#b91451")
        with self.assertRaisesRegex(AssertionError, "fixed head anchor"):
            validate("float", frames)

    def test_grid_aligned_detached_island_rejected(self):
        frames = cycle("swim")
        ImageDraw.Draw(frames[1]).rectangle((80,16,81,17), fill="#b91451")
        with self.assertRaisesRegex(AssertionError, "detached"):
            validate("swim", frames)

    def test_no_swim_face_in_sleeping_float(self):
        frames = cycle("float")
        patch = (10,44,39,75)
        for f in frames:
            f.paste(otter().crop(patch), (patch[0],patch[1]))
        with self.assertRaises(AssertionError):
            validate("float", frames)


if __name__ == "__main__":
    unittest.main()
