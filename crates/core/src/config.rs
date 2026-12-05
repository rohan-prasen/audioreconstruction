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
#[path = "../tests/unit/config.rs"]
mod tests;
