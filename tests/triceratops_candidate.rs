//! Native compiler evidence for a generated, deliberately non-shipping candidate.
use diypets::deskpet_state::{DeskpetState, DeskpetStateId};
use diypets::deskpet_xml::DeskpetPack;
use std::{fs, path::Path, process::Command};

#[test]
#[ignore = "review workflow stages the exact original-sourced candidate XML"]
fn triceratops_candidate_parses_plays_and_can_be_selected() {
    let fixture = std::env::var_os("DIYPETS_TRICERATOPS_CANDIDATE").expect("candidate XML path");
    let xml = fs::read_to_string(&fixture).expect("read candidate XML");
    let pack = DeskpetPack::parse(&xml).expect("production XML parser rejected review candidate");
    assert_eq!((pack.tile_w, pack.tile_h, pack.ground_y), (128, 128, 119));
    assert_eq!(pack.frames.len(), 160);
    let required = ["1", "2", "3", "4", "5", "7", "8", "9", "10", "13", "19"];
    for id in required {
        let animation = &pack.animations[id];
        assert!(!animation.sequence.is_empty(), "state {id} has no frames");
        for &n in &animation.sequence {
            assert!(
                pack.frames[n as usize].iter().any(|p| p >> 24 != 0),
                "#{n} in state {id} has no visible pixels"
            );
        }
    }
    assert!(pack.animations["19"].next_gravity.is_empty());
    let mut state = DeskpetState::new(pack);
    for id in [
        DeskpetStateId::Drag,
        DeskpetStateId::Fall,
        DeskpetStateId::FallSoft,
        DeskpetStateId::FallHard,
    ] {
        state.set_state(id);
        assert!(state.current_frame().is_some());
    }
    state.y = 0.0;
    state.release_drag(0.0, 0.0, 20);
    for _ in 0..200 {
        state.tick(100, 300.0, 1920.0);
        assert!(state.current_frame().is_some());
    }
    assert_eq!(state.y, 300.0);

    let temp = tempfile::tempdir().unwrap();
    let cwd = temp.path().join("neutral");
    let user = temp.path().join("profile");
    let app = user.join("diypets");
    let installed = app.join("packs/triceratops_review");
    fs::create_dir_all(&installed).unwrap();
    fs::create_dir_all(&cwd).unwrap();
    fs::copy(Path::new(&fixture), installed.join("deskpet.xml")).unwrap();
    fs::write(app.join("settings.toml"), "pet_pack = 'triceratops_review'\n").unwrap();
    let cmd = |binary| {
        let mut c = Command::new(binary);
        c.current_dir(&cwd)
            .env("HOME", &user)
            .env("USERPROFILE", &user)
            .env("APPDATA", &user)
            .env("LOCALAPPDATA", &user)
            .env("XDG_DATA_HOME", &user)
            .env("XDG_CONFIG_HOME", user.join("config"));
        c
    };
    let doctor = cmd(env!("CARGO_BIN_EXE_diypets")).arg("doctor").output().unwrap();
    assert!(doctor.status.success(), "{doctor:?}");
    assert!(String::from_utf8_lossy(&doctor.stdout).contains("triceratops_review"));

    // Studio can export a quadruped custom pack without needing a live profile.
    // This intentionally does not claim Studio ingested the recovered source.
    let exported = cwd.join("studio-export");
    let studio = cmd(env!("CARGO_BIN_EXE_diypets-creator"))
        .args(["--template", "cat", "--id", "studio_candidate_smoke", "--out"])
        .arg(&exported)
        .output()
        .unwrap();
    assert!(studio.status.success(), "{studio:?}");
    assert!(DeskpetPack::parse(&fs::read_to_string(exported.join("deskpet.xml")).unwrap()).is_ok());
}
