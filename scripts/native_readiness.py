"""Bounded readiness predicates; never count a blank capture as acceptance."""
import time
from pathlib import PurePosixPath
from urllib.parse import urlparse, unquote
from PIL import ImageChops


def stable_ready(read, timeout=12, dwell=.65, clock=time.monotonic, sleep=time.sleep):
    """Require uninterrupted readiness and fresh observations before input."""
    if timeout <= dwell or dwell <= 0:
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
        elif since is None or value != previous or now - last > .5:
            since = now
        elif now - since >= dwell:
            return value
        previous = value
        last = now
        sleep(.12)
    raise AssertionError('native panel did not become stably ready')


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
