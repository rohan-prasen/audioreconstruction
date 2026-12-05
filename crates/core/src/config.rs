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
        // FLAC can encode rates above 65,535 Hz in units of 10 Hz.
        let valid_rate = (1..=65_535).contains(&config.sample_rate)
            || ((65_536..=655_350).contains(&config.sample_rate)
                && config.sample_rate.is_multiple_of(10));
        if !valid_rate
            || !(1..=8).contains(&config.in_channels)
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
