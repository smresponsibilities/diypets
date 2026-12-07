import unittest
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
import prepare_winget as w
from validate_winget_output import accept_validation, WARNING_HRESULT
import submit_winget as submit


class WinGetTests(unittest.TestCase):
    def test_semver_not_lexicographic(self):
        self.assertGreater(w.version_key("0.10.0"), w.version_key("0.9.9"))
        for version in ("0.1.2-rc1", "v0.1.2", "0.01.2"):
            with self.assertRaises(ValueError):
                w.version_key(version)

    def test_duplicate_and_downgrade(self):
        entries = [{"type": "dir", "name": "0.4.2"}]
        with patch.object(w, "api", return_value=entries):
            self.assertIsNotNone(w.upstream_state("0.4.2")[1])
            self.assertIsNotNone(w.upstream_state("0.4.1")[1])
        for state in ("open", "closed"):
            found = {"total_count": 1, "incomplete_results": False, "items": [
                {"state": state, "title": "Update DIYPets to 0.4.3", "html_url": "https://github.com/microsoft/winget-pkgs/pull/1"}]}
            with patch.object(w, "api", side_effect=[entries, found]):
                self.assertIsNotNone(w.upstream_state("0.4.3")[1])
        with patch.object(w, "api", side_effect=[entries, {"total_count": 0, "items": [], "incomplete_results": False}, []]):
            self.assertEqual(w.upstream_state("0.4.3"), ("0.4.2", None))

    def test_release_requires_all_assets(self):
        release = {"tag_name": "v0.4.3", "published_at": "2026-12-08T00:00:00Z", "assets": [
            {"name": n, "size": 1, "browser_download_url": f"https://github.com/{w.REPO}/releases/download/v0.4.3/{n}"}
            for n in w.REQUIRED_ASSETS]}
        self.assertEqual(set(w.release_assets(release, "0.4.3")), w.REQUIRED_ASSETS)
        with self.assertRaises(ValueError):
            w.release_assets(dict(release, draft=True), "0.4.3")
        release["assets"].pop()
        with self.assertRaises(ValueError):
            w.release_assets(release, "0.4.3")

    def test_preserve_manifest_dependency_and_aliases(self):
        common = "PackageIdentifier: smresponsibilities.diypets\nPackageVersion: 0.4.2\n"
        installer = common + """ReleaseDate: 2026-12-03
Installers:
  - Architecture: x64
    InstallerType: zip
    NestedInstallerType: portable
    NestedInstallerFiles:
      - RelativeFilePath: diypets.exe
        PortableCommandAlias: diypets
      - RelativeFilePath: diypets-settings.exe
        PortableCommandAlias: diypets-settings
      - RelativeFilePath: diypets-creator.exe
        PortableCommandAlias: diypets-creator
    Dependencies:
      PackageDependencies:
        - PackageIdentifier: Microsoft.VCRedist.2015+.x64
    InstallerUrl: https://example.invalid/old.zip
    InstallerSha256: OLD
"""
        templates = {".installer.yaml": installer, ".locale.en-US.yaml": common + "ReleaseNotesUrl: old\n", ".yaml": common}
        output = w.update_manifests(templates, "0.4.2", "0.4.3", "2026-12-08T00:00:00Z", "https://example.invalid/new.zip", "A"*64)
        self.assertEqual(len(output), 3)
        result = output[w.PACKAGE + ".installer.yaml"]
        self.assertIn(w.VC, result)
        self.assertIn("PackageVersion: 0.4.3", result)
        self.assertIn("InstallerSha256: " + "A"*64, result)
        templates[".installer.yaml"] = installer.replace(w.VC, "wrong")
        with self.assertRaises(ValueError):
            w.update_manifests(templates, "0.4.2", "0.4.3", "2026-12-08", "url", "A"*64)

    def test_direct_head_duplicate(self):
        entries = [{"type": "dir", "name": "0.4.2"}]
        with patch.object(w, "api", side_effect=[entries, {"total_count": 0, "items": [], "incomplete_results": False}, [{"html_url": "https://github.com/microsoft/winget-pkgs/pull/9"}]]):
            self.assertIn("already submitted", w.upstream_state("0.4.3")[1])

    def test_bundle_integrity(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            for suffix in w.SUFFIXES:
                (directory / (w.PACKAGE + suffix)).write_text("fixture")
            before = w.bundle_digest(directory)
            (directory / (w.PACKAGE + ".yaml")).write_text("changed")
            self.assertNotEqual(before, w.bundle_digest(directory))
            (directory / "unexpected.txt").write_text("unexpected")
            with self.assertRaises(ValueError):
                w.bundle_digest(directory)

    def test_legacy_native_warning_policy(self):
        prefix = "Manifest validation succeeded with warnings.\n"
        warnings = [f"Manifest Warning: The schema header URL does not match the expected pattern. Value: # yaml-language-server: $schema=https://aka.ms/winget-manifest.{kind}.1.28.0.schema.json Line: 1, Column: 25 File: {w.PACKAGE}{suffix}" for suffix, kind in w.SCHEMA_TYPES.items()]
        output = prefix + "\n".join(warnings)
        accept_validation(WARNING_HRESULT, output, "v1.11.510")
        accept_validation(WARNING_HRESULT - (1 << 32), output, "v1.11.510")
        accept_validation(0, "Manifest validation succeeded.", "v1.11.510")
        for code, message, version in ((WARNING_HRESULT, output, "v9.0"), (1, output, "v1.11.510"), (WARNING_HRESULT + 1, output, "v1.11.510"), (WARNING_HRESULT, output + "\nManifest Error: bad", "v1.11.510"), (WARNING_HRESULT, prefix + "\n".join([warnings[0]] * 3), "v1.11.510"), (0, output, "v1.11.510")):
            with self.assertRaises(ValueError):
                accept_validation(code, message, version)

    def test_actual_native_ci_warning_fixture(self):
        fixture = json.loads((Path(__file__).parent / "fixtures" / "winget-validation-warning.json").read_text(encoding="utf-8"))
        accept_validation(fixture["exit_code"], fixture["output"], fixture["client"])
        with self.assertRaises(ValueError):
            accept_validation(-1978335191, fixture["output"], fixture["client"])
        with self.assertRaises(ValueError):
            accept_validation(fixture["exit_code"], fixture["output"].replace("defaultLocale", "defaultlocale"), fixture["client"])

    def test_submission_duplicate_does_not_write(self):
        with patch.object(w, "validate_schema"), patch.object(w, "bundle_digest", return_value="abc"), patch.object(w, "upstream_state", return_value=("0.4.2", "already submitted")), patch.object(submit, "api") as api:
            submit.submit(Path("."), "0.4.3", "abc")
            api.assert_not_called()

    def test_tampered_bundle_does_not_write(self):
        with patch.object(w, "validate_schema"), patch.object(w, "bundle_digest", return_value="wrong"), patch.object(submit, "api") as api:
            with self.assertRaises(ValueError):
                submit.submit(Path("."), "0.4.3", "abc")
            api.assert_not_called()


if __name__ == "__main__":
    unittest.main()
