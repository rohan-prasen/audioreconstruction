use std::{
    fs, io,
    path::{Path, PathBuf},
    sync::Arc,
};

use ort::{
    environment::Environment,
    ep::{self, ExecutionProvider},
    session::{Session, builder::SessionBuilder},
    sys,
    value::{Outlet, TensorElementType, TensorRef, ValueType},
};
use thiserror::Error;

use crate::{
    ConfigError, ModelConfig, Progress, Provider, ProviderFallback, ProviderPreference, audio,
    metadata, provider::ProviderSession, segments::run_segments,
};

/// An ONNX Runtime environment provisioned with a local shared library.
#[derive(Clone)]
pub struct Runtime {
    environment: Environment,
    library: Arc<libloading::Library>,
}

/// A validated export and its reusable inference session.
pub struct ReconstructionModel {
    config: ModelConfig,
    runtime: Runtime,
    model_path: PathBuf,
    session: ProviderSession<Session>,
}

/// Diagnostics from a successfully published FLAC.
#[derive(Debug)]
pub struct ReconstructionReport {
    /// The provider configured on the current session after any fallback.
    pub provider: Provider,
    pub fallback: Option<ProviderFallback>,
    pub metadata_warning: Option<String>,
}

#[derive(Debug, Error)]
pub enum ReconstructionError {
    #[error(transparent)]
    Config(#[from] ConfigError),
    #[error("could not read model {path}: {source}")]
    Asset { path: PathBuf, source: io::Error },
    #[error("could not initialize ONNX Runtime: {0}")]
    Runtime(String),
    #[error("incompatible ONNX model: {0}")]
    Model(String),
    #[error("invalid input audio: {0}")]
    Input(String),
    #[error("ONNX inference failed: {0}")]
    Inference(String),
    #[error("could not write output {path}: {source}")]
    Output { path: PathBuf, source: io::Error },
}

impl Runtime {
    /// Loads a locally provisioned ONNX Runtime shared library.
    pub fn load(library: impl AsRef<Path>) -> Result<Self, ReconstructionError> {
        let library = library.as_ref();
        let path = library.canonicalize().map_err(|error| {
            ReconstructionError::Runtime(format!("{}: {error}", library.display()))
        })?;
        let environment = ort::init_from(&path)
            .map_err(|error| ReconstructionError::Runtime(error.to_string()))?
            .build()
            .map_err(|error| ReconstructionError::Runtime(error.to_string()))?;
        // Verify the requested image backs ort's process-wide API before using provider symbols.
        let library = unsafe {
            let library = libloading::Library::new(path).map_err(runtime_error)?;
            let get_base: libloading::Symbol<
                unsafe extern "system" fn() -> *const sys::OrtApiBase,
            > = library.get(b"OrtGetApiBase").map_err(runtime_error)?;
            let base = get_base()
                .as_ref()
                .ok_or_else(|| runtime_error("ONNX Runtime returned no API base"))?;
            if !std::ptr::eq((base.GetApi)(sys::ORT_API_VERSION), ort::api()) {
                return Err(runtime_error(
                    "the process is using a different ONNX Runtime library",
                ));
            }
            library
        };
        Ok(Self {
            environment,
            library: Arc::new(library),
        })
    }

    /// Opens a generator with the requested provider preference.
    pub fn load_model(
        &self,
        model: impl AsRef<Path>,
        config: impl AsRef<Path>,
        preference: ProviderPreference,
    ) -> Result<ReconstructionModel, ReconstructionError> {
        let config = ModelConfig::load(config)?;
        let path = model.as_ref();
        let metadata = fs::metadata(path).map_err(|source| ReconstructionError::Asset {
            path: path.into(),
            source,
        })?;
        if !metadata.is_file() {
            return Err(ReconstructionError::Asset {
                path: path.into(),
                source: io::Error::new(io::ErrorKind::InvalidInput, "expected a model file"),
            });
        }
        let model_path = path
            .canonicalize()
            .map_err(|source| ReconstructionError::Asset {
                path: path.into(),
                source,
            })?;
        let session =
            ProviderSession::open(preference.preferred(std::env::consts::OS), |provider| {
                open_session(self, &model_path, config, provider)
            })?;
        Ok(ReconstructionModel {
            config,
            runtime: self.clone(),
            model_path,
            session,
        })
    }
}

impl ReconstructionModel {
    pub fn config(&self) -> ModelConfig {
        self.config
    }

