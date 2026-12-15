//! Explicit, read-only registry metadata checks. No runner polling or installation.
use crate::updates::{InstallMethod, archive, version};
use serde_json::Value;
use std::io::Read;
use std::sync::mpsc;
use std::time::{Duration, Instant};

const MAX_BODY: u64 = 512 * 1024;
const RELEASE: &str = "https://github.com/smresponsibilities/diypets/releases/download";

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Observation {
    Listed,
    NotConfirmed,
    Unavailable,
}

fn endpoint(method: InstallMethod, target: &str) -> Option<String> {
    version(target)?;
    let url = match method {
        InstallMethod::Cargo => "https://index.crates.io/di/yp/diypets".into(),
        InstallMethod::WinGet => format!("https://raw.githubusercontent.com/microsoft/winget-pkgs/master/manifests/s/smresponsibilities/diypets/{target}/smresponsibilities.diypets.installer.yaml"),
        InstallMethod::Scoop => "https://raw.githubusercontent.com/smresponsibilities/diypets-bucket/main/bucket/diypets.json".into(),
        InstallMethod::Homebrew => "https://raw.githubusercontent.com/smresponsibilities/homebrew-tap/main/Formula/diypets.rb".into(),
        InstallMethod::Aur => "https://aur.archlinux.org/rpc/v5/info/diypets-bin".into(),
        InstallMethod::Nix => format!("https://raw.githubusercontent.com/smresponsibilities/diypets/v{target}/flake.nix"),
        InstallMethod::Deb => format!("https://api.github.com/repos/smresponsibilities/diypets/releases/tags/v{target}"),
        _ => return None,
    };
    Some(url)
}

fn digest(value: &str) -> bool {
    value.len() == 64 && value.bytes().all(|b| b.is_ascii_hexdigit())
}

fn asset_url(target: &str, asset: &str) -> String {
    format!("{RELEASE}/v{target}/{asset}")
}

fn one_field<'a>(text: &'a str, prefix: &str) -> Option<&'a str> {
    let mut values = text.lines().filter_map(|line| line.strip_prefix(prefix).map(str::trim));
    let first = values.next()?;
    if first.is_empty() || values.next().is_some() { return None; }
    Some(first)
}

fn quoted(value: &str) -> Option<&str> {
    value.strip_prefix('"')?.strip_suffix('"')
}

