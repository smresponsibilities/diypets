use std::process::Command;

fn main() {
    let out_dir = std::path::PathBuf::from(std::env::var_os("OUT_DIR").expect("OUT_DIR"));
    for id in ["highland_cow", "dog", "polar_bear", "goat", "stegosaurus"] {
        let path = format!("assets/{id}/deskpet.xml");
        println!("cargo:rerun-if-changed={path}");
        let xml = std::fs::read(&path).unwrap_or_else(|e| panic!("read {path}: {e}"));
        let compressed = miniz_oxide::deflate::compress_to_vec(&xml, 6);
        std::fs::write(out_dir.join(format!("{id}.xml.deflate")), compressed)
            .expect("write compressed built-in pack");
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
