import unittest
from pathlib import PurePosixPath
from PIL import Image
from native_readiness import stable_ready, selected_exact, StartupPaint, unique_mac_action, mac_panel_chrome


class Clock:
    def __init__(self): self.t = 0.
    def now(self): return self.t
    def sleep(self, seconds): self.t += seconds


class Tests(unittest.TestCase):
    def test_ready(self):
        c = Clock()
        self.assertEqual(stable_ready(lambda: 'panel' if c.t >= .6 else None, clock=c.now, sleep=c.sleep), 'panel')
        self.assertGreaterEqual(c.t, 1.25)

    def test_flicker(self):
        c = Clock()
        with self.assertRaises(AssertionError):
            stable_ready(lambda: 'panel' if int(c.t*10)%2 else None, timeout=2, clock=c.now, sleep=c.sleep)

    def test_identity_changes(self):
        c = Clock()
        with self.assertRaises(AssertionError):
            stable_ready(lambda: str(int(c.t*10)), timeout=2, clock=c.now, sleep=c.sleep)

    def test_stale_read(self):
        c = Clock()
        def read():
            c.sleep(.7)
            return 'panel'
        with self.assertRaises(AssertionError):
            stable_ready(read, timeout=3, clock=c.now, sleep=c.sleep)

    def test_slow_ax_samples(self):
        c = Clock()
        def read():
            c.sleep(.7)
            return 'owned-cancel'
        self.assertEqual(stable_ready(read, timeout=6, max_gap=3., clock=c.now, sleep=c.sleep), 'owned-cancel')
        self.assertGreaterEqual(c.t, 1.52)

    def test_stalled_ax_samples(self):
        c = Clock()
        def read():
            c.sleep(3.1)
            return 'owned-cancel'
        with self.assertRaises(AssertionError):
            stable_ready(read, timeout=12, max_gap=3., clock=c.now, sleep=c.sleep)

    def test_mac_chrome_excludes_file_rows(self):
        nodes = {0: {"AXRole":"AXWindow","AXChildren":[1,2,3]},
                 1: {"AXRole":"AXTable","AXChildren":list(range(4,604))},
                 2: {"AXRole":"AXButton","AXTitle":"Cancel","AXEnabled":True},
                 3: {"AXRole":"AXButton","AXTitle":"Open","AXEnabled":False}}
        nodes.update({n:{"AXRole":"AXRow","AXChildren":[]} for n in range(4,604)})
        touched=[]
        def value(item,key):
            touched.append(item)
            return nodes[item].get(key)
        controls=mac_panel_chrome(0,value)
        self.assertEqual(controls,[0,1,2,3])
        self.assertEqual(unique_mac_action(controls,value,{"cancel"}),2)
        self.assertTrue(all(n<4 for n in touched))
        nodes[0]["AXChildren"].append(604)
        nodes[604]={"AXRole":"AXButton","AXTitle":"Cancel","AXEnabled":True}
        self.assertIsNone(unique_mac_action(mac_panel_chrome(0,value),value,{"cancel"}))
        nodes[0]["AXChildren"]=list(range(4,604))
        self.assertEqual(mac_panel_chrome(0,value),[])

    def test_mac_button_identity(self):
        controls = {
            1: {'AXRole':'AXButton','AXTitle':'Cancel','AXEnabled':True},
            2: {'AXRole':'AXButton','AXTitle':'Open','AXEnabled':False},
            3: {'AXRole':'AXButton','AXTitle':'Cancel','AXEnabled':False},
            4: {'AXRole':'AXButton','AXTitle':'Cancel','AXEnabled':True},
            5: {'AXRole':'AXStaticText','AXTitle':'Cancel','AXEnabled':True},
        }
        value = lambda item, key: controls[item].get(key)
        self.assertEqual(unique_mac_action([1,2,3,5],value,{'cancel'}),1)
        self.assertEqual(unique_mac_action([1,1,2],value,{'cancel'}),1)
        self.assertIsNone(unique_mac_action([1,4],value,{'cancel'}))
        self.assertIsNone(unique_mac_action([2],value,{'open'}))
        self.assertIsNone(unique_mac_action([3,5],value,{'cancel'}))

    def test_selection(self):
        p = PurePosixPath('/tmp/native import with spaces.png')
        cases = [([], False), ([{'names':[p.name]}], True), ([{'names':['native import...png']}], False), ([{'names':[p.name]}, {'names':['other.png']}], False), ([{'url':'file:///tmp/native%20import%20with%20spaces.png'}], True), ([{'url':'file:///wrong/native%20import%20with%20spaces.png','names':[p.name]}], False), ([{'url':'https://example.com/native%20import%20with%20spaces.png'}], False), ([{'names':['search']}], False)]
        for records, expected in cases:
            self.assertEqual(selected_exact(records, p), expected, records)

    def test_first_paint(self):
        base = Image.new('RGB', (128,128), '#e2b06a')
        art = base.copy(); art.paste('#ff0000', (20,20,60,60))
        gate = StartupPaint(0)
        self.assertTrue(gate.pending(base, base, .1))
        self.assertTrue(gate.pending(base, base, 4.9))
        self.assertFalse(gate.pending(base, art, 4.95))
        gate.verified()
        with self.assertRaises(AssertionError): gate.pending(base, base, 4.99)
        self.assertEqual(gate.blank_frames, 2)

    def test_persistent_blank(self):
        base = Image.new('RGB', (128,128), '#e2b06a')
        gate = StartupPaint(0)
        self.assertTrue(gate.pending(base, base, .5))
        with self.assertRaises(AssertionError): gate.pending(base, base, 5.)

    def test_not_a_blank(self):
        base = Image.new('RGB', (128,128), '#e2b06a')
        gate = StartupPaint(0)
        for color in ('black', 'white', 'red'):
            self.assertFalse(gate.pending(base, Image.new('RGB', base.size, color), .1))
        with self.assertRaises(AssertionError): gate.pending(base, Image.new('RGB',(20,20)), .1)


if __name__ == '__main__': unittest.main()
