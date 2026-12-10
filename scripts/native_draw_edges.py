"""Execute actual drawing tools using native pointer input, not model calls."""
def drawing_edges(app,gui,project):
    def state():
        return app.wait(lambda s:True,"studio state")["state"]
    def select(key,tool):
        app.click("tool:"+key)
        app.wait(lambda s:s["state"]["tool"]==tool,"tool not selected: "+key)
    def expect(predicate,desc):
        return app.wait(lambda s:predicate(s["state"]),desc)["state"]
    def undo(digest):
        app.click("undo")
        expect(lambda s:s["body_hash"]==digest,"undo failed to restore "+digest)
    original=state()["body_hash"]
    app.click("clear")
    blank=expect(lambda s:s["body_pixels"]==0,"clear failed")["body_hash"]
    select("fill","Fill")
    app.click("draw:canvas",fx=.5,fy=.5)
    filled=expect(lambda s:s["body_pixels"]==128*128,"flood fill left holes")["body_hash"]
    app.capture("draw-op-fill")
    select("erase","Eraser")
    app.click("draw:canvas",fx=.5,fy=.5)
    expect(lambda s:0<s["body_pixels"]<128*128,"eraser did not remove alpha")
    app.capture("draw-op-erase")
    undo(filled)
    select("shade","Shade")
    app.click("draw:canvas",fx=.5,fy=.5)
    shaded=expect(lambda s:s["body_pixels"]==128*128 and s["body_hash"]!=filled,"shade changed no RGB or changed alpha")["body_hash"]
    app.capture("draw-op-shade")
    prior_color=state()["color"]
    select("pick","Eyedropper")
    app.click("draw:canvas",fx=.5,fy=.5)
    expect(lambda s:s["tool"]=="Brush" and s["color"]!=prior_color and s["body_hash"]==shaded,"eyedropper did not pick changed color")
    app.capture("draw-op-pick")
    select("recolor","Recolor")
    app.click("draw:canvas",fx=.2,fy=.2)
    expect(lambda s:s["body_pixels"]==128*128 and s["body_hash"]!=shaded,"recolor failed")
    app.capture("draw-op-recolor")
    app.click("clear")
    expect(lambda s:s["body_hash"]==blank,"second clear failed")
    for key,tool in (("line","Line"),("rect","Rect"),("oval","Circle")):
        select(key,tool)
        app.drag("draw:canvas",(.33,.33),(.64,.64))
        expect(lambda s:20<s["body_pixels"]<128*128 and s["body_hash"]!=blank,"shape did not draw: "+key)
        app.capture("draw-op-"+key)
        undo(blank)
    select("rect","Rect")
    app.drag("draw:canvas",(.38,.38),(.58,.58))
    rectangle=expect(lambda s:s["body_pixels"]>20,"selection fixture missing")["body_hash"]
    select("select","Select")
    app.drag("draw:canvas",(.25,.25),(.75,.75))
    expect(lambda s:s["selection"] is not None,"marquee not created")
    import sys
    modifier="command" if sys.platform=="darwin" else "ctrl"
    gui.hotkey(modifier,"c")
    expect(lambda s:s["status"] is not None and s["status"][0].startswith("Copied "),"copy selection failed")
    gui.press("delete")
    expect(lambda s:s["body_hash"]==blank,"delete did not clear selected rectangle")
    gui.hotkey(modifier,"v")
    expect(lambda s:s["body_hash"]==rectangle,"paste did not restore exact copied pixels")
    app.capture("draw-op-select-copy-delete-paste")
    gui.press("escape")
    expect(lambda s:s["selection"] is None,"selection did not clear")
    app.dialog("dialog:open","Open DIYPets project",project)
    expect(lambda s:s["body_hash"]==original and not s["unsaved"],"draw-edge fixture restore failed")
