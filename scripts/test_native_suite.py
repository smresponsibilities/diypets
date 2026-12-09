"""Unit-test aggregate rejection independently of the GUI and child-process runner."""
import copy
import json
from pathlib import Path
import tempfile
from PIL import Image
from native_suite import validate_pet

def main():
    with tempfile.TemporaryDirectory() as td:
        out=Path(td)
        pet="stegosaurus"
        for n in (pet+"-transparent-dark.png",pet+"-resized.png"):
            Image.new("RGB",(32,32)).save(out/n)
        for n in ("full-interaction-run.mp4","desktop-recording-preview.gif"):
            (out/n).write_bytes(b"fixture")
        (out/"visual-timeline.json").write_text(json.dumps({"frames":list(range(8)),"error":None}))
        sha="1"*64
        report={"commit":"a"*40,"status":"passed","built_sha256":sha,"installed_sha256":sha,
                "cases":[{"pet":pet,"status":"passed","trace":[{}]*8,
                          "motion":{"distinct_positions":2,"distinct_crops":3}}],
                "system_transitions":{"status":"passed","hidden_without_compositor":True,"visible_after_restart":True}}
        def check(r,code=0):
            return validate_pet(r,pet,"a"*40,sha,out,code,"linux")
        check(report)
        def reject(edit,code=0):
            r=copy.deepcopy(report)
            edit(r)
            try:check(r,code)
            except (AssertionError,KeyError):return
            raise AssertionError("bad runner evidence accepted")
        reject(lambda r:None,1)
        reject(lambda r:r.update(status="failed"))
        reject(lambda r:r.update(commit="b"*40))
        reject(lambda r:r.update(installed_sha256="2"*64))
        reject(lambda r:r["cases"][0].update(pet="dog"))
        reject(lambda r:r["cases"][0].update(trace=[{}]))
        reject(lambda r:r["cases"][0]["motion"].update(distinct_positions=1))
        reject(lambda r:r["system_transitions"].update(visible_after_restart=False))
        (out/"full-interaction-run.mp4").unlink()
        reject(lambda r:None)
        print("Native suite aggregate: positive and nine negative controls passed")

if __name__=="__main__":
    main()
