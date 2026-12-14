"""Select a real source output; never substitute a same-monitor drag."""


def contains(rect, origin):
    x, y, w, h = rect
    l, t = origin
    return w > 0 and h > 0 and l <= x and t <= y and x+w <= l+800 and y+h <= t+600


def source_output(rect, secondary):
    candidates = [p for p in ((0, 0), secondary) if contains(rect, p)]
    return candidates[0] if len(candidates) == 1 else None


def cross_display_route(rect, secondary):
    source = source_output(rect, secondary)
    if source is None:
        raise AssertionError('pet not fully on an active output: '+str(rect))
    # Always prove primary -> secondary, even when the WM/runner relocated
    # the pet to the new output during attach. In that case first drag back.
    return [(secondary, (0, 0)), ((0, 0), secondary)] if source == secondary else [((0, 0), secondary)]
