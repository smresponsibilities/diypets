use std::{fs, process::Command};

#[test]
fn all_three_binaries_work_without_adjacent_assets() {
    let temp = tempfile::tempdir().unwrap();
    let bin = temp.path().join("bin");
    let cwd = temp.path().join("empty");
    let home = temp.path().join("isolated-home");
    for path in [&bin, &cwd, &home] {
        fs::create_dir_all(path).unwrap();
    }
    let names = [
        ("diypets", env!("CARGO_BIN_EXE_diypets")),
        ("diypets-settings", env!("CARGO_BIN_EXE_diypets-settings")),
        ("diypets-creator", env!("CARGO_BIN_EXE_diypets-creator")),
    ];
    for (name, original) in names {
        fs::copy(
            original,
            bin.join(format!("{name}{}", std::env::consts::EXE_SUFFIX)),
        )
        .unwrap();
    }
    let command = |name: &str| {
        let mut cmd = Command::new(bin.join(format!("{name}{}", std::env::consts::EXE_SUFFIX)));
        cmd.current_dir(&cwd)
            .env("HOME", &home)
            .env("USERPROFILE", &home)
            .env("APPDATA", &home)
            .env("XDG_DATA_HOME", &home)
            .env("XDG_CONFIG_HOME", &home);
        cmd
    };
    assert!(!bin.join("assets").exists());
    assert!(!cwd.join("assets").exists());
    let expected: std::collections::BTreeSet<&str> = [
        "highland_cow",
        "dog",
        "polar_bear",
        "goat",
        "stegosaurus",
        "triceratops",
    ]
    .into_iter()
    .collect();
    let runner = command("diypets").arg("--check-builtins").output().unwrap();
    assert!(runner.status.success(), "{runner:?}");
    let stdout = String::from_utf8(runner.stdout).unwrap();
    let entries: Vec<_> = stdout
        .lines()
        .filter_map(|line| line.split_once(' '))
        .collect();
    assert_eq!(entries.len(), 6, "{stdout}");
    let ids: std::collections::HashSet<_> = entries.iter().map(|(id, _)| *id).collect();
    let hashes: std::collections::HashSet<_> = entries.iter().map(|(_, hash)| *hash).collect();
    assert_eq!(
        ids,
        expected
            .iter()
            .copied()
            .collect::<std::collections::HashSet<&str>>()
    );
    assert_eq!(hashes.len(), 6, "{stdout}");

    let settings = command("diypets-settings")
        .arg("--check-builtins")
        .output()
        .unwrap();
    assert!(settings.status.success(), "{settings:?}");
    let stdout = String::from_utf8(settings.stdout).unwrap();
    for id in expected {
        assert!(
            stdout.lines().any(|l| l == format!("{id} installed")),
            "{stdout}"
        );
        let rejected = command("diypets-creator")
            .args(["--template", "cat", "--id", id])
            .output()
            .unwrap();
        assert!(
            !rejected.status.success(),
            "Creator accepted reserved ID {id}"
        );
        assert!(String::from_utf8_lossy(&rejected.stderr).contains("Reserved built-in pack ID"));
    }
    let out = cwd.join("new-pet");
    let creator = command("diypets-creator")
        .args(["--template", "cat", "--id", "offline_test_pet", "--out"])
        .arg(&out)
        .output()
        .unwrap();
    assert!(creator.status.success(), "{creator:?}");
    assert!(out.join("deskpet.xml").is_file());
    assert!(out.join("icon.png").is_file());
    assert!(!bin.join("assets").exists());
}
