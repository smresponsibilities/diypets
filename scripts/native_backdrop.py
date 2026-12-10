"""Verify the real desktop background before launching a native pet."""
import time
import numpy as np


def backdrop_fraction(image, rgb):
    pixels = np.asarray(image.convert('RGB'), dtype=np.int16)
    h, w = pixels.shape[:2]
    if h < 40 or w < 40:
        raise AssertionError('desktop capture is too small')
    # Exclude taskbar/menu edges but not a large foreground window.
    interior = pixels[h//10:9*h//10, w//10:9*w//10]
    return float((np.max(np.abs(interior-np.asarray(rgb, dtype=np.int16)), axis=2) <= 5).mean())


def require_backdrop(image, rgb):
    fraction = backdrop_fraction(image, rgb)
    assert fraction >= .95, f'controlled desktop backdrop not visible: {fraction:.3f}'
    return fraction


def establish_backdrop(root, capture, rgb, failure_path, windows=False,
                       timeout=5.0, clock=time.monotonic, sleep=time.sleep):
    """Raise the fixture before launch, then capture it at normal window level."""
    deadline = clock() + timeout
    last = None
    while clock() < deadline:
        if windows:
            # The terminal can remain above a newly created override-redirect
            # Tk window after the Creator closes. Reorder the fixture, then
            # relinquish topmost before the pet starts. Never cover a live pet.
            root.attributes('-topmost', True)
            try:
                root.update()
                root.lift()
            finally:
                root.attributes('-topmost', False)
            root.lift()
            root.focus_force()
        root.update()
        sleep(.2)
        last = capture()
        if clock() < deadline and backdrop_fraction(last, rgb) >= .95:
            return last
    if last is not None:
        last.save(failure_path)
        require_backdrop(last, rgb)
    raise AssertionError('controlled desktop backdrop did not settle before deadline')
