"""Fast negative controls for the evidence gate, no GUI or Rust needed."""
import copy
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
        custom=next(c for c in report["cases"] if c["case"]=="custom-export-playback")
        custom.update(sha256="2"*64,samples=[{"rect":[i,0,16,16],"artwork":{"mask_iou":.99,"mean_rgb_error":1}} for i in range(8)])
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
        (root/"custom-pet-08.png").unlink()
        reject(lambda r:None)
        image.save(root/"custom-pet-08.png")
        (root/"fixture.png").write_bytes(b"\x89PNG\r\n\x1a\nfixture")
        reject(lambda r:None)
        (root/"fixture.png").write_bytes(b"not a PNG")
        reject(lambda r:None)
        print(f"Evidence contract: {expected} required checkpoints, 26 negative controls passed")

if __name__=="__main__":
    main()
