//! Shared, read-only release discovery. No executable downloads or shell commands.
use serde::{Deserialize, Serialize};
use std::fs;
use std::io::{Read, Write};
use std::sync::atomic::{AtomicU64, Ordering};
use std::path::{Path, PathBuf};
use std::sync::mpsc;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const API: &str = "https://api.github.com/repos/smresponsibilities/diypets/releases/latest";
const RELEASES: &str = "https://github.com/smresponsibilities/diypets/releases";
const DAY: u64 = 86400;
const MAX_BODY: u64 = 512 * 1024;
pub const CURRENT: &str = env!("CARGO_PKG_VERSION");
pub const INSTRUCTIONS: &str = "https://github.com/smresponsibilities/diypets#update-reminders";

/// User-confirmed installation method, not an ownership or availability claim.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum InstallMethod {
    #[default]
    Unknown,
    WinGet,
    Scoop,
    Homebrew,
    Cargo,
    Aur,
    Nix,
    Deb,
    Archive,
}

impl InstallMethod {
    pub const ALL: [Self; 9] = [
        Self::Unknown, Self::WinGet, Self::Scoop, Self::Homebrew, Self::Cargo,
        Self::Aur, Self::Nix, Self::Deb, Self::Archive,
    ];

    pub fn label(self) -> &'static str {
        match self {
            Self::Unknown => "Not sure",
            Self::WinGet => "WinGet",
            Self::Scoop => "Scoop",
            Self::Homebrew => "Homebrew",
            Self::Cargo => "Cargo",
            Self::Aur => "AUR",
            Self::Nix => "Nix",
            Self::Deb => "DEB",
            Self::Archive => "Archive / installer",
        }
    }

    pub fn supported(self) -> bool {
        match self {
            Self::WinGet | Self::Scoop => cfg!(windows),
            Self::Homebrew => cfg!(any(target_os = "macos", target_os = "linux")),
            Self::Aur | Self::Nix | Self::Deb => cfg!(target_os = "linux"),
            _ => true,
        }
    }

    /// Static, package-scoped text only. Never executed by DIYPets.
    pub fn command(self) -> Option<&'static str> {
        if !self.supported() { return None; }
        match self {
            Self::WinGet => Some("winget upgrade --id smresponsibilities.diypets --exact"),
            Self::Scoop => Some("scoop update diypets"),
            Self::Homebrew => Some("brew upgrade smresponsibilities/diypets/diypets"),
            Self::Cargo => Some("cargo install diypets --locked"),
            _ => None,
        }
    }

    pub fn guidance(self) -> &'static str {
        match self {
            Self::Unknown => "Identify your original installer before upgrading. Do not mix installation methods.",
            Self::Aur => "Check the installed AUR package and use its original helper or reviewed PKGBUILD. Availability is not verified.",
            Self::Nix => "Check the official tagged flake, then inspect your profile or declarative configuration. Nixpkgs and build availability are not verified.",
            Self::Deb => "Check for an official release DEB, then confirm your original APT repository or DEB provider. APT availability is not verified.",
            Self::Archive => "Use the matching official release archive or original installer. Verify the published checksum first.",
            _ => "Check your package manager's available version before running this command; its release may lag behind GitHub.",
        }
    }
}

fn now() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_secs()
}

pub(crate) fn version(s: &str) -> Option<[u64; 3]> {
    let mut parts = s.split('.');
    let mut v = [0; 3];
    for item in &mut v {
        let part = parts.next()?;
        if part.is_empty() || (part.len() > 1 && part.starts_with('0'))
            || !part.bytes().all(|b| b.is_ascii_digit()) {
            return None;
        }
        *item = part.parse().ok()?;
    }
    if parts.next().is_some() { return None; }
    Some(v)
}

pub(crate) fn archive() -> Option<&'static str> {
    match (std::env::consts::OS, std::env::consts::ARCH) {
        ("windows", "x86_64") => Some("diypets-x86_64-pc-windows-msvc.zip"),
        ("macos", "aarch64") => Some("diypets-aarch64-apple-darwin.tar.gz"),
        ("linux", "x86_64") => Some("diypets-x86_64-unknown-linux-gnu.tar.gz"),
        _ => None,
    }
}

#[derive(Deserialize)]
struct Asset {
    name: String,
    browser_download_url: String,
}

#[derive(Deserialize)]
struct Release {
    tag_name: String,
    html_url: String,
    draft: bool,
    prerelease: bool,
    assets: Vec<Asset>,
}

fn parse_release(body: &[u8], target: Option<&str>) -> Option<String> {
    let r: Release = serde_json::from_slice(body).ok()?;
    let v = r.tag_name.strip_prefix('v')?;
    version(v)?;
    if r.draft || r.prerelease || r.html_url != format!("{RELEASES}/tag/v{v}") {
        return None;
    }
    let target = target?;
    for name in [target.to_owned(), format!("{target}.sha256")] {
        let mut matching = r.assets.iter().filter(|a| a.name == name);
        let a = matching.next()?;
        if matching.next().is_some()
            || a.browser_download_url != format!("{RELEASES}/download/v{v}/{name}") {
            return None;
        }
    }
    Some(v.to_owned())
}

pub fn release_url(v: &str) -> Option<String> {
    version(v)?;
    Some(format!("{RELEASES}/tag/v{v}"))
}

