"""Offline review-art controls; no runtime dependency."""
import unittest

from render import butterfly, validate


def cycle(clip):
    return [butterfly(clip,i) for i in range(4)]


class MonarchArtTests(unittest.TestCase):
    def test_shared_master_and_real_cyclic_motion(self):
        for name in ("flutter", "land"):
            frames=cycle(name)
            self.assertEqual(frames[0].tobytes(), butterfly().tobytes())
            self.assertEqual(len(validate(name,frames)["bounds_source_px"]),4)

    def test_duplicate_phase_is_rejected(self):
        frames=cycle("flutter")
        frames[1]=frames[0]
        with self.assertRaisesRegex(AssertionError,"no actual wing movement"):
            validate("flutter",frames)

    def test_flutter_root_cannot_drift(self):
        frames=cycle("flutter")
        p=frames[2].copy()
        frames[2].paste((0,0,0,0),(0,0,32,32))
        frames[2].paste(p,(0,1))
        with self.assertRaisesRegex(AssertionError,"flutter anchor drift"):
            validate("flutter",frames)

    def test_contact_toe_pixels_cannot_drift(self):
        frames=cycle("land")
        frames[3].putpixel((9,26),(142,92,65,255))
        with self.assertRaisesRegex(AssertionError,"ground toes moved"):
            validate("land",frames)

    def test_detached_pattern_dot_rejected(self):
        frames=cycle("flutter")
        frames[0].putpixel((28,2),(255,231,174,255))
        with self.assertRaisesRegex(AssertionError,"detached"):
            validate("flutter",frames)


if __name__=="__main__":
    unittest.main()
