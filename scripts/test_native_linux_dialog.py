import os
import subprocess
import sys
import unittest
from types import SimpleNamespace as NS
from native_linux_dialog import active_x11_dialog, live_group_members, stop_owned_linux_group


class BadWindow(Exception):
    pass


class Display:
    def __init__(self, ids=(20, 20), owner=11, mapped=2, broken=False, title='Import PNG'):
        self.ids = iter(ids)
        self.owner, self.mapped, self.broken, self.title = owner, mapped, broken, title
        self.created = []
    def screen(self):
        return NS(root=self)
    def intern_atom(self, name):
        return name
    def create_resource_object(self, kind, wid):
        self.created.append(wid)
        if self.broken:
            raise BadWindow()
        return self
    def get_full_property(self, key, atom):
        if key == '_NET_ACTIVE_WINDOW':
            value = next(self.ids, 0)
            return NS(value=[value]) if value is not None else None
        if key == '_NET_WM_NAME':
            return NS(value=self.title)
        if key == '_NET_WM_PID':
            return NS(value=[self.owner])
        raise AssertionError(key)
    def get_attributes(self):
        return NS(map_state=self.mapped)


def check(d, read_proc=lambda path: ''):
    return active_x11_dialog(d, 11, 'Import PNG', 1, 2, BadWindow, read_proc)


class Tests(unittest.TestCase):
    def test_missing_and_zero(self):
        for id in (None, 0):
            d = Display(ids=(id,))
            self.assertFalse(check(d))
            self.assertEqual(d.created, [])
    def test_destroyed(self):
        self.assertFalse(check(Display(broken=True)))
    def test_changed_active(self):
        self.assertFalse(check(Display(ids=(20, 21))))
    def test_real_owned_window(self):
        self.assertTrue(check(Display()))
        self.assertFalse(check(Display(mapped=0)))
        self.assertFalse(check(Display(title='Wrong title')))
    def test_zenity_ancestry(self):
        def proc(path):
            return {'/proc/22/comm': 'zenity\n', '/proc/22/stat': '22 (zenity) S 11'}[path]
        self.assertTrue(check(Display(owner=22, title='zenity'), proc))
        self.assertFalse(check(Display(owner=22), lambda path: 'unrelated'))
        def vanished(path):
            raise FileNotFoundError(path)
        self.assertFalse(check(Display(owner=22), vanished))
    @unittest.skipUnless(sys.platform.startswith('linux'), 'Linux process sessions only')
    def test_orphan_picker_group_cleanup(self):
        sibling = subprocess.Popen([sys.executable, '-c', 'import time;time.sleep(60)'], start_new_session=True)
        proc = subprocess.Popen([sys.executable, '-c', 'import subprocess,sys;subprocess.Popen([sys.executable,"-c","import time;time.sleep(60)"]);'], start_new_session=True)
        try:
            proc.wait(timeout=5)
            self.assertTrue(live_group_members(proc.pid))
            stop_owned_linux_group(proc)
            self.assertFalse(live_group_members(proc.pid))
            self.assertIsNone(sibling.poll())
        finally:
            stop_owned_linux_group(proc)
            stop_owned_linux_group(sibling)


if __name__ == '__main__': unittest.main()