#[derive(Clone, Deserialize, Serialize, Default)]
#[serde(default)]
struct Cache {
    checked: u64,
    attempted: u64,
    next_check: u64,
    latest: Option<String>,
    etag: Option<String>,
    failures: u32,
}

#[derive(Clone, Deserialize, Serialize)]
#[serde(default)]
struct Preferences {
    enabled: bool,
    skipped: Option<String>,
    snooze_until: u64,
    snoozed_version: Option<String>,
}
impl Default for Preferences {
    fn default() -> Self {
        Self { enabled: true, skipped: None, snooze_until: 0, snoozed_version: None }
    }
}

#[derive(Deserialize, Serialize, Default)]
struct Notice {
    version: String,
    at: u64,
}

fn read<T: serde::de::DeserializeOwned + Default>(path: &Path) -> T {
    let mut body = Vec::new();
    let Ok(file) = fs::File::open(path) else { return T::default(); };
    if file.take(8193).read_to_end(&mut body).is_err() || body.len() > 8192 {
        return T::default();
    }
    serde_json::from_slice(&body).unwrap_or_default()
}

// First launch defaults to enabled. Unreadable or corrupt existing
// preferences must not silently opt the user back into network requests.
fn read_preferences(path: &Path) -> Preferences {
    let file = match fs::File::open(path) {
        Ok(file) => file,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Preferences::default(),
        Err(_) => return Preferences { enabled: false, ..Preferences::default() },
    };
    let mut body = Vec::new();
    if file.take(8193).read_to_end(&mut body).is_ok() && body.len() <= 8192
        && let Ok(prefs) = serde_json::from_slice::<Preferences>(&body)
    {
        return prefs;
    }
    Preferences { enabled: false, ..Preferences::default() }
}

// Keep the previous complete record intact if creating, flushing or replacing
// a file fails. No fallback may truncate the destination in place.
fn save<T: Serialize>(path: &Path, value: &T) -> bool {
    static SERIAL: AtomicU64 = AtomicU64::new(0);
    let Some(parent) = path.parent() else { return false; };
    if fs::create_dir_all(parent).is_err() { return false; }
    let Ok(body) = serde_json::to_vec(value) else { return false; };
    let temp = path.with_extension(format!("{}.{}.tmp", std::process::id(), SERIAL.fetch_add(1, Ordering::Relaxed)));
    let Ok(mut file) = fs::OpenOptions::new().write(true).create_new(true).open(&temp) else { return false; };
    let ready = file.write_all(&body).and_then(|()| file.sync_all()).is_ok();
    drop(file);
    let replaced = ready && fs::rename(&temp, path).is_ok();
    if !replaced { let _ = fs::remove_file(&temp); }
    replaced
}

struct Lease(PathBuf);
impl Lease {
    fn acquire(dir: &Path, name: &str) -> Option<Self> {
        fs::create_dir_all(dir).ok()?;
        let path = dir.join(name);
        let stale = fs::metadata(&path).and_then(|m| m.modified()).ok()
            .and_then(|t| t.elapsed().ok()).is_some_and(|age| age > Duration::from_secs(3600));
        if stale { let _ = fs::remove_file(&path); }
        fs::OpenOptions::new().write(true).create_new(true).open(&path).ok()?;
        Some(Self(path))
    }
}
impl Drop for Lease {
    fn drop(&mut self) { let _ = fs::remove_file(&self.0); }
}

fn due(cache: &Cache, at: u64, manual: bool) -> bool {
    let last_attempt = if cache.attempted == 0 { cache.checked } else { cache.attempted };
    if at < last_attempt { return true; }
    if manual && cache.failures == 0 {
        cache.checked == 0 || at.saturating_sub(cache.checked) >= 60
    } else {
        at >= cache.next_check
    }
}

fn snooze_deadline(prefs: &Preferences, v: &str) -> u64 {
    // Legacy preferences without a version retain their original snooze.
    if prefs.snoozed_version.as_deref().is_none_or(|s| s == v) {
        prefs.snooze_until
    } else {
        0
    }
}

fn candidate(cache: &Cache, prefs: &Preferences, at: u64, current: &str) -> Option<String> {
    let latest = cache.latest.as_ref()?;
    if cache.failures != 0 || cache.checked == 0 || at < cache.checked
        || at.saturating_sub(cache.checked) > DAY
        || version(latest)? <= version(current)?
        || prefs.skipped.as_ref() == Some(latest) || at < snooze_deadline(prefs, latest) {
        return None;
    }
    Some(latest.clone())
}

fn backoff(cache: &mut Cache, at: u64, retry_at: u64) {
    cache.failures = cache.failures.saturating_add(1);
    let delay = (3600u64 << cache.failures.saturating_sub(1).min(5)).min(DAY);
    cache.next_check = at.saturating_add(delay).max(retry_at);
}

fn retry_at(resp: &ureq::Response, at: u64) -> u64 {
    let after = resp.header("Retry-After").and_then(|v| v.parse::<u64>().ok())
        .map(|n| at.saturating_add(n)).unwrap_or(0);
    let reset = if resp.header("X-RateLimit-Remaining") == Some("0") {
        resp.header("X-RateLimit-Reset").and_then(|v| v.parse::<u64>().ok()).unwrap_or(0)
    } else { 0 };
    after.max(reset)
}

