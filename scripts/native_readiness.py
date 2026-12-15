"""Bounded readiness predicates; never count a blank capture as acceptance."""
import time
from pathlib import PurePosixPath
from urllib.parse import urlparse, unquote
from PIL import ImageChops


def stable_ready(read, timeout=12, dwell=.65, clock=time.monotonic, sleep=time.sleep, max_gap=.5):
    """Require uninterrupted readiness and fresh observations before input."""
    if timeout <= dwell or dwell <= 0 or max_gap <= 0:
        raise ValueError('invalid readiness timing')
    deadline = clock() + timeout
    since = None
    previous = None
    while clock() < deadline:
        value = read()
        now = clock()
        if now >= deadline:
            break
        if not value:
            since = None
        elif since is None or value != previous or now - last > max_gap:
            since = now
        elif now - since >= dwell:
            return value
        previous = value
        last = now
        sleep(.12)
    raise AssertionError('native panel did not become stably ready')


def mac_panel_chrome(root, value):
    """Traverse dialog chrome, not hundreds of file-browser rows."""
    from collections import deque
    queue = deque([(root, 0)])
    items = []
    while queue and len(items) < 240:
        item, depth = queue.popleft()
        items.append(item)
        role = value(item, "AXRole")
        if depth < 12 and role not in {"AXTable", "AXOutline", "AXList", "AXBrowser", "AXRow", "AXCell"}:
            queue.extend((child, depth + 1) for child in value(item, "AXChildren") or [])
    # A truncated search cannot establish uniqueness.
    return items if not queue else []


def unique_mac_action(items, value, labels):
    """Resolve an enabled native button, deduplicating identical AX objects."""
    matches = []
    for item in items:
        if value(item, "AXRole") != "AXButton":
            continue
        label = str(value(item, "AXTitle") or "").casefold()
        if label in labels and value(item, "AXEnabled") and item not in matches:
            matches.append(item)
    return matches[0] if len(matches) == 1 else None


def selected_exact(records, path):
    """An explicit, single selected row, never a search field or arbitrary label."""
    if len(records) != 1:
        return False
    record = records[0]
    if record.get('url'):
        url = urlparse(record['url'])
        return url.scheme == 'file' and url.netloc in ('', 'localhost') and unquote(url.path) == str(path)
    return PurePosixPath(str(path)).name in record.get('names', [])


class StartupPaint:
    """Only a fully unchanged backdrop before first verified artwork is startup."""
    def __init__(self, started, timeout=5.0):
        if timeout <= 0:
            raise ValueError('invalid paint timeout')
        self.deadline = started + timeout
        self.ready = False
        self.blank_frames = 0

    def pending(self, before, after, now):
        if before.size != after.size:
            raise AssertionError('capture dimensions changed')
        blank = ImageChops.difference(before.convert('RGB'), after.convert('RGB')).getbbox() is None
        if not blank:
            return False
        if self.ready or now >= self.deadline:
            raise AssertionError('native artwork invisible after first-paint deadline or verified frame')
        self.blank_frames += 1
        return True

    def verified(self):
        self.ready = True
