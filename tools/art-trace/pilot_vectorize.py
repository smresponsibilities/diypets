#!/usr/bin/env python3
"""Stage (c): style-lock quantization + vectorizer head-to-head comparison.

Compares:
  - VTracer (CPU, expected <100ms)
  - Unlimited-SVG RegionTrace (T4, via baidu/Unlimited-SVG on the style-locked region)

Each logs time, path count, token count, XML validity and SSIM. CPU dry-run uses a
deterministic palette mosaic vectorizer instead of loading either model.
"""
from __future__ import annotations

import io
import json
import math
import re
import tempfile
import time
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
from PIL import Image, ImageOps

STYLE_PALETTE = [
    "#1b1b1b", "#f5f1e8", "#e8613c", "#f2b134", "#5b8c5a", "#3a6ea5", "#7a4f2b", "#c9a227",
    "#d78b55", "#8d99ae", "#222222", "#ffffff", "#a23b3b", "#4b6b8a", "#e5989b", "#6c757d",
]
PATH_RE = re.compile(r"<(?:[A-Za-z0-9_-]+:)?(path|polygon|polyline|rect|circle|ellipse|line)\b", re.IGNORECASE)
TOKEN_RE = re.compile(r"<[^>]+>|[A-Za-z0-9_.-]+")


def style_lock(image: Image.Image) -> Image.Image:
    """Snap every pixel to the fixed 16-colour DIYPets pilot palette (no dithering)."""
    flat = []
    for hex_color in STYLE_PALETTE:
        hex_color = hex_color.lstrip("#")
        flat.extend(int(hex_color[i:i + 2], 16) for i in (0, 2, 4))
    palette_img = Image.new("P", (1, 1))
    palette_img.putpalette(flat)
    return image.convert("RGB").quantize(palette=palette_img, dither=Image.Dither.NONE).convert("RGB")


def svg_metrics(svg_text: str) -> dict:
    xml_valid = True
    error = None
    try:
        root = ElementTree.fromstring(svg_text)
        if not root.tag.lower().endswith("svg"):
            raise ValueError(f"root element is {root.tag}")
    except Exception as exc:
        xml_valid = False
        error = f"{type(exc).__name__}: {exc}"
    return {
        "xml_valid": xml_valid,
        "xml_error": error,
        "path_count": len(PATH_RE.findall(svg_text)),
        "token_count": len(TOKEN_RE.findall(svg_text)),
        "bytes": len(svg_text.encode("utf-8")),
    }


def _gray_array(image: Image.Image, size: int = 160) -> np.ndarray:
    return np.asarray(
        image.convert("L").resize((size, size), Image.Resampling.BILINEAR),
        dtype=np.float64,
    )


def ssim(reference: Image.Image, candidate: Image.Image, window: int = 7) -> float:
    """Local-window SSIM on grayscale 160x160 images (uniform window)."""
    a = _gray_array(reference)
    b = _gray_array(candidate)
    c1 = (0.01 * 255) ** 2
    c2 = (0.03 * 255) ** 2
    a_win = np.lib.stride_tricks.sliding_window_view(a, (window, window))
    b_win = np.lib.stride_tricks.sliding_window_view(b, (window, window))
    mu_a = a_win.mean(axis=(-2, -1))
    mu_b = b_win.mean(axis=(-2, -1))
    var_a = ((a_win - mu_a[..., None, None]) ** 2).mean(axis=(-2, -1))
    var_b = ((b_win - mu_b[..., None, None]) ** 2).mean(axis=(-2, -1))
    cov = ((a_win - mu_a[..., None, None]) * (b_win - mu_b[..., None, None])).mean(axis=(-2, -1))
    ssim_map = ((2 * mu_a * mu_b + c1) * (2 * cov + c2)) / (
        (mu_a ** 2 + mu_b ** 2 + c1) * (var_a + var_b + c2)
    )
    value = float(ssim_map.mean())
    return value if math.isfinite(value) else 0.0


