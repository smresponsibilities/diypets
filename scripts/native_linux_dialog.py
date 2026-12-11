"""Identify the real active X11 picker and clean up only its test session."""
import os
import signal
import subprocess
import time
from pathlib import Path


def active_x11_dialog(d, pid, title, window_atom, cardinal_atom, bad_window,
                      read_proc=lambda path: Path(path).read_text()):
    root = d.screen().root
    active_atom = d.intern_atom('_NET_ACTIVE_WINDOW')
    def active_id():
        prop = root.get_full_property(active_atom, window_atom)
        return int(prop.value[0]) if prop is not None and len(prop.value) else 0
    try:
        wid = active_id()
        if wid <= 0:
            return False
        win = d.create_resource_object('window', wid)
        name = win.get_full_property(d.intern_atom('_NET_WM_NAME'), d.intern_atom('UTF8_STRING'))
        label = name.value if name else win.get_wm_name()
        if isinstance(label, bytes):
            label = label.decode(errors='replace')
        if win.get_attributes().map_state != 2:
            return False
        owner = win.get_full_property(d.intern_atom('_NET_WM_PID'), cardinal_atom)
        if not owner or not len(owner.value):
            return False
        p = int(owner.value[0])
        if p == pid:
            owned = isinstance(label, str) and title in label
        else:
            owned = False
            try:
                if p <= 1 or read_proc(f'/proc/{p}/comm').strip() not in ('zenity', 'kdialog'):
                    return False
                for _ in range(16):
                    stat = read_proc(f'/proc/{p}/stat')
                    p = int(stat.rsplit(')', 1)[1].split()[1])
                    if p == pid:
                        owned = True
                        break
                    if p <= 1:
                        break
            except (OSError, ValueError, IndexError):
                return False
        return owned and active_id() == wid
    except bad_window:
        # The WM can clear the active ID or destroy the old window between
        # reads. Poll again; never send input to this stale target.
        return False


def live_group_members(group):
    members = []
    for path in Path('/proc').glob('[0-9]*/stat'):
        try:
            fields = path.read_text().rsplit(')', 1)[1].split()
            if int(fields[2]) == group and int(fields[3]) == group and fields[0] not in ('Z', 'X'):
                members.append(int(path.parent.name))
        except (OSError, ValueError, IndexError):
            continue
    return members


def stop_owned_linux_group(proc):
    """The caller MUST have created proc with start_new_session=True."""
    group = proc.pid
    if group <= 1 or group == os.getpgrp():
        raise AssertionError('refusing to terminate the test harness process group')
    if proc.poll() is None and (os.getpgid(group) != group or os.getsid(group) != group):
        raise AssertionError('application does not own its expected isolated session')
    for sig in (signal.SIGTERM, signal.SIGKILL):
        if live_group_members(group):
            try:
                os.killpg(group, sig)
            except ProcessLookupError:
                pass
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            proc.poll()
            if not live_group_members(group):
                proc.wait(timeout=1)
                return
            time.sleep(.1)
    raise AssertionError('owned application process group did not terminate')