fn refresh(dir: &Path, manual: bool) {
    let Some(_lease) = Lease::acquire(dir, "request.lock") else { return; };
    let path = dir.join("cache.json");
    let mut cache: Cache = read(&path);
    let prefs: Preferences = read_preferences(&dir.join("preferences.json"));
    let at = now();
    if (!manual && !prefs.enabled) || !due(&cache, at, manual) || archive().is_none() { return; }
    request_release(&mut cache, API, archive(), at);
    let _ = save(&path, &cache);
}

// Only production refresh supplies API; tests use a loopback HTTP server.
#[derive(Debug, PartialEq, Eq)]
enum RequestOutcome {
    Verified,
    RateLimited,
    Transient,
    Rejected,
}

fn request_release(cache: &mut Cache, endpoint: &str, target: Option<&str>, at: u64) -> RequestOutcome {
    request_release_inner(cache, endpoint, target, at, None)
}

fn request_release_inner(cache: &mut Cache, endpoint: &str, target: Option<&str>, at: u64, ci_token: Option<&str>) -> RequestOutcome {
    cache.attempted = at;
    let agent = ureq::AgentBuilder::new()
        .redirects(0)
        .timeout_connect(Duration::from_secs(3))
        .timeout(Duration::from_secs(5))
        .build();
    let mut request = agent.get(endpoint).set("User-Agent", "diypets-update-check")
        .set("Accept", "application/vnd.github+json");
    // Only the ignored CI integration test supplies a token, never the app.
    // The exact host/path guard plus zero redirects prevents credential forwarding.
    if let Some(token) = ci_token.filter(|_| endpoint == API) {
        request = request.set("Authorization", &format!("Bearer {token}"));
    }
    let mut conditional = false;
    if cache.latest.as_deref().and_then(version).is_some()
        && let Some(etag) = cache.etag.as_deref().filter(|v| !v.is_empty() && v.len() <= 256 && v.is_ascii() && !v.chars().any(char::is_control))
    {
        request = request.set("If-None-Match", etag);
        conditional = true;
    }
    match request.call() {
        Ok(resp) if resp.status() == 304 && conditional => {
            cache.checked = at;
            cache.next_check = at.saturating_add(DAY);
            cache.failures = 0;
            RequestOutcome::Verified
        }
        Ok(resp) if resp.status() == 200 => {
            let etag = resp.header("ETag").filter(|v| v.len() <= 256).map(str::to_owned);
            let mut body = Vec::new();
            let result = resp.into_reader().take(MAX_BODY + 1).read_to_end(&mut body);
            if result.is_ok() && body.len() as u64 <= MAX_BODY {
                if let Some(v) = parse_release(&body, target) {
                    cache.latest = Some(v);
                    cache.etag = etag;
                    cache.checked = at;
                    cache.next_check = at.saturating_add(DAY);
                    cache.failures = 0;
                    RequestOutcome::Verified
                } else {
                    cache.etag = None;
                    backoff(cache, at, 0);
                    RequestOutcome::Rejected
                }
            } else {
                cache.etag = None;
                backoff(cache, at, 0);
                RequestOutcome::Rejected
            }
        }
        Err(ureq::Error::Status(304, _)) if conditional => {
            cache.checked = at;
            cache.next_check = at.saturating_add(DAY);
            cache.failures = 0;
            RequestOutcome::Verified
        }
        Err(ureq::Error::Status(code @ (403 | 429), resp)) => {
            let limited = code == 429 || resp.header("X-RateLimit-Remaining") == Some("0") || resp.header("Retry-After").is_some();
            backoff(cache, at, retry_at(&resp, at));
            if limited { RequestOutcome::RateLimited } else { RequestOutcome::Rejected }
        }
        Err(ureq::Error::Status(500 | 502 | 503 | 504, _)) | Err(ureq::Error::Transport(_)) => {
            backoff(cache, at, 0);
            RequestOutcome::Transient
        }
        _ => {
            backoff(cache, at, 0);
            RequestOutcome::Rejected
        },
    }
}

pub struct UpdateChecker {
    dir: PathBuf,
    next_poll: Instant,
    cache: Cache,
    prefs: Preferences,
    worker: Option<mpsc::Receiver<()>>,
    manual_view: bool,
}

impl Default for UpdateChecker {
    fn default() -> Self {
        let dir = crate::settings::user_data_dir().join("updates");
        Self {
            cache: read(&dir.join("cache.json")),
            prefs: read_preferences(&dir.join("preferences.json")),
            dir,
            next_poll: Instant::now() + Duration::from_secs(5),
            worker: None,
            manual_view: false,
        }
    }
}

impl UpdateChecker {
    /// Returns true only when the shared state has been refreshed.
    pub fn tick(&mut self) -> bool {
        if Instant::now() < self.next_poll { return false; }
        self.next_poll = Instant::now() + Duration::from_secs(5);
        self.reload();
        if self.prefs.enabled && due(&self.cache, now(), false) { self.start(false); }
        true
    }

    fn reload(&mut self) {
        self.cache = read(&self.dir.join("cache.json"));
        self.prefs = read_preferences(&self.dir.join("preferences.json"));
        if self.worker.as_ref().is_some_and(|rx| !matches!(rx.try_recv(), Err(mpsc::TryRecvError::Empty))) {
            self.worker = None;
        }
    }

