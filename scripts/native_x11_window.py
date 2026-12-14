"""Read mapped X11 client bounds without spawning xdotool for each sample."""
from Xlib import X, Xatom, display, error


class X11Windows:
    def __init__(self):
        self.connection = display.Display()
        self.root = self.connection.screen().root
        self.pid_atom = self.connection.intern_atom('_NET_WM_PID')
        self.title_atom = self.connection.intern_atom('_NET_WM_NAME')
        self.utf8 = self.connection.intern_atom('UTF8_STRING')
        self.clients_atom = self.connection.intern_atom('_NET_CLIENT_LIST')

    def bounds(self, pid, title):
        clients = self.root.get_full_property(self.clients_atom, Xatom.WINDOW)
        # Override-redirect windows are not necessarily in the EWMH client list.
        ids = set(clients.value if clients is not None else [])
        ids.update(w.id for w in self.root.query_tree().children)
        found = []
        for wid in ids:
            win = self.connection.create_resource_object('window', int(wid))
            try:
                owner = win.get_full_property(self.pid_atom, Xatom.CARDINAL)
                if owner is None or len(owner.value) != 1 or owner.value[0] != pid:
                    continue
                name = win.get_full_property(self.title_atom, self.utf8)
                value = name.value if name is not None else win.get_wm_name()
                if isinstance(value, bytes):
                    value = value.decode('utf-8', errors='replace')
                if value != title or win.get_attributes().map_state != X.IsViewable:
                    continue
                size = win.get_geometry()
                origin = self.root.translate_coords(win, 0, 0)
                found.append((origin.x, origin.y, size.width, size.height))
            except error.BadWindow:
                continue
        if len(found) != 1:
            raise AssertionError(f'expected one mapped X11 window for PID {pid} and title {title!r}, found {found}')
        return found[0]

    def close(self):
        self.connection.close()
