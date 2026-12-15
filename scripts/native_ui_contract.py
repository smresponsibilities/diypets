"""Fail if an allegedly passing native run omits required UI journeys."""
import json
import sys
import re
import math
from PIL import Image, UnidentifiedImageError
from pathlib import Path

REQUIRED={
 "diypets-settings":{
   "compact-layout","normal-layout","gallery","gallery-search","tab-herd","herd-add",
   "herd-clear","herd-cap","tab-controls","toggle-always_on_top","toggle-climb_windows",
   "toggle-click_through","toggle-typing_reflex","toggle-cpu_sprint","toggle-start_on_login",
   "slider-pet_size","slider-walk_speed","tab-gallery","import-pack-cancelled","clean-close",
   "update-available","update-origin-unknown","update-origin-cargo","update-origin-cargo-compact","update-snoozed",
   "update-new-version-after-snooze","update-skipped","update-manual-check","update-auto-disabled",
   "update-registry-ready","update-registry-result","update-registry-origin-isolated",
 },
 "diypets-creator":{
   "compact-layout","normal-layout","draw-start","shortcuts-open","paint","undo","redo",
   "tab-Costumes","costume-duplicate","costume-capture","tab-Rig","tab-Animate",
   "tab-ImportSheet","sheet-manual","sheet-islands","sheet-auto","sheet-import","tab-Sandbox",
   "sandbox-ball","sandbox-reset","tab-Export","export-library","overwrite-modal","unsaved-modal",
   "dialog-png-cancelled","dialog-png-accepted","dialog-save-accepted","dialog-open-accepted",
   "dialog-sheet-accepted","dialog-xml-accepted","dialog-gif-accepted","dialog-card-gif-accepted","close-discard",
   "dialog-save-cancelled","save-cancel-preserves-file","dialog-svg-accepted","svg-import","reject-corrupt-png","reject-corrupt-project",
   "reject-reserved-pack-id","overwrite-accepted","draw-op-fill","draw-op-erase","draw-op-shade","draw-op-pick",
   "draw-op-recolor","draw-op-line","draw-op-rect","draw-op-oval","draw-op-select-copy-delete-paste",
 }|{"tool-"+x for x in ("erase","fill","shade","recolor","pick","line","rect","oval","select","brush")},
 "diypets":{"custom-export-playback","update-runner-bubble","update-runner-restart-dedup"},
}

def validate_image(root,name):
    p=root/name
    assert p.resolve().is_relative_to(root.resolve()),"screenshot path escapes evidence directory"
    assert p.is_file() and not p.is_symlink(),"missing or symlinked screenshot"
    try:
        with Image.open(p) as im:
            assert im.format=="PNG" and min(im.size)>=8,"invalid screenshot format or dimensions"
            im.verify()
        with Image.open(p) as im:
            im.load()
    except (OSError,UnidentifiedImageError) as e:
        raise AssertionError("corrupt screenshot: "+str(p)) from e

def validate_idle(report,root):
    data=report["updater_idle_benchmark"]
    path=root/"update-idle-benchmark.json"
    assert path.is_file() and not path.is_symlink(),"idle benchmark evidence missing"
    assert json.loads(path.read_text())==data,"idle evidence differs from report"
    assert data["scope"]=="same-binary warm-cache idle preference comparison"
    assert type(data["pid"]) is int and data["pid"]>0
    runner_hashes={case["sha256"] for case in report["cases"]
        if case["case"] in {"update-runner-bubble","update-runner-restart-dedup","custom-export-playback"}}
    assert runner_hashes=={data["sha256"]},"idle benchmark runner identity mismatch"
    samples=data["samples"]
    assert [s["auto_check"] for s in samples]==[False,True,True,False]
    for sample in samples:
        assert type(sample["auto_check"]) is bool
        elapsed=sample["elapsed_seconds"]
        cpu=sample["cpu_seconds"]
        assert type(elapsed) in (int,float) and math.isfinite(elapsed) and elapsed>=12
        assert type(cpu) in (int,float) and math.isfinite(cpu) and cpu>=0
        rss=sample["rss_bytes"]
        assert len(rss)==12 and all(type(x) is int and x>0 for x in rss)

def validate(report,commit,root):
    assert report["status"]=="passed","native UI report did not pass"
    assert report["commit"]==commit,"UI report belongs to another commit"
    assert set(report["binaries"])=={"diypets-settings","diypets-creator"},"native UI binary identity missing"
    assert not report.get("failures"),"native UI failures remain"
    for item in report["binaries"].values():
        assert re.fullmatch(r"[0-9a-f]{64}",item["sha256"]) and item["pid"]>0
    passed={}
    for case in report["cases"]:
        assert case["status"]=="passed","failed checkpoint in reported pass"
        passed.setdefault(case["app"],set()).add(case["case"])
        if case["case"] not in {"clean-close","close-discard","custom-export-playback"}:
            assert "screenshot" in case,"checkpoint screenshot omitted"
        if "screenshot" in case:
            validate_image(root,case["screenshot"])
        if case["case"]=="update-origin-cargo-compact":
            assert case["clipboard_verified"] is True,"native clipboard round trip missing"
            layout=case["layout"]
            assert layout["navigation"]==3 and abs(layout["width"]-640)<=45 and abs(layout["height"]-480)<=65,"compact upgrade dialog layout missing"
            x0,y0,x1,y1=layout["dialog_bounds"]
            assert 0<=x0<x1<=layout["width"] and 0<=y0<y1<=layout["height"],"full dialog clipped"
        if case["case"]=="update-registry-result":
            assert case["state"]["registry_status"] in {
                "This version is not confirmed in the package source; it may lag GitHub.",
                "Package source check unavailable. Check your package manager manually."},"invalid registry outcome"
        if case["case"]=="update-registry-origin-isolated":
            assert case["state"]["registry_status"] is None,"stale registry result across install methods"
        if case["case"] in {"update-runner-bubble","update-runner-restart-dedup"}:
            assert re.fullmatch(r"[0-9a-f]{64}",case["sha256"]),"update runner identity absent"
            assert case["release"]=="999.1.0","update runner fixture identity absent"
        if case["case"]=="custom-export-playback":
            samples=case["samples"]
            assert re.fullmatch(r"[0-9a-f]{64}",case["sha256"]),"custom runner identity absent"
            assert len(samples)>=8,"custom playback samples missing"
            assert len({tuple(v["rect"][:2]) for v in samples})>1,"custom playback stationary"
            for i,sample in enumerate(samples,1):
                assert sample["artwork"]["mask_iou"]>=.68 and sample["artwork"]["mean_rgb_error"]<=38,"custom artwork mismatch"
                validate_image(root,f"custom-pet-{i:02}.png")
    missing={app:sorted(cases-passed.get(app,set())) for app,cases in REQUIRED.items() if cases-passed.get(app,set())}
    assert not missing,f"required UI checkpoints absent: {missing}"
    validate_idle(report,root)
    return sum(map(len,REQUIRED.values()))

if __name__=="__main__":
    report=Path(sys.argv[1])
    count=validate(json.loads(report.read_text()),sys.argv[2],report.parent)
    print(f"{count} distinct required native UI checkpoints present")
