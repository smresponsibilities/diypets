//! Five bundled packs, compressed at build time and decoded only on request.
use crate::deskpet_xml::DeskpetPack;
use std::path::PathBuf;

pub const IDS: [&str; 5] = ["highland_cow", "dog", "polar_bear", "goat", "stegosaurus"];

pub fn is_builtin(id: &str) -> bool {
    IDS.contains(&id)
}

pub fn xml(id: &str) -> Option<String> {
    let compressed: &[u8] = match id {
        "highland_cow" => include_bytes!(concat!(env!("OUT_DIR"), "/highland_cow.xml.deflate")),
        "dog" => include_bytes!(concat!(env!("OUT_DIR"), "/dog.xml.deflate")),
        "polar_bear" => include_bytes!(concat!(env!("OUT_DIR"), "/polar_bear.xml.deflate")),
        "goat" => include_bytes!(concat!(env!("OUT_DIR"), "/goat.xml.deflate")),
        "stegosaurus" => include_bytes!(concat!(env!("OUT_DIR"), "/stegosaurus.xml.deflate")),
        _ => return None,
    };
    String::from_utf8(miniz_oxide::inflate::decompress_to_vec(compressed).ok()?).ok()
}

/// Bundled preview PNGs are small and avoid a network request or full XML decode.
pub fn icon(id: &str) -> Option<image::RgbaImage> {
    let bytes: &[u8] = match id {
        "highland_cow" => include_bytes!("../catalog_icons/highland_cow.png"),
        "dog" => include_bytes!("../catalog_icons/dog.png"),
        "polar_bear" => include_bytes!("../catalog_icons/polar_bear.png"),
        "goat" => include_bytes!("../catalog_icons/goat.png"),
        "stegosaurus" => include_bytes!("../catalog_icons/stegosaurus.png"),
        _ => return None,
    };
    Some(image::load_from_memory(bytes).ok()?.to_rgba8())
}

/// Keep filesystem packs and user overrides preferred. If missing or corrupt,
/// fall back to the requested built-in, not to a different mascot.
pub fn load_pack(id: &str, override_path: Option<PathBuf>) -> Result<DeskpetPack, String> {
    if let Some(path) = override_path
        && let Ok(xml) = std::fs::read_to_string(path)
        && let Ok(pack) = DeskpetPack::parse(&xml)
    {
        return Ok(pack);
    }
    let xml = xml(id).ok_or_else(|| format!("No valid mascot pack: {id}"))?;
    DeskpetPack::parse(&xml)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashSet;

    #[test]
    fn all_five_builtin_packs_decode_and_parse_without_assets() {
        let empty = tempfile::tempdir().unwrap();
        let mut distinct = HashSet::new();
        for id in IDS {
            let data = xml(id).unwrap();
            assert!(distinct.insert(data));
            let pack = load_pack(id, Some(empty.path().join(id).join("deskpet.xml"))).unwrap();
            assert!(!pack.frames.is_empty(), "{id}");
            let icon = icon(id).unwrap();
            assert!(icon.width() > 0 && icon.height() > 0, "{id}");
        }
        assert_eq!(distinct.len(), 5);
        assert!(xml("missing").is_none());
        assert!(load_pack("missing", None).is_err());
    }

    #[test]
    fn filesystem_override_wins_and_corrupt_override_recovers() {
        let temp = tempfile::tempdir().unwrap();
        let path = temp.path().join("deskpet.xml");
        std::fs::write(&path, xml("dog").unwrap()).unwrap();
        let expected = load_pack("dog", None).unwrap();
        let actual = load_pack("highland_cow", Some(path.clone())).unwrap();
        assert_eq!(actual.frames, expected.frames);
        std::fs::write(&path, "invalid xml").unwrap();
        let recovered = load_pack("highland_cow", Some(path)).unwrap();
        assert_eq!(recovered.frames, load_pack("highland_cow", None).unwrap().frames);
    }
}
