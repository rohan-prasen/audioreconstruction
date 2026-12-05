use std::{
    fs, io,
    path::{Path, PathBuf},
};

use ort::{
    environment::Environment,
    session::Session,
    value::{Outlet, TensorElementType, TensorRef, ValueType},
};
use thiserror::Error;

use crate::{ConfigError, ModelConfig, Progress, audio, metadata, segments::run_segments};

/// An ONNX Runtime environment provisioned with a local shared library.
pub struct Runtime(Environment);

/// A validated export and its reusable inference session.
pub struct ReconstructionModel {
    config: ModelConfig,
    session: Session,
}

/// Diagnostics from a successfully published FLAC.
#[derive(Debug)]
pub struct ReconstructionReport {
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
        let environment = ort::init_from(path)
            .map_err(|error| ReconstructionError::Runtime(error.to_string()))?
            .build()
            .map_err(|error| ReconstructionError::Runtime(error.to_string()))?;
        Ok(Self(environment))
    }

    /// Opens a local generator and validates it against the supplied export config.
    pub fn load_model(
        &self,
        model: impl AsRef<Path>,
        config: impl AsRef<Path>,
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
        let session = Session::builder(&self.0)
            .map_err(|error| ReconstructionError::Runtime(error.to_string()))?
            .commit_from_file(path)
            .map_err(|error| ReconstructionError::Model(error.to_string()))?;
        let shape = tensor_shape(config).map(|size| size as i64);
        validate_outlet(session.inputs(), "audio", shape)?;
        validate_outlet(session.outputs(), "audio_out", shape)?;
        Ok(ReconstructionModel { config, session })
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
        if output.try_exists().map_err(output_error)?
            && same_file::is_same_file(input, output).map_err(|error| {
                ReconstructionError::Input(format!("{}: {error}", input.display()))
            })?
        {
            return Err(output_error(io::Error::new(
                io::ErrorKind::InvalidInput,
                "source and destination are the same file",
            )));
        }
        let mut channels = audio::prepare(input, self.config)
            .map_err(|error| ReconstructionError::Input(format!("{}: {error}", input.display())))?;
        self.reconstruct_prepared(&mut channels, progress)?;
        let directory = output
            .parent()
            .filter(|parent| !parent.as_os_str().is_empty())
            .unwrap_or_else(|| Path::new("."));
        let staged = tempfile::Builder::new()
            .suffix(".flac")
            .tempfile_in(directory)
            .map_err(output_error)?
            .into_temp_path();
        audio::write_flac(&staged, &channels, self.config).map_err(output_error)?;
        let metadata_warning = metadata::copy(input, &staged).map_err(output_error)?;
        staged
            .persist(output)
            .map_err(|error| output_error(error.error))?;
        Ok(ReconstructionReport { metadata_warning })
    }

    fn reconstruct_prepared(
        &mut self,
        channels: &mut [Vec<f32>],
        progress: Option<&mut dyn FnMut(Progress)>,
    ) -> Result<(), ReconstructionError> {
        let shape = tensor_shape(self.config);
        run_segments(channels, self.config, progress, |input, output| {
            let input = TensorRef::from_array_view((shape, input)).map_err(inference_error)?;
            let results = self
                .session
                .run(ort::inputs!["audio" => input])
                .map_err(inference_error)?;
            let (actual_shape, values) = results["audio_out"]
                .try_extract_tensor::<f32>()
                .map_err(inference_error)?;
            copy_output(actual_shape, values, shape, output)
        })
    }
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
