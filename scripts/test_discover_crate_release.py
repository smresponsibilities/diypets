import unittest
from discover_crate_release import ARCHIVES, REPO, REQUIRED, choose


def release():
    return {"tag_name": "v0.4.4", "draft": False, "prerelease": False, "published_at": "2026-12-08T00:00:00Z",
            "assets": [{"name": name, "browser_download_url": f"https://github.com/{REPO}/releases/download/v0.4.4/{name}",
                        "size": 10, "digest": "sha256:" + "a" * 64} for name in sorted(REQUIRED)]}


class DiscoveryTests(unittest.TestCase):
    def test_new_release(self):
        self.assertEqual(choose(release(), [{"vers": "0.4.1", "yanked": False}])[:2], ("0.4.4", True))

    def test_duplicate_and_rollback(self):
        for v in ("0.4.4", "0.5.0"):
            self.assertFalse(choose(release(), [{"vers": v, "yanked": False}])[1])

    def test_yanked(self):
        with self.assertRaises(ValueError):
            choose(release(), [{"vers": "0.4.4", "yanked": True}])

    def test_draft_prerelease(self):
        for key in ("draft", "prerelease"):
            candidate = release()
            candidate[key] = True
            with self.assertRaises(ValueError):
                choose(candidate, [])

    def test_missing_and_unverified_asset(self):
        candidate = release()
        candidate["assets"].pop()
        with self.assertRaises(ValueError):
            choose(candidate, [])
        candidate = release()
        candidate["assets"][0]["digest"] = None
        with self.assertRaises(ValueError):
            choose(candidate, [])


if __name__ == "__main__":
    unittest.main()
