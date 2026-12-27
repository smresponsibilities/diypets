#!/usr/bin/env python3
"""Stage (b): LaMa occlusion inpainting on the parent mask + 5px pivot collar.

The largest part is treated as the parent. Other parts are erased from the parent image
with LaMa (or a deterministic blur fallback in CPU dry-run), and a 5px pivot collar is
computed at the parent/child overlap centroid.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from pilot_segment import mask_to_pil, pil_to_mask

_LAMA = None


def dilate_mask(mask: np.ndarray, radius: int) -> np.ndarray:
    if radius <= 0:
        return mask.copy()
    return pil_to_mask(mask_to_pil(mask).filter(ImageFilter.MaxFilter(radius * 2 + 1)))


def _centroid(mask: np.ndarray) -> tuple[float, float] | None:
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    return float(xs.mean()), float(ys.mean())


def overlap_centroid(parent_mask: np.ndarray, child_mask: np.ndarray, radius: int = 5) -> dict:
    """Attachment pivot at the overlap of the dilated parent mask and the child mask."""
    overlap = dilate_mask(parent_mask, radius) & child_mask
    area = int(overlap.sum())
    if area > 0:
        ys, xs = np.nonzero(overlap)
        return {"x": float(xs.mean()), "y": float(ys.mean()), "overlap_px": area, "source": "overlap_centroid"}
    pc = _centroid(parent_mask)
    cc = _centroid(child_mask)
    if pc and cc:
        pc_ys, pc_xs = np.nonzero(parent_mask)
        cc_ys, cc_xs = np.nonzero(child_mask)
        # Closest pair on a small boundary sample if boxes do not overlap.
        p_pts = np.column_stack([pc_xs[::max(1, len(pc_xs) // 200)], pc_ys[::max(1, len(pc_ys) // 200)]])
        c_pts = np.column_stack([cc_xs[::max(1, len(cc_xs) // 200)], cc_ys[::max(1, len(cc_ys) // 200)]])
        if len(p_pts) and len(c_pts):
            dists = ((p_pts[:, None, :] - c_pts[None, :, :]) ** 2).sum(axis=2)
            i, j = np.unravel_index(int(np.argmin(dists)), dists.shape)
            mid = (p_pts[i] + c_pts[j]) / 2.0
            return {"x": float(mid[0]), "y": float(mid[1]), "overlap_px": 0, "source": "nearest_boundary_midpoint"}
        return {"x": (pc[0] + cc[0]) / 2.0, "y": (pc[1] + cc[1]) / 2.0, "overlap_px": 0, "source": "centroid_midpoint"}
    point = pc or cc or (parent_mask.shape[1] / 2.0, parent_mask.shape[0] / 2.0)
    return {"x": point[0], "y": point[1], "overlap_px": 0, "source": "mask_centroid"}


def collar_mask(shape: tuple[int, int], pivot: dict, thickness: int = 5, inner_radius: int = 4) -> np.ndarray:
    h, w = shape
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot(xx - pivot["x"], yy - pivot["y"])
    return (r >= inner_radius) & (r <= inner_radius + thickness)


def _blur_inpaint(image: Image.Image, mask: np.ndarray) -> Image.Image:
    radius = max(8, min(image.size) // 32)
    blurred = image.filter(ImageFilter.GaussianBlur(radius))
    a = np.asarray(image, dtype=np.float32).copy()
    b = np.asarray(blurred, dtype=np.float32)
    a[mask] = b[mask]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), mode="RGB")


def inpaint_with_lama(image: Image.Image, mask: np.ndarray) -> tuple[Image.Image, str]:
    global _LAMA
    from simple_lama_inpainting import SimpleLama  # optional heavy dependency
    if _LAMA is None:
        _LAMA = SimpleLama()
    result = _LAMA(image, mask_to_pil(mask))
    return result.convert("RGB"), "lama"


def inpaint_parent(image: Image.Image, seg: dict, entry: dict, dry_run: bool = False) -> dict:
    started = time.perf_counter()
    warnings: list[str] = []
    parts = entry["parts"]
    masks = seg["parts"]
    parent_part = max(parts, key=lambda p: int(masks[p].sum()))
    parent_mask = masks[parent_part].copy()
    children = [p for p in parts if p != parent_part]
    child_union = np.zeros_like(parent_mask)
    for part in children:
        child_union |= masks[part]
    occlusion = dilate_mask(child_union, 2) | (seg["foreground"] & ~parent_mask)
    occlusion &= dilate_mask(seg["foreground"], 1)
    pivot = None
    best_area = -1
    for part in children:
        cand = overlap_centroid(parent_mask, masks[part], radius=5)
        if cand["overlap_px"] > best_area:
            best_area = cand["overlap_px"]
            pivot = {**cand, "child_part": part}
    if pivot is None:
        c = _centroid(parent_mask) or (image.size[0] / 2.0, image.size[1] / 2.0)
        pivot = {"x": c[0], "y": c[1], "overlap_px": 0, "source": "parent_centroid", "child_part": None}
    collar = collar_mask(parent_mask.shape, pivot, thickness=5, inner_radius=4)

    backend = "blur_fallback" if dry_run else "lama"
    if dry_run:
        inpainted = _blur_inpaint(image, occlusion)
    else:
        try:
            inpainted, backend = inpaint_with_lama(image, occlusion)
        except Exception as exc:  # pragma: no cover - GPU/model dependent
            warnings.append(f"LaMa unavailable ({type(exc).__name__}: {exc}); using blur fallback")
            backend = "blur_fallback"
            inpainted = _blur_inpaint(image, occlusion)
    return {
        "image": inpainted,
        "parent_part": parent_part,
        "parent_mask": parent_mask,
        "occlusion_mask": occlusion,
        "pivot": pivot,
        "collar_mask": collar,
        "collar_px": 5,
        "backend": backend,
        "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 2),
        "warnings": warnings,
    }


def write_inpaint(result: dict, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    parent_path = out_dir / "inpainted_parent.png"
    result["image"].save(parent_path)
    mask_dir = out_dir / "masks"
    mask_dir.mkdir(exist_ok=True)
    mask_to_pil(result["parent_mask"]).save(mask_dir / "parent.png")
    mask_to_pil(result["occlusion_mask"]).save(mask_dir / "occlusion.png")
    mask_to_pil(result["collar_mask"]).save(out_dir / "pivot_collar.png")

    # Collar overlay PNG for quick review.
    overlay = result["image"].convert("RGBA")
    collar_rgba = Image.new("RGBA", overlay.size, (0, 0, 0, 0))
    arr = np.zeros((overlay.size[1], overlay.size[0], 4), dtype=np.uint8)
    arr[result["collar_mask"]] = (232, 40, 120, 220)
    collar_rgba = Image.fromarray(arr, mode="RGBA")
    Image.alpha_composite(overlay, collar_rgba).convert("RGB").save(out_dir / "pivot_collar_overlay.png")

    meta = {
        "backend": result["backend"],
        "elapsed_ms": result["elapsed_ms"],
        "warnings": result["warnings"],
        "parent_part": result["parent_part"],
        "pivot": result["pivot"],
        "collar_px": result["collar_px"],
        "inpainted_parent_png": str(parent_path),
        "pivot_collar_png": str(out_dir / "pivot_collar.png"),
        "pivot_collar_overlay_png": str(out_dir / "pivot_collar_overlay.png"),
    }
    (out_dir / "inpaint.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return meta
