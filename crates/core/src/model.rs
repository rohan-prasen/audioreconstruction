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

use crate::{ConfigError, ModelConfig, Progress, audio, segments::run_segments};

/// An ONNX Runtime environment provisioned with a local shared library.
pub struct Runtime(Environment);

/// A validated export and its reusable inference session.
pub struct ReconstructionModel {
    config: ModelConfig,
    session: Session,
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
    ) -> Result<(), ReconstructionError> {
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
        staged
            .persist(output)
            .map_err(|error| output_error(error.error))?;
        Ok(())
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
mod tests {
    use super::*;

    #[test]
    fn rejects_incorrect_tensor_contracts() {
        let tensor = |ty| ValueType::Tensor {
            ty,
            shape: [1_i64, 2, 3].into(),
            dimension_symbols: ort::value::SymbolicDimensions::empty(3),
        };
        for outlet in [
            Outlet::new("wrong", tensor(TensorElementType::Float32)),
            Outlet::new("audio", tensor(TensorElementType::Int16)),
        ] {
            assert!(matches!(
                validate_outlet(&[outlet], "audio", [1, 2, 3]),
                Err(ReconstructionError::Model(_))
            ));
        }
        let mut output = [0.0; 6];
        assert!(matches!(
            copy_output(&[1, 3, 2], &[1.0; 6], [1, 2, 3], &mut output),
            Err(ReconstructionError::Inference(_))
        ));
        assert_eq!(output, [0.0; 6]);
    }

    #[test]
    fn missing_runtime_returns_a_typed_error() {
        let dir = tempfile::tempdir().unwrap();
        assert!(matches!(
            Runtime::load(dir.path().join("missing")),
            Err(ReconstructionError::Runtime(_))
        ));
    }

    #[test]
    #[ignore = "requires AUDIORECONSTRUCTOR_TEST_ORT with the native library path"]
    fn runs_current_export_and_reuses_session() {
        let runtime =
            Runtime::load(std::env::var_os("AUDIORECONSTRUCTOR_TEST_ORT").unwrap()).unwrap();
        let assets = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../packages/onnx/exported");
        let config_path = assets.join("config.json");
        let model_path = assets.join("model.onnx");
        let mut model = runtime.load_model(&model_path, &config_path).unwrap();
        let config = model.config();
        for len in [7, config.segment_length() + 1] {
            assert!(matches!(
                model.reconstruct_prepared(&mut [], None),
                Err(ReconstructionError::Input(_))
            ));
            let mut channels = vec![vec![0.25; len], vec![-0.5; len]];
            let mut seen = Vec::new();
            model
                .reconstruct_prepared(&mut channels, Some(&mut |progress| seen.push(progress)))
                .unwrap();
            assert!(channels.iter().all(|channel| channel.len() == len));
            assert!(channels.iter().flatten().all(|sample| sample.is_finite()));
            assert_eq!(seen.len(), len.div_ceil(config.segment_length()));
        }
        let dir = tempfile::tempdir().unwrap();
        let mismatched = dir.path().join("config.json");
        fs::write(
            &mismatched,
            r#"{"sample_rate":44100,"segment_length":10,"in_channels":2}"#,
        )
        .unwrap();
        assert!(matches!(
            runtime.load_model(model_path, mismatched),
            Err(ReconstructionError::Model(_))
        ));
        assert!(matches!(
            runtime.load_model(dir.path().join("missing"), config_path),
            Err(ReconstructionError::Asset { .. })
        ));
    }
}
