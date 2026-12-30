#!/usr/bin/env python3
"""Playwright gate for the Rig Lab Pre-Sealed Two-Layer MLS candidate.

Requires a static server rooted at the repository's docs/ directory, e.g.:
  python -m http.server 8000 --bind 127.0.0.1 --directory docs
Then:
  python docs/rig-compare/tools/playwright_presealed_gate.py --base http://127.0.0.1:8000 --out artifacts
"""
import argparse
import hashlib
import json
import pathlib


def wait_complete(page, count, timeout=300000):
    page.wait_for_function(
        "(n)=>document.getElementById('status').textContent.startsWith('Complete: '+n+' rendered, 0 errors')",
        arg=count,
        timeout=timeout,
    )


def canvas_hash(page, index=0, frame=0):
    page.locator("#frame").evaluate("(e,n)=>{e.value=n;e.dispatchEvent(new Event('input'))}", frame)
    card = page.locator("#results article[data-renderer]").nth(index)
    card.scroll_into_view_if_needed()
    page.wait_for_function(
        "([i,f])=>{let c=document.querySelectorAll('#results article[data-renderer]')[i];return c&&c.dataset.frame===String(f)&&c.querySelector('canvas').width>1&&!c.querySelector('canvas').hidden}",
        arg=[index, frame],
        timeout=30000,
    )
    raw = card.locator("canvas").first.evaluate("(c)=>c.toDataURL()")
    return hashlib.sha256(raw.encode()).hexdigest()


def run(base, out_dir):
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    errors = []
    failed = []
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1600, "height": 1200}, device_scale_factor=1, accept_downloads=True)
        page = ctx.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("requestfailed", lambda r: failed.append((r.url, r.failure)))
        page.on("response", lambda r: failed.append((r.url, r.status)) if r.status >= 400 else None)
        try:
            # 1. Benchmark gallery: new card beside existing engines + Layer debug toggle.
            page.goto(base + "/rig-compare.html", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_function("document.getElementById('status').textContent.includes('18 cards')", timeout=90000)
            page.locator("#tabs button[data-tab=improvements]").click()
            page.wait_for_function("document.getElementById('status').textContent.includes('15 cards')", timeout=90000)
            new_card = page.locator("#cards article.card", has_text="PRESEALED-2L-MLS").first
            new_card.wait_for(state="visible", timeout=60000)
            new_card.evaluate("(el)=>el.scrollIntoView({block:'center'})")
            page.wait_for_function(
                "()=>{const c=[...document.querySelectorAll('#cards article.card')].find(a=>a.textContent.includes('PRESEALED-2L-MLS'));if(!c)return false;const cv=c.querySelector('canvas');if(!cv||cv.width<2)return false;const d=cv.getContext('2d').getImageData(0,0,cv.width,cv.height).data;for(let i=3;i<d.length;i+=64)if(d[i])return true;return false}",
                timeout=60000,
            )
            page.locator("#layerDebug").check()
            page.wait_for_function(
                "()=>{const c=[...document.querySelectorAll('#cards article.card')].find(a=>a.textContent.includes('PRESEALED-2L-MLS'));return c&&c.querySelector('canvas')&&c.querySelector('canvas').dataset.layers==='source|torso|limbs|final'}",
                timeout=30000,
            )
            page.locator("#layerDebug").uncheck()
            page.wait_for_function(
                "()=>{const c=[...document.querySelectorAll('#cards article.card')].find(a=>a.textContent.includes('PRESEALED-2L-MLS'));return c&&c.querySelector('canvas')&&!c.querySelector('canvas').dataset.layers}",
                timeout=30000,
            )
            page.wait_for_timeout(800)
            page.screenshot(path=str(out_dir / "rig_compare_page.png"))

            # 2. Live Rig Lab: fixture path/layout, Layer debug, pin drag + exact restore.
            page.goto(base + "/rig-compare/live.html", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_function("document.getElementById('status').textContent.includes('30 engines ready')", timeout=90000)
            page.locator("#fixtureLayout").select_option("quadruped")
            page.locator("#fixturePath").fill("assets/test/blank_4limb.png")
            page.locator("#loadFixture").click()
            wait_complete(page, 2)
            source_info = page.locator("#sourceInfo").inner_text()
            assert "quadruped" in source_info and "4× block" in source_info, source_info
            page.locator("#fixtureLayout").select_option("biped")
            wait_complete(page, 2)
            assert "biped" in page.locator("#sourceInfo").inner_text()
            page.locator("#fixtureLayout").select_option("quadruped")
            wait_complete(page, 2)

            page.locator("[data-select=none]").first.click()
            page.locator("#candidates input[value=PRESEALED-2L-MLS]").check()
            page.locator("#action").select_option("walk")
            wait_complete(page, 1)
            page.locator("#layerDebug").check()
            wait_complete(page, 1)
            page.wait_for_function("document.querySelectorAll('.layerStrip:not([hidden]) canvas').length===4", timeout=30000)
            page.locator("#layerDebug").uncheck()
            wait_complete(page, 1)

            page.locator("#pinSelect").select_option("fl")
            with page.expect_download(timeout=30000) as dl:
                page.locator("#exportSpec").click()
            exported = json.loads(pathlib.Path(dl.value.path()).read_text())
            pin_spec = next(p for p in exported["pins"] if p["id"] == "fl")
            orig_x = float(pin_spec["x"])
            orig_y = float(pin_spec["y"])
            before = canvas_hash(page, 0, 0)
            editor = page.locator("#editor")
            editor.scroll_into_view_if_needed()
            box = editor.bounding_box()
            grid_w = editor.evaluate("(c)=>c.width")
            grid_h = editor.evaluate("(c)=>c.height")
            px = box["x"] + orig_x * box["width"] / grid_w
            py = box["y"] + orig_y * box["height"] / grid_h
            page.mouse.move(px, py)
            page.mouse.down()
            page.mouse.move(px + 8, py - 6, steps=4)
            page.mouse.up()
            wait_complete(page, 1)
            moved = canvas_hash(page, 0, 0)
            assert moved != before, "pin drag did not change rendered PNG"
            page.locator("#pinX").fill(str(orig_x))
            page.locator("#pinY").fill(str(orig_y))
            page.locator("#applyPin").click()
            wait_complete(page, 1)
            restored = canvas_hash(page, 0, 0)
            assert restored == before, "restoring pin coordinates was not byte-identical"
            assert not errors, errors
            assert not failed, failed
            result = {"status": "PASS", "console_errors": errors, "failed_requests": failed, "screenshot": str(out_dir / "rig_compare_page.png")}
            (out_dir / "rig_compare_playwright_result.json").write_text(json.dumps(result, indent=2) + "\n")
            print(json.dumps(result))
        except Exception as exc:
            try:
                page.screenshot(path=str(out_dir / "rig_compare_failure.png"))
            except Exception:
                pass
            (out_dir / "rig_compare_playwright_result.json").write_text(
                json.dumps({"status": "FAIL", "error": str(exc), "console_errors": errors, "failed_requests": failed}, indent=2) + "\n"
            )
            raise
        finally:
            ctx.close()
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--out", default="artifacts")
    args = parser.parse_args()
    run(args.base.rstrip("/"), args.out)
