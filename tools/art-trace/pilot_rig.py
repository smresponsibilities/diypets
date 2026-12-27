#!/usr/bin/env python3
"""Stage (d): zero-shot auto-rigging + rig overlay.

Rig rules:
  - wheeled: minEnclosingCircle axles on wheel part masks
  - quadruped/bird: SuperAnimal keypoints when DeepLabCut is available; otherwise
    deterministic mask-centroid keypoints (recorded as mask_geometry_fallback)
  - breakable/hinged/solid: overlap centroid pivots (5px collar)
"""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from pilot_inpaint import overlap_centroid
from pilot_segment import mask_outline

KEYPOINT_COLORS = ["#ff3b30", "#ff9500", "#ffcc00", "#34c759", "#00c7be", "#30b0c7", "#5856d6", "#af52de"]


def _is_in_circle(circle, point, eps=1e-7) -> bool:
    cx, cy, r = circle
    return (point[0] - cx) ** 2 + (point[1] - cy) ** 2 <= r * r + eps


def _circle_two(a, b):
    cx, cy = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
    return cx, cy, math.hypot(a[0] - b[0], a[1] - b[1]) / 2.0


def _circle_three(a, b, c):
    ax, ay = a
    bx, by = b
    cx, cy = c
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        pairs = [(_circle_two(a, b), c), (_circle_two(a, c), b), (_circle_two(b, c), a)]
        return max(pairs, key=lambda item: item[0][2])[0]
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    return ux, uy, math.hypot(ax - ux, ay - uy)


def min_enclosing_circle(points: list[tuple[float, float]]) -> dict:
    """Smallest circle enclosing all points (Welzl-style incremental algorithm)."""
    pts = [(float(x), float(y)) for x, y in points]
    if not pts:
        return {"cx": 0.0, "cy": 0.0, "r": 0.0, "points": 0}
    rng = random.Random(20261227)
    rng.shuffle(pts)
    circle = (pts[0][0], pts[0][1], 0.0)
    for i, p in enumerate(pts):
        if _is_in_circle(circle, p):
            continue
        circle = (p[0], p[1], 0.0)
        for j in range(i):
            q = pts[j]
            if _is_in_circle(circle, q):
                continue
            circle = _circle_two(p, q)
            for k in range(j):
                r = pts[k]
                if not _is_in_circle(circle, r):
                    circle = _circle_three(p, q, r)
    return {"cx": round(circle[0], 2), "cy": round(circle[1], 2), "r": round(circle[2], 2), "points": len(pts)}


def _mask_points_for_circle(mask: np.ndarray) -> list[tuple[float, float]]:
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return []
    if len(xs) <= 300:
        idx = np.arange(len(xs))
    else:
        idx = np.linspace(0, len(xs) - 1, 300).astype(int)
    return [(float(xs[i]), float(ys[i])) for i in idx]


def fallback_keypoints(entry: dict, masks: dict[str, np.ndarray]) -> list[dict]:
    keypoints = []
    for part in entry["parts"]:
        ys, xs = np.nonzero(masks[part])
        if len(xs) == 0:
            continue
        keypoints.append({
            "name": part,
            "x": round(float(xs.mean()), 2),
            "y": round(float(ys.mean()), 2),
            "score": 1.0,
        })
    return keypoints


def superanimal_precompute(entries: list[dict], image_paths: dict[str, Path], out_dir: Path,
                           device: str | None = None) -> tuple[dict, list[str]]:
    """Run SuperAnimal once per animal family (quadruped / bird). Returns slug -> keypoints."""
    warnings: list[str] = []
    results: dict[str, dict] = {}
    groups: dict[str, list[dict]] = {}
    for entry in entries:
        if entry.get("archetype") != "animal":
            continue
        family = "superanimal_bird" if entry.get("rigging") == "bird" else "superanimal_quadruped"
        groups.setdefault(family, []).append(entry)
    if not groups:
        return results, warnings
    try:
        from deeplabcut.pose_estimation_pytorch.apis import superanimal_analyze_images
    except Exception as exc:
        warnings.append(f"SuperAnimal unavailable ({type(exc).__name__}: {exc}); using mask-centroid keypoints")
        return results, warnings
    if device is None:
        try:
            import torch
            device = "cuda" if torch.cuda.is_available() else "cpu"
        except Exception:
            device = "cpu"
    for family, group in groups.items():
        paths = [str(image_paths[e["slug"]]) for e in group]
        family_out = out_dir / "superanimal" / family
        family_out.mkdir(parents=True, exist_ok=True)
        try:
            predictions = superanimal_analyze_images(
                superanimal_name=family,
                model_name="resnet_50",
                detector_name="fasterrcnn_mobilenet_v3_large_fpn",
                images=paths,
                max_individuals=1,
                out_folder=str(family_out),
                progress_bar=False,
                device=device,
                pose_threshold=0.1,
                bbox_threshold=0.4,
                plot_skeleton=False,
            )
        except Exception as exc:  # pragma: no cover - GPU/model dependent
            warnings.append(f"SuperAnimal {family} inference failed ({type(exc).__name__}: {exc})")
            continue
        by_stem = {Path(p).stem: e["slug"] for p, e in zip(paths, group)}
        for image_key, pred in (predictions or {}).items():
            slug = by_stem.get(Path(str(image_key)).stem)
            if slug is None:
                continue
            raw = pred.get("bodyparts") if isinstance(pred, dict) else None
            if raw is None:
                continue
            arr = np.asarray(raw, dtype=np.float64)
            if arr.ndim == 3:
                arr = arr[0]
            if arr.ndim != 2 or arr.shape[1] < 3:
                continue
            keypoints = []
            for idx, row in enumerate(arr):
                x, y, score = float(row[0]), float(row[1]), float(row[2])
                if score <= 0.05 or not (math.isfinite(x) and math.isfinite(y) and math.isfinite(score)):
                    continue
                keypoints.append({"name": f"bodypart_{idx}", "index": idx, "x": round(x, 2), "y": round(y, 2),
                                  "score": round(score, 4)})
            if keypoints:
                results[slug] = {"backend": family, "keypoints": keypoints}
    return results, warnings