fn parse(method: InstallMethod, body: &[u8], target: &str, asset: &str) -> Option<bool> {
    version(target)?;
    let text = std::str::from_utf8(body).ok()?;
    let result = match method {
        InstallMethod::Cargo => {
            let mut found = None;
            let mut count = 0;
            for line in text.lines().filter(|s| !s.is_empty()) {
                let row: Value = serde_json::from_str(line).ok()?;
                if row["name"].as_str()? != "diypets" { return None; }
                let v = row["vers"].as_str()?;
                let yanked = row["yanked"].as_bool()?;
                if v == target {
                    if found.is_some() || !digest(row["cksum"].as_str()?) { return None; }
                    found = Some(!yanked);
                }
                count += 1;
            }
            if count == 0 { return None; }
            found.unwrap_or(false)
        }
        InstallMethod::WinGet => {
            if asset != "diypets-x86_64-pc-windows-msvc.zip"
                || text.lines().filter(|line| *line == "Installers:").count() != 1
                || text.lines().filter(|line| line.starts_with("  - ")).count() != 1
                || one_field(text, "PackageIdentifier:")? != "smresponsibilities.diypets"
                || one_field(text, "  - Architecture:")? != "x64" { return None; }
            let v = one_field(text, "PackageVersion:")?;
            version(v)?;
            if one_field(text, "    InstallerUrl:")? != asset_url(v, asset)
                || !digest(one_field(text, "    InstallerSha256:")?) { return None; }
            v == target
        }
        InstallMethod::Scoop => {
            let row: Value = serde_json::from_slice(body).ok()?;
            let v = row["version"].as_str()?;
            version(v)?;
            if asset != "diypets-x86_64-pc-windows-msvc.zip"
                || row["architecture"]["64bit"]["url"].as_str()? != asset_url(v, asset)
                || !digest(row["architecture"]["64bit"]["hash"].as_str()?) { return None; }
            v == target
        }
        InstallMethod::Homebrew => {
            if text.lines().filter(|line| *line == "class Diypets < Formula").count() != 1 { return None; }
            let v = quoted(one_field(text, "  version ")?)?;
            version(v)?;
            if !matches!(asset, "diypets-aarch64-apple-darwin.tar.gz" | "diypets-x86_64-unknown-linux-gnu.tar.gz") { return None; }
            let expected = asset_url(v, asset);
            let mut count = 0;
            let mut lines = text.lines();
            while let Some(line) = lines.next() {
                if let Some(url) = line.trim().strip_prefix("url ").and_then(quoted)
                    && url == expected {
                    if !digest(lines.next()?.trim().strip_prefix("sha256 ").and_then(quoted)?) { return None; }
                    count += 1;
                }
            }
            if count != 1 { return None; }
            v == target
        }
        InstallMethod::Nix => {
            if asset != "diypets-x86_64-unknown-linux-gnu.tar.gz" { return None; }
            // Inspect the official tagged flake only. Do not interpret Nix,
            // execute it, or imply that nixpkgs or a user's profile is current.
            if one_field(text, "            pname = ")? != "\"diypets\";"
                || !text.lines().any(|l| l.trim() == "systems = [ \"x86_64-linux\" \"aarch64-darwin\" \"x86_64-darwin\" ];") {
                return None;
            }
            let field = one_field(text, "            version = ")?;
            if field == "(builtins.fromTOML (builtins.readFile ./Cargo.toml)).package.version;" {
                // The caller must also verify the exact tag's Cargo manifest.
                true
            } else {
                let v = quoted(field.strip_suffix(';')?)?;
                version(v)?;
                v == target
            }
        }
        InstallMethod::Deb => {
            if asset != "diypets-x86_64-unknown-linux-gnu.tar.gz" { return None; }
            let row: Value = serde_json::from_slice(body).ok()?;
            if row["tag_name"].as_str()? != format!("v{target}")
                || row["html_url"].as_str()? != format!("https://github.com/smresponsibilities/diypets/releases/tag/v{target}")
                || row["draft"].as_bool()? || row["prerelease"].as_bool()? { return None; }
            let name = format!("diypets_{target}-1_amd64.deb");
            let checksum = format!("{name}.sha256");
            let assets = row["assets"].as_array()?;
            let mut present = 0;
            for expected in [&name, &checksum] {
                let mut matches = assets.iter().filter(|a| a["name"].as_str() == Some(expected.as_str()));
                if let Some(a) = matches.next() {
                    if matches.next().is_some() || a["browser_download_url"].as_str()? != asset_url(target, expected)
                        || a["state"].as_str()? != "uploaded"
                        || a["size"].as_u64()? == 0
                        || !digest(a["digest"].as_str()?.strip_prefix("sha256:")?) { return None; }
                    present += 1;
                }
            }
            present == 2
        }
        InstallMethod::Aur => {
            let row: Value = serde_json::from_slice(body).ok()?;
            if row["version"].as_u64()? != 5 || row["type"].as_str()? != "multiinfo" { return None; }
            let results = row["results"].as_array()?;
            if row["resultcount"].as_u64()? != results.len() as u64 { return None; }
            match results.as_slice() {
                [] => false,
                [item] if item["Name"].as_str()? == "diypets-bin" => {
                    let (v, rel) = item["Version"].as_str()?.rsplit_once('-')?;
                    version(v)?;
                    if rel.is_empty() || !rel.split('.').all(|n| !n.is_empty() && n.bytes().all(|b| b.is_ascii_digit())) { return None; }
                    v == target
                }
                _ => return None,
            }
        }
        _ => return None,
    };
    Some(result)
}

