#!/usr/bin/env python3
"""Stage (a): foreground and per-archetype part masks -> <g id="part_*"> SVG.

Real T4 path:
  - SAM 3 (Ultralytics SAM3SemanticPredictor) when DIYPETS_SAM3_WEIGHTS / sam3.pt is available.
  - Grounded-SAM 2 otherwise: Grounding DINO (transformers) boxes + SAM 2.1 (ultralytics) masks.
CPU dry-run path:
  - deterministic geometric masks over a center-ellipse foreground, no ML dependencies.
"""
from __future__ import annotations

import colorsys
import json
import math
import os
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps

MAX_WORKING_SIDE = 1024


def load_rgb(path: str | Path, max_side: int = MAX_WORKING_SIDE) -> Image.Image:
    with Image.open(path) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        return img.copy()


def mask_to_pil(mask: np.ndarray) -> Image.Image:
    return Image.fromarray((mask.astype(np.uint8) * 255), mode="L")


def pil_to_mask(mask: Image.Image) -> np.ndarray:
    return np.asarray(mask.convert("L")) > 127


def _center_ellipse_mask(h: int, w: int) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w]
    cx, cy = w / 2.0, h / 2.0
    rx, ry = w * 0.40, h * 0.42
    return ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1.0


def _part_seeds(entry: dict, w: int, h: int) -> list[tuple[float, float]]:
    parts = entry["parts"]
    archetype = entry.get("archetype", "rigid")
    seeds: list[tuple[float, float]] = []
    wheel_slots = [(0.24, 0.76), (0.76, 0.76), (0.16, 0.72), (0.84, 0.72), (0.5, 0.8)]
    wheel_i = 0
    for part in parts:
        name = part.lower()
        if "wheel" in name:
            seeds.append(wheel_slots[wheel_i % len(wheel_slots)])
            wheel_i += 1
            continue
        if name in ("frame", "body", "cart_body", "torso"):
            seeds.append((0.5, 0.46))
        elif name in ("head",):
            seeds.append((0.22, 0.34) if archetype == "animal" else (0.5, 0.24))
        elif name in ("bill", "trunk"):
            seeds.append((0.12, 0.38) if name == "bill" else (0.15, 0.58))
        elif name in ("saddle", "roof"):
            seeds.append((0.5, 0.24))
        elif name == "cap":
            seeds.append((0.5, 0.15))
        elif name == "hub":
            seeds.append((0.5, 0.42))
        elif name in ("handlebar", "exhaust", "shaft", "tail", "handle"):
            seeds.append((0.80, 0.42) if name == "handle" else (
                (0.80, 0.30) if name in ("handlebar", "exhaust") else (0.86, 0.50)
            ))
        elif name == "leg":
            seeds.append((0.55, 0.82))
        elif name.startswith("blade_"):
            idx = int(name.split("_")[-1]) - 1
            angle = -math.pi / 2 + idx * math.pi / 2
            seeds.append((0.5 + math.cos(angle) * 0.34, 0.42 + math.sin(angle) * 0.34))
        elif name in ("leg_front", "front_legs"):
            seeds.append((0.34, 0.78))
        elif name in ("leg_rear", "rear_legs"):
            seeds.append((0.66, 0.78))
        elif name in ("legs",):
            seeds.append((0.5, 0.82))
        elif name in ("wing",):
            seeds.append((0.64, 0.50))
        elif name in ("ear",):
            seeds.append((0.34, 0.24))
        elif name in ("face",):
            seeds.append((0.42, 0.28))
        elif name in ("horn",):
            seeds.append((0.16, 0.32))
        elif name in ("base",):
            seeds.append((0.5, 0.76))
        elif name in ("tower",):
            seeds.append((0.5, 0.62))
        elif name in ("seat",):
            seeds.append((0.5, 0.56))
        elif name in ("back",):
            seeds.append((0.5, 0.24))
        elif name in ("cab",):
            seeds.append((0.5, 0.28))
        else:
            i = len(seeds)
            angle = 2 * math.pi * i / max(1, len(parts))
            seeds.append((0.5 + math.cos(angle) * 0.28, 0.5 + math.sin(angle) * 0.28))
    return [(sx * w, sy * h) for sx, sy in seeds]


