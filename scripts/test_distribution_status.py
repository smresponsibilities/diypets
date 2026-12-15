import unittest
import base64
import json
from distribution_status import ARCHIVES, GH, RELEASE, REPO, channel, collect, relation, version, release_digests, match_manifest_digests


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
        self.assertEqual(report["channels"]["nix"]["observation"], "unavailable")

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

    def test_manifest_digest_binding(self):
        names = sorted(ARCHIVES)
        assets = [{"name": a, "browser_download_url": RELEASE+"/download/v0.4.4/"+a,
                   "digest": "sha256:"+str(i+1)*64} for i,a in enumerate(names)]
        obj = {"tag_name":"v0.4.4","html_url":RELEASE+"/tag/v0.4.4",
               "draft":False,"prerelease":False,"assets":assets}
        expected = release_digests(obj,"0.4.4")
        self.assertEqual(match_manifest_digests(expected,{names[0]:"1"*64}),"matched_release_metadata")
        for bad in ({names[0]:"2"*64}, {"other.zip":"1"*64}, {names[0]:"bad"}, {}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                match_manifest_digests(expected,bad)
        assets[0].pop("digest")
        self.assertEqual(match_manifest_digests(release_digests(obj,"0.4.4"),{names[0]:"1"*64}),"unverified_missing_release_digest")
        assets[0]["browser_download_url"] = "https://example.com/"+names[0]
        with self.assertRaises(ValueError):
            release_digests(obj,"0.4.4")

    def test_registry_integrity_independent(self):
        win = "diypets-x86_64-pc-windows-msvc.zip"
        path = "manifests/s/smresponsibilities/diypets"
        digest = "a"*64
        manifest = "\n".join(["PackageIdentifier: smresponsibilities.diypets","PackageVersion: 0.4.4",
            "Installers:","  - Architecture: x64","    InstallerUrl: "+RELEASE+"/download/v0.4.4/"+win,
            "    InstallerSha256: "+digest.upper(),"    Dependencies:",
            "      PackageDependencies:","        - PackageIdentifier: Microsoft.VCRedist.2015+.x64"])
        scoop = {"version":"0.4.4","architecture":{"64bit":{"url":RELEASE+"/download/v0.4.4/"+win,"hash":"b"*64}}}
        def file(p, body):
            return {"path":p,"encoding":"base64","content":base64.b64encode(body.encode()).decode()}
        def fixture(url):
            if url==GH+REPO+"/releases/latest":
                return {"tag_name":"v0.4.4","draft":False,"prerelease":False,"html_url":RELEASE+"/tag/v0.4.4",
                    "assets":[{"name":a,"browser_download_url":RELEASE+"/download/v0.4.4/"+a,"download_count":0,"digest":"sha256:"+digest} for a in ARCHIVES]}
            if url==GH+"microsoft/winget-pkgs/contents/"+path:
                return [{"name":"0.4.4","type":"dir","path":path+"/0.4.4"}]
            if url==GH+"microsoft/winget-pkgs/contents/"+path+"/0.4.4/smresponsibilities.diypets.installer.yaml":
                return file(path+"/0.4.4/smresponsibilities.diypets.installer.yaml",manifest)
            if url==GH+"smresponsibilities/diypets-bucket/contents/bucket/diypets.json":
                return file("bucket/diypets.json",json.dumps(scoop))
            raise OSError()
        rows=collect(fixture)["channels"]
        self.assertEqual(rows["winget"]["asset_integrity"],"matched_release_metadata")
        self.assertEqual(rows["scoop"]["observation"],"unavailable")
        scoop["architecture"]["64bit"]["hash"]=digest
        self.assertEqual(collect(fixture)["channels"]["scoop"]["asset_integrity"],"matched_release_metadata")
        original = manifest
        for manifest in (original.replace("PackageIdentifier: smresponsibilities.diypets","PackageIdentifier: other.package",1),
                         original+"\nPackageIdentifier: other.package",
                         original+"\n  - Architecture: arm64",
                         original.replace("    InstallerUrl:", "        InstallerUrl:",1)):
            self.assertEqual(collect(fixture)["channels"]["winget"]["observation"],"unavailable")
        manifest = original
        self.assertEqual(collect(fixture)["channels"]["winget"]["asset_integrity"],"matched_release_metadata")

    def test_homebrew_both_platforms(self):
        digest = "a"*64
        names = sorted(a for a in ARCHIVES if not a.endswith(".zip"))
        urls = [RELEASE+"/download/v0.4.4/"+a for a in names]
        formula = 'class Diypets < Formula\n  version "0.4.4"\n' + "".join(
            '  url "'+url+'"\n  sha256 "'+digest+'"\n' for url in urls) + "end\n"
        def fixture(url):
            if url == GH+REPO+"/releases/latest":
                return {"tag_name":"v0.4.4","draft":False,"prerelease":False,"html_url":RELEASE+"/tag/v0.4.4",
                    "assets":[{"name":a,"browser_download_url":RELEASE+"/download/v0.4.4/"+a,"download_count":0,"digest":"sha256:"+digest} for a in ARCHIVES]}
            if url == GH+"smresponsibilities/homebrew-tap/contents/Formula/diypets.rb":
                return {"path":"Formula/diypets.rb","encoding":"base64","content":base64.b64encode(formula.encode()).decode()}
            raise OSError()
        self.assertEqual(collect(fixture)["channels"]["homebrew"]["asset_integrity"],"matched_release_metadata")
        formula = formula.replace(digest, "b"*64, 1)
        self.assertEqual(collect(fixture)["channels"]["homebrew"]["observation"],"unavailable")

    def test_official_tagged_flake_and_deb(self):
        digest = "a"*64
        v = "0.4.4"
        name = "diypets_0.4.4-1_amd64.deb"
        assets = [{"name": a, "browser_download_url": RELEASE+"/download/v"+v+"/"+a,
                   "download_count":0, "digest":"sha256:"+digest} for a in ARCHIVES]
        flake = '            pname = "diypets";\n            version = "0.4.1";\n'
        manifest = '[package]\nname="diypets"\nversion="0.4.4"\n'
        def file(path, body):
            return {"path":path,"encoding":"base64","content":base64.b64encode(body.encode()).decode()}
        def fixture(url):
            if url==GH+REPO+"/releases/latest":
                return {"tag_name":"v"+v,"draft":False,"prerelease":False,
                        "html_url":RELEASE+"/tag/v"+v,"assets":assets}
            if url==GH+REPO+"/contents/flake.nix?ref=v"+v:
                return file("flake.nix",flake)
            if url==GH+REPO+"/contents/Cargo.toml?ref=v"+v:
                return file("Cargo.toml",manifest)
            raise OSError()
        rows=collect(fixture)["channels"]
        self.assertEqual(rows["nix"]["version_relation"],"behind")
        self.assertEqual(rows["ubuntu_deb"]["approval"],"not_listed")
        flake=flake.replace('"0.4.1"','(builtins.fromTOML (builtins.readFile ./Cargo.toml)).package.version')
        for a in [name,name+".sha256"]:
            assets.append({"name":a,"browser_download_url":RELEASE+"/download/v"+v+"/"+a,
                           "state":"uploaded","size":12,"digest":"sha256:"+digest})
        rows=collect(fixture)["channels"]
        self.assertEqual(rows["nix"]["version_relation"],"current")
        self.assertEqual(rows["ubuntu_deb"]["approval"],"official_release_asset")
        assets[-1]["digest"]="invalid"
        self.assertEqual(collect(fixture)["channels"]["ubuntu_deb"]["observation"],"unavailable")
        manifest=manifest.replace('name="diypets"','name="other"')
        self.assertEqual(collect(fixture)["channels"]["nix"]["observation"],"unavailable")

    def test_ahead_not_current(self):
        row = channel("fixture", lambda: {"version": "0.5.0"}, "0.4.4")
        self.assertEqual(row["version_relation"], "ahead")
        self.assertEqual(row["native_acceptance"], "unverified")


if __name__ == "__main__":
    unittest.main()
