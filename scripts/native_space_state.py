"""Require persistent agreement between native window metadata and real pixels."""
import time
import numpy as np


def classify_space(image, center, native_before, native_after, exists):
    if not exists or native_before != native_after:
        return 'transition'
    pixels = np.asarray(image.convert('RGB'), dtype=np.int16)
    color = np.max(np.abs(pixels - [237, 18, 104]), axis=2) < 35
    x, y = center
    if x < 8 or y < 8 or x+8 > color.shape[1] or y+8 > color.shape[0]:
        return 'transition'
    home = float(color[y-8:y+8, x-8:x+8].mean()) > .85
    present = int(color.sum()) >= 1024
    if native_before and home:
        return 'home'
    if not native_before and not present:
        return 'away'
    return 'transition'


def stable_state(observe, expected, timeout=12, dwell=1.2, clock=time.monotonic, sleep=time.sleep):
    """A transient witness disappearance must never initiate the reverse swipe."""
    deadline = clock() + timeout
    start = None
    while clock() < deadline:
        state = observe()
        now = clock()
        if state == expected:
            if start is None:
                start = now
            if now-start >= dwell:
                return True
        else:
            start = None
        sleep(.15)
    return False