    fn start(&mut self, manual: bool) {
        if self.worker.is_some() || archive().is_none() { return; }
        let dir = self.dir.clone();
        let (tx, rx) = mpsc::channel();
        if std::thread::Builder::new().name("diypets-update".into()).spawn(move || {
            refresh(&dir, manual);
            let _ = tx.send(());
        }).is_ok() {
            self.worker = Some(rx);
        }
    }

    pub fn manual(&mut self) {
        self.manual_view = true;
        self.reload();
        if due(&self.cache, now(), true) { self.start(true); }
    }

    pub fn enabled(&self) -> bool { self.prefs.enabled }
    pub fn set_enabled(&mut self, enabled: bool) -> bool {
        let Some(_lease) = Lease::acquire(&self.dir, "preferences.lock") else { return false; };
        let mut prefs: Preferences = read_preferences(&self.dir.join("preferences.json"));
        prefs.enabled = enabled;
        if !save(&self.dir.join("preferences.json"), &prefs) { return false; }
        if !enabled { self.manual_view = false; }
        self.prefs = prefs;
        true
    }
    pub fn available(&self) -> Option<String> {
        archive()?;
        if !self.prefs.enabled && !self.manual_view { return None; }
        if self.manual_view {
            let mut prefs = self.prefs.clone();
            prefs.skipped = None;
            prefs.snooze_until = 0;
            candidate(&self.cache, &prefs, now(), CURRENT)
        } else {
            candidate(&self.cache, &self.prefs, now(), CURRENT)
        }
    }
    pub fn status(&self) -> &'static str {
        if archive().is_none() { "No release archive for this architecture" }
        else if self.worker.is_some() { "Checking..." }
        else if self.cache.failures != 0 { "Check unavailable; retry scheduled" }
        else if !self.prefs.enabled && !self.manual_view { "Automatic checks off" }
        else if self.cache.checked == 0 { "Not checked yet" }
        else if now() < self.cache.checked || now().saturating_sub(self.cache.checked) > DAY { "Last check expired" }
        else if self.cache.latest.as_deref().and_then(version).is_none() { "Last check invalid" }
        else if self.cache.latest.as_deref().and_then(version) > version(CURRENT) { "New upstream release" }
        else { "Up to date with last check" }
    }
    pub fn later(&mut self, v: &str) -> bool {
        if version(v).is_none() { return false; }
        let Some(_lease) = Lease::acquire(&self.dir, "preferences.lock") else { return false; };
        let mut prefs: Preferences = read_preferences(&self.dir.join("preferences.json"));
        prefs.snooze_until = now().saturating_add(DAY);
        prefs.snoozed_version = Some(v.to_owned());
        if !save(&self.dir.join("preferences.json"), &prefs) { return false; }
        self.manual_view = false;
        self.prefs = prefs;
        true
    }
    pub fn skip(&mut self, v: &str) -> bool {
        let Some(_lease) = Lease::acquire(&self.dir, "preferences.lock") else { return false; };
        if version(v).is_none() { return false; }
        let mut prefs: Preferences = read_preferences(&self.dir.join("preferences.json"));
        prefs.skipped = Some(v.to_owned());
        if !save(&self.dir.join("preferences.json"), &prefs) { return false; }
        self.manual_view = false;
        self.prefs = prefs;
        true
    }
    /// Serialize delivery across processes. A failed renderer cannot consume a reminder.
    pub fn deliver_notice<T>(&self, v: &str, render: impl FnOnce() -> Option<T>) -> Option<T> {
        if !self.prefs.enabled || self.available().as_deref() != Some(v) { return None; }
        let path = self.dir.join("notice.json");
        // Already-delivered releases are the normal steady state. Avoid
        // creating/removing a lock and re-reading cache/preferences every poll.
        // Revalidate under the lease before any actual notification.
        let observed: Notice = read(&path);
        if observed.version == v && observed.at >= snooze_deadline(&self.prefs, v) { return None; }
        let _lease = Lease::acquire(&self.dir, "notice.lock")?;
        let prefs: Preferences = read_preferences(&self.dir.join("preferences.json"));
        let cache: Cache = read(&self.dir.join("cache.json"));
        if !prefs.enabled || candidate(&cache, &prefs, now(), CURRENT).as_deref() != Some(v) {
            return None;
        }
        let previous: Notice = read(&path);
        if previous.version == v && previous.at >= snooze_deadline(&prefs, v) { return None; }
        let rendered = render()?;
        if !save(&path, &Notice { version: v.to_owned(), at: now() }) { return None; }
        Some(rendered)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    fn fixture(v: &str) -> serde_json::Value {
        let a = "test.zip";
        json!({"tag_name":format!("v{v}"), "html_url":format!("{RELEASES}/tag/v{v}"),
               "draft":false,"prerelease":false,"assets":[
            {"name":a,"browser_download_url":format!("{RELEASES}/download/v{v}/{a}")},
            {"name":format!("{a}.sha256"),"browser_download_url":format!("{RELEASES}/download/v{v}/{a}.sha256")}
        ]})
    }
    #[test]
    fn stable_version_order_and_malformed() {
        assert!(version("0.4.10") > version("0.4.9"));
        for v in ["1.2", "1.2.3-rc", "01.2.3", "1.2.3.4", "v1.2.3", "1.2.+3"] {
            assert!(version(v).is_none(), "{v}");
        }
    }
    #[test]
    fn exact_release_and_asset_identity() {
        let mut f = fixture("1.2.3");
        let parse = |f: &serde_json::Value| parse_release(&serde_json::to_vec(f).unwrap(), Some("test.zip"));
        assert_eq!(parse(&f).as_deref(), Some("1.2.3"));
        assert!(parse_release(&serde_json::to_vec(&f).unwrap(), None).is_none());
        f["assets"][0]["browser_download_url"] = json!("https://example.com/test.zip");
        assert!(parse(&f).is_none());
        f = fixture("1.2.3");
        f["prerelease"] = json!(true);
        assert!(parse(&f).is_none());
        f = fixture("1.2.3");
        f["draft"] = json!(true);
        assert!(parse(&f).is_none());
        f = fixture("1.2.3");
        f["assets"].as_array_mut().unwrap().pop();
        assert!(parse(&f).is_none());
    }
    #[test]
    fn scheduling_and_backoff() {
        let mut c = Cache::default();
        assert!(due(&c, 100, false));
        c.checked = 100;
        c.next_check = 100 + DAY;
        assert!(!due(&c, 159, true));
        assert!(due(&c, 160, true));
        assert!(!due(&c, 160, false));
        backoff(&mut c, 200, 10000);
        assert_eq!(c.next_check, 10000);
        assert!(!due(&c, 9999, true));
        backoff(&mut c, 10000, 0);
        assert_eq!(c.next_check, 17200);
    }
    #[test]
    fn candidate_suppression_and_downgrade() {
        let mut c = Cache { checked: 100, latest: Some("0.4.5".into()), ..Cache::default() };
        let mut p = Preferences::default();
        assert_eq!(candidate(&c, &p, 110, "0.4.4").as_deref(), Some("0.4.5"));
        assert!(candidate(&c, &p, 110, "0.4.5").is_none());
        assert!(candidate(&c, &p, 110, "0.5.0").is_none());
        p.skipped = Some("0.4.5".into());
        assert!(candidate(&c, &p, 110, "0.4.4").is_none());
        p.skipped = None;
        p.snooze_until = 200;
        assert!(candidate(&c, &p, 199, "0.4.4").is_none());
        assert!(candidate(&c, &p, 200, "0.4.4").is_some());
        c.failures = 1;
        assert!(candidate(&c, &p, 200, "0.4.4").is_none());
        c.failures = 0;
        assert!(candidate(&c, &p, 101 + DAY, "0.4.4").is_none());
    }
    // Serve exactly one HTTP response over loopback. No public network or
    // environment-provided endpoint is needed for protocol regression tests.
    fn exchange(cache: &mut Cache, status: &str, headers: &str, body: &str, at: u64) -> String {
        exchange_for_target(cache, status, headers, body, at, "test.zip")
    }

    fn exchange_for_target(cache: &mut Cache, status: &str, headers: &str, body: &str, at: u64, target: &str) -> String {
        exchange_outcome(cache, status, headers, body, at, target, None).0
    }

    fn exchange_outcome(cache: &mut Cache, status: &str, headers: &str, body: &str, at: u64, target: &str, ci_token: Option<&str>) -> (String, RequestOutcome) {
        use std::io::{BufRead, BufReader, Write};
        use std::net::TcpListener;
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let endpoint = format!("http://{}/releases/latest", listener.local_addr().unwrap());
        listener.set_nonblocking(true).unwrap();
        let response = format!(
            "HTTP/1.1 {status}\r\nConnection: close\r\nContent-Length: {}\r\n{headers}\r\n{body}",
            body.len()
        );
        let server = std::thread::spawn(move || {
            let deadline = Instant::now() + Duration::from_secs(6);
            let mut stream = loop {
                match listener.accept() {
                    Ok((stream, _)) => break stream,
                    Err(e) if e.kind() == std::io::ErrorKind::WouldBlock && Instant::now() < deadline => {
                        std::thread::sleep(Duration::from_millis(5));
                    }
                    Err(e) => panic!("HTTP fixture accept: {e}"),
                }
            };
            stream.set_nonblocking(false).unwrap();
            stream.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
            let mut reader = BufReader::new(&mut stream);
            let mut request = String::new();
            loop {
                let mut line = String::new();
                assert!(reader.read_line(&mut line).unwrap() > 0);
                request.push_str(&line);
                if line == "\r\n" { break; }
            }
            drop(reader);
            stream.write_all(response.as_bytes()).unwrap();
            request
        });
        let outcome = request_release_inner(cache, &endpoint, Some(target), at, ci_token);
        (server.join().unwrap().to_ascii_lowercase(), outcome)
    }

    #[test]
    fn http_ci_outcome_classification_and_credential_scope() {
        let cases = [
            ("403 Forbidden", "X-RateLimit-Remaining: 0\r\n", "", RequestOutcome::RateLimited),
            ("403 Forbidden", "", "", RequestOutcome::Rejected),
            ("429 Too Many Requests", "", "", RequestOutcome::RateLimited),
            ("503 Service Unavailable", "", "", RequestOutcome::Transient),
            ("200 OK", "", "bad metadata", RequestOutcome::Rejected),
            ("302 Found", "Location: https://example.invalid/\r\n", "", RequestOutcome::Rejected),
        ];
        for (status, headers, body, expected) in cases {
            let mut cache = Cache::default();
            let (request, actual) = exchange_outcome(&mut cache, status, headers, body, 100, "test.zip", Some("fixture-token"));
            assert_eq!(actual, expected);
            assert_eq!(cache.failures, 1);
            assert!(!request.contains("authorization:"));
            assert!(!request.contains("fixture-token"));
        }
        let mut cache = Cache::default();
        let (_, actual) = exchange_outcome(&mut cache, "200 OK", "", &fixture("1.2.3").to_string(), 100, "test.zip", None);
        assert_eq!(actual, RequestOutcome::Verified);
        assert_eq!(cache.failures, 0);
    }

    #[test]
    fn http_etag_and_rate_limit_contract() {
        let mut c = Cache::default();
        let body = fixture("1.2.3").to_string();
        let request = exchange(&mut c, "200 OK", "ETag: \"stable\"\r\n", &body, 100);
        assert!(request.starts_with("get /releases/latest "));
        assert_eq!(c.latest.as_deref(), Some("1.2.3"));
        assert_eq!(c.etag.as_deref(), Some("\"stable\""));
        let request = exchange(&mut c, "304 Not Modified", "", "", 200);
        assert!(request.contains("if-none-match: \"stable\""));
        assert_eq!(c.checked, 200);
        assert_eq!(c.failures, 0);
        exchange(&mut c, "429 Too Many Requests",
            "Retry-After: 7200\r\nX-RateLimit-Remaining: 3\r\nX-RateLimit-Reset: 999999\r\n", "", 300);
        assert_eq!(c.next_check, 7500);
        exchange(&mut c, "403 Forbidden",
            "X-RateLimit-Remaining: 0\r\nX-RateLimit-Reset: 999999\r\n", "", 400);
        assert_eq!(c.next_check, 999999);
        assert_eq!(c.failures, 2);
    }

    #[test]
    fn http_rejects_bad_metadata_and_redirects() {
        let mut c = Cache::default();
        exchange(&mut c, "200 OK", "", "not JSON", 100);
        assert_eq!(c.failures, 1);
        assert!(c.latest.is_none());
        exchange(&mut c, "302 Found", "Location: https://example.invalid/\r\n", "", 200);
        assert_eq!(c.failures, 2);
        assert!(c.latest.is_none());
    }

    #[test]
    fn manual_view_can_revisit_skipped_version_without_reenabling_checks() {
        if archive().is_none() { return; }
        let dir = tempfile::tempdir().unwrap();
        let at = now();
        let mut checker = UpdateChecker {
            dir: dir.path().to_owned(),
            next_poll: Instant::now(),
            cache: Cache { checked: at, next_check: at + DAY, latest: Some("999.0.0".into()), ..Cache::default() },
            prefs: Preferences { enabled: false, skipped: Some("999.0.0".into()), snooze_until: at + DAY, snoozed_version: Some("999.0.0".into()) },
            worker: None,
            manual_view: false,
        };
        assert!(save(&checker.dir.join("cache.json"), &checker.cache));
        assert!(save(&checker.dir.join("preferences.json"), &checker.prefs));
        assert!(checker.available().is_none());
        checker.manual();
        assert_eq!(checker.available().as_deref(), Some("999.0.0"));
        assert!(!checker.enabled());
        assert!(checker.worker.is_none());
        assert!(checker.skip("999.0.0"));
        assert!(checker.available().is_none());
    }

    #[test]
    fn unsolicited_304_and_bad_etag_recovery() {
        let mut c = Cache { latest: Some("1.2.3".into()), ..Cache::default() };
        let request = exchange(&mut c, "304 Not Modified", "", "", 100);
        assert!(!request.contains("if-none-match:"));
        assert_eq!(c.failures, 1);
        assert_eq!(c.checked, 0);
        c.etag = Some("\"old\"".into());
        exchange(&mut c, "200 OK", "", "not JSON", 200);
        assert!(c.etag.is_none());
        assert_eq!(c.failures, 2);
        exchange(&mut c, "200 OK", "", &fixture("1.2.4").to_string(), 300);
        assert_eq!(c.latest.as_deref(), Some("1.2.4"));
        assert_eq!(c.failures, 0);
    }

    #[test]
    fn oversized_local_cache_is_rejected() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("cache.json");
        let body = format!("{{\"checked\":42}}{}", " ".repeat(8192));
        fs::write(&path, body).unwrap();
        assert_eq!(read::<Cache>(&path).checked, 0);
    }

    #[test]
    fn snooze_is_bound_to_release_not_next_release() {
        let mut cache = Cache { checked: 100, latest: Some("0.4.5".into()), ..Cache::default() };
        let prefs = Preferences { snooze_until: 300, snoozed_version: Some("0.4.5".into()), ..Preferences::default() };
        assert!(candidate(&cache, &prefs, 110, "0.4.4").is_none());
        cache.latest = Some("0.4.6".into());
        assert_eq!(candidate(&cache, &prefs, 110, "0.4.4").as_deref(), Some("0.4.6"));
        assert_eq!(snooze_deadline(&prefs, "0.4.6"), 0);
    }

    #[test]
    fn manual_install_guidance_never_guesses_or_runs_commands() {
        assert_eq!(InstallMethod::default(), InstallMethod::Unknown);
        assert_eq!(InstallMethod::Cargo.command(), Some("cargo install diypets --locked"));
        for method in [InstallMethod::Unknown, InstallMethod::Aur, InstallMethod::Nix, InstallMethod::Deb, InstallMethod::Archive] {
            assert!(method.command().is_none());
        }
        assert_eq!(InstallMethod::WinGet.command().is_some(), cfg!(windows));
        assert_eq!(InstallMethod::Scoop.command().is_some(), cfg!(windows));
        assert_eq!(InstallMethod::Homebrew.command().is_some(), cfg!(any(target_os = "macos", target_os = "linux")));
        for method in InstallMethod::ALL {
            assert!(!method.label().is_empty());
            assert!(!method.guidance().is_empty());
            if let Some(command) = method.command() {
                assert!(command.contains("diypets"));
                assert!(!command.contains("--all"));
                assert!(!command.contains("--force"));
            }
        }
    }

    #[test]
    #[ignore = "requires fresh GitHub release JSON fetched by CI"]
    fn published_release_contract() {
        let path = std::env::var_os("DIYPETS_RELEASE_FIXTURE").expect("CI release JSON path");
        let mut body = String::new();
        fs::File::open(path).unwrap().take(MAX_BODY + 1).read_to_string(&mut body).unwrap();
        assert!(body.len() as u64 <= MAX_BODY);
        let metadata: serde_json::Value = serde_json::from_str(&body).unwrap();
        let tag = metadata["tag_name"].as_str().unwrap();
        let expected = tag.strip_prefix('v').unwrap();
        assert!(version(expected).is_some());
        for target in [
            "diypets-x86_64-pc-windows-msvc.zip",
            "diypets-aarch64-apple-darwin.tar.gz",
            "diypets-x86_64-unknown-linux-gnu.tar.gz",
        ] {
            assert_eq!(parse_release(body.as_bytes(), Some(target)).as_deref(), Some(expected), "release {tag}, archive {target}");
            let mut received = Cache::default();
            let request = exchange_for_target(&mut received, "200 OK", "ETag: \"published\"\r\n", &body, 100, target);
            assert!(request.starts_with("get /releases/latest "));
            assert_eq!(received.latest.as_deref(), Some(expected));
            assert_eq!(received.checked, 100);
            assert_eq!(received.failures, 0);
            assert_eq!(received.etag.as_deref(), Some("\"published\""));
        }
        let mut cache = Cache::default();
        exchange(&mut cache, "200 OK", "", &body, 100);
        // exchange normally uses a synthetic test.zip target, so the real
        // response must not be accepted as that unrelated asset.
        assert!(cache.latest.is_none());
        assert_eq!(cache.failures, 1);
        let cache = Cache { latest: Some(expected.to_owned()), checked: 100, ..Cache::default() };
        let prefs = Preferences::default();
        assert!(candidate(&cache, &prefs, 101, expected).is_none());
        assert_eq!(
            candidate(&cache, &prefs, 101, CURRENT).is_some(),
            version(expected) > version(CURRENT)
        );
        println!("Verified live GitHub release {tag}: all three archive/checksum pairs");
    }

    #[test]
    #[ignore = "requires outbound access to the public GitHub API"]
    fn public_https_release_contract() {
        let target = archive().expect("CI must use a supported release target");
        let at = now();
        let mut cache = Cache::default();
        let mut outcome = request_release(&mut cache, API, Some(target), at);
        // Never hide rejected metadata or unexpected HTTP responses. Allow one
        // bounded transport retry and, only on an explicit shared-IP quota
        // response, verify the same endpoint/parser with the CI read-only token.
        if outcome == RequestOutcome::Transient {
            std::thread::sleep(Duration::from_secs(2));
            outcome = request_release(&mut cache, API, Some(target), at);
        }
        if outcome == RequestOutcome::RateLimited {
            let token = std::env::var("DIYPETS_CI_READ_TOKEN").expect("public API rate limited; CI read token required");
            println!("Unauthenticated GitHub quota exhausted; verifying same production parser over authenticated HTTPS");
            outcome = request_release_inner(&mut cache, API, Some(target), at, Some(&token));
        }
        assert_eq!(outcome, RequestOutcome::Verified, "live release request must be verified");
        assert_eq!(cache.failures, 0);
        assert_eq!(cache.checked, at);
        assert!(cache.latest.as_deref().and_then(version).is_some());
        assert_eq!(cache.next_check, at + DAY);
        println!("Verified direct HTTPS production updater request: v{} / {target}", cache.latest.unwrap());
    }

    #[test]
    fn renderer_failure_retry_and_notice_persistence() {
        if archive().is_none() { return; }
        let dir = tempfile::tempdir().unwrap();
        let at = now();
        let mut checker = UpdateChecker {
            dir: dir.path().to_owned(),
            next_poll: Instant::now(),
            cache: Cache { checked: at, latest: Some("999.0.0".into()), ..Cache::default() },
            prefs: Preferences::default(),
            worker: None,
            manual_view: false,
        };
        assert!(save(&checker.dir.join("cache.json"), &checker.cache));
        assert!(checker.deliver_notice::<()>("999.0.0", || None).is_none());
        assert!(!checker.dir.join("notice.json").exists());
        assert_eq!(checker.deliver_notice("999.0.0", || Some(42)), Some(42));
        let saved: Notice = read(&checker.dir.join("notice.json"));
        assert_eq!(saved.version, "999.0.0");
        checker.reload();
        assert!(checker.deliver_notice::<()>("999.0.0", || panic!("duplicate rendered")).is_none());
        // An expired snooze must still allow a previously delivered release.
        assert!(save(&checker.dir.join("notice.json"), &Notice { version: "999.0.0".into(), at: at.saturating_sub(2) }));
        let prefs = Preferences { snooze_until: at.saturating_sub(1), snoozed_version: Some("999.0.0".into()), ..Preferences::default() };
        assert!(save(&checker.dir.join("preferences.json"), &prefs));
        checker.reload();
        assert_eq!(checker.deliver_notice("999.0.0", || Some(99)), Some(99));
        checker.cache.latest = Some("999.0.1".into());
        assert!(save(&checker.dir.join("cache.json"), &checker.cache));
        assert_eq!(checker.deliver_notice("999.0.1", || Some(7)), Some(7));
        assert!(checker.set_enabled(false));
        assert!(checker.deliver_notice::<()>("999.0.1", || panic!("disabled rendered")).is_none());
    }

    #[test]
    fn atomic_replace_preserves_existing_destination_on_failure() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("preferences.json");
        fs::create_dir(&path).unwrap();
        let marker = path.join("keep");
        fs::write(&marker, b"untouched").unwrap();
        assert!(!save(&path, &Preferences::default()));
        assert_eq!(fs::read(marker).unwrap(), b"untouched");
        assert_eq!(fs::read_dir(dir.path()).unwrap().count(), 1);
        fs::remove_dir_all(&path).unwrap();
        let mut prefs = Preferences::default();
        assert!(save(&path, &prefs));
        prefs.enabled = false;
        assert!(save(&path, &prefs));
        assert!(!read::<Preferences>(&path).enabled);
        assert_eq!(fs::read_dir(dir.path()).unwrap().count(), 1);
    }

    #[test]
    fn atomic_replace_never_exposes_partial_json_to_readers() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("cache.json");
        let initial = Cache { checked: 1, latest: Some("1.2.3".into()), ..Cache::default() };
        assert!(save(&path, &initial));
        let reader_path = path.clone();
        let reader = std::thread::spawn(move || {
            for _ in 0..200 {
                let raw = fs::read(&reader_path).unwrap();
                let parsed: Cache = serde_json::from_slice(&raw).unwrap();
                assert!(parsed.checked > 0);
                assert_eq!(parsed.latest.as_deref(), Some("1.2.3"));
            }
        });
        for stamp in 2..22 {
            let new = Cache { checked: stamp, ..initial.clone() };
            assert!(save(&path, &new));
        }
        reader.join().unwrap();
        assert_eq!(read::<Cache>(&path).checked, 21);
    }

    #[test]
    fn corrupt_preferences_do_not_reenable_network_requests() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("preferences.json");
        assert!(read_preferences(&path).enabled);
        for malformed in ["not JSON", "{", "{\"enabled\":\"false\"}"] {
            fs::write(&path, malformed).unwrap();
            assert!(!read_preferences(&path).enabled);
        }
        fs::write(&path, " ".repeat(8193)).unwrap();
        assert!(!read_preferences(&path).enabled);
        assert!(save(&path, &Preferences::default()));
        assert!(read_preferences(&path).enabled);
        assert!(save(&path, &Preferences { enabled: false, ..Preferences::default() }));
        assert!(!read_preferences(&path).enabled);
    }

    #[test]
    fn clock_rollback_rebases_once_without_repeated_requests() {
        let mut cache = Cache { checked: 10_000, next_check: 96_400, latest: Some("1.2.3".into()), ..Cache::default() };
        assert!(due(&cache, 100, false));
        exchange(&mut cache, "429 Too Many Requests", "", "", 100);
        assert_eq!(cache.attempted, 100);
        assert!(!due(&cache, 101, false));
        assert!(!due(&cache, 101, true));
        assert!(due(&cache, cache.next_check, false));
        exchange(&mut cache, "200 OK", "", &fixture("1.2.4").to_string(), 200);
        assert_eq!(cache.checked, 200);
        assert_eq!(cache.attempted, 200);
        assert!(!due(&cache, 201, false));
    }

    #[test]
    fn shared_lease_and_preferences() {
        let dir = tempfile::tempdir().unwrap();
        let lease = Lease::acquire(dir.path(), "request.lock").unwrap();
        assert!(Lease::acquire(dir.path(), "request.lock").is_none());
        drop(lease);
        assert!(Lease::acquire(dir.path(), "request.lock").is_some());
        let path = dir.path().join("preferences.json");
        let p = Preferences { enabled: false, skipped: Some("0.4.5".into()), snooze_until: 42, snoozed_version: Some("0.4.5".into()) };
        assert!(save(&path, &p));
        let got: Preferences = read(&path);
        assert!(!got.enabled);
        assert_eq!(got.skipped, p.skipped);
        assert_eq!(got.snooze_until, 42);
        assert!(save(&path, &Preferences::default()));
        assert!(read::<Preferences>(&path).enabled);
    }
}