fn cargo_manifest_matches(body: &[u8], target: &str) -> bool {
    let Ok(text) = std::str::from_utf8(body) else { return false; };
    let Ok(value) = toml::from_str::<toml::Value>(text) else { return false; };
    value.get("package").and_then(|p| p.get("name")).and_then(toml::Value::as_str) == Some("diypets")
        && value.get("package").and_then(|p| p.get("version")).and_then(toml::Value::as_str) == Some(target)
}

fn query(url: &str, method: InstallMethod, target: &str, asset: &str) -> Observation {
    let agent = ureq::AgentBuilder::new().redirects(0)
        .timeout_connect(Duration::from_secs(3)).timeout(Duration::from_secs(5)).build();
    match agent.get(url).set("User-Agent", "diypets-package-source-check").call() {
        Ok(response) if response.status() == 200 => {
            let mut body = Vec::new();
            if response.into_reader().take(MAX_BODY + 1).read_to_end(&mut body).is_err()
                || body.len() as u64 > MAX_BODY { return Observation::Unavailable; }
            match parse(method, &body, target, asset) {
                Some(true) if method == InstallMethod::Nix => {
                    let manifest = format!("https://raw.githubusercontent.com/smresponsibilities/diypets/v{target}/Cargo.toml");
                    match agent.get(&manifest).set("User-Agent", "diypets-package-source-check").call() {
                        Ok(response) if response.status() == 200 => {
                            let mut bytes = Vec::new();
                            if response.into_reader().take(MAX_BODY + 1).read_to_end(&mut bytes).is_ok()
                                && bytes.len() as u64 <= MAX_BODY && cargo_manifest_matches(&bytes, target) {
                                Observation::Listed
                            } else { Observation::Unavailable }
                        }
                        Err(ureq::Error::Status(404, _)) => Observation::NotConfirmed,
                        _ => Observation::Unavailable,
                    }
                }
                Some(true) => Observation::Listed,
                Some(false) => Observation::NotConfirmed,
                None => Observation::Unavailable,
            }
        }
        Err(ureq::Error::Status(404, _)) => Observation::NotConfirmed,
        _ => Observation::Unavailable,
    }
}

type Pending = (InstallMethod, String, mpsc::Receiver<Observation>);
type ResultEntry = (InstallMethod, String, Instant, Observation);

#[derive(Default)]
pub struct RegistryCheck {
    pending: Option<Pending>,
    results: Vec<ResultEntry>,
    last_attempt: Option<Instant>,
}

impl RegistryCheck {
    pub fn supports(&self, method: InstallMethod) -> bool {
        method.supported() && archive().is_some() && endpoint(method, "0.0.0").is_some()
    }

    pub fn busy(&self) -> bool { self.pending.is_some() }

    pub fn poll(&mut self) {
        let Some((method, target, receiver)) = self.pending.as_ref() else { return; };
        let result = match receiver.try_recv() {
            Ok(v) => v,
            Err(mpsc::TryRecvError::Empty) => return,
            Err(mpsc::TryRecvError::Disconnected) => Observation::Unavailable,
        };
        self.results.retain(|(m, _, _, _)| m != method);
        self.results.push((*method, target.clone(), Instant::now(), result));
        self.pending = None;
    }

    fn result(&self, method: InstallMethod, target: &str) -> Option<&ResultEntry> {
        self.results.iter().find(|(m, v, at, _)| *m == method && v == target && at.elapsed() < Duration::from_secs(60))
    }

    pub fn can_start(&self, method: InstallMethod, target: &str) -> bool {
        self.supports(method) && version(target).is_some() && !self.busy()
            && self.result(method, target).is_none()
            && self.last_attempt.is_none_or(|at| at.elapsed() >= Duration::from_secs(5))
    }

