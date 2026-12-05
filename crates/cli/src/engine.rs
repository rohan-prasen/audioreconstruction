//! Reconstruction engine abstraction and `audioreconstructor-core` adapter.

use std::fs;
use std::path::{Path, PathBuf};
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, Instant};

use audioreconstructor_core::{
    Progress, Provider, ProviderFallback, ProviderPreference, ReconstructionModel, Runtime,
};
use audioreconstructor_tui::{FallbackNotice, ProviderLabel};

use crate::CliError;
use crate::cache::ResolvedAssets;

/// Per-segment progress update reported during reconstruction.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct SegmentProgress {
    pub completed: usize,
    pub total: usize,
}

impl SegmentProgress {
    /// Returns bounded percentage (`0..=100`).
    pub fn percent(self) -> u8 {
        if self.total == 0 {
            return 0;
        }
        let clamped = self.completed.min(self.total);
        ((clamped * 100) / self.total) as u8
    }
}

/// Completed reconstruction details for one audio file.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct FileOutcome {
    pub sample_rate_hz: u32,
    pub channels: u16,
    pub provider: ProviderLabel,
    pub fallback: Option<FallbackNotice>,
    pub metadata_warning: Option<String>,
    pub elapsed: Duration,
}

/// Result of an in-process `doctor` self-test.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct SelfTestOutcome {
    pub provider: ProviderLabel,
    pub fallback: Option<FallbackNotice>,
}

/// Factory for loading a reusable reconstruction model session.
pub trait Engine: Send + Sync {
    fn load(
        &self,
        assets: &ResolvedAssets,
        preference: ProviderPreference,
    ) -> Result<Box<dyn LoadedModel>, CliError>;
}

/// Reusable loaded reconstruction model session.
pub trait LoadedModel {
    fn reconstruct_file(
        &mut self,
        input: &Path,
        output: &Path,
        on_progress: &mut dyn FnMut(SegmentProgress),
    ) -> Result<FileOutcome, CliError>;

    fn self_test(&mut self) -> Result<SelfTestOutcome, CliError>;
}

/// Production engine backed directly by `audioreconstructor-core` in-process ONNX inference.
#[derive(Clone, Copy, Debug, Default)]
pub struct CoreEngine;

impl Engine for CoreEngine {
    fn load(
        &self,
        assets: &ResolvedAssets,
        preference: ProviderPreference,
    ) -> Result<Box<dyn LoadedModel>, CliError> {
        let runtime = shared_runtime(&assets.ort)?;
        let model = runtime
            .load_model(&assets.model, &assets.config, preference)
            .map_err(|err| CliError::Runtime(err.to_string()))?;
        Ok(Box::new(CoreLoadedModel { model }))
    }
}

fn shared_runtime(ort_path: &Path) -> Result<Runtime, CliError> {
    static PROCESS_RUNTIME: OnceLock<Mutex<Option<(PathBuf, Runtime)>>> = OnceLock::new();
    let canonical = ort_path.canonicalize().map_err(|err| {
        CliError::Runtime(format!(
            "Could not locate ONNX Runtime '{}': {err}",
            ort_path.display()
        ))
    })?;
    let slot = PROCESS_RUNTIME.get_or_init(|| Mutex::new(None));
    let mut guard = slot.lock().unwrap_or_else(|poisoned| poisoned.into_inner());
    if let Some((loaded_path, runtime)) = guard.as_ref() {
        if loaded_path == &canonical {
            return Ok(runtime.clone());
        }
        return Err(CliError::Runtime(format!(
            "ONNX Runtime is already initialized from '{}'; cannot reload from '{}'",
            loaded_path.display(),
            canonical.display()
        )));
    }
    let runtime = Runtime::load(&canonical).map_err(|err| CliError::Runtime(err.to_string()))?;
    *guard = Some((canonical, runtime.clone()));
    Ok(runtime)
}

struct CoreLoadedModel {
    model: ReconstructionModel,
}

