"""Verify native dialog-button input without re-clicking or fabricating events."""


def press_dialog(app, gui, key):
    app.focus()
    initial = app.widget(key)
    rect = initial['widgets'][key]['rect']
    # Force a real pointer move even when a just-dismissed picker left the
    # OS cursor at the same coordinates as the next button.
    gui.moveTo(*app.coords(initial, rect, .25, .5))
    x, y = app.coords(initial, rect)
    gui.moveTo(x, y)

    def ready(s):
        widget = s['widgets'].get(key, {})
        return (s['frame'] > initial['frame'] and s.get('focused')
                and widget.get('enabled') and widget.get('hovered')
                and not widget.get('pointer_down')
                and widget.get('rect') == rect
                and app.coords(s, rect) == (x, y)
                and tuple(gui.position()) == (x, y))

    hovered = app.wait(ready, 'dialog button not hovered in fresh frame: '+key, timeout=5)
    gui.mouseDown()
    try:
        app.wait(lambda s: s['frame'] > hovered['frame'] and s.get('focused')
                 and s['widgets'].get(key, {}).get('pointer_down'),
                 'dialog button did not receive pointer press: '+key, timeout=.6)
    finally:
        gui.mouseUp()