    pub fn start(&mut self, method: InstallMethod, target: &str) {
        if !self.can_start(method, target) { return; }
        let (Some(url), Some(asset)) = (endpoint(method, target), archive()) else { return; };
        let target = target.to_owned();
        let request_target = target.clone();
        let (tx, rx) = mpsc::channel();
        self.last_attempt = Some(Instant::now());
        if std::thread::Builder::new().name("diypets-registry".into()).spawn(move || {
            let _ = tx.send(query(&url, method, &request_target, asset));
        }).is_ok() {
            self.pending = Some((method, target, rx));
        }
    }

    pub fn status(&self, method: InstallMethod, target: &str) -> Option<&'static str> {
        if self.pending.as_ref().is_some_and(|(m, v, _)| *m == method && v == target) {
            return Some("Checking package source...");
        }
        self.result(method, target).map(|(_, _, _, result)| match result {
            Observation::Listed if method == InstallMethod::Nix => "Official tagged flake and Cargo version found. Build and profile availability not verified.",
            Observation::Listed if method == InstallMethod::Deb => "Official release DEB and checksum metadata found. APT availability and installability not verified.",
            Observation::Listed => "Version listed in source metadata. Installability not verified.",
            Observation::NotConfirmed => "This version is not confirmed in the package source; it may lag GitHub.",
            Observation::Unavailable => "Package source check unavailable. Check your package manager manually.",
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    const WIN: &str = "diypets-x86_64-pc-windows-msvc.zip";
    const MAC: &str = "diypets-aarch64-apple-darwin.tar.gz";
    const V: &str = "0.4.4";

    #[test]
    fn cargo_exact_non_yanked() {
        let mut row = json!({"name":"diypets","vers":V,"yanked":false,"cksum":"a".repeat(64)});
        let check = |v: &Value| parse(InstallMethod::Cargo, v.to_string().as_bytes(), V, WIN);
        assert_eq!(check(&row), Some(true));
        row["yanked"] = json!(true);
        assert_eq!(check(&row), Some(false));
        row["name"] = json!("other");
        assert_eq!(check(&row), None);
        row["name"] = json!("diypets");
        let duplicate = format!("{row}\n{row}");
        assert_eq!(parse(InstallMethod::Cargo, duplicate.as_bytes(), V, WIN), None);
        row["vers"] = json!("0.4.3");
        assert_eq!(check(&row), Some(false));
    }

    #[test]
    fn exact_win_get_and_scoop() {
        let url = asset_url(V, WIN);
        let hash = "a".repeat(64);
        let manifest = format!("PackageIdentifier: smresponsibilities.diypets\nPackageVersion: {V}\nInstallers:\n  - Architecture: x64\n    InstallerUrl: {url}\n    InstallerSha256: {hash}\n        - PackageIdentifier: Microsoft.VCRedist.2015+.x64\n");
        let check = |s: &str| parse(InstallMethod::WinGet, s.as_bytes(), V, WIN);
        assert_eq!(check(&manifest), Some(true));
        assert_eq!(check(&manifest.replace("smresponsibilities.diypets","other")), None);
        assert_eq!(check(&manifest.replace("x64\n","arm64\n")), None);
        assert_eq!(check(&manifest.replace(&url, "https://example.com/file")), None);
        assert_eq!(check(&format!("{manifest}  - Architecture: arm64\n")), None);
        let mut scoop = json!({"version":V,"architecture":{"64bit":{"url":url,"hash":hash}}});
        let check = |v: &Value| parse(InstallMethod::Scoop, v.to_string().as_bytes(), V, WIN);
        assert_eq!(check(&scoop), Some(true));
        scoop["architecture"]["64bit"]["hash"] = json!("invalid");
        assert_eq!(check(&scoop), None);
    }

    #[test]
    fn brew_and_aur_identity() {
        let formula = format!("class Diypets < Formula\n  version \"{V}\"\n  on_macos do\n    on_arm do\n      url \"{}\"\n      sha256 \"{}\"\n    end\n  end\nend\n", asset_url(V, MAC), "a".repeat(64));
        assert_eq!(parse(InstallMethod::Homebrew, formula.as_bytes(), V, MAC), Some(true));
        assert_eq!(parse(InstallMethod::Homebrew, formula.as_bytes(), "0.4.5", MAC), Some(false));
        assert_eq!(parse(InstallMethod::Homebrew, formula.replace("class Diypets", "class Other").as_bytes(), V, MAC), None);
        let mut aur = json!({"version":5,"type":"multiinfo","resultcount":1,"results":[{"Name":"diypets-bin","Version":"0.4.4-1"}]});
        let check = |v: &Value| parse(InstallMethod::Aur, v.to_string().as_bytes(), V, MAC);
        assert_eq!(check(&aur), Some(true));
        aur["results"][0]["Version"] = json!("0.4.3-1");
        assert_eq!(check(&aur), Some(false));
        aur["results"][0]["Name"] = json!("other");
        assert_eq!(check(&aur), None);
        aur["resultcount"] = json!(0);
        aur["results"] = json!([]);
        assert_eq!(check(&aur), Some(false));
    }

    // Exercise the actual HTTP boundary, not only the JSON parser.
    fn exchange(status: &str, headers: &str, body: &str) -> Observation {
        use std::io::{BufRead, BufReader, Write};
        use std::net::TcpListener;
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        listener.set_nonblocking(true).unwrap();
        let url = format!("http://{}/registry", listener.local_addr().unwrap());
        let response = format!("HTTP/1.1 {status}\r\nConnection: close\r\nContent-Length: {}\r\n{headers}\r\n{body}", body.len());
        let server = std::thread::spawn(move || {
            let deadline = Instant::now() + Duration::from_secs(6);
            let mut stream = loop {
                match listener.accept() {
                    Ok((stream, _)) => break stream,
                    Err(e) if e.kind() == std::io::ErrorKind::WouldBlock && Instant::now() < deadline => std::thread::sleep(Duration::from_millis(5)),
                    Err(e) => panic!("fixture accept: {e}"),
                }
            };
            stream.set_nonblocking(false).unwrap();
            stream.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
            let mut reader = BufReader::new(&mut stream);
            let mut line = String::new();
            reader.read_line(&mut line).unwrap();
            assert!(line.starts_with("GET /registry "));
            loop {
                line.clear();
                assert!(reader.read_line(&mut line).unwrap() > 0);
                if line == "\r\n" { break; }
            }
            drop(reader);
            // A deliberately oversized body may cause the client to close early.
            let _ = stream.write_all(response.as_bytes());
        });
        let result = query(&url, InstallMethod::Cargo, V, WIN);
        server.join().unwrap();
        result
    }

    #[test]
    fn http_registry_contract() {
        let body = json!({"name":"diypets","vers":V,"yanked":false,"cksum":"a".repeat(64)}).to_string();
        assert_eq!(exchange("200 OK", "", &body), Observation::Listed);
        assert_eq!(exchange("200 OK", "", &body.replace(V,"0.4.3")), Observation::NotConfirmed);
        assert_eq!(exchange("404 Not Found", "", ""), Observation::NotConfirmed);
        assert_eq!(exchange("429 Too Many Requests", "", ""), Observation::Unavailable);
        assert_eq!(exchange("302 Found", "Location: https://example.invalid/\r\n", ""), Observation::Unavailable);
        assert_eq!(exchange("200 OK", "", "not json"), Observation::Unavailable);
        let oversized = format!("{body}\n{}", " ".repeat(MAX_BODY as usize));
        assert_eq!(exchange("200 OK", "", &oversized), Observation::Unavailable);
    }

    #[test]
    #[ignore = "requires public registry HTTPS"]
    fn public_cargo_source_contract() {
        let url = endpoint(InstallMethod::Cargo, V).unwrap();
        let result = query(&url, InstallMethod::Cargo, V, WIN);
        assert!(matches!(result, Observation::Listed | Observation::NotConfirmed), "public Cargo index response could not be validated");
        let absent = query(&url, InstallMethod::Cargo, "999.0.0", WIN);
        assert_eq!(absent, Observation::NotConfirmed);
        println!("Verified public Cargo sparse index response: {V} {result:?}; 999.0.0 not confirmed");
    }

    #[test]
    fn official_nix_and_deb_sources() {
        let linux = "diypets-x86_64-unknown-linux-gnu.tar.gz";
        let flake = "      systems = [ \"x86_64-linux\" \"aarch64-darwin\" \"x86_64-darwin\" ];\n            pname = \"diypets\";\n            version = \"0.4.4\";\n";
        assert_eq!(parse(InstallMethod::Nix, flake.as_bytes(), V, linux), Some(true));
        assert_eq!(parse(InstallMethod::Nix, flake.as_bytes(), "0.4.5", linux), Some(false));
        let derived = flake.replace("\"0.4.4\";", "(builtins.fromTOML (builtins.readFile ./Cargo.toml)).package.version;");
        assert_eq!(parse(InstallMethod::Nix, derived.as_bytes(), V, linux), Some(true));
        assert_eq!(parse(InstallMethod::Nix, flake.replace("pname = \"diypets\"", "pname = \"other\"").as_bytes(), V, linux), None);
        assert_eq!(parse(InstallMethod::Nix, flake.as_bytes(), V, WIN), None);
        assert!(cargo_manifest_matches(b"[package]\nname=\"diypets\"\nversion=\"0.4.4\"\n", V));
        assert!(!cargo_manifest_matches(b"[package]\nname=\"other\"\nversion=\"0.4.4\"\n", V));
        assert!(!cargo_manifest_matches(b"[package]\nname=\"diypets\"\nversion=\"0.4.3\"\n", V));
        let name = format!("diypets_{V}-1_amd64.deb");
        let checksum = format!("{name}.sha256");
        let mut release = json!({"tag_name":format!("v{V}"),"html_url":format!("https://github.com/smresponsibilities/diypets/releases/tag/v{V}"),"draft":false,"prerelease":false,"assets":[]});
        let check = |v: &Value| parse(InstallMethod::Deb,v.to_string().as_bytes(),V,linux);
        assert_eq!(check(&release),Some(false));
        for a in [&name, &checksum] {
            release["assets"].as_array_mut().unwrap().push(json!({"name":a,"browser_download_url":asset_url(V,a),"state":"uploaded","size":1,"digest":format!("sha256:{}", "a".repeat(64))}));
        }
        assert_eq!(check(&release),Some(true));
        let mut bad = release.clone();
        bad["assets"][0]["browser_download_url"] = json!("https://example.invalid/deb");
        assert_eq!(check(&bad),None);
        bad = release.clone();
        bad["assets"][0]["digest"] = json!("invalid");
        assert_eq!(check(&bad),None);
        bad = release.clone();
        bad["prerelease"] = json!(true);
        assert_eq!(check(&bad),None);
        let duplicate = release["assets"][0].clone();
        release["assets"].as_array_mut().unwrap().push(duplicate);
        assert_eq!(check(&release),None);
    }

    #[test]
    fn no_untrusted_url_and_result_scoping() {
        assert!(endpoint(InstallMethod::WinGet, "../other").is_none());
        assert!(endpoint(InstallMethod::Nix, V).unwrap().ends_with("/v0.4.4/flake.nix"));
        assert!(endpoint(InstallMethod::Deb, "../other").is_none());
        let mut state = RegistryCheck::default();
        let (tx, rx) = mpsc::channel();
        state.pending = Some((InstallMethod::Cargo, V.into(), rx));
        assert!(state.busy());
        assert_eq!(state.status(InstallMethod::Homebrew, V), None);
        assert!(state.status(InstallMethod::Cargo, V).is_some());
        tx.send(Observation::Listed).unwrap();
        state.poll();
        assert!(!state.busy());
        assert!(state.status(InstallMethod::Cargo, V).is_some());
        assert_eq!(state.status(InstallMethod::Cargo, "0.4.5"), None);
        assert!(!state.can_start(InstallMethod::Cargo, V));
    }
}
