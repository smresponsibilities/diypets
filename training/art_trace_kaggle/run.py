"""Self-contained Kaggle runner for DIYPets Unlimited-SVG batch tracing.

Executed inside a Kaggle Notebook with a single NVIDIA Tesla T4 GPU.
The generated copy of this file has the base64 bundle appended and main(payload) called.
Set DIYPETS_DRY_RUN=1 (with DIYPETS_WORK and DIYPETS_OBJECT_COUNT) for a CPU-only
orchestration dry run; it skips pip/model work and writes fixture SVGs so the
download/postprocess path can be validated before spending GPU time.
"""
import base64
import io
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path


def work_root():
    return Path(os.environ.get("DIYPETS_WORK", "/kaggle/working"))


def object_count():
    return os.environ.get("DIYPETS_OBJECT_COUNT", "120")


def prepare_workspace(payload, work):
    work.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(payload))) as z:
        z.extractall(work)
    print("Extracted bundle:", sorted(str(p.relative_to(work)) for p in work.rglob("*") if p.is_file())[:20], flush=True)

    refs = work / "art-sources" / "references"
    refs.mkdir(parents=True, exist_ok=True)
    for png in sorted((work / "docs/sprites").glob("*.png")):
        (refs / png.name).write_bytes(png.read_bytes())

    obj_dir = work / "art-sources" / "objects"
    subprocess.run(
        [sys.executable, str(work / "tools/art-trace/scribble_objects.py"),
         "--out", str(obj_dir), "--count", object_count()],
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
    (refs / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    out_dir = work / "art-traces" / "raw"
    out_dir.mkdir(parents=True, exist_ok=True)
    return refs, out_dir


def dry_run_trace(refs, out_dir, tracer):
    """Exercise the manifest/SVG contract without torch or the model."""
    subprocess.run(
        [sys.executable, str(tracer), "--help"],
        check=True, stdout=subprocess.DEVNULL,
    )
    fixture = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">'
        '<rect x="16" y="16" width="96" height="96" rx="20" fill="#e8613c"/>'
        '<circle cx="48" cy="56" r="8" fill="#222222"/>'
        '<circle cx="80" cy="56" r="8" fill="#222222"/>'
        '<path d="M44 84Q64 98 84 84" fill="none" stroke="#222222" stroke-width="6" stroke-linecap="round"/>'
        '</svg>'
    )
    entries = []
    for png in sorted(refs.glob("*.png")):
        slug = re.sub(r"[^a-z0-9]+", "-", png.stem.lower()).strip("-")
        out_svg = out_dir / f"{slug}.svg"
        out_svg.write_text(fixture, encoding="utf-8")
        entries.append({
            "slug": slug,
            "name": slug.replace("-", " "),
            "input": png.name,
            "inputSha256": "dry-run",
            "png": str(png),
            "svg": str(out_svg),
            "bytes": out_svg.stat().st_size,
            "traceModel": "dry-run-fixture",
            "upstream": "https://github.com/baidu/Unlimited-SVG (MIT)",
        })
    (out_dir / "traced-manifest.json").write_text(json.dumps({
        "schemaVersion": 1,
        "note": "Dry-run fixture traces; no GPU/model used.",
        "traceModel": "dry-run-fixture",
        "count": len(entries),
        "failures": [],
        "entries": entries,
    }, indent=2) + "\n", encoding="utf-8")
    return 0


def main(payload):
    work = work_root()
    refs, out_dir = prepare_workspace(payload, work)
    dry_run = os.environ.get("DIYPETS_DRY_RUN") == "1"
    if dry_run:
        print("DRY RUN: skipping pip install and GPU model inference", flush=True)
        rc = dry_run_trace(refs, out_dir, work / "tools/art-trace/unlimited_svg_batch.py")
    else:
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
        rc = subprocess.run(cmd, check=False).returncode

    svgs = sorted(out_dir.glob("*.svg"))
    print("tracer exit code:", rc, "svg count:", len(svgs), flush=True)
    if not svgs:
        print("No traced SVG outputs were produced.", flush=True)
        sys.exit(2)
    print("Traced outputs:", [p.name for p in svgs], flush=True)
