#!/usr/bin/env python3
"""Positive and negative fixture tests for validate_manifest.py.

Run:
  python3 tools/art-trace/test_validate_manifest.py
"""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import validate_manifest as vm  # noqa: E402

MANIFEST_PATH = ROOT / "artwork" / "pilot-manifest.json"


class ManifestValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    def mutated(self):
        return copy.deepcopy(self.doc)

    def test_real_manifest_is_valid_with_ten_clean_sources_and_three_archetypes(self):
        self.assertEqual(vm.validate_manifest(self.doc), [])
        self.assertEqual(len(self.doc["entries"]), 10)
        self.assertEqual({e["archetype"] for e in self.doc["entries"]},
                         {"wheeled", "rigid", "animal"})
        self.assertTrue(all(e["source_type"] in vm.SOURCE_TYPES for e in self.doc["entries"]))
        self.assertTrue(all(e["source_type"] != "procedural" for e in self.doc["entries"]))

    # Negative fixture 1: bad SHA-256.
    def test_rejects_bad_sha256(self):
        doc = self.mutated()
        doc["entries"][0]["sha256"] = "not-a-valid-sha256"
        errors = vm.validate_manifest(doc)
        self.assertTrue(any("sha256" in e for e in errors), errors)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "source.bin"
            path.write_bytes(b"real photo fixture")
            with self.assertRaises(vm.ManifestError):
                vm.verify_file_sha256(path, "0" * 64)

    # Negative fixture 2: non-CC0 license (CC BY-SA).
    def test_rejects_cc_by_sa(self):
        doc = self.mutated()
        doc["entries"][1]["license"] = "CC BY-SA 4.0"
        errors = vm.validate_manifest(doc)
        self.assertTrue(any("license" in e for e in errors), errors)

    # Negative fixture 3: missing source page URL.
    def test_rejects_missing_source_url(self):
        doc = self.mutated()
        doc["entries"][2]["source_page_url"] = ""
        errors = vm.validate_manifest(doc)
        self.assertTrue(any("source_page_url" in e for e in errors), errors)

    # Negative fixture 4: procedural source type.
    def test_rejects_procedural_source_type(self):
        doc = self.mutated()
        doc["entries"][3]["source_type"] = "procedural"
        errors = vm.validate_manifest(doc)
        self.assertTrue(any("source_type" in e for e in errors), errors)


if __name__ == "__main__":
    unittest.main(verbosity=2)
