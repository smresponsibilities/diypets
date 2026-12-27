#!/usr/bin/env python3
"""Hard preflight gates for the clean 2D side-view pilot sources.

Every manifest entry must pass these gates before any vectorization work:
  1. orthographic / anti-3D: wheeled objects need circular wheels (aspect 0.90-1.10,
     circularity >= 0.85); every grounded object needs front/rear ground contacts
     level within 4% of object height.
  2. full-focus sharpness: Laplacian variance across a 3x3 grid of occupied object
     tiles; no occupied tile may be blurry or below 35% of the sharpest tile.
  3. zero obstruction / zero crop: foreground must not touch left/right/top borders
     and must not contain extra foreground clutter fragments (especially near the
     lower limbs / wheels).
  4. genericity metadata + license allowlist: CC0 1.0 / Public domain / Apache-2.0
     only (CC BY and CC BY-SA rejected); no landmarks, dates, brands or scene words.
  5. canonical normalization: tight foreground crop, leveled ground plane, centered
     on a uniform 1024x1024 canvas with at least a 10% uniform margin.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

CANVAS_SIZE = 1024
MARGIN_RATIO = 0.10
MIN_WHEEL_CIRCULARITY = 0.85
WHEEL_ASPECT_MIN = 0.90
WHEEL_ASPECT_MAX = 1.10
MAX_CONTACT_SKEW = 0.04
MIN_LAPLACIAN_VAR = 12.0
MIN_TILE_RATIO = 0.35

ALLOWED_LICENSE_RE = re.compile(
    r"^(?:cc0(?: 1\.0)?(?: universal)?|public domain|apache-2\.0)$",
    re.IGNORECASE,
)

# Reject hyper-specific landmarks, dates, brands and scene/context metadata.
HYPER_SPECIFIC_PATTERNS = (
    (re.compile(r"\b(?:18|19|20)\d{2}\b"), "date/year"),
    (re.compile(r"\bin\s+[A-Z][A-Za-z]+"), "place phrase"),
    (
        re.compile(
            r"\b(?:France|Germany|England|Britain|Japan|China|India|Italy|Spain|"
            r"Netherlands|America|Europe|Africa|Zimbabwe|California|Haikou|Nishapur|"
            r"Upminster|London|Paris|Richmond|Nanjing|Tokyo|Delhi)\b"
        ),
        "place name",
    ),
    (
        re.compile(
            r"\b(?:Valtra|John Deere|Ford|Honda|Toyota|Subaru|Audi|Porsche|BMW|"
            r"Mercedes|Nikon|Canon|Sony|iPhone|Samsung)\b"
        ),
        "brand",
    ),
    (
        re.compile(
            r"\b(?:garage|street|outdoor|outdoors|snow|snowing|grass|grassy|wall|"
            r"tree|trees|background|scene|museum|forge|field|road|city|town|village|"
            r"park|beach|sky|sunset|landscape|room|kitchen|workshop|clutter|bokeh)\b",
            re.IGNORECASE,
        ),
        "scene/context",
    ),
    (re.compile(r"\b(?:3/4|three-quarter|perspective|angled|oblique|3d)\b", re.IGNORECASE), "non-orthographic"),
    (re.compile(r"\b(?:near|in front of|behind|next to)\b", re.IGNORECASE), "scene phrase"),
)


def _get_cv2():
    try:
        import cv2  # noqa: PLC0415
    except Exception as exc:  # pragma: no cover - dependency guard
        raise RuntimeError(
            "pilot_preflight requires opencv-python-headless (or opencv-python); "
            f"could not import cv2: {exc}"
        ) from exc
    return cv2


def license_errors(entry: dict, prefix: str = "entry") -> list[str]:
    errors: list[str] = []
    license_value = str(entry.get("license", "")).strip()
    if re.search(r"\bcc[-\s]?by\b|\bby-sa\b|\bcc[-\s]?by-sa\b", license_value, re.IGNORECASE):
        errors.append(f"{prefix}.license rejects CC BY / CC BY-SA attribution licenses: {license_value!r}")
    elif not ALLOWED_LICENSE_RE.fullmatch(license_value):
        errors.append(
            f"{prefix}.license must be CC0 1.0 Universal, Public domain or Apache-2.0, got {license_value!r}"
        )
    evidence = entry.get("license_evidence")
    if not isinstance(evidence, str) or not evidence.startswith("https://"):
        errors.append(f"{prefix}.license_evidence must be an https URL proving the file-level license")
    return errors


def metadata_errors(entry: dict, prefix: str = "entry") -> list[str]:
    """Genericity metadata filter + file-level license allowlist."""
    errors = license_errors(entry, prefix)
    text_fields = {
        "title": entry.get("title", ""),
        "description": entry.get("description", ""),
        "object": entry.get("object", ""),
        "filename": entry.get("filename", ""),
    }
    prompts = entry.get("prompts") or {}
    if isinstance(prompts, dict):
        text_fields["prompt.foreground"] = prompts.get("foreground", "")
        parts = prompts.get("parts") or []
        if isinstance(parts, list):
            text_fields["prompt.parts"] = " ".join(str(p) for p in parts)
    for field, value in text_fields.items():
        text = str(value or "")
        for pattern, reason in HYPER_SPECIFIC_PATTERNS:
            match = pattern.search(text)
            if match:
                errors.append(
                    f"{prefix}.{field} is hyper-specific ({reason}: {match.group(0)!r}) in {text!r}"
                )
    return errors


def load_image(source: str | Path | Image.Image) -> Image.Image:
    if isinstance(source, Image.Image):
        return source.copy()
    with Image.open(source) as img:
        return ImageOps.exif_transpose(img).copy()


def _rgb_and_mask(image: Image.Image) -> tuple[Image.Image, np.ndarray, bool]:
    """Return an RGB image composited on white and a filled foreground silhouette."""
    rgba = image.convert("RGBA")
    arr = np.asarray(rgba)
    alpha = arr[..., 3]
    if alpha.size and float((alpha < 250).mean()) > 0.005:
        mask = alpha > 16
        a = (alpha.astype(np.float32) / 255.0)[..., None]
        rgb = (arr[..., :3].astype(np.float32) * a + 255.0 * (1.0 - a)).astype(np.uint8)
        return Image.fromarray(rgb, mode="RGB"), mask, True

    cv2 = _get_cv2()
    rgb_img = image.convert("RGB")
    rgb = np.asarray(rgb_img)
    bgr = rgb[..., ::-1].copy()
    border = np.concatenate([bgr[0], bgr[-1], bgr[:, 0], bgr[:, -1]], axis=0)
    bg_color = np.median(border, axis=0)
    diff = np.abs(bgr.astype(np.int16) - bg_color.astype(np.int16)).max(axis=2)
    bg_like = (diff <= 28).astype(np.uint8)
    num, labels = cv2.connectedComponents(bg_like, connectivity=8)
    border_labels = set(
        int(v)
        for v in np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    )
    border_labels.discard(0)
    if not border_labels:
        mask = np.ones(rgb.shape[:2], dtype=bool)
    else:
        mask = ~np.isin(labels, list(border_labels))
    return rgb_img, mask, False


def _main_component(mask: np.ndarray) -> tuple[np.ndarray, list[dict]]:
    cv2 = _get_cv2()
    num, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    if num <= 1:
        return np.zeros_like(mask, dtype=bool), []
    areas = stats[1:, cv2.CC_STAT_AREA]
    main_idx = 1 + int(np.argmax(areas))
    main = labels == main_idx
    extras = []
    for idx in range(1, num):
        if idx == main_idx:
            continue
        x, y, w, h, area = (int(v) for v in stats[idx])
        extras.append({"x": x, "y": y, "w": w, "h": h, "area": area})
    return main, extras


def _bbox(mask: np.ndarray) -> tuple[int, int, int, int]:
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return (0, 0, 0, 0)
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    return (x0, y0, x1 - x0 + 1, y1 - y0 + 1)


def _contact_points(mask: np.ndarray, bbox: tuple[int, int, int, int]) -> dict:
    x0, y0, w, h = bbox
    mid_x = x0 + w // 2
    left = mask[:, :mid_x]
    right = mask[:, mid_x:]
    ys_l, xs_l = np.nonzero(left)
    ys_r, xs_r = np.nonzero(right)
    result = {"ok": False}
    if len(xs_l) == 0 or len(xs_r) == 0:
        return result
    y_left = int(ys_l.max())
    y_right = int(ys_r.max())
    sel_l = ys_l >= y_left - 1
    sel_r = ys_r >= y_right - 1
    x_left = float(xs_l[sel_l].mean())
    x_right = float(xs_r[sel_r].mean() + mid_x)
    height = max(1, h)
    skew = abs(y_left - y_right) / float(height)
    return {
        "ok": True,
        "left_y": y_left,
        "right_y": y_right,
        "left_x": x_left,
        "right_x": x_right,
        "skew": round(skew, 4),
    }


def _sharpness(rgb_img: Image.Image, main_mask: np.ndarray,
               bbox: tuple[int, int, int, int]) -> tuple[list[dict], list[str]]:
    cv2 = _get_cv2()
    gray = cv2.cvtColor(np.asarray(rgb_img), cv2.COLOR_RGB2GRAY).astype(np.float64)
    lap = cv2.Laplacian(gray, cv2.CV_64F, ksize=3)
    x0, y0, w, h = bbox
    tiles: list[dict] = []
    for gy in range(3):
        for gx in range(3):
            tx0 = x0 + (gx * w) // 3
            tx1 = x0 + ((gx + 1) * w) // 3
            ty0 = y0 + (gy * h) // 3
            ty1 = y0 + ((gy + 1) * h) // 3
            if tx1 <= tx0 or ty1 <= ty0:
                continue
            tile_mask = main_mask[ty0:ty1, tx0:tx1]
            coverage = float(tile_mask.mean())
            if coverage < 0.05:
                continue
            tile_gray = gray[ty0:ty1, tx0:tx1]
            std = float(tile_gray.std())
            var = float(lap[ty0:ty1, tx0:tx1].var())
            tiles.append({
                "row": gy,
                "col": gx,
                "coverage": round(coverage, 3),
                "std": round(std, 2),
                "laplacian_var": round(var, 2),
                "flat": coverage >= 0.98 and std < 2.0,
            })
    eval_tiles = [t for t in tiles if not t["flat"] and t["std"] >= 2.0]
    if not eval_tiles:
        eval_tiles = [t for t in tiles if not t["flat"]]
    failures: list[str] = []
    if not eval_tiles:
        failures.append("sharpness gate: no occupied detail tiles found")
        return tiles, failures
    sharpest = max(t["laplacian_var"] for t in eval_tiles)
    for tile in eval_tiles:
        var = tile["laplacian_var"]
        ratio = var / sharpest if sharpest > 0 else 0.0
        tile["ratio_to_sharpest"] = round(ratio, 3)
        if var < MIN_LAPLACIAN_VAR:
            failures.append(
                f"sharpness gate: tile r{tile['row']}c{tile['col']} Laplacian variance "
                f"{var:.2f} < {MIN_LAPLACIAN_VAR}"
            )
        elif sharpest > 0 and ratio < MIN_TILE_RATIO:
            failures.append(
                f"sharpness gate: tile r{tile['row']}c{tile['col']} is only "
                f"{ratio * 100:.0f}% of the sharpest tile (< {MIN_TILE_RATIO * 100:.0f}%)"
            )
    return tiles, failures


def _wheel_gate(rgb_img: Image.Image, main_mask: np.ndarray,
                bbox: tuple[int, int, int, int]) -> tuple[list[dict], list[str]]:
    cv2 = _get_cv2()
    x0, y0, w, h = bbox
    maxdim = float(max(w, h))
    gray = cv2.cvtColor(np.asarray(rgb_img), cv2.COLOR_RGB2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 1.2)
    min_r = max(6, int(0.04 * maxdim))
    max_r = max(min_r + 2, int(0.46 * maxdim))
    min_dist = max(10, int(0.10 * maxdim))
    circles = None
    for param2 in (30, 20, 14):
        found = cv2.HoughCircles(
            gray,
            cv2.HOUGH_GRADIENT,
            dp=1.2,
            minDist=min_dist,
            param1=100,
            param2=param2,
            minRadius=min_r,
            maxRadius=max_r,
        )
        if found is not None and len(found[0]) > 0:
            circles = found[0]
            break
    edges = cv2.Canny(gray, 60, 160)
    if edges.any():
        eys, exs = np.nonzero(edges)
    else:
        eys = np.zeros(0, dtype=int)
        exs = np.zeros(0, dtype=int)

    candidates: list[dict] = []
    if circles is not None:
        for cx, cy, r in circles:
            cx, cy, r = float(cx), float(cy), float(r)
            if not (x0 - 0.05 * w <= cx <= x0 + 1.05 * w):
                continue
            if not (y0 + 0.20 * h <= cy <= y0 + 1.10 * h):
                continue
            if r < 0.05 * maxdim:
                continue
            if len(exs) < 20:
                continue
            dx = exs.astype(np.float64) - cx
            dy = eys.astype(np.float64) - cy
            dist = np.hypot(dx, dy)
            annulus = np.abs(dist - r) <= max(3.0, 0.12 * r)
            lower_arc = dy >= -0.25 * r
            sel = annulus & lower_arc
            count = int(sel.sum())
            if count < 12:
                circularity = 0.0
                aspect = 0.0
            else:
                radii = dist[sel]
                circularity = max(0.0, 1.0 - float(radii.std() / max(r, 1e-6)))
                ext_x = float(np.abs(dx[sel]).max())
                ext_y = float(np.abs(dy[sel]).max())
                if ext_x <= 1e-6 or ext_y <= 1e-6:
                    aspect = 0.0
                else:
                    aspect = min(ext_x, ext_y) / max(ext_x, ext_y)
            candidates.append({
                "cx": round(cx, 1),
                "cy": round(cy, 1),
                "r": round(r, 1),
                "points": count,
                "circularity": round(circularity, 3),
                "aspect": round(aspect, 3),
            })
    candidates.sort(key=lambda c: c["r"], reverse=True)
    dominant: list[dict] = []
    for cand in candidates:
        if any(math.hypot(cand["cx"] - kept["cx"], cand["cy"] - kept["cy"]) < 0.2 * kept["r"]
               for kept in dominant):
            continue
        dominant.append(cand)
        if len(dominant) >= 2:
            break
    failures: list[str] = []
    if not dominant:
        failures.append("wheel gate: no circular wheel detected (possible 3D/oblique wheel)")
        return [], failures
    largest_r = dominant[0]["r"]
    for wheel in dominant:
        if wheel["r"] < 0.55 * largest_r:
            continue
        if wheel["circularity"] < MIN_WHEEL_CIRCULARITY:
            failures.append(
                f"wheel gate: wheel at ({wheel['cx']}, {wheel['cy']}) circularity "
                f"{wheel['circularity']} < {MIN_WHEEL_CIRCULARITY}"
            )
        if not (WHEEL_ASPECT_MIN <= wheel["aspect"] <= WHEEL_ASPECT_MAX):
            failures.append(
                f"wheel gate: wheel at ({wheel['cx']}, {wheel['cy']}) aspect "
                f"{wheel['aspect']} outside [{WHEEL_ASPECT_MIN}, {WHEEL_ASPECT_MAX}]"
            )
    return dominant, failures


def normalize_image(rgb_img: Image.Image, main_mask: np.ndarray, contacts: dict,
                    canvas_size: int = CANVAS_SIZE,
                    margin_ratio: float = MARGIN_RATIO) -> tuple[Image.Image, dict]:
    """Tight crop, level ground plane, center-pad on 1024x1024 with >=10% margin."""
    angle = 0.0
    work_rgb = rgb_img.convert("RGB")
    work_mask = main_mask
    if contacts.get("ok"):
        dx = float(contacts["right_x"] - contacts["left_x"])
        dy = float(contacts["right_y"] - contacts["left_y"])
        if abs(dx) > 1e-6:
            angle = math.degrees(math.atan2(dy, dx))
        if abs(angle) > 0.05:
            work_rgb = work_rgb.rotate(
                angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=(255, 255, 255)
            )
            mask_img = Image.fromarray((work_mask.astype(np.uint8) * 255), mode="L").rotate(
                angle, resample=Image.Resampling.NEAREST, expand=True, fillcolor=0
            )
            work_mask = np.asarray(mask_img) > 127
    bbox = _bbox(work_mask)
    x0, y0, w, h = bbox
    crop_rgb = work_rgb.crop((x0, y0, x0 + w, y0 + h))
    margin_px = int(math.ceil(canvas_size * margin_ratio))
    target = max(1, canvas_size - 2 * margin_px)
    scale = target / float(max(w, h))
    new_w = max(1, int(round(w * scale)))
    new_h = max(1, int(round(h * scale)))
    resized = crop_rgb.resize((new_w, new_h), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (canvas_size, canvas_size), (255, 255, 255))
    ox = (canvas_size - new_w) // 2
    oy = (canvas_size - new_h) // 2
    canvas.paste(resized, (ox, oy))
    info = {
        "canvas": [canvas_size, canvas_size],
        "marginPx": margin_px,
        "margins": {
            "left": ox,
            "top": oy,
            "right": canvas_size - new_w - ox,
            "bottom": canvas_size - new_h - oy,
        },
        "rotationDeg": round(angle, 3),
        "scale": round(scale, 4),
        "croppedSize": [w, h],
    }
    return canvas, info


def run_preflight(source: str | Path | Image.Image, entry: dict) -> dict:
    failures: list[str] = []
    scores: dict = {}
    failures.extend(metadata_errors(entry))
    try:
        image = load_image(source)
        rgb_img, raw_mask, used_alpha = _rgb_and_mask(image)
    except Exception as exc:
        failures.append(f"image preflight failed to load source: {type(exc).__name__}: {exc}")
        return {"ok": False, "failures": failures, "scores": scores, "normalized": None}

    scores["sourceSize"] = list(image.size)
    scores["usedAlphaBackground"] = used_alpha
    if not raw_mask.any():
        failures.append("foreground gate: could not extract a foreground mask")
        return {"ok": False, "failures": failures, "scores": scores, "normalized": None}

    main_mask, extras = _main_component(raw_mask)
    if not main_mask.any():
        failures.append("foreground gate: foreground mask has no main component")
        return {"ok": False, "failures": failures, "scores": scores, "normalized": None}
    img_w, img_h = rgb_img.size
    bbox = _bbox(main_mask)
    x0, y0, w, h = bbox
    scores["bbox"] = {"x": x0, "y": y0, "width": w, "height": h}

    # Gate 3a: zero crop on left/right/top borders (bottom contact is allowed).
    touches = []
    if x0 <= 0:
        touches.append("left")
    if x0 + w >= img_w:
        touches.append("right")
    if y0 <= 0:
        touches.append("top")
    scores["borderTouches"] = touches
    if touches:
        failures.append(f"zero-crop gate: object mask touches {', '.join(touches)} border")

    # Gate 3b: foreground clutter / extra components (especially lower limbs).
    main_area = int(main_mask.sum())
    clutter = []
    lower_y = y0 + 0.65 * h
    for extra in extras:
        overlaps_lower = (extra["y"] + extra["h"]) >= lower_y
        significant = extra["area"] >= max(4, int(0.001 * main_area))
        if overlaps_lower and extra["area"] >= 4:
            clutter.append({**extra, "reason": "lower_limb_clutter"})
        elif significant:
            clutter.append({**extra, "reason": "extra_component"})
    scores["clutterComponents"] = clutter[:12]
    if clutter:
        failures.append(
            f"obstruction gate: {len(clutter)} foreground clutter fragment(s) detected"
        )

    # Gate 2: full-focus sharpness on a 3x3 grid over occupied object tiles.
    tiles, sharp_failures = _sharpness(rgb_img, main_mask, bbox)
    scores["sharpnessTiles"] = tiles
    failures.extend(sharp_failures)

    # Gate 1a: grounded objects must have level front/rear ground contacts.
    contacts = _contact_points(main_mask, bbox)
    scores["contacts"] = contacts
    if not contacts.get("ok"):
        failures.append("ground-contact gate: missing left/right ground contact")
    elif contacts["skew"] > MAX_CONTACT_SKEW:
        failures.append(
            f"ground-contact gate: front/rear contact Y skew {contacts['skew'] * 100:.1f}% "
            f"of object height (> {MAX_CONTACT_SKEW * 100:.0f}%)"
        )

    # Gate 1b: wheeled objects must have circular (not 3D/oblique) wheels.
    if entry.get("archetype") == "wheeled" or entry.get("rigging") == "wheeled":
        wheels, wheel_failures = _wheel_gate(rgb_img, main_mask, bbox)
        scores["wheels"] = wheels
        failures.extend(wheel_failures)
    else:
        scores["wheels"] = []

    normalized = None
    if not failures:
        normalized, norm_info = normalize_image(rgb_img, main_mask, contacts)
        scores["normalization"] = norm_info
    else:
        scores["normalization"] = None

    return {
        "ok": not failures,
        "failures": failures,
        "scores": scores,
        "normalized": normalized,
    }
