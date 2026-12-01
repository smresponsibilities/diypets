"""Run: python -m pip install playwright pillow; python -m playwright install chromium
python docs/rig-compare/tools/playwright_live.py --base https://shivammahajan.com/diypets
For a local checkout: python -m http.server 8000 --directory docs ; use --base http://localhost:8000
"""
import argparse, hashlib, json, pathlib, tempfile
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

def fixture(path, jpeg=False):
    im=Image.new("RGB" if jpeg else "RGBA",(64,64),"white" if jpeg else (0,0,0,0))
    d=ImageDraw.Draw(im); d.ellipse((23,4,42,23),fill="#33495f"); d.rectangle((20,22,44,43),fill="#78b9ae")
    d.rectangle((22,42,30,60),fill="#33495f"); d.rectangle((35,42,43,60),fill="#33495f")
    d.rectangle((11,25,20,38),fill="#78b9ae"); d.rectangle((44,25,53,38),fill="#78b9ae")
    im.save(path)

def run(browser,base,out,mobile):
    ctx=browser.new_context(viewport={"width":390,"height":844} if mobile else {"width":1440,"height":900},is_mobile=mobile,has_touch=mobile,device_scale_factor=1,accept_downloads=True,record_video_dir=str(out/"videos"))
    page=ctx.new_page(); errors=[]; failed=[]
    page.on("console",lambda m: errors.append(m.text) if m.type=="error" else None)
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("requestfailed",lambda r:failed.append((r.url,r.failure)))
    page.on("response",lambda r:failed.append((r.url,r.status)) if r.status>=400 else None)
    def fit(): assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),"horizontal page overflow"
    def complete():
        page.wait_for_function("document.getElementById('status').textContent.startsWith('Complete: 2 rendered, 0 errors')",timeout=120000)
        fit()
    def spec():
        with page.expect_download() as d: page.locator("#exportSpec").click()
        return json.loads(pathlib.Path(d.value.path()).read_text())
    def hash_frames():
        page.locator("#frame").evaluate("(e)=>{e.value=3;e.dispatchEvent(new Event('input'))}")
        return page.locator("#results article canvas:first-child").evaluate_all("(cs)=>cs.map(c=>c.toDataURL())")
    try:
        page.goto(base+"/rig-compare.html",wait_until="domcontentloaded",timeout=45000)
        page.wait_for_function("document.getElementById('status').textContent.includes('18 cards')",timeout=90000); fit()
        page.locator("#cards article").first.get_by_text("Pin to comparison",exact=True).click()
        assert page.locator("#pinCount").inner_text()=="1 / 4"
        for tab,count in [("improvements",14),("smoke",4),("history",18)]:
            page.locator("[data-tab="+tab+"]").click()
            page.wait_for_function("(n)=>document.getElementById('status').textContent.includes(n+' cards')",arg=count,timeout=90000)
        page.screenshot(path=str(out/"gallery.png"),full_page=False)
        page.get_by_role("link",name="Live Rig Lab",exact=False).first.click()
        page.wait_for_function("document.getElementById('status').textContent.includes('21 engines ready')",timeout=90000)
        page.locator("#archetype").select_option("biped")
        with tempfile.TemporaryDirectory() as tmp:
            tmp=pathlib.Path(tmp); p=tmp/"sprite.png"; j=tmp/"photo.jpg"; fixture(p); fixture(j,True)
            page.locator("#file").set_input_files(str(p)); complete()
            page.locator("#pinSelect").select_option("fl"); a=spec(); before=hash_frames()
            x=float(page.locator("#pinX").input_value()); y=float(page.locator("#pinY").input_value())
            page.locator("#pinX").fill(str(x+4)); page.locator("#pinY").fill(str(y-3)); page.locator("#applyPin").click(); complete()
            moved=spec(); assert moved["pins"]!=a["pins"]; after=hash_frames(); assert before!=after
            page.locator("#undo").click(); complete(); assert spec()["pins"]==a["pins"]
            page.locator("#redo").click(); complete(); assert spec()["pins"]==moved["pins"]
            page.locator("#addPin").click(); complete(); added=spec(); assert len(added["pins"])==len(moved["pins"])+1
            page.locator("#deletePin").click(); complete(); assert spec()["pins"]==moved["pins"]
            page.locator("#undo").click(); complete(); assert spec()["pins"]==added["pins"]
            page.locator("#redo").click(); complete(); assert spec()["pins"]==moved["pins"]
            # Drag actual native pin, mouse or CDP touch.
            page.locator("#pinSelect").select_option("fl"); c=page.locator("#editor"); c.scroll_into_view_if_needed(); box=c.bounding_box()
            px=box["x"]+float(page.locator("#pinX").input_value())*box["width"]/moved["grid_w"]; py=box["y"]+float(page.locator("#pinY").input_value())*box["height"]/moved["grid_h"]
            if mobile:
                session=ctx.new_cdp_session(page)
                session.send("Input.dispatchTouchEvent",{"type":"touchStart","touchPoints":[{"x":px,"y":py}]})
                session.send("Input.dispatchTouchEvent",{"type":"touchMove","touchPoints":[{"x":px+12,"y":py-9}]})
                session.send("Input.dispatchTouchEvent",{"type":"touchEnd","touchPoints":[]})
            else:
                page.mouse.move(px,py); page.mouse.down(); page.mouse.move(px+12,py-9,steps=4); page.mouse.up()
            complete(); edited=spec(); assert edited["pins"]!=moved["pins"]
            saved=tmp/"saved.json"; saved.write_text(json.dumps(edited)); edited_frames=hash_frames()
            page.locator("#resetPins").click(); complete()
            page.locator("#importSpec").set_input_files(str(saved)); complete(); assert spec()["pins"]==edited["pins"]; assert hash_frames()==edited_frames
            for result in page.locator("#results article").all():
                assert "56fb8981a672484c37db977561c0ab4ebea2423f" in result.inner_text()
                result.get_by_text("Pin to comparison",exact=True).click()
            page.locator("#onlyPinned").check(); assert page.locator("#results article:visible").count()==2
            page.locator("#results").scroll_into_view_if_needed(); page.screenshot(path=str(out/"comparison.png"),full_page=False)
            page.locator("#results article").first.get_by_role("button",name="Pick as winner").click()
            for el in ["exportPng","exportGif","exportWinner"]:
                with page.expect_download() as d: page.locator("#"+el).click()
                assert pathlib.Path(d.value.path()).stat().st_size>0
            page.locator("#mode").select_option("photo");page.locator("#grid").select_option("48");page.locator("#palette").select_option("16")
            page.locator("#file").set_input_files(str(j));complete();fit();page.screenshot(path=str(out/"photo.png"),full_page=False)
        assert not errors,errors
        assert not failed,failed
        print(json.dumps({"mobile":mobile,"status":"PASS","console":errors,"failed":failed}))
    finally: ctx.close()

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--base",default="https://shivammahajan.com/diypets");p.add_argument("--out",default="rig-lab-evidence");args=p.parse_args()
    with sync_playwright() as pw:
        b=pw.chromium.launch(headless=True)
        for mobile in [False,True]:
            out=pathlib.Path(args.out)/("mobile" if mobile else "desktop");out.mkdir(parents=True,exist_ok=True)
            run(b,args.base.rstrip("/"),out,mobile)
        b.close()