    /// Reconstructs a source file and publishes a complete FLAC at the destination.
    pub fn reconstruct_file(
        &mut self,
        input: impl AsRef<Path>,
        output: impl AsRef<Path>,
        progress: Option<&mut dyn FnMut(Progress)>,
    ) -> Result<ReconstructionReport, ReconstructionError> {
        let (input, output) = (input.as_ref(), output.as_ref());
        let output_error = |source| ReconstructionError::Output {
            path: output.into(),
            source,
        };
        let input = input
            .canonicalize()
            .map_err(|error| ReconstructionError::Input(format!("{}: {error}", input.display())))?;
        let identity = same_file::Handle::from_path(&input)
            .map_err(|error| ReconstructionError::Input(format!("{}: {error}", input.display())))?;
        let directory = output
            .parent()
            .filter(|parent| !parent.as_os_str().is_empty())
            .unwrap_or_else(|| Path::new("."))
            .canonicalize()
            .map_err(output_error)?;
        let basename = output
            .as_os_str()
            .as_encoded_bytes()
            .rsplit(|byte| std::path::is_separator(char::from(*byte)))
            .next()
            .unwrap_or_default();
        let filename = output
            .file_name()
            .filter(|_| !matches!(basename, b"" | b"." | b".."))
            .ok_or_else(|| {
                output_error(io::Error::new(
                    io::ErrorKind::InvalidInput,
                    "expected an output filename",
                ))
            })?;
        // Anchor both paths before calling user progress code.
        let destination = directory.join(filename);
        check_destination(&identity, &destination).map_err(output_error)?;
        let (mut channels, input_peak) = audio::prepare(&input, self.config)
            .map_err(|error| ReconstructionError::Input(format!("{}: {error}", input.display())))?;
        self.reconstruct_prepared(&mut channels, progress)?;
        audio::restore_level(&mut channels, input_peak);
        let metadata_warning = publish_output(&identity, &destination, |staged| {
            audio::write_flac(staged, &channels, self.config)?;
            metadata::copy(&input, staged)
        })
        .map_err(output_error)?;
        Ok(ReconstructionReport {
            provider: self.session.provider,
            fallback: self.session.fallback.clone(),
            metadata_warning,
        })
    }

    fn reconstruct_prepared(
        &mut self,
        channels: &mut [Vec<f32>],
        progress: Option<&mut dyn FnMut(Progress)>,
    ) -> Result<(), ReconstructionError> {
        let shape = tensor_shape(self.config);
        let (runtime, model_path, config) = (&self.runtime, &self.model_path, self.config);
        run_segments(channels, config, progress, |input, output| {
            self.session.run(
                |provider| open_session(runtime, model_path, config, provider),
                |session| run_segment(session, shape, input, output),
            )
        })
    }
}

fn publish_output<T>(
    source: &same_file::Handle,
    destination: &Path,
    finalize: impl FnOnce(&Path) -> io::Result<T>,
) -> io::Result<T> {
    let directory = destination.parent().ok_or_else(|| {
        io::Error::new(
            io::ErrorKind::InvalidInput,
            "expected an output parent directory",
        )
    })?;
    let mut staging_builder = tempfile::Builder::new();
    staging_builder.prefix(".audioreconstructor-");
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        staging_builder.permissions(fs::Permissions::from_mode(0o700));
    }
    let staging = staging_builder.tempdir_in(directory)?;
    let staged = tempfile::Builder::new()
        .suffix(".flac")
        .tempfile_in(staging.path())?
        .into_temp_path();
    let report = finalize(&staged)?;
    check_destination(source, destination)?;
    staged.persist(destination).map_err(|error| error.error)?;
    Ok(report)
}

fn check_destination(source: &same_file::Handle, destination: &Path) -> io::Result<()> {
    match same_file::Handle::from_path(destination) {
        Ok(handle) if source == &handle => Err(io::Error::new(
            io::ErrorKind::InvalidInput,
            "source and destination are the same file",
        )),
        Ok(_) => Ok(()),
        Err(error) if error.kind() == io::ErrorKind::NotFound => Ok(()),
        Err(error) => Err(error),
    }
}

fn open_session(
    runtime: &Runtime,
    model_path: &Path,
    config: ModelConfig,
    provider: Provider,
) -> Result<Session, ReconstructionError> {
    let builder = Session::builder(&runtime.environment).map_err(runtime_error)?;
    let session = configure_provider(builder, provider, &runtime.library)?
        .commit_from_file(model_path)
        .map_err(|error| ReconstructionError::Model(error.to_string()))?;
    let shape = tensor_shape(config).map(|size| size as i64);
    validate_outlet(session.inputs(), "audio", shape)?;
    validate_outlet(session.outputs(), "audio_out", shape)?;
    Ok(session)
}