def _partition_by_seeds(foreground: np.ndarray, seeds: list[tuple[float, float]]) -> dict[str, np.ndarray]:
    ys, xs = np.nonzero(foreground)
    if len(xs) == 0:
        return {}
    seed_arr = np.asarray(seeds, dtype=np.float64)
    # Voronoi assignment in chunks to keep memory bounded on large photos.
    assignments = np.empty(len(xs), dtype=np.int32)
    chunk = 200_000
    for start in range(0, len(xs), chunk):
        px = xs[start:start + chunk, None].astype(np.float64)
        py = ys[start:start + chunk, None].astype(np.float64)
        d2 = (px - seed_arr[None, :, 0]) ** 2 + (py - seed_arr[None, :, 1]) ** 2
        assignments[start:start + chunk] = np.argmin(d2, axis=1)
    return assignments, ys, xs


def dry_run_masks(image: Image.Image, entry: dict) -> dict:
    w, h = image.size
    foreground = _center_ellipse_mask(h, w)
    seeds = _part_seeds(entry, w, h)
    assignments, ys, xs = _partition_by_seeds(foreground, seeds)
    masks = {part: np.zeros((h, w), dtype=bool) for part in entry["parts"]}
    for idx, part in enumerate(entry["parts"]):
        sel = assignments == idx
        masks[part][ys[sel], xs[sel]] = True
    # Every part must have at least one pixel so downstream layers are well-defined.
    largest = max(masks, key=lambda k: int(masks[k].sum()))
    for part in entry["parts"]:
        if not masks[part].any():
            seeds_i = entry["parts"].index(part)
            sx, sy = int(round(seeds[seeds_i][0])), int(round(seeds[seeds_i][1]))
            sx = min(max(sx, 1), w - 2)
            sy = min(max(sy, 1), h - 2)
            masks[part][sy, sx] = True
            masks[largest][sy, sx] = False
    return {"foreground": foreground, "parts": masks, "backend": "dry_run_geometry", "warnings": []}


def mask_outline(mask: np.ndarray, points_count: int = 32) -> list[tuple[float, float]]:
    """Radial boundary polygon: enough for a readable <g id="part_*"> vector silhouette."""
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return []
    if len(xs) < 3:
        cx, cy = float(xs.mean()), float(ys.mean())
        r = 4.0
        return [(cx - r, cy - r), (cx + r, cy - r), (cx + r, cy + r), (cx - r, cy + r)]
    h, w = mask.shape
    boundary = np.zeros_like(mask)
    boundary[1:-1, 1:-1] = (
        mask[1:-1, 1:-1]
        & ~(mask[:-2, 1:-1] & mask[2:, 1:-1] & mask[1:-1, :-2] & mask[1:-1, 2:])
    )
    by, bx = np.nonzero(boundary)
    if len(bx) < 3:
        by, bx = ys, xs
    cx, cy = float(xs.mean()), float(ys.mean())
    angles = np.arctan2(by - cy, bx - cx)
    radii = np.hypot(bx - cx, by - cy)
    bins = np.floor((angles + math.pi) / (2 * math.pi) * points_count).astype(int) % points_count
    points: list[tuple[float, float]] = []
    for b in range(points_count):
        sel = bins == b
        if not sel.any():
            continue
        order = np.argmax(radii[sel])
        idx = np.nonzero(sel)[0][order]
        points.append((float(bx[idx]), float(by[idx])))
    if len(points) < 3:
        x0, x1, y0, y1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
        points = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return points


def _hex_color(rgb: tuple[int, int, int]) -> str:
    return "#%02x%02x%02x" % tuple(int(max(0, min(255, v))) for v in rgb)


