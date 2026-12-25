//! In-process audio reconstruction using local Audioreconstruction assets.

#[cfg(feature = "onnx")]
mod audio;
mod config;
#[cfg(feature = "onnx")]
mod metadata;
#[cfg(feature = "onnx")]
mod model;
#[cfg(feature = "onnx")]
mod provider;
#[cfg(feature = "onnx")]
mod resample;
#[cfg(feature = "onnx")]
mod segments;

pub use config::{ConfigError, ModelConfig};
#[cfg(feature = "onnx")]
pub use audio::mp3_decode_supported;
#[cfg(feature = "onnx")]
pub use model::{ReconstructionError, ReconstructionModel, ReconstructionReport, Runtime};
#[cfg(feature = "onnx")]
pub use provider::{Provider, ProviderFallback, ProviderPreference};
#[cfg(feature = "onnx")]
pub use segments::Progress;
