"""Offline art verification controls; not a runtime or pack acceptance test."""
import unittest

from PIL import ImageDraw

from render import mallard, validate


def cycle(name):
    return [mallard(name,i) for i in range(4)]


class MallardArtTests(unittest.TestCase):
    def test_two_motion_studies_share_one_master(self):
        for name in ("waddle", "dabble"):
            frames=cycle(name)
            self.assertEqual(frames[0].tobytes(), mallard().tobytes())
            self.assertEqual(len(validate(name,frames)["bounds"]),4)

    def test_duplicate_waddle_pose_cannot_fake_motion(self):
        frames=cycle("waddle")
        frames[3]=frames[2]
        with self.assertRaises(AssertionError):
            validate("waddle",frames)

    def test_dabbling_web_toes_do_not_slide(self):
        frames=cycle("dabble")
        self.assertEqual(frames[1].getpixel((48,114))[3],255)
        ImageDraw.Draw(frames[1]).rectangle((48,114,49,115),fill="#a02c41")
        with self.assertRaisesRegex(AssertionError, "feet slid"):
            validate("dabble",frames)

    def test_ground_contact_is_rechecked_even_for_valid_aligned_art(self):
        frames=cycle("waddle")
        p=frames[1].copy()
        frames[1].paste((0,0,0,0),(0,0,128,128))
        frames[1].paste(p,(0,-2))
        with self.assertRaisesRegex(AssertionError,"planted foot line"):
            validate("waddle",frames)

    def test_detached_pixel_cluster_rejected(self):
        frames=cycle("waddle")
        ImageDraw.Draw(frames[1]).rectangle((88,14,89,15),fill="#a02c41")
        with self.assertRaisesRegex(AssertionError,"detached"):
            validate("waddle",frames)


if __name__=="__main__":
    unittest.main()
