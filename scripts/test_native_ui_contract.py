"""Fast negative controls for the evidence gate, no GUI or Rust needed."""
import copy
import tempfile
from pathlib import Path
from native_ui_contract import REQUIRED, validate

def main():
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        # Deliberately only a signature fixture: this tests the report validator,
        # not the image-content oracle or actual UI.
        (root/"fixture.png").write_bytes(b"\x89PNG\r\n\x1a\nfixture")
        report={"status":"passed","commit":"a"*40,"binaries":{
            name:{"sha256":"1"*64,"pid":1} for name in ("diypets-settings","diypets-creator")
        },"cases":[{"app":app,"case":case,"status":"passed","screenshot":"fixture.png"}
                   for app,cases in REQUIRED.items() for case in sorted(cases)]}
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
        reject(lambda r:r["binaries"].pop("diypets-creator"))
        reject(lambda r:r["cases"][0].update(status="failed"))
        reject(lambda r:r["cases"][0].update(screenshot="missing.png"))
        required_shot=next(i for i,c in enumerate(report["cases"]) if c["case"] not in {"clean-close","close-discard","custom-export-playback"})
        reject(lambda r:r["cases"][required_shot].pop("screenshot"))
        reject(lambda r:r["cases"][0].update(screenshot="../fixture.png"))
        (root/"fixture.png").write_bytes(b"not a PNG")
        reject(lambda r:None)
        print(f"Evidence contract: {expected} required checkpoints, 9 negative controls passed")

if __name__=="__main__":
    main()