impl LoadedModel for CoreLoadedModel {
    fn reconstruct_file(
        &mut self,
        input: &Path,
        output: &Path,
        on_progress: &mut dyn FnMut(SegmentProgress),
    ) -> Result<FileOutcome, CliError> {
        let config = self.model.config();
        let started = Instant::now();
        let mut forward = |event: Progress| {
            on_progress(SegmentProgress {
                completed: event.completed_segments,
                total: event.total_segments,
            });
        };
        let report = self
            .model
            .reconstruct_file(input, output, Some(&mut forward))
            .map_err(|err| CliError::Runtime(err.to_string()))?;

        Ok(FileOutcome {
            sample_rate_hz: config.sample_rate(),
            channels: config.channels() as u16,
            provider: map_provider(report.provider),
            fallback: report.fallback.map(map_fallback),
            metadata_warning: report.metadata_warning,
            elapsed: started.elapsed(),
        })
    }

    fn self_test(&mut self) -> Result<SelfTestOutcome, CliError> {
        let temp = tempfile::tempdir()
            .map_err(|err| CliError::Io(format!("Could not create self-test temp dir: {err}")))?;
        let input = temp.path().join("selftest.wav");
        let output = temp.path().join("selftest_reconstructed.flac");

        let config = self.model.config();
        let wav_bytes =
            build_synthetic_pcm16_wav(config.sample_rate(), config.channels() as u16, 64);
        fs::write(&input, wav_bytes)
            .map_err(|err| CliError::Io(format!("Could not write self-test WAV: {err}")))?;

        let report = self
            .model
            .reconstruct_file(&input, &output, None)
            .map_err(|err| CliError::Runtime(format!("Self-test inference failed: {err}")))?;
        let header = fs::read(&output)
            .map_err(|err| CliError::Io(format!("Could not verify self-test FLAC: {err}")))?;
        if header.len() < 4 || &header[..4] != b"fLaC" {
            return Err(CliError::Runtime(
                "Self-test output is not a valid FLAC stream".into(),
            ));
        }

        Ok(SelfTestOutcome {
            provider: map_provider(report.provider),
            fallback: report.fallback.map(map_fallback),
        })
    }
}

fn map_provider(provider: Provider) -> ProviderLabel {
    match provider {
        Provider::Cpu => ProviderLabel::Cpu,
        Provider::CoreMl => ProviderLabel::CoreMl,
        Provider::DirectMl => ProviderLabel::DirectMl,
    }
}

fn map_fallback(fallback: ProviderFallback) -> FallbackNotice {
    FallbackNotice::new(
        map_provider(fallback.attempted),
        ProviderLabel::Cpu,
        fallback.reason,
    )
}

/// Builds a minimal valid uncompressed PCM-16 WAV containing `frames` silent frames.
pub fn build_synthetic_pcm16_wav(sample_rate: u32, channels: u16, frames: u32) -> Vec<u8> {
    let bits_per_sample: u16 = 16;
    let block_align = channels * (bits_per_sample / 8);
    let byte_rate = sample_rate * u32::from(block_align);
    let data_size = frames * u32::from(block_align);
    let riff_size = 36 + data_size;

    let mut out = Vec::with_capacity((44 + data_size) as usize);
    out.extend_from_slice(b"RIFF");
    out.extend_from_slice(&riff_size.to_le_bytes());
    out.extend_from_slice(b"WAVE");
    out.extend_from_slice(b"fmt ");
    out.extend_from_slice(&16u32.to_le_bytes());
    out.extend_from_slice(&1u16.to_le_bytes()); // PCM
    out.extend_from_slice(&channels.to_le_bytes());
    out.extend_from_slice(&sample_rate.to_le_bytes());
    out.extend_from_slice(&byte_rate.to_le_bytes());
    out.extend_from_slice(&block_align.to_le_bytes());
    out.extend_from_slice(&bits_per_sample.to_le_bytes());
    out.extend_from_slice(b"data");
    out.extend_from_slice(&data_size.to_le_bytes());
    out.resize(out.len() + data_size as usize, 0);
    out
}
