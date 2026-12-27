#!/usr/bin/env python3
"""Build the side-by-side pilot contact sheet PNG:
original | segmented | inpainted_parent | vtracer | unlimited_svg | rig_overlay
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

PANEL_ORDER = [
    ("normalized", "normalized 1024"),
    ("segmented", "segmented"),
    ("inpainted_parent", "inpainted_parent"),
    ("vtracer", "vtracer"),
    ("unlimited_svg", "unlimited_svg"),
    ("rig_overlay", "rig_overlay"),
]


def _fit_panel(image: Image.Image, size: int) -> Image.Image:
    canvas = Image.new("RGB", (size, size), (246, 248, 252))
    fitted = ImageOps.contain(image.convert("RGB"), (size - 8, size - 8), Image.Resampling.LANCZOS)
    canvas.paste(fitted, ((size - fitted.width) // 2, (size - fitted.height) // 2))
    return canvas


def make_contact_sheet(entry: dict, panel_paths: dict[str, Path | Image.Image], dest_path: Path,
                       panel_size: int = 256, metrics: dict | None = None) -> Path:
    panel_size = int(panel_size)
    gap = 10
    header_h = 46
    label_h = 22
    footer_h = 24
    width = len(PANEL_ORDER) * panel_size + (len(PANEL_ORDER) + 1) * gap
    height = header_h + panel_size + label_h + footer_h + gap * 2
    sheet = Image.new("RGB", (width, height), (238, 242, 249))
    draw = ImageDraw.Draw(sheet)
    title = f"{entry.get('slug', 'object')} · {entry.get('title', '')}"
    draw.text((gap, 8), title[:160], fill=(20, 30, 48))
    draw.text((gap, 26), f"{entry.get('archetype')} / {entry.get('rigging')} · candidate lab output (not production art)",
              fill=(74, 89, 112))

    for index, (key, label) in enumerate(PANEL_ORDER):
        x = gap + index * (panel_size + gap)
        y = header_h + gap
        source = panel_paths.get(key)
        if isinstance(source, (str, Path)) and Path(source).exists():
            with Image.open(source) as img:
                panel = _fit_panel(img, panel_size)
        elif isinstance(source, Image.Image):
            panel = _fit_panel(source, panel_size)
        else:
            panel = Image.new("RGB", (panel_size, panel_size), (250, 250, 250))
            ImageDraw.Draw(panel).text((12, panel_size // 2), f"{label} missing", fill=(180, 40, 40))
        sheet.paste(panel, (x, y))
        draw.rectangle([x, y, x + panel_size - 1, y + panel_size - 1], outline=(206, 215, 230), width=1)
        draw.text((x + 4, y + panel_size + 8), label, fill=(32, 44, 64))

    if metrics:
        vectorizers = metrics.get("vectorizers", {})
        parts = []
        for key, label in (("vtracer", "VTracer"), ("unlimited_svg_region", "Unlimited-SVG RegionTrace")):
            m = vectorizers.get(key, {})
            if m:
                value = f"{m.get('time_ms', '?')}ms"
                if m.get("ssim") is not None:
                    value += f" SSIM {m['ssim']}"
                parts.append(f"{label}: {value}")
        if parts:
            draw.text((gap, height - footer_h + 4), " | ".join(parts)[:200], fill=(74, 89, 112))

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(dest_path, format="PNG")
    return dest_path
