"""Control genuine RandR outputs on an isolated Xorg dummy-driver test display."""
from Xlib import X
from Xlib.ext import randr


class DummyTopology:
    def __init__(self, display):
        self.display = display
        self.root = display.screen().root
        self.opcode = display.display.get_extension_major('RANDR')
        resources = self.resources()
        if len(resources.outputs) < 2:
            raise AssertionError('two RandR outputs required; a large Xvfb screen is not sufficient')
        self.primary, self.secondary = resources.outputs[:2]
        info = self.output(self.secondary)
        if info.name.rstrip('\x00') != 'DUMMY1' or len(info.crtcs) != 1:
            raise AssertionError('expected isolated Xorg dummy output DUMMY1')
        self.crtc = info.crtcs[0]
        self.mode = next(m.id for m in resources.modes if m.width == 800 and m.height == 600)
        if self.mode not in info.modes:
            randr.AddOutputMode(display=display.display, opcode=self.opcode,
                                output=self.secondary, mode=self.mode)
            display.sync()
        assert self.output(self.primary).crtc and not self.output(self.secondary).crtc
        assert self.size() == (800, 600)

    def resources(self):
        return self.root.xrandr_get_screen_resources_current()

    def output(self, output):
        return self.display.xrandr_get_output_info(output, self.resources().config_timestamp)

    def size(self):
        g = self.root.get_geometry()
        return g.width, g.height

    def set_secondary(self, position):
        if position is not None:
            x, y = position
            assert position in ((800, 0), (0, 600))
            width, height = max(800, x + 800), max(600, y + 600)
            self.root.xrandr_set_screen_size(width, height, round(width*25.4/96), round(height*25.4/96))
            self.display.sync()
            mode, outputs = self.mode, [self.secondary]
        else:
            x = y = 0
            mode, outputs = 0, []
        result = randr.SetCrtcConfig(display=self.display.display, opcode=self.opcode,
                                     crtc=self.crtc, timestamp=X.CurrentTime,
                                     config_timestamp=self.resources().config_timestamp,
                                     x=x, y=y, mode=mode, rotation=1, outputs=outputs)
        assert result.status == 0, f'RandR SetCrtcConfig status {result.status}'
        self.display.sync()
        assert bool(self.output(self.secondary).crtc) == (position is not None)
        assert self.output(self.primary).crtc
        if position is None:
            self.root.xrandr_set_screen_size(800, 600, 212, 159)
            self.display.sync()
            width, height = 800, 600
        assert self.size() == (width, height), f'wrong RandR framebuffer {self.size()}'
        return self.size()


if __name__ == '__main__':
    from Xlib.display import Display
    d = Display()
    try:
        topology = DummyTopology(d)
        for _ in range(3):
            assert topology.set_secondary((800, 0)) == (1600, 600)
            assert topology.set_secondary(None) == (800, 600)
            assert topology.set_secondary((0, 600)) == (800, 1200)
            assert topology.set_secondary(None) == (800, 600)
        print('12 real RandR output attach/detach transitions passed')
    finally:
        d.close()
