"""Self-contained Kaggle runner for DIYPets Unlimited-SVG batch tracing.

Executed inside a Kaggle Notebook with a single NVIDIA Tesla T4 GPU.
The generated copy of this file has the base64 bundle appended and main(payload) called.
"""
import base64
import io
import os
import subprocess
import sys
import zipfile
from pathlib import Path


def main(payload: str) -> None:
    work = Path("/kaggle/working")
    work.mkdir(parents=True, exist_ok=True)
    raw_bytes = base64.b64decode(payload)
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as z:
        z.extractall(work)
    print("Extracted bundle:", sorted(str(p.relative_to(work)) for p in work.rglob("*") if p.is_file())[:20], flush=True)

    refs = work / "art-sources" / "references"
    refs.mkdir(parents=True, exist_ok=True)
    for png in sorted((work / "docs/sprites").glob("*.png")):
        target = refs / png.name
        target.write_bytes(png.read_bytes())
    # Generate a Scribblenauts-inspired original object library (CC0) for breadth.
    obj_dir = work / "art-sources" / "objects"
    subprocess.run(
        [sys.executable, str(work / "tools/art-trace/scribble_objects.py"),
         "--out", str(obj_dir), "--count", os.environ.get("DIYPETS_OBJECT_COUNT", "120")],
        check=True,
    )
    for png in sorted(obj_dir.glob("*.png")):
        (refs / png.name).write_bytes(png.read_bytes())
    manifest = {
        "schemaVersion": 1,
        "note": "DIYPets reference rasters for Unlimited-SVG tracing (candidate only).",
        "count": len(list(refs.glob("*.png"))),
        "entries": [
            {"id": f"diypets.{p.stem}", "slug": p.stem, "png": str(p.relative_to(work))}
            for p in sorted(refs.glob("*.png"))
        ],
    }
    import json
    (refs / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    out_dir = work / "art-traces" / "raw"
    out_dir.mkdir(parents=True, exist_ok=True)
    pip = [sys.executable, "-m", "pip", "install", "-q", "-r", str(work / "tools/art-trace/requirements.txt")]
    print("Installing tracer dependencies:", " ".join(pip), flush=True)
    subprocess.run(pip, check=False)
    cmd = [
        sys.executable,
        str(work / "tools/art-trace/unlimited_svg_batch.py"),
        "--input", str(refs),
        "--out", str(out_dir),
    ]
    print("Running:", " ".join(cmd), flush=True)
    result = subprocess.run(cmd, check=False)
    print("tracer exit code:", result.returncode, flush=True)
    if not list(out_dir.glob("*.svg")):
        print("No traced SVG outputs were produced.", flush=True)
        sys.exit(2)
    print("Traced outputs:", [p.name for p in sorted(out_dir.glob("*.svg"))], flush=True)


if __name__ == "__main__":
    raise SystemExit("This template is completed by build_kernel.py")
