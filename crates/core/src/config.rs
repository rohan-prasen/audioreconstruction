use std::{
    fs, io, mem,
    path::{Path, PathBuf},
};

use serde::Deserialize;
use thiserror::Error;

/// Validated settings read from the config accompanying an Audioreconstruction export.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct ModelConfig(Settings);

#[derive(Clone, Copy, Debug, Deserialize, Eq, PartialEq)]
struct Settings {
    sample_rate: u32,
    segment_length: usize,
    in_channels: usize,
}

#[derive(Debug, Error)]
pub enum ConfigError {
    #[error("could not read config {path}: {source}")]
    Read { path: PathBuf, source: io::Error },
    #[error("could not parse config {path}: {source}")]
    Parse {
        path: PathBuf,
        source: serde_json::Error,
    },
    #[error("config {path} contains an invalid sample rate or tensor size")]
    Dimensions { path: PathBuf },
}

impl ModelConfig {
    /// Reads audio settings and verifies that one input tensor can be represented.
    pub fn load(path: impl AsRef<Path>) -> Result<Self, ConfigError> {
        let path = path.as_ref();
        let data = fs::read(path).map_err(|source| ConfigError::Read {
            path: path.into(),
            source,
        })?;
        let config: Settings =
            serde_json::from_slice(&data).map_err(|source| ConfigError::Parse {
                path: path.into(),
                source,
            })?;
        let tensor_size = config
            .segment_length
            .checked_mul(config.in_channels)
            .and_then(|samples| samples.checked_mul(mem::size_of::<f32>()));
        if !(1..=i32::MAX as u32).contains(&config.sample_rate)
            || config.in_channels > i32::MAX as usize
            || !tensor_size.is_some_and(|size| (1..=isize::MAX as usize).contains(&size))
        {
            return Err(ConfigError::Dimensions { path: path.into() });
        }
        Ok(Self(config))
    }

    pub fn sample_rate(&self) -> u32 {
        self.0.sample_rate
    }

    pub fn segment_length(&self) -> usize {
        self.0.segment_length
    }

    pub fn channels(&self) -> usize {
        self.0.in_channels
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn loads_the_current_export_config() {
        let path =
            Path::new(env!("CARGO_MANIFEST_DIR")).join("../../packages/onnx/exported/config.json");
        let config = ModelConfig::load(path).unwrap();
        assert_eq!(config.sample_rate(), 44_100);
        assert_eq!(config.segment_length(), 131_072);
        assert_eq!(config.channels(), 2);
    }

    #[test]
    fn classifies_invalid_configs() {
        let temp = tempfile::tempdir().unwrap();
        let path = temp.path().join("config.json");
        assert!(matches!(
            ModelConfig::load(&path),
            Err(ConfigError::Read { .. })
        ));
        for data in [
            r#"{"sample_rate":44100,"in_channels":2}"#,
            r#"{"sample_rate":"44100","segment_length":1,"in_channels":2}"#,
            r#"{"sample_rate":44100,"segment_length":-1,"in_channels":2}"#,
        ] {
            fs::write(&path, data).unwrap();
            assert!(matches!(
                ModelConfig::load(&path),
                Err(ConfigError::Parse { .. })
            ));
        }
        for data in [
            r#"{"sample_rate":44100,"segment_length":1,"in_channels":0}"#.to_owned(),
            r#"{"sample_rate":0,"segment_length":1,"in_channels":2}"#.to_owned(),
            format!(
                r#"{{"sample_rate":44100,"segment_length":{},"in_channels":2}}"#,
                usize::MAX
            ),
        ] {
            fs::write(&path, data).unwrap();
            assert!(matches!(
                ModelConfig::load(&path),
                Err(ConfigError::Dimensions { .. })
            ));
        }
    }
}
