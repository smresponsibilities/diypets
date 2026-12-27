#!/usr/bin/env python3
"""CPU-only checks for the Unlimited-SVG Kaggle kernel helpers."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from unlimited_svg_batch import patch_remote_bf16  # noqa: E402


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        remote = root / "modeling_unlimitedsvg.py"
        remote.write_text(
            "images = images.to(torch.bfloat16)\n"
            "with torch.autocast('cuda', dtype=torch.bfloat16):\n"
            "    pass\n",
            encoding="utf-8",
        )
        assert patch_remote_bf16(root) is True, "expected remote BF16 patch"
        patched = remote.read_text(encoding="utf-8")
        assert "torch.bfloat16" not in patched, patched
        assert patched.count("torch.float16") == 2, patched
        assert patch_remote_bf16(root) is False, "second patch must be a no-op"
        assert patch_remote_bf16(root / "missing") is False, "missing model code must be reported"
    print("unlimited_svg_batch helper checks passed")


if __name__ == "__main__":
    main()