fn runtime_error(error: impl std::fmt::Display) -> ReconstructionError {
    ReconstructionError::Runtime(error.to_string())
}

fn configure_provider(
    builder: SessionBuilder,
    provider: Provider,
    library: &libloading::Library,
) -> Result<SessionBuilder, ReconstructionError> {
    let (builder, provider) = match provider {
        Provider::Cpu => (builder, ep::CPU::default().build()),
        Provider::CoreMl => return configure_coreml(builder, library),
        Provider::DirectMl if ep::DirectML::is_available().map_err(runtime_error)? => {
            let builder = builder
                .with_memory_pattern(false)
                .map_err(runtime_error)?
                .with_parallel_execution(false)
                .map_err(runtime_error)?;
            (builder, ep::DirectML::default().with_device_id(0).build())
        }
        provider => {
            return Err(ReconstructionError::Runtime(format!(
                "{provider:?} is unavailable"
            )));
        }
    };
    builder
        .with_execution_providers([provider.error_on_failure()])
        .map_err(runtime_error)
}

#[cfg(target_os = "macos")]
fn configure_coreml(
    mut builder: SessionBuilder,
    library: &libloading::Library,
) -> Result<SessionBuilder, ReconstructionError> {
    use ort::AsPointer;
    if !ep::CoreML::is_available().map_err(runtime_error)? {
        return Err(runtime_error("Core ML is unavailable"));
    }
    // API 20 needs the dedicated entry point from this same runtime image.
    unsafe {
        type Register = unsafe extern "C" fn(*mut sys::OrtSessionOptions, u32) -> sys::OrtStatusPtr;
        let register: libloading::Symbol<Register> = library
            .get(b"OrtSessionOptionsAppendExecutionProvider_CoreML")
            .map_err(runtime_error)?;
        ort::Error::result_from_status(register(builder.ptr_mut(), 0)).map_err(runtime_error)?;
    }
    Ok(builder)
}

#[cfg(not(target_os = "macos"))]
fn configure_coreml(
    _: SessionBuilder,
    _: &libloading::Library,
) -> Result<SessionBuilder, ReconstructionError> {
    Err(runtime_error("Core ML is unavailable on this platform"))
}

fn run_segment(
    session: &mut Session,
    shape: [usize; 3],
    input: &[f32],
    output: &mut [f32],
) -> Result<(), ReconstructionError> {
    let input = TensorRef::from_array_view((shape, input)).map_err(inference_error)?;
    let results = session
        .run(ort::inputs!["audio" => input])
        .map_err(inference_error)?;
    let (actual_shape, values) = results["audio_out"]
        .try_extract_tensor::<f32>()
        .map_err(inference_error)?;
    copy_output(actual_shape, values, shape, output)
}

fn tensor_shape(config: ModelConfig) -> [usize; 3] {
    [1, config.channels(), config.segment_length()]
}

fn inference_error(error: ort::Error) -> ReconstructionError {
    ReconstructionError::Inference(error.to_string())
}

fn copy_output(
    actual_shape: &[i64],
    values: &[f32],
    shape: [usize; 3],
    output: &mut [f32],
) -> Result<(), ReconstructionError> {
    if actual_shape != shape.map(|size| size as i64) || values.len() != output.len() {
        return Err(ReconstructionError::Inference(
            "unexpected output tensor shape".into(),
        ));
    }
    if values.iter().any(|sample| !sample.is_finite()) {
        return Err(ReconstructionError::Inference(
            "output tensor contains a non-finite sample".into(),
        ));
    }
    output.copy_from_slice(values);
    Ok(())
}

fn validate_outlet(
    outlets: &[Outlet],
    name: &str,
    shape: [i64; 3],
) -> Result<(), ReconstructionError> {
    if let [outlet] = outlets
        && outlet.name() == name
        && let ValueType::Tensor {
            ty, shape: actual, ..
        } = outlet.dtype()
        && *ty == TensorElementType::Float32
        && **actual == shape
    {
        return Ok(());
    }
    Err(ReconstructionError::Model(format!(
        "expected float32 {name} with shape {shape:?}, got {outlets:?}"
    )))
}

#[cfg(test)]
#[path = "../tests/unit/model.rs"]
mod tests;