def compute_rig(entry: dict, masks: dict[str, np.ndarray], inpaint_result: dict,
                superanimal: dict | None = None) -> dict:
    rigging = entry.get("rigging", "solid")
    pivot = dict(inpaint_result["pivot"])
    rig = {
        "rigging": rigging,
        "archetype": entry.get("archetype"),
        "pivot": pivot,
        "collar_px": 5,
        "axles": [],
        "keypoints": [],
        "joints": [],
        "backend": "overlap_centroid",
        "warnings": [],
    }
    if rigging == "wheeled":
        wheels = [p for p in entry["parts"] if "wheel" in p.lower()]
        for part in wheels:
            pts = _mask_points_for_circle(masks[part])
            if not pts:
                continue
            circle = min_enclosing_circle(pts)
            rig["axles"].append({"part": part, **circle})
        rig["backend"] = "minEnclosingCircle"
        if not rig["axles"]:
            rig["warnings"].append("no wheel part masks available for minEnclosingCircle axles")
    elif rigging in ("quadruped", "bird"):
        if superanimal and superanimal.get("keypoints"):
            rig["keypoints"] = superanimal["keypoints"]
            rig["backend"] = superanimal.get("backend", "superanimal")
        else:
            rig["keypoints"] = fallback_keypoints(entry, masks)
            rig["backend"] = "mask_geometry_fallback"
    else:
        # breakable / hinged / solid: rig child parts to the parent via overlap centroid.
        parent = inpaint_result["parent_part"]
        for part in entry["parts"]:
            if part == parent:
                continue
            joint = overlap_centroid(masks[parent], masks[part], radius=5)
            rig["joints"].append({
                "parent": parent,
                "child": part,
                "pivot": joint,
            })
        if not rig["joints"]:
            rig["joints"].append({"parent": parent, "child": None, "pivot": {**pivot, "child_part": None}})
        rig["backend"] = "overlap_centroid"
    return rig


def save_rig(rig: dict, base_image: Image.Image, out_dir: Path, entry: dict) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    w, h = base_image.size
    overlay = base_image.convert("RGB").copy()
    draw = ImageDraw.Draw(overlay, "RGBA")
    # Slight dim so rig lines read clearly.
    dim = Image.new("RGBA", (w, h), (10, 14, 24, 48))
    overlay = Image.alpha_composite(overlay.convert("RGBA"), dim).convert("RGB")
    draw = ImageDraw.Draw(overlay, "RGBA")

    for axle in rig.get("axles", []):
        cx, cy, r = axle["cx"], axle["cy"], axle["r"]
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(0, 229, 255, 255), width=4)
        draw.line([cx - r - 8, cy, cx + r + 8, cy], fill=(255, 255, 255, 230), width=2)
        draw.line([cx, cy - r - 8, cx, cy + r + 8], fill=(255, 255, 255, 230), width=2)
        draw.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=(0, 229, 255, 255))
        draw.text((max(4, cx - r), max(4, cy - r - 18)), f"axle r={r:.0f}", fill=(0, 229, 255, 255))

    keypoints = rig.get("keypoints", [])
    for i, kp in enumerate(keypoints):
        x, y = float(kp["x"]), float(kp["y"])
        color = KEYPOINT_COLORS[i % len(KEYPOINT_COLORS)]
        r = 6
        draw.ellipse([x - r, y - r, x + r, y + r], fill=color, outline=(255, 255, 255, 255), width=2)
        draw.text((x + 8, y - 7), str(i), fill=(255, 255, 255, 255))
    if len(keypoints) >= 2:
        # Draw a sparse chain among confident keypoints for a readable rig graph.
        pts = [(float(k["x"]), float(k["y"])) for k in keypoints[:14]]
        for a, b in zip(pts, pts[1:]):
            draw.line([a, b], fill=(255, 255, 255, 130), width=2)

    for joint in rig.get("joints", []):
        p = joint.get("pivot", {})
        x, y = float(p.get("x", rig["pivot"]["x"])), float(p.get("y", rig["pivot"]["y"]))
        draw.line([x - 12, y, x + 12, y], fill=(255, 64, 160, 255), width=3)
        draw.line([x, y - 12, x, y + 12], fill=(255, 64, 160, 255), width=3)
        draw.ellipse([x - 5, y - 5, x + 5, y + 5], outline=(255, 64, 160, 255), width=3)
    if rig.get("archetype") == "rigid":
        px, py = float(rig["pivot"]["x"]), float(rig["pivot"]["y"])
        inner, outer = 4, 9
        draw.ellipse([px - outer, py - outer, px + outer, py + outer],
                     outline=(255, 64, 160, 255), width=5)
        draw.ellipse([px - inner, py - inner, px + inner, py + inner],
                     outline=(255, 255, 255, 160), width=1)

    label = f"{entry.get('slug', 'object')} · {entry.get('archetype')}/{rig.get('rigging')} · {rig.get('backend')}"
    draw.rectangle([0, 0, w, 26], fill=(12, 18, 30, 210))
    draw.text((8, 7), label, fill=(255, 255, 255, 255))
    png_path = out_dir / "rig_overlay.png"
    overlay.save(png_path)
    rig_path = out_dir / "rig.json"
    rig_path.write_text(json.dumps(rig, indent=2) + "\n", encoding="utf-8")
    return {"rig": str(rig_path), "rig_overlay": str(png_path)}
