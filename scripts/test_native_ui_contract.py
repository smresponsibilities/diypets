"""Fast negative controls for the evidence gate, no GUI or Rust needed."""
import copy
import json
import tempfile
from pathlib import Path
from PIL import Image
from native_ui_contract import REQUIRED, validate

def main():
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        # Valid PNG fixture tests the evidence validator, not the GUI.
        image=Image.new("RGB",(32,32),(20,40,80))
        image.save(root/"fixture.png")
        for i in range(1,9):
            image.save(root/f"custom-pet-{i:02}.png")
        report={"status":"passed","commit":"a"*40,"binaries":{
            name:{"sha256":"1"*64,"pid":1} for name in ("diypets-settings","diypets-creator")
        },"cases":[{"app":app,"case":case,"status":"passed","screenshot":"fixture.png"}
                   for app,cases in REQUIRED.items() for case in sorted(cases)]}
        for case in report["cases"]:
            if case["case"] in {"update-runner-bubble","update-runner-restart-dedup"}:
                case.update(sha256="2"*64,release="999.1.0")
        for case in report["cases"]:
            if case["case"]=="update-registry-result":
                case["state"]={"registry_status":"This version is not confirmed in the package source; it may lag GitHub."}
            elif case["case"]=="update-registry-origin-isolated":
                case["state"]={"registry_status":None}
        compact=next(c for c in report["cases"] if c["case"]=="update-origin-cargo-compact")
        compact.update(clipboard_verified=True,layout={"navigation":3,"width":640,"height":480,"dialog_bounds":[90,90,550,400]})
        custom=next(c for c in report["cases"] if c["case"]=="custom-export-playback")
        custom.update(sha256="2"*64,samples=[{"rect":[i,0,16,16],"artwork":{"mask_iou":.99,"mean_rgb_error":1}} for i in range(8)])
        report["updater_idle_benchmark"]={"scope":"same-binary warm-cache idle preference comparison",
            "sha256":"2"*64,"pid":123,"samples":[{"auto_check":enabled,"elapsed_seconds":12.1,
            "cpu_seconds":0.5,"rss_bytes":[1024]*12} for enabled in (False,True,True,False)]}
        idle_path=root/"update-idle-benchmark.json"
        idle_path.write_text(json.dumps(report["updater_idle_benchmark"]))
        expected=sum(map(len,REQUIRED.values()))
        assert validate(report,"a"*40,root)==expected
        def reject(change):
            x=copy.deepcopy(report)
            change(x)
            try:validate(x,"a"*40,root)
            except (AssertionError,KeyError):return
            raise AssertionError("invalid report passed")
        reject(lambda r:r.update(status="failed"))
        reject(lambda r:r.update(commit="b"*40))
        reject(lambda r:r["cases"].pop())
        # Missing updater evidence must fail even if every unrelated UI case passes.
        for missing in sorted(c for cases in REQUIRED.values() for c in cases if c.startswith("update-")):
            reject(lambda r:r.update(cases=[c for c in r["cases"] if c["case"]!=missing]))
        reject(lambda r:r["binaries"].pop("diypets-creator"))
        reject(lambda r:r["cases"][0].update(status="failed"))
        reject(lambda r:r["cases"][0].update(screenshot="missing.png"))
        required_shot=next(i for i,c in enumerate(report["cases"]) if c["case"] not in {"clean-close","close-discard","custom-export-playback"})
        reject(lambda r:r["cases"][required_shot].pop("screenshot"))
        reject(lambda r:r["cases"][0].update(screenshot="../fixture.png"))
        reject(lambda r:r["binaries"]["diypets-creator"].update(sha256="z"*64))
        reject(lambda r:r.update(failures=[{"error":"failed app"}]))
        def sample_case(r):
            return next(c for c in r["cases"] if c["case"]=="custom-export-playback")
        reject(lambda r:sample_case(r)["samples"].pop())
        reject(lambda r:sample_case(r).update(samples=[sample_case(r)["samples"][0]]*8))
        reject(lambda r:sample_case(r)["samples"][0]["artwork"].update(mean_rgb_error=90))
        def compact_case(r):
            return next(c for c in r["cases"] if c["case"]=="update-origin-cargo-compact")
        reject(lambda r:compact_case(r).update(clipboard_verified=False))
        reject(lambda r:compact_case(r)["layout"].update(height=900))
        reject(lambda r:compact_case(r)["layout"].update(dialog_bounds=[90,90,650,400]))
        reject(lambda r:next(c for c in r["cases"] if c["case"]=="update-registry-result")["state"].update(registry_status="Version listed"))
        reject(lambda r:next(c for c in r["cases"] if c["case"]=="update-registry-origin-isolated")["state"].update(registry_status="stale"))
        reject(lambda r:r.pop("updater_idle_benchmark"))
        reject(lambda r:r["updater_idle_benchmark"].update(sha256="9"*64))
        # Match the sidecar deliberately so these exercise semantic checks,
        # not only the byte-for-byte report consistency gate.
        def reject_idle(change):
            x=copy.deepcopy(report)
            change(x["updater_idle_benchmark"])
            idle_path.write_text(json.dumps(x["updater_idle_benchmark"]))
            try:
                validate(x,"a"*40,root)
            except (AssertionError,KeyError):
                pass
            else:
                raise AssertionError("invalid idle benchmark passed")
            finally:
                idle_path.write_text(json.dumps(report["updater_idle_benchmark"]))
        reject_idle(lambda d:d.update(sha256="9"*64))
        reject_idle(lambda d:d["samples"].pop())
        reject_idle(lambda d:d["samples"][0].update(auto_check=True))
        reject_idle(lambda d:d["samples"][0].update(elapsed_seconds=1))
        reject_idle(lambda d:d["samples"][0].update(cpu_seconds=-1))
        reject_idle(lambda d:d["samples"][0].update(rss_bytes=[1]*11))
        reject_idle(lambda d:d["samples"][0].update(rss_bytes=[0]*12))
        idle_path.unlink()
        reject(lambda r:None)
        idle_path.write_text(json.dumps(report["updater_idle_benchmark"]))
        (root/"custom-pet-08.png").unlink()
        reject(lambda r:None)
        image.save(root/"custom-pet-08.png")
        (root/"fixture.png").write_bytes(b"\x89PNG\r\n\x1a\nfixture")
        reject(lambda r:None)
        (root/"fixture.png").write_bytes(b"not a PNG")
        reject(lambda r:None)
        print(f"Evidence contract: {expected} required checkpoints, 45 negative controls passed")

if __name__=="__main__":
    main()