def mean_rgb(image: Image.Image, mask: np.ndarray) -> tuple[int, int, int]:
    if not mask.any():
        return (128, 128, 128)
    arr = np.asarray(image, dtype=np.float32)
    mean = arr[mask].mean(axis=0)
    return tuple(int(round(v)) for v in mean)


def part_display_color(part: str, index: int) -> str:
    hue = (index * 0.137 + 0.08) % 1.0
    r, g, b = colorsys.hsv_to_rgb(hue, 0.55, 0.95)
    return _hex_color((r * 255, g * 255, b * 255))


def render_segmented_svg(image: Image.Image, seg: dict, entry: dict) -> str:
    w, h = image.size
    parts = entry["parts"]
    masks = seg["parts"]
    fg_path = mask_outline(seg["foreground"], 40)
    fg_d = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f} {y:.1f}" for i, (x, y) in enumerate(fg_path)) + " Z" if fg_path else ""
    groups = []
    for i, part in enumerate(parts):
        outline = mask_outline(masks[part], 28)
        if not outline:
            continue
        d = " ".join(f"{'M' if j == 0 else 'L'}{x:.1f} {y:.1f}" for j, (x, y) in enumerate(outline)) + " Z"
        fill = _hex_color(mean_rgb(image, masks[part]))
        groups.append(
            f'<g id="part_{part}" data-part="{part}">'
            f'<path d="{d}" fill="{fill}" stroke="{part_display_color(part, i)}" stroke-width="2"/>'
            f'<circle cx="{np.nonzero(masks[part])[1].mean():.1f}" cy="{np.nonzero(masks[part])[0].mean():.1f}" r="2" fill="#ffffff"/>'
            f'</g>'
        )
    backdrop = f'<path id="foreground" d="{fg_d}" fill="#eef2f7" stroke="#34405a" stroke-width="2"/>' if fg_d else ""
    title = entry.get("title", entry.get("slug", "object")).replace("&", "&amp;").replace("<", "&lt;")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">'
        f'<title>{title} segmented parts</title>{backdrop}<g id="parts">{"".join(groups)}</g></svg>'
    )


def save_segmented_png(image: Image.Image, seg: dict, entry: dict, dest: Path) -> None:
    w, h = image.size
    fg = seg["foreground"]
    canvas = Image.new("RGB", (w, h), (244, 247, 252))
    masked = np.asarray(image).copy()
    masked[~fg] = (244, 247, 252)
    canvas = Image.fromarray(masked, mode="RGB")
    draw = ImageDraw.Draw(canvas)
    for i, part in enumerate(entry["parts"]):
        outline = mask_outline(seg["parts"][part], 28)
        if len(outline) >= 3:
            draw.line(outline + [outline[0]], fill=part_display_color(part, i), width=3)
    canvas.save(dest)


def _best_grounding_box(detections: list[dict], label: str, w: int, h: int):
    candidates = []
    for det in detections:
        det_label = str(det.get("label", "")).strip().lower()
        if det_label != label.strip().lower():
            continue
        box = det.get("box") or {}
        score = float(det.get("score", 0.0))
        x1 = float(box.get("xmin", 0.0) if "xmin" in box else box.get("x1", 0.0))
        y1 = float(box.get("ymin", 0.0) if "ymin" in box else box.get("y1", 0.0))
        x2 = float(box.get("xmax", 0.0) if "xmax" in box else box.get("x2", 0.0))
        y2 = float(box.get("ymax", 0.0) if "ymax" in box else box.get("y2", 0.0))
        x1, x2 = sorted((max(0.0, min(w - 1.0, x1)), max(0.0, min(w - 1.0, x2))))
        y1, y2 = sorted((max(0.0, min(h - 1.0, y1)), max(0.0, min(h - 1.0, y2))))
        if x2 - x1 < 2 or y2 - y1 < 2:
            continue
        candidates.append((score, [x1, y1, x2, y2]))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def _ultralytics_mask_to_np(result, h: int, w: int) -> np.ndarray:
    if result is None or getattr(result, "masks", None) is None or result.masks.data is None:
        return np.zeros((h, w), dtype=bool)
    data = result.masks.data
    if hasattr(data, "detach"):
        data = data.detach().cpu().numpy()
    data = np.asarray(data)
    if data.ndim == 3:
        # pick the largest predicted mask
        areas = data.reshape(data.shape[0], -1).sum(axis=1)
        data = data[int(np.argmax(areas))]
    if data.ndim != 2:
        return np.zeros((h, w), dtype=bool)
    mask = data > 0.5
    if mask.shape != (h, w):
        mask = pil_to_mask(mask_to_pil(mask).resize((w, h), Image.Resampling.NEAREST))
    return mask


