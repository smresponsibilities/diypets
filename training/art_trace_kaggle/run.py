"""Self-contained Kaggle runner for the DIYPets Epic A inverted pilot.

Ran inside a Kaggle script kernel with one NVIDIA Tesla T4 GPU. The generated copy of
this file has the base64 bundle appended and main(payload) called. The bundle contains
only scripts, requirements, artwork/pilot-manifest.json and run-config.json (RUN_ID);
source photographs are downloaded here from the manifest URLs and verified by SHA-256.

Set DIYPETS_DRY_RUN=1 (with DIYPETS_WORK) for a CPU-only end-to-end dry run: it still
downloads and verifies the real manifest sources, skips pip/GPU preflight/model work,
and runs the pilot pipeline with deterministic fallbacks.
"""
import base64
import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree


def work_root() -> Path:
    return Path(os.environ.get("DIYPETS_WORK", "/kaggle/working"))


def extract_bundle(payload: str, work: Path) -> dict:
    work.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(payload))) as z:
        z.extractall(work)
    config_path = work / "run-config.json"
    if not config_path.is_file():
        raise SystemExit("kernel bundle missing run-config.json (RUN_ID)")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    run_id = str(config.get("runId", "")).strip()
    if not run_id:
        raise SystemExit("kernel bundle has an empty runId")
    print(f"RUN_ID: {run_id}", flush=True)
    print("Extracted bundle:", sorted(str(p.relative_to(work)) for p in work.rglob("*") if p.is_file()), flush=True)
    return config


def download_sources(work: Path) -> tuple[Path, dict]:
    trace_dir = work / "tools" / "art-trace"
    sys.path.insert(0, str(trace_dir))
    import validate_manifest as vm  # noqa: PLC0415

    manifest_path = work / "artwork" / "pilot-manifest.json"
    doc = vm.load_manifest(manifest_path)
    sources_dir = work / "art-sources" / "pilot"
    sources_dir.mkdir(parents=True, exist_ok=True)
    for entry in doc["entries"]:
        dest = vm.download_and_verify(entry, sources_dir)
        print(f"source verified: {entry['slug']} <- {entry['direct_download_url']} "
              f"({dest.stat().st_size} bytes, sha256 {entry['sha256'][:12]}...)", flush=True)
    return manifest_path, doc


def gpu_preflight() -> None:
    print("preflight: nvidia-smi + torch.cuda.is_available()", flush=True)
    subprocess.run(["nvidia-smi"], check=True)
    import torch  # noqa: PLC0415
    if not torch.cuda.is_available():
        raise SystemExit("preflight failed: torch.cuda.is_available() is False")
    name = torch.cuda.get_device_name(0)
    major, minor = torch.cuda.get_device_capability()
    print(f"preflight ok: CUDA GPU {name} (sm_{major}{minor}), torch {torch.__version__}", flush=True)


def install_dependencies(work: Path) -> None:
    req_dir = work / "tools" / "art-trace"
    base = [sys.executable, "-m", "pip", "install", "-q", "-r", str(req_dir / "requirements.txt")]
    print("Installing base tracer dependencies:", " ".join(base), flush=True)
    subprocess.run(base, check=True)
    pilot = [sys.executable, "-m", "pip", "install", "-q", "-r", str(req_dir / "requirements-pilot.txt")]
    print("Installing pilot stage dependencies:", " ".join(pilot), flush=True)
    subprocess.run(pilot, check=True)
    lama = [sys.executable, "-m", "pip", "install", "-q", "--no-deps",
            "simple-lama-inpainting==0.1.2", "fire==0.5.0"]
    print("Installing LaMa inpainting (no-deps):", " ".join(lama), flush=True)
    subprocess.run(lama, check=True)


