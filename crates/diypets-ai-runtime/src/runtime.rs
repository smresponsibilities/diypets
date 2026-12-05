use anyhow::{Context, Result, ensure, bail};
use ort::{environment::Environment, ep::{self, ExecutionProviderDispatch}, session::Session, value::{DynValue, Tensor, TensorElementType, ValueType, Outlet}};
use half::f16;
use std::{collections::BTreeMap, sync::OnceLock};
use crate::manifest::{Registry, TensorSpec, ModelSpec};

static ENV: OnceLock<Result<Environment, String>> = OnceLock::new();
fn environment() -> Result<&'static Environment> {
    ENV.get_or_init(|| {
        #[cfg(feature = "load-dynamic")]
        let builder = if let Some(path) = std::env::var_os("ORT_DYLIB_PATH") {
            ort::init_from(std::path::PathBuf::from(path)).map_err(|e|e.to_string())?
        } else { ort::init() };
        #[cfg(not(feature = "load-dynamic"))]
        let builder = ort::init();
        builder.with_name("diypets").with_telemetry(false).build().map_err(|e|e.to_string())
    })
        .as_ref().map_err(|e| anyhow::anyhow!("{e}"))
}
fn providers(request: &str) -> Result<Vec<ExecutionProviderDispatch>> {
    let mut candidates: Vec<(&str, ExecutionProviderDispatch)> = vec![
        #[cfg(feature = "cuda")]
        ("cuda", ep::CUDA::default().build()),
        #[cfg(all(feature = "directml", target_os = "windows"))]
        ("directml", ep::DirectML::default().build()),
        #[cfg(all(feature = "coreml", target_os = "macos"))]
        ("coreml", ep::CoreML::default().build()),
    ];
    match request {
        "cpu" => Ok(vec![ep::CPU::default().build().error_on_failure()]),
        "auto" => {
            let mut out: Vec<_> = candidates.drain(..).map(|(_, ep)| ep).collect();
            out.push(ep::CPU::default().build());
            Ok(out)
        }
        "cuda" | "directml" | "coreml" => {
            let (_, provider) = candidates.into_iter().find(|(name, _)| *name == request)
                .with_context(|| format!("requested EP {request} not compiled for this platform"))?;
            Ok(vec![provider.error_on_failure()])
        }
        _ => bail!("DIYPETS_EP must be auto|cpu|cuda|directml|coreml"),
    }
}
fn validate(ports: &[Outlet], specs: &BTreeMap<String, TensorSpec>) -> Result<()> {
    ensure!(ports.len() == specs.len(), "tensor count mismatch");
    for port in ports {
        let spec = specs.get(port.name()).with_context(|| format!("unexpected tensor {}", port.name()))?;
        let ValueType::Tensor { ty, shape, .. } = port.dtype() else { bail!("not a tensor"); };
        let expected = match spec.dtype.as_str() {
            "f32" => TensorElementType::Float32,
            "f16" => TensorElementType::Float16,
            "i64" => TensorElementType::Int64,
            _ => bail!("unsupported dtype"),
        };
        ensure!(*ty == expected, "dtype mismatch: {}", port.name());
        ensure!(shape.len() == spec.shape.len() && shape.iter().zip(&spec.shape).all(|(a,b)| a == b || *a == -1 || *b == -1), "shape mismatch: {}", port.name());
    }
    Ok(())
}
pub struct Model {
    pub session: Session,
    pub spec: ModelSpec,
}
impl Model {
    pub fn load(registry: &Registry, id: &str) -> Result<Self> {
        let (spec, path) = registry.verified_path(id)?;
        let request = std::env::var("DIYPETS_EP").unwrap_or_else(|_| "auto".into());
        let open = |provider: &str| -> Result<Session> {
            let mut builder = Session::builder(environment()?)?
                .with_execution_providers(providers(provider)?).map_err(|e| anyhow::anyhow!("{e}"))?;
            if provider == "directml" || (provider == "auto" && cfg!(all(feature="directml",target_os="windows"))) {
                builder = builder.with_memory_pattern(false).map_err(|e| anyhow::anyhow!("{e}"))?;
            }
            if !matches!(provider, "cpu" | "auto") {
                builder = builder.with_disable_cpu_fallback().map_err(|e| anyhow::anyhow!("{e}"))?;
            }
            Ok(builder.commit_from_file(&path)?)
        };
        let session = match open(&request) {
            Ok(session) => session,
            Err(e) if request == "auto" => {
                eprintln!("Auto execution provider failed ({e}); retrying CPU");
                open("cpu").context("CPU fallback failed")?
            }
            Err(e) => return Err(e).with_context(|| format!("failed to initialize requested EP {request}")),
        };
        validate(session.inputs(), &spec.inputs)?;
        validate(session.outputs(), &spec.outputs)?;
        Ok(Self { session, spec: spec.clone() })
    }
    pub fn float_input(&self, name: &str, shape: &[usize], data: &[f32]) -> Result<DynValue> {
        let spec = self.spec.inputs.get(name).context("missing float input")?;
        ensure!(shape.len() == spec.shape.len() && shape.iter().zip(&spec.shape).all(|(a,b)| *b == -1 || *a as i64 == *b), "input shape mismatch: {name}");
        ensure!(data.iter().all(|v| v.is_finite()), "non-finite input");
        match spec.dtype.as_str() {
            "f32" => Ok(Tensor::from_array((shape.to_vec(), data.to_vec()))?.into_dyn()),
            "f16" => Ok(Tensor::from_array((shape.to_vec(), data.iter().map(|x| f16::from_f32(*x)).collect::<Vec<_>>()))?.into_dyn()),
            _ => bail!("input {name} not float"),
        }
    }
}
pub fn floats(value: &DynValue, expected: &[i64]) -> Result<Vec<f32>> {
    let (shape, data) = match value.dtype() {
        ValueType::Tensor { ty: TensorElementType::Float32, .. } => {
            let (s, d) = value.try_extract_tensor::<f32>()?; (s, d.to_vec())
        }
        ValueType::Tensor { ty: TensorElementType::Float16, .. } => {
            let (s, d) = value.try_extract_tensor::<f16>()?; (s, d.iter().map(|v| v.to_f32()).collect())
        }
        _ => bail!("expected float output"),
    };
    ensure!(shape.iter().copied().eq(expected.iter().copied()), "unexpected output shape: {shape:?}");
    ensure!(data.iter().all(|v| v.is_finite()), "non-finite output");
    Ok(data)
}
