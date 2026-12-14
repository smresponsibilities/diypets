import unittest
from distribution_status import ARCHIVES, GH, RELEASE, REPO, channel, collect, relation, version


class StatusTests(unittest.TestCase):
    def test_numeric_order(self):
        self.assertEqual(relation("0.4.9", "0.4.10"), "behind")
        self.assertEqual(relation("0.4.10", "0.4.9"), "ahead")
        self.assertEqual(relation("0.4.4", "0.4.4"), "current")
        self.assertEqual(relation("0.4.4", None), "unknown")

    def test_reject_nonstable(self):
        for v in ("v0.4.4", "0.4.4-beta", "0.04.4", "", None):
            with self.subTest(v=v), self.assertRaises(ValueError):
                version(v)

    def test_independent_failure(self):
        def unavailable(url):
            raise OSError("offline")
        report = collect(unavailable)
        self.assertEqual(len(report["channels"]), 8)
        self.assertIsNone(report["github_stars"])
        self.assertFalse(report["publication_authorized"])
        self.assertEqual(report["channels"]["winget"]["observation"], "unavailable")
        self.assertEqual(report["channels"]["nix"]["observation"], "unverified")

    def test_release_identity_and_counts(self):
        def fixture(url):
            if url == GH + REPO + "/releases/latest":
                return {"tag_name": "v0.4.4", "draft": False, "prerelease": False,
                        "html_url": RELEASE + "/tag/v0.4.4", "assets": [
                            {"name": a, "browser_download_url": RELEASE + "/download/v0.4.4/" + a,
                             "download_count": 2} for a in ARCHIVES] + [{"name": "checksum", "download_count": 99}]}
            raise OSError()
        row = collect(fixture)["channels"]["github"]
        self.assertEqual(row["downloads"], 6)
        self.assertEqual(row["version"], "0.4.4")

    def test_wrong_release_rejected(self):
        def fixture(url):
            return {"tag_name": "v0.4.4", "draft": False, "prerelease": False,
                    "html_url": "https://github.com/other/repo/releases/tag/v0.4.4"}
        self.assertEqual(collect(fixture)["channels"]["github"]["observation"], "unavailable")

    def test_invalid_version_not_observed(self):
        row = channel("fixture", lambda: {"version": "0.4.4-rc"}, "0.4.4")
        self.assertEqual(row["observation"], "unavailable")

    def test_ahead_not_current(self):
        row = channel("fixture", lambda: {"version": "0.5.0"}, "0.4.4")
        self.assertEqual(row["version_relation"], "ahead")
        self.assertEqual(row["native_acceptance"], "unverified")


if __name__ == "__main__":
    unittest.main()