def validate_outputs(out_dir: Path, run_id: str, expected: int) -> None:
    real_mode = os.environ.get("DIYPETS_DRY_RUN") != "1"
    forbidden = {
        "dry_run_geometry", "geometry_fallback", "blur_fallback", "unlimited_fallback",
        "mask_geometry_fallback", "dry_run_mosaic", "vtracer_fallback",
    }
    manifest_path = out_dir / "traced-manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(f"missing output manifest: {manifest_path}")
    doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    if doc.get("runId") != run_id:
        raise SystemExit(f"traced-manifest RUN_ID mismatch: expected {run_id!r}, got {doc.get('runId')!r}")
    if doc.get("expected") != expected or doc.get("processed") != expected or len(doc.get("entries", [])) != expected:
        raise SystemExit(f"coverage mismatch: expected={expected} processed={doc.get('processed')} "
                         f"entries={len(doc.get('entries', []))}")
    if doc.get("failures"):
        raise SystemExit(f"pilot failures: {doc['failures']}")
    for entry in doc["entries"]:
        slug = entry.get("slug")
        for key in ("segmentedSvg", "vtracerSvg", "unlimitedSvg"):
            rel = entry.get("outputs", {}).get(key)
            if not rel:
                raise SystemExit(f"{slug}: missing output {key}")
            path = out_dir / rel
            if not path.is_file():
                raise SystemExit(f"{slug}: missing file {path}")
            ElementTree.fromstring(path.read_text(encoding="utf-8"))
        contact = out_dir / entry["outputs"]["contactSheet"]
        if not contact.is_file() or contact.stat().st_size < 1000:
            raise SystemExit(f"{slug}: missing contact sheet {contact}")
        normalized = entry.get("outputs", {}).get("normalizedPreview")
        if not normalized or not (out_dir / normalized).is_file():
            raise SystemExit(f"{slug}: missing normalizedPreview output")
        preflight = entry.get("metrics", {}).get("preflight")
        if not isinstance(preflight, dict) or preflight.get("ok") is not True:
            raise SystemExit(f"{slug}: preflight gate result missing or failed")
        if real_mode:
            metrics = entry.get("metrics", {})
            backends = {
                **{stage: metrics.get(stage, {}).get("backend") for stage in ("segmentation", "inpaint", "rig")},
                **{f"vectorizer.{name}": stats.get("backend")
                   for name, stats in (metrics.get("vectorizers") or {}).items() if isinstance(stats, dict)},
            }
            for stage, backend in backends.items():
                if backend in forbidden:
                    raise SystemExit(f"{slug}: real GPU run fell back to {backend!r} in {stage}")
    print(f"validated {expected} entries: RUN_ID matches, 100% coverage, preflight ok, "
          "normalized previews, valid XML, contact sheets present", flush=True)


def main(payload: str) -> None:
    work = work_root()
    config = extract_bundle(payload, work)
    run_id = config["runId"]
    dry_run = os.environ.get("DIYPETS_DRY_RUN") == "1"
    manifest_path, doc = download_sources(work)
    expected = len(doc["entries"])

    pilot = work / "tools" / "art-trace" / "pilot_pipeline.py"
    out_dir = work / "art-output"
    cmd = [
        sys.executable, str(pilot),
        "--manifest", str(manifest_path),
        "--sources", str(work / "art-sources" / "pilot"),
        "--out", str(out_dir),
        "--run-id", run_id,
    ]
    if dry_run:
        print("DRY RUN: skipping pip install, nvidia-smi and GPU model inference", flush=True)
        cmd.append("--dry-run")
        rc = subprocess.run(cmd, check=False).returncode
    else:
        print("preflight: nvidia-smi (before dependency install)", flush=True)
        subprocess.run(["nvidia-smi"], check=True)
        install_dependencies(work)
        gpu_preflight()
        print("Running pilot pipeline on T4:", " ".join(cmd), flush=True)
        rc = subprocess.run(cmd, check=False).returncode

    validate_outputs(out_dir, run_id, expected)
    print("pilot outputs:", sorted(str(p.relative_to(out_dir)) for p in out_dir.iterdir()), flush=True)
    if rc != 0:
        raise SystemExit(f"pilot pipeline exited with code {rc}")
