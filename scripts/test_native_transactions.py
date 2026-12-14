import unittest
from native_input_transaction import press_dialog
from native_monitor_route import cross_display_route, source_output


class Gui:
    def __init__(self):
        self.xy = (0, 0)
        self.events = []
        self.down = False
    def position(self): return self.xy
    def moveTo(self, x, y): self.xy = (x, y); self.events.append(('move', x, y))
    def mouseDown(self): self.down = True; self.events.append('down')
    def mouseUp(self): self.down = False; self.events.append('up')


class App:
    def __init__(self, gui, mode='good'):
        self.gui, self.mode, self.frame = gui, mode, 1
    def focus(self): pass
    def coords(self, s, rect, fx=.5, fy=.5):
        l,t,r,b=rect
        return round(l+(r-l)*fx),round(t+(b-t)*fy)
    def widget(self, key): return self.snapshot()
    def snapshot(self):
        rect=[100,100,180,124]
        hover=self.gui.position()==(140,112) and self.mode!='no-hover'
        if self.mode=='shift': rect=[101,100,181,124]
        return {'frame':self.frame,'focused':self.mode!='unfocused','widgets':{'save':{'rect':rect,'enabled':self.mode!='disabled','hovered':hover,'pointer_down':self.gui.down and self.mode!='no-down'}}}
    def wait(self, pred, desc, timeout):
        for _ in range(10):
            if self.mode!='stale': self.frame+=1
            s=self.snapshot()
            if pred(s): return s
        raise AssertionError(desc)


class Tests(unittest.TestCase):
    def test_repeated_dialog_input(self):
        for _ in range(100):
            g=Gui(); a=App(g)
            g.xy=(140,112)
            press_dialog(a,g,'save')
            self.assertEqual(g.events,[('move',120,112),('move',140,112),'down','up'])
            self.assertFalse(g.down)
    def test_negative_controls(self):
        for mode in ('no-hover','unfocused','disabled','stale','no-down'):
            for _ in range(20):
                g=Gui(); a=App(g,mode)
                with self.assertRaises(AssertionError): press_dialog(a,g,'save')
                self.assertFalse(g.down)
                self.assertEqual(g.events.count('down'),int(mode=='no-down'))
                self.assertEqual(g.events.count('up'),int(mode=='no-down'))
    def test_monitor_route(self):
        for secondary in ((800,0),(0,600)):
            for x in (0,100,672):
                for y in (0,100,472):
                    primary=(x,y,128,128)
                    second=(x+secondary[0],y+secondary[1],128,128)
                    self.assertEqual(cross_display_route(primary,secondary),[((0,0),secondary)])
                    self.assertEqual(cross_display_route(second,secondary),[(secondary,(0,0)),((0,0),secondary)])
            for bad in ((-1,0,128,128),(750,550,128,128),(0,0,0,128),(2000,2000,128,128)):
                self.assertIsNone(source_output(bad,secondary))
                with self.assertRaises(AssertionError): cross_display_route(bad,secondary)
        self.assertEqual(cross_display_route((1292,472,128,128),(800,0)),[((800,0),(0,0)),((0,0),(800,0))])


if __name__=='__main__': unittest.main()
