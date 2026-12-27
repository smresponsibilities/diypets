#!/usr/bin/env python3
"""Positive and negative fixture tests for pilot_preflight.py hard gates.

Run:
  python3 tools/art-trace/test_pilot_preflight.py
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pilot_preflight as pf  # noqa: E402


def make_entry(**overrides):
    entry = {
        "id": "pilot-fixture",
        "slug": "fixture",
        "source_type": "cc0_illustration",
        "object": "wooden block",
        "title": "Wooden block in side elevation",
        "archetype": "rigid",
        "rigging": "solid",
        "description": "Clean flat side elevation of a simple wooden block.",
        "parts": ["top", "base"],
        "prompts": {"foreground": "wooden block", "parts": ["top", "base"]},
        "creator": "fixture",
        "license": "CC0 1.0 Universal",
        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
        "license_evidence": "https://openclipart.org/share",
        "source_page_url": "https://example.org/detail/fixture",
        "direct_download_url": "https://example.org/image/fixture.png",
        "filename": "wooden_block.png",
        "sha256": "0" * 64,
    }
    entry.update(overrides)
    return entry


def sharp_textured_block(draw: ImageDraw.ImageDraw, box, fill=(90, 70, 50), stripe=14):
    x0, y0, x1, y1 = box
    draw.rectangle(box, fill=fill, outline="black", width=3)
    for y in range(y0 + 6, y1 - 4, stripe):
        draw.line([x0 + 4, y, x1 - 4, y], fill="black", width=2)


def run_on_image(image: Image.Image, entry: dict) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "source.png"
        image.save(path)
        return pf.run_preflight(path, entry)


class PreflightGateTests(unittest.TestCase):
    def test_rejects_3d_angled_wheel(self):
        img = Image.new("RGB", (520, 420), "white")
        d = ImageDraw.Draw(img)
        sharp_textured_block(d, (110, 70, 420, 230))
        # Chassis and level right support contact (y=360).
        d.rectangle([150, 220, 170, 290], fill=(60, 60, 60), outline="black", width=2)
        d.rectangle([405, 220, 425, 360], fill=(50, 50, 50), outline="black", width=3)
        for y in range(230, 356, 12):
            d.line([408, y, 422, y], fill="black", width=2)
        # 3D/angled wheel: clearly elliptical (aspect ~0.45), bottom at y=360.
        d.ellipse([90, 270, 250, 360], fill=(45, 45, 45), outline="black", width=8)
        entry = make_entry(archetype="wheeled", rigging="wheeled", object="wooden cart",
                           title="Wooden cart in side elevation",
                           description="Simple wooden cart in flat side elevation.",
                           parts=["wheel", "body"], prompts={"foreground": "wooden cart",
                           "parts": ["wheel", "cart body"]})
        result = run_on_image(img, entry)
        self.assertFalse(result["ok"])
        self.assertTrue(any("wheel gate" in f for f in result["failures"]), result["failures"])

    def test_rejects_bokeh_limb(self):
        img = Image.new("RGB", (620, 520), "white")
        d = ImageDraw.Draw(img)
        sharp_textured_block(d, (90, 60, 530, 250), fill=(120, 90, 60), stripe=12)
        # Sharp front leg.
        sharp_textured_block(d, (130, 250, 175, 440), fill=(70, 50, 40), stripe=10)
        # Rear leg, then blur that whole limb tile (shallow DOF / bokeh).
        sharp_textured_block(d, (430, 250, 480, 440), fill=(70, 50, 40), stripe=10)
        blurred = img.crop((390, 245, 620, 520)).filter(ImageFilter.GaussianBlur(radius=14))
        img.paste(blurred, (390, 245))
        entry = make_entry(rigging="breakable", parts=["seat", "leg_front", "leg_rear"],
                           prompts={"foreground": "wooden chair",
                                    "parts": ["seat", "front leg", "rear leg"]})
        result = run_on_image(img, entry)
        self.assertFalse(result["ok"], {"failures": result["failures"],
                                        "tiles": result["scores"].get("sharpnessTiles")})
        self.assertTrue(any("sharpness gate" in f for f in result["failures"]), result["failures"])

    def test_rejects_border_crop(self):
        img = Image.new("RGB", (420, 420), "white")
        d = ImageDraw.Draw(img)
        sharp_textured_block(d, (0, 80, 220, 360))
        entry = make_entry()
        result = run_on_image(img, entry)
        self.assertFalse(result["ok"])
        self.assertTrue(any("zero-crop gate" in f for f in result["failures"]), result["failures"])

    def test_rejects_lower_limb_clutter_obstruction(self):
        img = Image.new("RGB", (520, 460), "white")
        d = ImageDraw.Draw(img)
        sharp_textured_block(d, (120, 70, 400, 250))
        sharp_textured_block(d, (135, 250, 175, 390), fill=(70, 50, 40), stripe=10)
        sharp_textured_block(d, (345, 250, 385, 390), fill=(70, 50, 40), stripe=10)
        # Separate foreground clutter fragment next to the lower limbs.
        d.rectangle([430, 360, 465, 395], fill=(40, 40, 40))
        entry = make_entry()
        result = run_on_image(img, entry)
        self.assertFalse(result["ok"])
        self.assertTrue(any("obstruction gate" in f for f in result["failures"]), result["failures"])

    def test_rejects_non_cc0_and_hyper_specific_metadata(self):
        good = make_entry()
        self.assertEqual(pf.metadata_errors(good), [])
        bad_license = make_entry(license="CC BY-SA 4.0")
        self.assertTrue(any("license" in e for e in pf.metadata_errors(bad_license)))
        bad_by = make_entry(license="CC BY 4.0")
        self.assertTrue(any("license" in e for e in pf.metadata_errors(bad_by)))
        bad_specific = make_entry(
            title="Valtra tractor in France in 2021",
            description="Parked in front of a garage",
        )
        errors = pf.metadata_errors(bad_specific)
        self.assertTrue(any("date/year" in e for e in errors), errors)
        self.assertTrue(any("place" in e for e in errors), errors)
        self.assertTrue(any("brand" in e for e in errors), errors)
        self.assertTrue(any("scene/context" in e for e in errors), errors)

    def test_normalizes_to_1024_square_with_uniform_10_percent_margin(self):
        img = Image.new("RGB", (400, 300), "white")
        d = ImageDraw.Draw(img)
        x0, y0, x1, y1 = 50, 60, 230, 220
        cell = 8
        for cy in range(y0, y1, cell):
            for cx in range(x0, x1, cell):
                color = (40, 40, 40) if ((cx - x0) // cell + (cy - y0) // cell) % 2 == 0 else (200, 180, 150)
                d.rectangle([cx, cy, min(cx + cell - 1, x1), min(cy + cell - 1, y1)], fill=color)
        d.rectangle([x0, y0, x1, y1], outline="black", width=3)
        entry = make_entry()
        result = run_on_image(img, entry)
        self.assertTrue(result["ok"], result["failures"])
        normalized = result["normalized"]
        self.assertIsNotNone(normalized)
        self.assertEqual(normalized.size, (1024, 1024))
        arr = np.asarray(normalized)
        fg = (arr < 245).any(axis=2)
        ys, xs = np.nonzero(fg)
        self.assertGreater(len(xs), 0)
        left, top = int(xs.min()), int(ys.min())
        right = 1023 - int(xs.max())
        bottom = 1023 - int(ys.max())
        margin_px = result["scores"]["normalization"]["marginPx"]
        self.assertGreaterEqual(min(left, top, right, bottom), margin_px - 1)
        width = int(xs.max()) - int(xs.min()) + 1
        height = int(ys.max()) - int(ys.min()) + 1
        self.assertLessEqual(max(width, height), 1024 - 2 * margin_px + 1)
        self.assertGreaterEqual(max(width, height), 1024 - 2 * margin_px - 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
