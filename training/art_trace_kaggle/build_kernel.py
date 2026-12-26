"""Bundle DIYPets tools/art-trace + mascot references into a private Kaggle GPU kernel.

Usage:
  python training/art_trace_kaggle/build_kernel.py --username <kaggle-user> --output <dir>

The generated run.py embeds a base64 zip with:
  - tools/art-trace/* (batch tracer, post-processor, license, requirements)
  - docs/sprites/*.png (built-in mascot reference strips)
  - a small runner that calls unlimited_svg_batch.py on the bundled PNGs

No credentials are embedded. Secrets stay in GitHub Actions and are never printed.
"""
import argparse
import base64
import io
import json
import re
import zipfile
from pathlib import Path


def bundle(username: str, out: Path, limit: int = 5) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", username):
        raise ValueError("invalid Kaggle username")
    root = Path(__file__).resolve().parents[2]
    art_trace = root / "tools/art-trace"
    if not art_trace.is_dir():
        raise FileNotFoundError(f"missing {art_trace}")
    sprites = sorted((root / "docs/sprites").glob("*.png"))
    if not sprites:
        raise FileNotFoundError("missing docs/sprites/*.png mascot strips")
    sprites = sprites[:limit] if limit > 0 else sprites

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in (
            "unlimited_svg_batch.py",
            "scribble_objects.py",
            "requirements.txt",
            "UPSTREAM-LICENSE",
            "svg-post.mjs",
            "svg-sanitize.mjs",
            "postprocess.mjs",
            "build-references.mjs",
        ):
            src = art_trace / name
            if not src.exists():
                raise FileNotFoundError(f"missing {src}")
            z.write(src, f"tools/art-trace/{name}")
        z.write(root / "tools/pack-compiler.mjs", "tools/pack-compiler.mjs")
        for png in sprites:
            z.write(png, f"docs/sprites/{png.name}")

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
    print(f"Kaggle bundle generated: {len(payload)} encoded bytes; {len(sprites)} reference(s); no credentials embedded")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--username", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--limit", type=int, default=5)
    a = p.parse_args()
    bundle(a.username, Path(a.output), a.limit)
