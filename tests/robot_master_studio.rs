//! Test the current Studio CLI against the unapproved #54 master, safely offline.
use diypets::deskpet_xml::DeskpetPack;
use std::{fs, process::Command};

#[test]
#[ignore = "review workflow stages the actual SVG outside of the Cargo source package"]
fn original_robot_master_imports_and_exports_without_shipping() {
    let tmp = tempfile::tempdir().unwrap();
    let input = tmp.path().join("master.svg");
    let out = tmp.path().join("export");
    let home = tmp.path().join("profile");
    fs::create_dir(&home).unwrap();
    let fixture = std::env::var_os("DIYPETS_ROBOT_MASTER").expect("actual review master SVG path");
    fs::copy(fixture, &input).unwrap();

    let result = Command::new(env!("CARGO_BIN_EXE_diypets-creator"))
        .current_dir(tmp.path())
        .env("HOME", &home)
        .env("USERPROFILE", &home)
        .env("APPDATA", &home)
        .env("LOCALAPPDATA", &home)
        .env("XDG_DATA_HOME", home.join("data"))
        .env("XDG_CONFIG_HOME", home.join("config"))
        .arg("--from-svg")
        .arg(&input)
        .args(["--name", "Agent Robot Review", "--id", "agent_robot_review",
            "--archetype", "biped", "--author", "DIYPets"])
        .arg("--out")
        .arg(&out)
        .output()
        .unwrap();
    assert!(result.status.success(), "{result:?}");
    let xml = fs::read_to_string(out.join("deskpet.xml")).unwrap();
    let pack = DeskpetPack::parse(&xml).unwrap();
    assert!(pack.frames.iter().any(|frame| frame.iter().any(|p| p >> 24 != 0)));
    assert!(out.join("icon.png").is_file());
    assert!(!home.join("diypets").join("settings.toml").exists());
}
