//! Exercise the actual executable and filesystem lookup on an isolated Windows profile.
#![cfg(windows)]

use std::fs;
use std::path::Path;
use std::process::Command;

fn put(root: &Path, settings: &str) {
    fs::create_dir_all(root).unwrap();
    fs::write(root.join("settings.toml"), settings).unwrap();
}

fn doctor(exe: &Path, cwd: &Path, appdata: &Path, expected: &Path, size: u32) {
    let output = Command::new(exe)
        .arg("doctor")
        .current_dir(cwd)
        .env("APPDATA", appdata)
        .env("LOCALAPPDATA", appdata)
        .output()
        .unwrap();
    assert!(output.status.success());
    let stdout = String::from_utf8(output.stdout).unwrap();
    let config = stdout.lines().find(|line| line.trim_start().starts_with("Config Path"))
        .and_then(|line| line.split_once(':')).unwrap().1.trim();
    let reported = config.strip_suffix(" (exists=true)").expect("must read existing config");
    assert_eq!(fs::canonicalize(reported).unwrap(), fs::canonicalize(expected.join("settings.toml")).unwrap());
    assert!(stdout.contains(&format!("{size}px / 11")), "{stdout}");
}

#[test]
fn scoop_uses_appdata_but_extracted_portable_tree_stays_writable() {
    let temp = tempfile::tempdir().unwrap();
    let appdata = temp.path().join("roaming");
    let profile = appdata.join("diypets");
    let cwd = temp.path().join("neutral");
    let unrelated = temp.path().join("unrelated");
    let old = "pet_size = 81\nwalk_speed = 11\n";
    let new = "pet_size = 139\nwalk_speed = 11\n";
    fs::create_dir_all(&cwd).unwrap();
    fs::create_dir_all(unrelated.join("assets")).unwrap();
    put(&unrelated, old);
    put(&profile, new);

    for suffix in [env!("CARGO_PKG_VERSION"), "current"] {
        let version = temp.path().join("custom_scoop/apps/diypets").join(suffix);
        fs::create_dir_all(version.join("assets")).unwrap();
        let exe = version.join("diypets.exe");
        fs::copy(env!("CARGO_BIN_EXE_diypets"), &exe).unwrap();
        put(&version, old);

        // A complete manually extracted tree is still portable, even if its
        // folders look like Scoop's and a generic manifest happens to exist.
        doctor(&exe, &cwd, &appdata, &version, 81);
        fs::write(version.join("manifest.json"), b"{}").unwrap();
        doctor(&exe, &cwd, &appdata, &version, 81);
        fs::write(version.join("install.json"), b"{}").unwrap();
        doctor(&exe, &cwd, &appdata, &profile, 139);
        // A dev-shaped working directory must not redirect a managed binary.
        doctor(&exe, &unrelated, &appdata, &profile, 139);
        assert_eq!(fs::read_to_string(version.join("settings.toml")).unwrap(), old);
        assert_eq!(fs::read_to_string(profile.join("settings.toml")).unwrap(), new);
    }
}
