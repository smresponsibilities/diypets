import unittest
from PIL import Image
from native_dialog_select import select_action
from native_space_state import classify_space, stable_state


def control(name, id='', kind='Button', visible=True, enabled=True):
    return dict(name=name, id=id, type=kind, visible=visible, enabled=enabled)


class Clock:
    def __init__(self): self.t = 0
    def now(self): return self.t
    def sleep(self, delta): self.t += delta


class Tests(unittest.TestCase):
    def test_buttons(self):
        for name, id in [('open','1'),('save','1'),('cancel','2')]:
            labels = {name}
            self.assertEqual(select_action([control('&'+name.title(), id)], labels), 0)
            self.assertEqual(select_action([control(name, '', 'SplitButton')], labels), 0)
            self.assertEqual(select_action([control(name,'other'), control(name,id,'SplitButton')], labels), 1)
            self.assertIsNone(select_action([control(name,id),control(name,id,'SplitButton')], labels))
            self.assertIsNone(select_action([control(name,'a'),control(name,'b')], labels))
            self.assertIsNone(select_action([control(name,id,visible=False),control(name,id,enabled=False),control(name,id,'MenuItem')], labels))
            self.assertIsNone(select_action([control('wrong',id)], labels))

    def test_pixels(self):
        home=Image.new('RGB',(320,240),'#182d49')
        home.paste((237,18,104),(50,50,250,180))
        away=Image.new('RGB',home.size,'#182d49')
        moved=Image.new('RGB',home.size,'#182d49')
        moved.paste((237,18,104),(260,50,310,180))
        self.assertEqual(classify_space(home,(150,100),True,True,True),'home')
        self.assertEqual(classify_space(away,(150,100),False,False,True),'away')
        self.assertEqual(classify_space(home,(150,100),False,False,True),'transition')
        self.assertEqual(classify_space(moved,(150,100),False,False,True),'transition')
        self.assertEqual(classify_space(away,(150,100),True,True,True),'transition')
        self.assertEqual(classify_space(away,(150,100),True,False,True),'transition')
        self.assertEqual(classify_space(away,(150,100),False,False,False),'transition')
        self.assertEqual(classify_space(away,(1,1),False,False,True),'transition')

    def test_stability(self):
        for expected in ('home','away'):
            other='home' if expected=='away' else 'away'
            c=Clock()
            self.assertTrue(stable_state(lambda: expected if c.t>=2 else other,expected,clock=c.now,sleep=c.sleep))
            self.assertGreaterEqual(c.t,3.2)
            c=Clock()
            self.assertFalse(stable_state(lambda: expected if c.t%1<.5 else other,expected,timeout=5,clock=c.now,sleep=c.sleep))
            c=Clock()
            self.assertFalse(stable_state(lambda:'transition',expected,timeout=5,clock=c.now,sleep=c.sleep))
            c=Clock()
            self.assertTrue(stable_state(lambda:expected,expected,clock=c.now,sleep=c.sleep))
            self.assertGreaterEqual(c.t,1.2)


if __name__=='__main__': unittest.main()