def render_svg_png(svg_text: str, width: int, height: int) -> Image.Image | None:
    try:
        import cairosvg
        png = cairosvg.svg2png(
            bytestring=svg_text.encode("utf-8"),
            output_width=width,
            output_height=height,
            background_color="white",
        )
        return Image.open(io.BytesIO(png)).convert("RGB")
    except Exception:
        return None


def _fallback_mosaic(style_image: Image.Image) -> tuple[str, Image.Image]:
    """Deterministic CPU-only stand-in vectorizer used by DIYPETS_DRY_RUN=1."""
    w, h = style_image.size
    cols = 24
    rows = max(1, round(cols * h / w))
    small = style_image.resize((cols, rows), Image.Resampling.NEAREST)
    arr = np.asarray(small)
    cw, ch = w / cols, h / rows
    rects = []
    for y in range(rows):
        for x in range(cols):
            r, g, b = (int(v) for v in arr[y, x])
            rects.append(
                f'<rect x="{x * cw:.2f}" y="{y * ch:.2f}" width="{cw + 0.5:.2f}" '
                f'height="{ch + 0.5:.2f}" fill="#{r:02x}{g:02x}{b:02x}"/>'
            )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">'
        f'<g id="dry-run-mosaic">{"".join(rects)}</g></svg>'
    )
    rendered = small.resize((w, h), Image.Resampling.NEAREST).convert("RGB")
    return svg, rendered


def vtracer_vectorize(png_path: Path, svg_path: Path) -> None:
    import vtracer
    if hasattr(vtracer, "Config"):
        cfg = vtracer.Config(
            mode="spline",
            hierarchical="cutout",
            filter_speckle=6,
            max_colors=len(STYLE_PALETTE),
            palette=STYLE_PALETTE,
            path_precision=2,
        )
        cfg.convert_file(str(png_path), str(svg_path))
    else:  # older vtracer API
        vtracer.convert_image_to_svg_py(
            str(png_path), str(svg_path),
            colormode="color", hierarchical="stacked", mode="spline",
            filter_speckle=6, color_precision=6, layer_difference=16,
            corner_threshold=60, length_threshold=4.0, max_iterations=10,
            splice_threshold=45, path_precision=2,
        )


class UnlimitedRegionTracer:
    """Loads baidu/Unlimited-SVG once and applies it to the style-locked region."""

    def __init__(self, model_name: str = "baidu/Unlimited-SVG", image_size: int = 1024):
        self.model_name = model_name
        self.image_size = image_size
        self.model = None
        self.tokenizer = None
        self.load_ms = None

    def _ensure_loaded(self) -> None:
        if self.model is not None:
            return
        started = time.perf_counter()
        import torch
        from huggingface_hub import snapshot_download
        from safetensors import safe_open
        from safetensors.torch import load_file
        from transformers import AutoModel, AutoTokenizer
        from unlimited_svg_batch import load_model
        self.torch = torch
        self.model, self.tokenizer = load_model(
            self.model_name, torch, snapshot_download, AutoModel, AutoTokenizer, safe_open, load_file
        )
        self.load_ms = round((time.perf_counter() - started) * 1000.0, 2)

    def trace(self, png_path: Path, svg_path: Path) -> dict:
        self._ensure_loaded()
        from PIL import Image
        from unlimited_svg_batch import flatten_alpha
        started = time.perf_counter()
        with tempfile.TemporaryDirectory() as tmp:
            prepared = Path(tmp) / "region.png"
            with Image.open(png_path) as image:
                ImageOps.pad(
                    flatten_alpha(ImageOps.exif_transpose(image), Image),
                    (self.image_size, self.image_size),
                    method=Image.Resampling.BICUBIC,
                    color=(127, 127, 127),
                ).save(prepared)
            with self.torch.inference_mode():
                raw = self.model.infer(
                    self.tokenizer,
                    prompt="<image> SVG:",
                    image_file=str(prepared),
                    output_path=tmp,
                    base_size=self.image_size,
                    image_size=self.image_size,
                    crop_mode=False,
                    eval_mode=True,
                )
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        match = re.search(r"<svg\b.*?</svg>", raw or "", re.DOTALL)
        if match is None:
            raise ValueError("Unlimited-SVG returned no complete <svg> element")
        svg_text = match.group(0)
        ElementTree.fromstring(svg_text)
        svg_path.write_text(svg_text, encoding="utf-8")
        llm_tokens = None
        try:
            encoded = self.tokenizer.encode(raw, add_special_tokens=False)
            llm_tokens = len(encoded)
        except Exception:
            llm_tokens = None
        return {"elapsed_ms": elapsed_ms, "raw_tokens": llm_tokens, "load_ms": self.load_ms}