def _fill_missing_parts(foreground: np.ndarray, masks: dict[str, np.ndarray], entry: dict,
                        image_size: tuple[int, int]) -> None:
    w, h = image_size
    if not foreground.any():
        foreground[:] = _center_ellipse_mask(h, w)
    # Keep every part inside the foreground.
    for part in entry["parts"]:
        masks[part] = masks.get(part, np.zeros((h, w), dtype=bool)) & foreground
    if not any(masks[p].any() for p in entry["parts"]):
        fallback = dry_run_masks(Image.new("RGB", (w, h)), entry)["parts"]
        for part in entry["parts"]:
            masks[part] = fallback[part]
        return
    largest = max(entry["parts"], key=lambda p: int(masks[p].sum()))
    for part in entry["parts"]:
        if masks[part].any():
            continue
        ys, xs = np.nonzero(masks[largest])
        if len(xs) == 0:
            masks[part][h // 2, w // 2] = True
            continue
        idx = len(xs) // 2
        masks[part][ys[idx], xs[idx]] = True
        masks[largest][ys[idx], xs[idx]] = False


def segment_with_sam3(image: Image.Image, entry: dict, weights: str) -> dict:
    from ultralytics.models.sam import SAM3SemanticPredictor

    overrides = {"conf": 0.25, "task": "segment", "mode": "predict", "model": weights, "verbose": False}
    predictor = SAM3SemanticPredictor(overrides=overrides)
    predictor.set_image(str(entry.get("_image_path", "")))
    h, w = image.size[1], image.size[0]

    def query(prompt: str) -> np.ndarray:
        results = predictor(text=[prompt])
        if results is None:
            return np.zeros((h, w), dtype=bool)
        if isinstance(results, (list, tuple)):
            for res in results:
                mask = _ultralytics_mask_to_np(res, h, w)
                if mask.any():
                    return mask
            return np.zeros((h, w), dtype=bool)
        return _ultralytics_mask_to_np(results, h, w)

    foreground = query(entry["prompts"]["foreground"])
    masks = {part: query(prompt) & foreground
             for part, prompt in zip(entry["parts"], entry["prompts"]["parts"])}
    return {"foreground": foreground, "parts": masks, "backend": "sam3_semantic", "warnings": []}


_DETECTOR_CACHE = None
_SAM2_CACHE = None


def _get_grounding_detector():
    global _DETECTOR_CACHE
    if _DETECTOR_CACHE is None:
        import torch
        from transformers import pipeline
        device = 0 if torch.cuda.is_available() else -1
        _DETECTOR_CACHE = pipeline(
            "zero-shot-object-detection",
            model="IDEA-Research/grounding-dino-tiny",
            device=device,
        )
    return _DETECTOR_CACHE


def _get_sam2():
    global _SAM2_CACHE
    if _SAM2_CACHE is None:
        from ultralytics import SAM
        _SAM2_CACHE = SAM("sam2.1_t.pt")
    return _SAM2_CACHE


def _sam2_box_mask(image: Image.Image, box: list[float]) -> np.ndarray:
    w, h = image.size
    model = _get_sam2()
    results = model.predict(source=np.asarray(image), bboxes=[box], verbose=False)
    if not results:
        return np.zeros((h, w), dtype=bool)
    return _ultralytics_mask_to_np(results[0], h, w)


def segment_with_grounded_sam2(image: Image.Image, entry: dict) -> dict:
    detector = _get_grounding_detector()
    w, h = image.size
    labels = [entry["prompts"]["foreground"]] + list(entry["prompts"]["parts"])
    try:
        detections = detector(image, candidate_labels=labels, threshold=0.15)
    except TypeError:
        detections = detector(image, candidate_labels=labels)
    fg_box = _best_grounding_box(detections, labels[0], w, h)
    if fg_box is None:
        fg_box = [w * 0.1, h * 0.1, w * 0.9, h * 0.9]
    foreground = _sam2_box_mask(image, fg_box)
    masks = {}
    for part, prompt in zip(entry["parts"], entry["prompts"]["parts"]):
        box = _best_grounding_box(detections, prompt, w, h)
        masks[part] = _sam2_box_mask(image, box) & foreground if box else np.zeros((h, w), dtype=bool)
    return {"foreground": foreground, "parts": masks, "backend": "grounded_sam2_dino_plus_sam2.1", "warnings": []}


def segment(image: Image.Image, entry: dict, image_path: Path, dry_run: bool = False) -> dict:
    started = time.perf_counter()
    warnings: list[str] = []
    if dry_run:
        result = dry_run_masks(image, entry)
    else:
        weights = os.environ.get("DIYPETS_SAM3_WEIGHTS") or (
            "sam3.pt" if Path("sam3.pt").exists() else ""
        )
        result = None
        if weights:
            try:
                result = segment_with_sam3(image, {**entry, "_image_path": str(image_path)}, weights)
            except Exception as exc:  # pragma: no cover - GPU/model dependent
                warnings.append(f"SAM 3 unavailable ({type(exc).__name__}: {exc}); trying Grounded-SAM 2")
        if result is None:
            try:
                result = segment_with_grounded_sam2(image, entry)
            except Exception as exc:  # pragma: no cover - GPU/model dependent
                warnings.append(f"Grounded-SAM 2 unavailable ({type(exc).__name__}: {exc}); using geometry fallback")
                result = dry_run_masks(image, entry)
                result["backend"] = "geometry_fallback"
    _fill_missing_parts(result["foreground"], result["parts"], entry, image.size)
    result["warnings"] = warnings + result.get("warnings", [])
    result["elapsed_ms"] = round((time.perf_counter() - started) * 1000.0, 2)
    return result


def write_segmentation(image: Image.Image, seg: dict, entry: dict, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    svg = render_segmented_svg(image, seg, entry)
    svg_path = out_dir / "segmented.svg"
    svg_path.write_text(svg, encoding="utf-8")
    png_path = out_dir / "segmented.png"
    save_segmented_png(image, seg, entry, png_path)
    mask_dir = out_dir / "masks"
    mask_dir.mkdir(exist_ok=True)
    for part, mask in seg["parts"].items():
        mask_to_pil(mask).save(mask_dir / f"part_{part}.png")
    mask_to_pil(seg["foreground"]).save(mask_dir / "foreground.png")
    meta = {
        "backend": seg["backend"],
        "elapsed_ms": seg["elapsed_ms"],
        "warnings": seg["warnings"],
        "parts": {
            part: {
                "area": int(seg["parts"][part].sum()),
                "bbox": _bbox(seg["parts"][part]),
            }
            for part in entry["parts"]
        },
    }
    (out_dir / "segmentation.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return {"svg": str(svg_path), "png": str(png_path), "meta": "segmentation.json"}


def _bbox(mask: np.ndarray) -> list[int]:
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return [0, 0, 0, 0]
    return [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
