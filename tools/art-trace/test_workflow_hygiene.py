#!/usr/bin/env python3
"""Static checks for the Epic A workflow requirements (NSTY-701.2)."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github/workflows/kaggle-art-trace.yml"


def main() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "scribble_objects" not in text, "workflow must not reference procedural scribble_objects.py"
    assert "docs/sprites" not in text, "workflow must not copy docs/sprites/*.png"
    assert "none,grain,halftone,hatch,scanlines" not in text, "5x static texture variants must be removed"
    assert "KernelWorkerStatus.COMPLETE" in text, "polling must require explicit COMPLETE status"
    assert "RUN_ID" in text and "github.run_id" in text and "github.run_attempt" in text, "RUN_ID must be injected"
    runner_text = (ROOT / "training/art_trace_kaggle/run.py").read_text(encoding="utf-8")
    assert "scribble_objects" not in runner_text, "runner must not execute procedural source art"
    assert "docs/sprites" not in runner_text, "runner must not copy mascot PNGs"
    assert "check=True" in runner_text, "pip install must use check=True"
    assert "nvidia-smi" in runner_text and "torch.cuda.is_available()" in runner_text
    assert "download_and_verify" in runner_text, "runner must download and verify manifest URLs"
    assert "normalizedPreview" in runner_text, "runner must validate normalized 1024x1024 previews"
    assert "test_pilot_preflight.py" in text, "CPU CI must run the preflight negative fixtures"
    assert "opencv-python-headless" in text, "CPU CI must install OpenCV for preflight"
    upload_blocks = list(re.finditer(r"uses:\s*actions/upload-artifact@v4\b", text))
    assert upload_blocks, "expected upload-artifact steps"
    for match in upload_blocks:
        window = text[match.start():match.start() + 600]
        # Stop at the next step if one starts before retention-days.
        next_step = window.find("\n      - name:")
        next_uses = window.find("\n      - uses:")
        cut = min([i for i in (next_step, next_uses) if i >= 0] or [len(window)])
        block = window[:cut]
        assert re.search(r"retention-days:\s*3\b", block), f"upload-artifact missing retention-days: 3 near:\n{block}"
    # Ensure the GPU job is not triggered by a branch push (T4 is workflow_dispatch/label only).
    gpu_section = text.split("  kaggle-gpu:", 1)[1]
    if_header = gpu_section.split("    runs-on:", 1)[0]
    assert "github.event_name == 'push'" not in if_header, "kaggle-gpu must not auto-run on push"
    assert "workflow_dispatch" in if_header and "inputs.run_kaggle == true" in if_header
    print("workflow hygiene checks passed")


if __name__ == "__main__":
    main()
