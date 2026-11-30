use anyhow::{Context, Result, ensure};
use serde::Deserialize;
use sha2::{Digest, Sha256};
use std::{collections::BTreeMap, fs::File, io::{Read, BufReader}, path::{Path, PathBuf}};

#[derive(Debug, Clone, Deserialize)]
pub struct TensorSpec {
    pub dtype: String,
    pub shape: Vec<i64>,
}
#[derive(Debug, Clone, Deserialize)]
pub struct ModelSpec {
    pub file: String,
    pub sha256: String,
    pub inputs: BTreeMap<String, TensorSpec>,
    pub outputs: BTreeMap<String, TensorSpec>,
}
#[derive(Debug, Deserialize)]
pub struct Registry {
    pub schema_version: u32,
    pub models: BTreeMap<String, ModelSpec>,
    #[serde(skip)]
    root: PathBuf,
}
impl Registry {
    pub fn load(dir: Option<&Path>) -> Result<Self> {
        let root = match dir {
            Some(p) => p.to_owned(),
            None => std::env::var_os("DIYPETS_MODEL_DIR").map(PathBuf::from)
                .context("set DIYPETS_MODEL_DIR or --model-dir")?,
        }.canonicalize()?;
        let mut registry: Self = serde_json::from_reader(File::open(root.join("model_manifest.json"))?)?;
        ensure!(registry.schema_version == 1, "unsupported manifest version");
        registry.root = root;
        Ok(registry)
    }
    pub fn verified_path(&self, id: &str) -> Result<(&ModelSpec, PathBuf)> {
        let spec = self.models.get(id).with_context(|| format!("missing model {id}"))?;
        ensure!(spec.file.ends_with(".onnx"), "model must be ONNX");
        let p = self.root.join(&spec.file).canonicalize()?;
        ensure!(p.starts_with(&self.root) && p.is_file(), "model escapes cache directory");
        let mut file = BufReader::new(File::open(&p)?);
        let mut hash = Sha256::new();
        let mut buffer = [0u8; 65536];
        loop {
            let n = file.read(&mut buffer)?;
            if n == 0 { break; }
            hash.update(&buffer[..n]);
        }
        ensure!(format!("{:x}", hash.finalize()) == spec.sha256.to_ascii_lowercase(), "SHA-256 mismatch for {id}");
        for s in spec.inputs.values().chain(spec.outputs.values()) {
            ensure!(matches!(s.dtype.as_str(), "f32" | "f16" | "i64"), "unsupported dtype");
            ensure!(!s.shape.is_empty() && s.shape.iter().all(|d| *d > 0 || *d == -1), "invalid tensor shape");
        }
        Ok((spec, p))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn validates_hash_and_rejects_tampering() {
        let root=std::env::temp_dir().join(format!("diypets-manifest-test-{}",std::process::id()));
        std::fs::create_dir_all(&root).unwrap();
        let file=root.join("model.onnx");
        std::fs::write(&file,b"fixture").unwrap();
        let hash=format!("{:x}",Sha256::digest(b"fixture"));
        let manifest=serde_json::json!({"schema_version":1,"models":{"model":{"file":"model.onnx","sha256":hash,"inputs":{"x":{"dtype":"f32","shape":[1]}},"outputs":{"y":{"dtype":"f32","shape":[1]}}}}});
        std::fs::write(root.join("model_manifest.json"),serde_json::to_vec(&manifest).unwrap()).unwrap();
        let r=Registry::load(Some(&root)).unwrap();
        assert!(r.verified_path("model").is_ok());
        assert!(r.verified_path("unknown").is_err());
        std::fs::write(&file,b"tampered").unwrap();
        assert!(r.verified_path("model").is_err());
        std::fs::remove_dir_all(root).unwrap();
    }
}
