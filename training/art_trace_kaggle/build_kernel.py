"""Bundle DIYPets Epic A pilot scripts + manifest into a private Kaggle GPU kernel.

Usage:
  python training/art_trace_kaggle/build_kernel.py --username <kaggle-user> \
      --output <dir> --run-id <github-run-id-attempt>

The generated run.py embeds a base64 zip with only scripts, requirements,
artwork/pilot-manifest.json and run-config.json (RUN_ID). No photographs, sprites,
procedural references or credentials are embedded; sources are downloaded and
SHA-256 verified inside the runner.
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import re
import zipfile
from pathlib import Path

BUNDLED_TOOLS = (
    "unlimited_svg_batch.py",
    "validate_manifest.py",
    "pilot_preflight.py",
    "pilot_segment.py",
    "pilot_inpaint.py",
    "pilot_vectorize.py",
    "pilot_rig.py",
    "pilot_contact.py",
    "pilot_pipeline.py",
    "requirements.txt",
    "requirements-pilot.txt",
    "UPSTREAM-LICENSE",
)


def bundle(username: str, out: Path, run_id: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", username):
        raise ValueError("invalid Kaggle username")
    if not re.fullmatch(r"[A-Za-z0-9._-]+", run_id):
        raise ValueError("invalid RUN_ID")
    root = Path(__file__).resolve().parents[2]
    art_trace = root / "tools/art-trace"
    if not art_trace.is_dir():
        raise FileNotFoundError(f"missing {art_trace}")
    manifest_path = root / "artwork" / "pilot-manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"missing {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if len(manifest.get("entries", [])) != 10:
        raise ValueError("pilot manifest must contain 10 entries")
    allowed_types = {"public_domain_plate", "cc0_illustration", "apache_vector"}
    if any(e.get("source_type") not in allowed_types for e in manifest["entries"]):
        raise ValueError(f"pilot manifest must contain only {sorted(allowed_types)} sources (no procedural art)")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in BUNDLED_TOOLS:
            src = art_trace / name
            if not src.exists():
                raise FileNotFoundError(f"missing {src}")
            z.write(src, f"tools/art-trace/{name}")
        z.writestr("artwork/pilot-manifest.json", json.dumps(manifest, indent=2) + "\n")
        z.writestr("run-config.json", json.dumps({"runId": run_id, "bundleVersion": 3}, indent=2) + "\n")

    payload = base64.b64encode(buf.getvalue()).decode()
    out.mkdir(parents=True, exist_ok=True)
    template = (Path(__file__).resolve().parent / "run.py").read_text(encoding="utf-8")
    (out / "run.py").write_text(
        template + "\nif __name__ == \"__main__\":\n    main(" + repr(payload) + ")\n",
        encoding="utf-8",
    )
    meta = json.loads((Path(__file__).resolve().parent / "kernel-metadata.json").read_text(encoding="utf-8"))
    meta["id"] = f"{username}/diypets-art-trace"
    meta["enable_gpu"] = True
    meta["is_private"] = True
    (out / "kernel-metadata.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"Kaggle bundle generated: {len(payload)} encoded bytes; 10 manifest entries; runId={run_id}; "
          "no raw images or credentials embedded")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--username", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--run-id", required=True)
    a = p.parse_args()
    bundle(a.username, Path(a.output), a.run_id)
