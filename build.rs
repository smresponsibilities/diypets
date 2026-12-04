use flate2::{Compression, write::GzEncoder};
use std::{fs, io::Write, path::PathBuf, process::Command};

fn main() {
    // Compressed XMLs are linked only by the desktop runner, not the GUI tools.
    let out = PathBuf::from(std::env::var_os("OUT_DIR").expect("OUT_DIR"));
    for id in [
        "highland_cow",
        "dog",
        "polar_bear",
        "goat",
        "stegosaurus",
        "triceratops",
    ] {
        let source = format!("assets/{id}/deskpet.xml");
        println!("cargo:rerun-if-changed={source}");
        let data = fs::read(&source).expect("read bundled pet XML");
        let mut encoder = GzEncoder::new(Vec::new(), Compression::best());
        encoder.write_all(&data).expect("compress bundled XML");
        fs::write(
            out.join(format!("{id}.xml.gz")),
            encoder.finish().expect("finish compression"),
        )
        .expect("write compressed bundled XML");
    }
    println!("cargo:rerun-if-changed=.git/HEAD");
    let git_hash = Command::new("git")
        .args(["rev-parse", "--short", "HEAD"])
        .output()
        .ok()
        .and_then(|o| String::from_utf8(o.stdout).ok())
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| "release".to_string());

    let target = std::env::var("TARGET").unwrap_or_else(|_| "unknown".to_string());
    let profile = std::env::var("PROFILE").unwrap_or_else(|_| "release".to_string());

    println!("cargo:rustc-env=DIYPETS_GIT_HASH={git_hash}");
    println!("cargo:rustc-env=DIYPETS_TARGET={target}");
    println!("cargo:rustc-env=DIYPETS_PROFILE={profile}");
}