def vectorize_compare(
    style_image: Image.Image,
    style_png: Path,
    out_dir: Path,
    entry: dict,
    dry_run: bool = False,
    region_tracer: UnlimitedRegionTracer | None = None,
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    width, height = style_image.size
    metrics = {"stylePalette": STYLE_PALETTE, "vectorizers": {}}

    for name in ("vtracer", "unlimited_svg_region"):
        svg_path = out_dir / f"{name}.svg"
        render_path = out_dir / f"{name}-render.png"
        started = time.perf_counter()
        extra: dict = {}
        rendered = None
        backend = "dry_run_mosaic" if dry_run else name
        if dry_run:
            svg_text, rendered = _fallback_mosaic(style_image)
            svg_path.write_text(svg_text, encoding="utf-8")
            rendered.save(render_path)
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        elif name == "vtracer":
            try:
                vtracer_vectorize(style_png, svg_path)
                elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
                svg_text = svg_path.read_text(encoding="utf-8")
                rendered = render_svg_png(svg_text, width, height)
                if rendered is not None:
                    rendered.save(render_path)
            except Exception as exc:  # pragma: no cover - dependency/runtime dependent
                backend = "vtracer_fallback"
                extra = {"fallback_reason": f"{type(exc).__name__}: {exc}"}
                svg_text, rendered = _fallback_mosaic(style_image)
                svg_path.write_text(svg_text, encoding="utf-8")
                rendered.save(render_path)
                elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        else:
            try:
                if region_tracer is None:
                    region_tracer = UnlimitedRegionTracer()
                extra = region_tracer.trace(style_png, svg_path)
                elapsed_ms = extra.pop("elapsed_ms")
                svg_text = svg_path.read_text(encoding="utf-8")
                rendered = render_svg_png(svg_text, width, height)
                if rendered is not None:
                    rendered.save(render_path)
            except Exception as exc:  # pragma: no cover - GPU/model dependent
                backend = "unlimited_fallback"
                extra = {"fallback_reason": f"{type(exc).__name__}: {exc}"}
                svg_text, rendered = _fallback_mosaic(style_image)
                svg_path.write_text(svg_text, encoding="utf-8")
                rendered.save(render_path)
                elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)

        stats = svg_metrics(svg_text)
        ssim_value = None
        if rendered is not None:
            ssim_value = round(ssim(style_image, rendered), 4)
        entry_metrics = {
            **stats,
            "backend": backend,
            "time_ms": elapsed_ms,
            "ssim": ssim_value,
            "svg": svg_path.name,
            "render": render_path.name if render_path.exists() else None,
            "dry_run_fixture": dry_run,
            **extra,
        }
        if name == "vtracer":
            entry_metrics["under_100ms"] = elapsed_ms < 100.0
        if name == "unlimited_svg_region":
            entry_metrics["blocked_by"] = None if stats["xml_valid"] else stats.get("xml_error")
        metrics["vectorizers"][name] = entry_metrics

    (out_dir / "vector-compare.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    return metrics
