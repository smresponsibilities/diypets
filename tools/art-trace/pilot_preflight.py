#!/usr/bin/env python3
"""Hard preflight gates for the clean 2D side-view pilot sources.

Every manifest entry must pass these gates before any vectorization work:
  1. orthographic / anti-3D: wheeled objects need circular wheels (aspect 0.90-1.10,
     circularity >= 0.85); every grounded object needs front/rear ground contacts
     level within 4% of object height.
  2. full-focus sharpness: Laplacian variance across a 3x3 grid of occupied object
     tiles (contrast-normalised local-window variance so sparse line-art tiles and
     flat-colour vector tiles are comparable); no occupied detail tile may be blurry
     or below 35% of the sharpest tile.
  3. zero obstruction / zero crop: foreground must not be clipped along left/right/top
     borders (>2% border span) and must not contain extra foreground clutter fragments
     (especially near the lower limbs / wheels).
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
MAX_BORDER_SPAN = 0.02
MIN_FOCUS_SCORE = 0.02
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
    transparent_fraction = float((alpha < 250).mean()) if alpha.size else 0.0
    if transparent_fraction > 0.05:
        mask = alpha > 128
        # Drop faint 1px render/export border artefacts while keeping real opaque edge contact.
        mask_faint_border = np.zeros_like(mask)
        mask_faint_border[0, :] = alpha[0, :] < 250
        mask_faint_border[-1, :] = alpha[-1, :] < 250
        mask_faint_border[:, 0] = alpha[:, 0] < 250
        mask_faint_border[:, -1] = alpha[:, -1] < 250
        mask &= ~mask_faint_border
        a = (alpha.astype(np.float32) / 255.0)[..., None]
        rgb = (arr[..., :3].astype(np.float32) * a + 255.0 * (1.0 - a)).astype(np.uint8)
        return Image.fromarray(rgb, mode="RGB"), mask, True

    # Composite any small transparent border/frame onto white, then remove the
    # exterior near-uniform background by flood fill from the image border.
    cv2 = _get_cv2()
    a = (alpha.astype(np.float32) / 255.0)[..., None] if alpha.size else 1.0
    rgb = (arr[..., :3].astype(np.float32) * a + 255.0 * (1.0 - a)).astype(np.uint8)
    rgb_img = Image.fromarray(rgb, mode="RGB")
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
    cv2 = _get_cv2()
    x0, y0, w, h = bbox
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return {"ok": False}
    y_bottom = int(ys.max())
    band_h = max(3, int(round(0.05 * max(1, h))))
    band = mask & (np.arange(mask.shape[0])[:, None] >= y_bottom - band_h)
    num, labels, stats, centroids = cv2.connectedComponentsWithStats(
        band.astype(np.uint8), connectivity=8
    )
    clusters = []
    for idx in range(1, num):
        area = int(stats[idx, cv2.CC_STAT_AREA])
        if area < 3:
            continue
        cys, cxs = np.nonzero(labels == idx)
        clusters.append({
            "area": area,
            "cx": float(cxs.mean()),
            "cy": float(cys.max()),
            "x0": int(cxs.min()),
            "x1": int(cxs.max()),
        })
    if not clusters:
        return {"ok": False}
    clusters.sort(key=lambda c: c["cx"])
    left_cluster = clusters[0]
    right_cluster = clusters[-1]
    if len(clusters) == 1:
        # One flat/connected ground contact: split it at its own horizontal midpoint.
        cys, cxs = np.nonzero(band)
        mid = (left_cluster["x0"] + left_cluster["x1"]) / 2.0
        sel_l = cxs <= mid
        sel_r = cxs > mid
        if sel_l.any() and sel_r.any():
            y_left = int(cys[sel_l].max())
            y_right = int(cys[sel_r].max())
            x_left = float(cxs[sel_l & (cys >= y_left - 1)].mean())
            x_right = float(cxs[sel_r & (cys >= y_right - 1)].mean())
        else:
            y_left = y_right = int(cys.max())
            x_left = float(left_cluster["x0"])
            x_right = float(left_cluster["x1"])
    else:
        y_left = int(round(left_cluster["cy"]))
        y_right = int(round(right_cluster["cy"]))
        x_left = left_cluster["cx"]
        x_right = right_cluster["cx"]
    if x_right - x_left < 1.0:
        x_left, x_right = float(x0), float(x0 + max(1, w - 1))
    skew = abs(y_left - y_right) / float(max(1, h))
    return {
        "ok": True,
        "left_y": y_left,
        "right_y": y_right,
        "left_x": x_left,
        "right_x": x_right,
        "skew": round(skew, 4),
        "contact_clusters": len(clusters),
    }


def _sharpness(rgb_img: Image.Image, main_mask: np.ndarray,
               bbox: tuple[int, int, int, int]) -> tuple[list[dict], list[str]]:
    """Edge acutance from the Laplacian over 3x3 occupied object tiles.

    The tile score is the contrast-normalised peak Laplacian (|Laplacian| divided
    by local 8x8 luminance contrast), which removes both edge-density and colour
    contrast differences between tiles while shallow DOF / bokeh falls far below
    the sharpest tile. Raw Laplacian variance is recorded for diagnostics.
    """
    cv2 = _get_cv2()
    gray = cv2.cvtColor(np.asarray(rgb_img), cv2.COLOR_RGB2GRAY).astype(np.float32)
    lap = cv2.Laplacian(gray, cv2.CV_32F, ksize=3)
    kernel = np.ones((8, 8), np.uint8)
    local_max = cv2.dilate(gray, kernel)
    local_min = cv2.erode(gray, kernel)
    local_contrast = local_max - local_min
    acutance = np.abs(lap) / (local_contrast + 16.0)
    detail = local_contrast >= 32.0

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
            tile_ac = acutance[ty0:ty1, tx0:tx1]
            tile_detail = detail[ty0:ty1, tx0:tx1]
            tile_lap = lap[ty0:ty1, tx0:tx1]
            has_detail = bool(tile_detail.any())
            if has_detail:
                tile_score = float(tile_ac[tile_detail].max())
                tile_var = float(tile_lap[tile_detail].var())
                is_flat = False
            elif coverage >= 0.95:
                tile_score = 0.0
                tile_var = 0.0
                is_flat = True
            else:
                tile_score = float(tile_ac.max())
                tile_var = float(tile_lap.var())
                is_flat = False
            tiles.append({
                "row": gy,
                "col": gx,
                "coverage": round(coverage, 3),
                "focus": round(tile_score, 4),
                "laplacian_var": round(tile_var, 2),
                "flat": is_flat,
            })
    eval_tiles = [t for t in tiles if not t["flat"]]
    if not eval_tiles:
        eval_tiles = tiles
    failures: list[str] = []
    if not eval_tiles:
        failures.append("sharpness gate: no occupied detail tiles found")
        return tiles, failures
    sharpest = max(t["focus"] for t in eval_tiles)
    for tile in eval_tiles:
        score = tile["focus"]
        ratio = score / sharpest if sharpest > 0 else 0.0
        tile["ratio_to_sharpest"] = round(ratio, 3)
        if score < MIN_FOCUS_SCORE:
            failures.append(
                f"sharpness gate: tile r{tile['row']}c{tile['col']} focus score "
                f"{score:.4f} < {MIN_FOCUS_SCORE}"
            )
        elif sharpest > 0 and ratio < MIN_TILE_RATIO:
            failures.append(
                f"sharpness gate: tile r{tile['row']}c{tile['col']} is only "
                f"{ratio * 100:.0f}% of the sharpest tile (< {MIN_TILE_RATIO * 100:.0f}%)"
            )
    return tiles, failures


def _wheel_gate(rgb_img: Image.Image, main_mask: np.ndarray,
                bbox: tuple[int, int, int, int]) -> tuple[list[dict], list[str]]:
    """Orthographic wheel gate from bottom-contact width profiles.

    For a circular wheel tangent to the ground, the silhouette width at height dy
    above the ground obeys w^2 = 8 r dy - 4 dy^2 (a circle). Fitting
    w^2 = c1 dy + c2 dy^2 gives semi-axes a (horizontal) and b (vertical):
    a circular side-view wheel has a ~= b (aspect 0.90..1.10) and low fit residual
    (circularity >= 0.85); a 3D/oblique elliptical wheel has aspect b/a < 0.90.
    """
    cv2 = _get_cv2()
    x0, y0, w, h = bbox
    # Fill enclosed holes (transparent wheel interiors/spokes) so ring wheels
    # become solid discs for the silhouette width profile.
    inv = (~main_mask).astype(np.uint8)
    num_inv, inv_labels, _, _ = cv2.connectedComponentsWithStats(inv, connectivity=8)
    border_labels = {
        int(v)
        for v in np.unique(np.concatenate([inv_labels[0], inv_labels[-1], inv_labels[:, 0], inv_labels[:, -1]]))
    }
    border_labels.discard(0)
    hole_labels = [i for i in range(1, num_inv) if i not in border_labels]
    solid_mask = main_mask | np.isin(inv_labels, hole_labels) if hole_labels else main_mask
    ys, xs = np.nonzero(solid_mask)
    if len(xs) == 0:
        return [], ["wheel gate: empty foreground mask"]
    y_bottom = int(ys.max())
    band_h = max(3, int(round(0.05 * max(1, h))))
    band = solid_mask & (np.arange(solid_mask.shape[0])[:, None] >= y_bottom - band_h)
    num, labels, stats, _ = cv2.connectedComponentsWithStats(band.astype(np.uint8), connectivity=8)
    contacts: list[float] = []
    for idx in range(1, num):
        if int(stats[idx, cv2.CC_STAT_AREA]) < 3:
            continue
        cys, cxs = np.nonzero(labels == idx)
        contacts.append(float(cxs.mean()))
    contacts.sort()
    failures: list[str] = []
    if not contacts:
        return [], ["wheel gate: no ground-contact wheel found"]
    wheels: list[dict] = []
    max_dy = max(6, int(0.45 * h))
    search_half = max(8, int(0.20 * w))
    for contact_x in contacts:
        profile: list[tuple[int, float]] = []
        for dy in range(2, max_dy + 1):
            y = y_bottom - dy
            if y < y0:
                break
            row = solid_mask[y]
            idx = int(round(contact_x))
            idx = max(0, min(len(row) - 1, idx))
            if not row[idx]:
                lo = max(0, idx - search_half)
                hi = min(len(row), idx + search_half + 1)
                found = np.nonzero(row[lo:hi])[0]
                if len(found) == 0:
                    break
                idx = lo + int(found[np.argmin(np.abs((lo + found) - idx))])
            left = idx
            while left > 0 and row[left - 1]:
                left -= 1
            right = idx
            while right < len(row) - 1 and row[right + 1]:
                right += 1
            width = float(right - left + 1)
            if width >= 2.0:
                profile.append((dy, width))
        if len(profile) < 8:
            failures.append(f"wheel gate: ground contact at x={contact_x:.1f} has no wheel profile")
            continue
        # Cut the profile at the first local maximum (wheel equator).
        peak_idx = None
        best_w = 0.0
        for i in range(2, len(profile) - 2):
            dy, width = profile[i]
            best_w = max(best_w, width)
            if width >= best_w * 0.999 and width > profile[i - 1][1] and width >= profile[i + 1][1]:
                if width >= 0.8 * best_w:
                    peak_idx = i
                    break
        if peak_idx is None:
            peak_idx = max(range(len(profile)), key=lambda i: profile[i][1])
        peak_width = profile[peak_idx][1]
        tail = [p[1] for p in profile[peak_idx + 1: peak_idx + 5]]
        if profile[peak_idx][0] < 4 or (
            tail and min(tail) >= peak_width * 0.995 and peak_idx < 4
        ):
            failures.append(
                f"wheel gate: ground contact at x={contact_x:.1f} is not a round wheel arc"
            )
            continue
        pts = profile[: peak_idx + 1]
        dy_arr = np.asarray([p[0] for p in pts], dtype=np.float64)
        w_arr = np.asarray([p[1] for p in pts], dtype=np.float64)
        if len(dy_arr) < 4:
            failures.append(f"wheel gate: wheel at x={contact_x:.1f} has too few profile rows")
            continue
        A = np.column_stack([dy_arr, dy_arr * dy_arr])
        coeff, *_ = np.linalg.lstsq(A, w_arr * w_arr, rcond=None)
        c1, c2 = float(coeff[0]), float(coeff[1])
        if not (c1 > 0 and c2 < 0):
            failures.append(f"wheel gate: wheel at x={contact_x:.1f} has invalid circular profile")
            continue
        b = -c1 / (2.0 * c2)
        a = math.sqrt(max(1e-6, c1 * b / 8.0))
        if a < 4.0 or b < 4.0:
            failures.append(f"wheel gate: wheel at x={contact_x:.1f} profile is degenerate")
            continue
        aspect = min(a, b) / max(a, b)
        pred = c1 * dy_arr + c2 * dy_arr * dy_arr
        residual = float(np.sqrt(np.mean((w_arr * w_arr - pred) ** 2)))
        norm = residual / max(1.0, float((w_arr * w_arr).max()))
        circularity = max(0.0, min(1.0, 1.0 - norm))
        wheel = {
            "contactX": round(contact_x, 1),
            "a": round(a, 1),
            "b": round(b, 1),
            "profileRows": len(pts),
            "circularity": round(circularity, 3),
            "aspect": round(aspect, 3),
        }
        wheels.append(wheel)
        if circularity < MIN_WHEEL_CIRCULARITY:
            failures.append(
                f"wheel gate: wheel at x={contact_x:.1f} circularity {circularity:.3f} "
                f"< {MIN_WHEEL_CIRCULARITY}"
            )
        if not (WHEEL_ASPECT_MIN <= aspect <= WHEEL_ASPECT_MAX):
            failures.append(
                f"wheel gate: wheel at x={contact_x:.1f} aspect {aspect:.3f} "
                f"outside [{WHEEL_ASPECT_MIN}, {WHEEL_ASPECT_MAX}]"
            )
    if wheels:
        dominant = max(wheels, key=lambda w: w["a"])
        if (dominant["circularity"] >= MIN_WHEEL_CIRCULARITY
                and WHEEL_ASPECT_MIN <= dominant["aspect"] <= WHEEL_ASPECT_MAX):
            return wheels, []
        failures = [
            f"wheel gate: dominant wheel at x={dominant['contactX']:.1f} "
            f"circularity {dominant['circularity']:.3f}, aspect {dominant['aspect']:.3f} "
            f"(need circularity >= {MIN_WHEEL_CIRCULARITY}, aspect "
            f"{WHEEL_ASPECT_MIN}-{WHEEL_ASPECT_MAX})"
        ]
        return wheels, failures
    if not failures:
        failures.append("wheel gate: no circular wheel detected (possible 3D/oblique wheel)")
    return wheels, failures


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

    # Gate 3a: zero-crop on left/right/top borders (bottom contact is allowed).
    # A tight SVG viewBox can tangent a border by a few pixels; treat a border as
    # cropped only when the object is clipped along more than 2% of that border.
    spans = {
        "left": float(main_mask[:, 0].sum()) / float(img_h),
        "right": float(main_mask[:, -1].sum()) / float(img_h),
        "top": float(main_mask[0, :].sum()) / float(img_w),
    }
    touches = [side for side, ratio in spans.items() if ratio > MAX_BORDER_SPAN]
    scores["borderSpans"] = {k: round(v, 4) for k, v in spans.items()}
    scores["borderTouches"] = touches
    if touches:
        failures.append(
            f"zero-crop gate: object mask is clipped along {', '.join(touches)} border "
            f"(> {MAX_BORDER_SPAN * 100:.0f}% border span)"
        )

    # Gate 3b: foreground clutter / extra components (especially lower limbs).
    main_area = int(main_mask.sum())
    clutter = []
    lower_y = y0 + 0.65 * h
    for extra in extras:
        # Thin horizontal ground rules/shadow hatch strokes are not obstructions.
        if extra["h"] <= max(2, int(0.02 * h)) and extra["w"] >= 3 * max(1, extra["h"]):
            continue
        overlaps_lower = (extra["y"] + extra["h"]) >= lower_y
        lower_threshold = max(16, int(0.008 * main_area))
        significant = extra["area"] >= max(16, int(0.015 * main_area))
        if overlaps_lower and extra["area"] >= lower_threshold:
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
