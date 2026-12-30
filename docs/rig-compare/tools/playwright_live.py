"""Local acceptance: serve docs via python -m http.server 8000 --bind 127.0.0.1 --directory docs.
python docs/rig-compare/tools/playwright_live.py --base http://127.0.0.1:8000
Requires playwright and pillow. Use --chromium-path for an installed system Chromium.
"""
import argparse, hashlib, io, json, pathlib, tempfile, time, zipfile
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

def fixture(path,jpeg=False):
    im=Image.new("RGB" if jpeg else "RGBA",(64,64),"white" if jpeg else (0,0,0,0))
    d=ImageDraw.Draw(im); d.ellipse((23,4,42,23),fill="#33495f");d.rectangle((20,22,44,43),fill="#78b9ae")
    d.rectangle((22,42,30,60),fill="#33495f");d.rectangle((35,42,43,60),fill="#33495f")
    d.rectangle((11,25,20,38),fill="#78b9ae");d.rectangle((44,25,53,38),fill="#78b9ae");im.save(path)

def run(browser,base,out,mobile):
    ctx=browser.new_context(viewport={"width":390,"height":844} if mobile else {"width":1440,"height":900},is_mobile=mobile,has_touch=mobile,device_scale_factor=1,accept_downloads=True,record_video_dir=str(out/"videos"))
    page=ctx.new_page();errors=[];failed=[];timing={}
    page.on("console",lambda m:errors.append(m.text) if m.type=="error" else None)
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("requestfailed",lambda r:failed.append((r.url,r.failure)))
    page.on("response",lambda r:failed.append((r.url,r.status)) if r.status>=400 else None)
    def fit(): assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),"page overflow"
    def complete(n=2):
        page.wait_for_function("(n)=>document.getElementById('status').textContent.startsWith('Complete: '+n+' rendered, 0 errors')",arg=n,timeout=300000);fit()
    def spec():
        with page.expect_download() as d:page.locator("#exportSpec").click()
        return json.loads(pathlib.Path(d.value.path()).read_text())
    def frame_hash(idx=0,frame=3):
        card=page.locator("#results article[data-renderer]").nth(idx);card.scroll_into_view_if_needed()
        page.locator("#frame").evaluate("(e,n)=>{e.value=n;e.dispatchEvent(new Event('input'))}",frame)
        page.wait_for_function("([i,f])=>{let c=document.querySelectorAll('#results article[data-renderer]')[i];return c&&c.dataset.frame===String(f)&&c.querySelector('canvas').width>1&&!c.querySelector('canvas').hidden}",arg=[idx,frame],timeout=15000)
        raw=card.locator("canvas").first.evaluate("(c)=>c.toDataURL()")
        return hashlib.sha256(raw.encode()).hexdigest()
    def save(id):
        with page.expect_download(timeout=300000) as d:page.locator("#"+id).click()
        return pathlib.Path(d.value.path()).read_bytes()
    try:
        page.goto(base+"/rig-compare.html",wait_until="domcontentloaded",timeout=45000)
        page.wait_for_function("document.getElementById('status').textContent.includes('18 cards')",timeout=90000)
        page.locator("#pinVisible").click();assert page.locator("#pinCount").inner_text()=="18";page.locator("#clearPins").click();fit()
        page.get_by_role("link",name="Live Rig Lab",exact=False).first.click()
        page.wait_for_function("document.getElementById('status').textContent.includes('30 engines ready')",timeout=90000)
        page.locator("#fixturePath").fill("assets/test/blank_4limb.png")
        page.locator("#fixtureLayout").select_option("quadruped")
        page.locator("#loadFixture").click();complete()
        assert "quadruped" in page.locator("#sourceInfo").inner_text()
        page.locator("#archetype").select_option("biped")
        with tempfile.TemporaryDirectory() as tmp:
            tmp=pathlib.Path(tmp);p=tmp/"sprite.png";j=tmp/"photo.jpg";fixture(p);fixture(j,True)
            page.locator("#file").set_input_files(str(p));complete()
            page.locator("#pinSelect").select_option("fl");a=spec();before=frame_hash()
            c=page.locator("#editor");c.scroll_into_view_if_needed();box=c.bounding_box()
            px=box["x"]+float(page.locator("#pinX").input_value())*box["width"]/a["grid_w"];py=box["y"]+float(page.locator("#pinY").input_value())*box["height"]/a["grid_h"]
            if mobile:
                session=ctx.new_cdp_session(page);session.send("Input.dispatchTouchEvent",{"type":"touchStart","touchPoints":[{"x":px,"y":py}]})
                session.send("Input.dispatchTouchEvent",{"type":"touchMove","touchPoints":[{"x":px+12,"y":py-9}]});session.send("Input.dispatchTouchEvent",{"type":"touchEnd","touchPoints":[]})
            else:page.mouse.move(px,py);page.mouse.down();page.mouse.move(px+12,py-9,steps=4);page.mouse.up()
            complete();moved=spec();after=frame_hash();assert moved["pins"]!=a["pins"];assert before!=after
            page.locator("#undo").click();complete();assert spec()["pins"]==a["pins"];assert frame_hash()==before
            page.locator("#redo").click();complete();assert spec()["pins"]==moved["pins"];assert frame_hash()==after
            page.locator("#addPin").click();complete();added=spec();assert len(added["pins"])==len(moved["pins"])+1;added_hash=frame_hash()
            page.locator("#deletePin").click();complete();assert spec()["pins"]==moved["pins"];assert frame_hash()==after
            page.locator("#undo").click();complete();assert spec()["pins"]==added["pins"];assert frame_hash()==added_hash
            page.locator("#redo").click();complete();assert spec()["pins"]==moved["pins"];assert frame_hash()==after
            saved=tmp/"saved.json";saved.write_text(json.dumps(moved));page.locator("#resetPins").click();complete()
            page.locator("#importSpec").set_input_files(str(saved));complete();assert spec()["pins"]==moved["pins"];assert frame_hash()==after
            page.locator("#mode").select_option("photo");page.locator("#grid").select_option("48");page.locator("#palette").select_option("16")
            page.locator("#file").set_input_files(str(j));complete();s=spec()
            raw=s["source"]["rgba"];colors={tuple(raw[i:i+3]) for i in range(0,len(raw),4) if raw[i+3]};assert len(colors)<=16
            assert {raw[i] for i in range(3,len(raw),4)}=={0,255}
            page.locator("[data-select=main]").click();complete(11);assert page.locator("#selectionCount").inner_text()=="11"
            page.locator("[data-pin=all]").first.click()
            page.locator("[data-select=all]").first.click();start=time.monotonic();page.wait_for_function("document.querySelectorAll('#results article[data-renderer]').length>4",timeout=180000)
            complete(30);timing["select_all_seconds"]=time.monotonic()-start
            assert page.locator("#pinnedCount").inner_text()=="30";page.locator("#onlyPinned").check()
            assert page.locator("#results article[data-renderer]:visible").count()==30
            for i in [0,7,14,29]:frame_hash(i,5)
            page.locator("#results article[data-renderer]").first.scroll_into_view_if_needed();page.screenshot(path=str(out/"all-29.png"))
            page.locator("#onlyPinned").uncheck();page.locator("[data-select=none]").click()
            page.locator("#candidates input[value=PRESEALED-2L-MLS]").check()
            page.locator("#layerDebug").check();complete(1)
            assert page.locator(".layerStrip canvas").count()==4
            page.locator("#layerDebug").uncheck();complete(1)
            page.locator("#candidates input[value=PRESEALED-2L-MLS]").uncheck()
            page.locator("#candidates input[value=IMP-3-bone_fk]").check();complete(1)
            page.locator("#display").select_option("mesh");complete(1);frame_hash()
            page.wait_for_function("document.querySelector('.traceNote').textContent.includes('contributing raster triangles')");page.screenshot(path=str(out/"mesh.png"))
            page.locator("#display").select_option("ownership");frame_hash();page.wait_for_function("document.querySelector('.traceNote').textContent.includes('unassigned')");page.screenshot(path=str(out/"ownership.png"))
            page.locator("#display").select_option("final")
            for body in ["bird","swimmer"]:
                page.locator("#archetype").select_option(body);page.locator("#quick").select_option(body);page.locator("#loadQuick").click();complete(1)
                hashes=[]
                for action in ["walk","run","breathe"]:
                    page.locator("#action").select_option(action);complete(1)
                    hashes.append(tuple(frame_hash(0,f) for f in range(8)))
                assert len(set(hashes))==3,(body,hashes)
            page.locator("#results article[data-renderer]").first.get_by_role("button",name="Pick as winner").click()
            assert save("exportPng").startswith(b"\x89PNG");assert save("exportGif").startswith(b"GIF")
            data=save("exportPack");assert data.startswith(b"PK")
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                assert z.testzip() is None;names=set(z.namelist());assert {"deskpet.xml","sprite-spec-v1.json","sheet.png"}<=names
                assert len([n for n in names if n.startswith("actions/")])>=6
                assert json.loads(z.read("sprite-spec-v1.json"))["schema_version"]==1
        assert not errors,errors
        assert not failed,failed
        result={"mobile":mobile,"status":"PASS","console":errors,"failed":failed,**timing};(out/"result.json").write_text(json.dumps(result,indent=2));print(json.dumps(result))
    except Exception as e:
        (out/"result.json").write_text(json.dumps({"mobile":mobile,"status":"FAIL","error":str(e),"console":errors,"failed":failed,**timing},indent=2))
        try:page.screenshot(path=str(out/"failure.png"))
        except Exception:pass
        raise
    finally:ctx.close()

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--base",default="http://127.0.0.1:8000");p.add_argument("--out",default="rig-lab-evidence");p.add_argument("--chromium-path");args=p.parse_args();failures=[]
    with sync_playwright() as pw:
        opts={"headless":True}
        if args.chromium_path:opts["executable_path"]=args.chromium_path
        b=pw.chromium.launch(**opts)
        for mobile in [False,True]:
            out=pathlib.Path(args.out)/("mobile" if mobile else "desktop");out.mkdir(parents=True,exist_ok=True)
            try:run(b,args.base.rstrip("/"),out,mobile)
            except Exception as e:failures.append(str(e));print("FAIL",mobile,e)
        b.close()
    if failures:raise SystemExit(1)
