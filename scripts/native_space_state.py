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
    """Require fresh, consecutive observations, all inside the deadline."""
    if timeout <= 0 or dwell <= 0:
        raise ValueError('positive timeout and dwell required')
    deadline = clock() + timeout
    start = previous = None
    count = 0
    max_gap = .75
    while clock() < deadline:
        began = clock()
        state = observe()
        now = clock()
        # A blocked WindowServer query or screenshot cannot establish that the
        # state persisted during the unobserved interval, or beyond timeout.
        if now >= deadline:
            return False
        fresh = now-began <= max_gap
        if previous is not None and now-previous > max_gap:
            start = None
            count = 0
        if state == expected and fresh:
            if start is None:
                start = now
            count += 1
            if count >= 3 and now-start >= dwell:
                return True
        else:
            start = None
            count = 0
        previous = now
        sleep(min(.15, deadline-now))
    return False
