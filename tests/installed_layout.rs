use std::fs;
use std::process::Command;

#[test]
fn installed_binary_resolves_project_root_from_unrelated_working_directory() {
    let temp = tempfile::tempdir().expect("create temporary install fixture");
    let install = temp.path().join("installed app");
    let elsewhere = temp.path().join("unrelated working directory");
    fs::create_dir_all(install.join("assets/dog")).unwrap();
    fs::create_dir_all(install.join("catalog_icons")).unwrap();
    fs::create_dir_all(&elsewhere).unwrap();
    fs::write(install.join("assets/dog/deskpet.xml"), "fixture").unwrap();
    fs::write(install.join("catalog.json"), "{}").unwrap();
    let binary = install.join(format!("diypets{}", std::env::consts::EXE_SUFFIX));
    fs::copy(env!("CARGO_BIN_EXE_diypets"), &binary).unwrap();
    let output = Command::new(&binary)
        .arg("doctor")
        .current_dir(&elsewhere)
        .output()
        .expect("run installed binary");
    assert!(output.status.success(), "{output:?}");
    let stdout = String::from_utf8(output.stdout).unwrap();
    assert!(
        stdout.contains(&install.join("settings.toml").display().to_string()),
        "{stdout}"
    );
}
