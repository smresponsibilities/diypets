import tempfile
import unittest
from pathlib import Path
from PIL import Image
from native_backdrop import backdrop_fraction, establish_backdrop, require_backdrop

RGB = (226, 176, 106)


class Clock:
    def __init__(self): self.t = 0.0
    def now(self): return self.t
    def sleep(self, dt): self.t += dt


class Root:
    def __init__(self): self.topmost = False; self.raised = 0
    def attributes(self, key, value):
        assert key == '-topmost'
        self.topmost = value
    def update(self): pass
    def lift(self): self.raised += 1
    def focus_force(self): pass


class Tests(unittest.TestCase):
    def test_foreground_window_rejected(self):
        clean = Image.new('RGB', (1024, 768), RGB)
        self.assertEqual(require_backdrop(clean, RGB), 1.0)
        blocked = clean.copy()
        blocked.paste((12, 12, 12), (26, 27, 1024, 653))
        self.assertLess(backdrop_fraction(blocked, RGB), .1)
        with self.assertRaises(AssertionError):
            require_backdrop(blocked, RGB)
        taskbar = clean.copy()
        taskbar.paste((240, 240, 240), (0, 720, 1024, 768))
        self.assertEqual(require_backdrop(taskbar, RGB), 1.0)

    def test_retry_and_restore_normal_level(self):
        root, c = Root(), Clock()
        clean = Image.new('RGB', (320, 240), RGB)
        frames = iter([Image.new('RGB', clean.size, 'black'), clean])
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'failed.png'
            def shot():
                self.assertFalse(root.topmost)
                return next(frames)
            got = establish_backdrop(root, shot, RGB, path, windows=True,
                                     clock=c.now, sleep=c.sleep)
            self.assertIs(got, clean)
            self.assertGreaterEqual(root.raised, 4)
            self.assertFalse(path.exists())
            self.assertFalse(root.topmost)

    def test_timeout_retains_failure_without_accepting_it(self):
        root, c = Root(), Clock()
        blocked = Image.new('RGB', (320, 240), 'black')
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'failed.png'
            with self.assertRaises(AssertionError):
                establish_backdrop(root, lambda: blocked, RGB, path, windows=True,
                                   timeout=.5, clock=c.now, sleep=c.sleep)
            self.assertTrue(path.exists())
            self.assertFalse(root.topmost)

    def test_late_clean_capture_is_not_a_pass(self):
        root, c = Root(), Clock()
        clean = Image.new('RGB', (320, 240), RGB)
        with tempfile.TemporaryDirectory() as d:
            def late():
                c.sleep(10)
                return clean
            with self.assertRaisesRegex(AssertionError, 'deadline'):
                establish_backdrop(root, late, RGB, Path(d)/'failed.png',
                                   timeout=.5, clock=c.now, sleep=c.sleep)


if __name__ == '__main__': unittest.main()
