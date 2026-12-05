//! Self-contained view-model types for `audioreconstructor-tui`.

use std::fmt;
use std::path::PathBuf;
use std::time::Duration;

use crate::theme::{ColorMode, MotionMode};

/// Execution provider displayed alongside active and completed audio work.
#[derive(Clone, Debug, Eq, PartialEq)]
pub enum ProviderLabel {
    Auto,
    Cpu,
    CoreMl,
    DirectMl,
    Custom(String),
}

impl ProviderLabel {
    /// Human-readable display label for terminal status lines.
    pub fn as_str(&self) -> &str {
        match self {
            Self::Auto => "Auto",
            Self::Cpu => "CPU",
            Self::CoreMl => "CoreML",
            Self::DirectMl => "DirectML",
            Self::Custom(label) => label.as_str(),
        }
    }
}

impl fmt::Display for ProviderLabel {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(self.as_str())
    }
}

/// Diagnostic describing an automatic fallback from an accelerator to CPU.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct FallbackNotice {
    pub attempted: ProviderLabel,
    pub active: ProviderLabel,
    pub reason: String,
}

impl FallbackNotice {
    /// Creates a new provider fallback notice.
    pub fn new(attempted: ProviderLabel, active: ProviderLabel, reason: impl Into<String>) -> Self {
        Self {
            attempted,
            active,
            reason: reason.into(),
        }
    }

    /// Formats a calm, plain-language summary line for the user.
    pub fn headline(&self) -> String {
        if self.reason.trim().is_empty() {
            format!(
                "{} unavailable, continuing on {}",
                self.attempted, self.active
            )
        } else {
            format!(
                "{} unavailable, continuing on {} ({})",
                self.attempted,
                self.active,
                self.reason.trim()
            )
        }
    }
}

/// Transfer progress for asset downloads during `setup`.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct ByteProgress {
    pub downloaded: u64,
    pub total: Option<u64>,
}

impl ByteProgress {
    /// Creates a download progress snapshot.
    pub fn new(downloaded: u64, total: Option<u64>) -> Self {
        Self { downloaded, total }
    }

    /// Returns bounded percentage (`0..=100`) when a non-zero total is known.
    pub fn percent(&self) -> Option<u8> {
        let total = self.total.filter(|&bytes| bytes > 0)?;
        let clamped = self.downloaded.min(total);
        Some(((u128::from(clamped) * 100) / u128::from(total)) as u8)
    }
}

/// State of a single check or asset row during `setup` or `doctor`.
#[derive(Clone, Debug, Eq, PartialEq)]
pub enum CheckKind {
    Pending,
    Active { progress: Option<ByteProgress> },
    Cached,
    Pass,
    Skip,
    Warn,
    Fail,
}

/// A single row displayed in a `setup` or `doctor` checklist.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct CheckRow {
    pub id: String,
    pub label: String,
    pub detail: Option<String>,
    pub kind: CheckKind,
}

impl CheckRow {
    /// Creates a checklist row.
    pub fn new(
        id: impl Into<String>,
        label: impl Into<String>,
        kind: CheckKind,
        detail: Option<String>,
    ) -> Self {
        Self {
            id: id.into(),
            label: label.into(),
            detail,
            kind,
        }
    }
}

/// Final overall health summary for `doctor` or `setup`.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum HealthStatus {
    Healthy,
    Unhealthy,
}

/// Live progress snapshot for an audio file currently being reconstructed.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct FileProgress {
    pub label: String,
    percent: u8,
    pub segments: Option<(usize, usize)>,
    pub provider: Option<ProviderLabel>,
    pub status_override: Option<String>,
}

impl FileProgress {
    /// Creates a new progress snapshot, clamping `percent` to `0..=100`.
    pub fn new(label: impl Into<String>, percent: u8) -> Self {
        Self {
            label: label.into(),
            percent: percent.min(100),
            segments: None,
            provider: None,
            status_override: None,
        }
    }

    /// Returns the bounded completion percentage (`0..=100`).
    pub fn percent(&self) -> u8 {
        self.percent
    }

    /// Updates the completion percentage, clamping to `0..=100`.
    pub fn set_percent(&mut self, percent: u8) {
        self.percent = percent.min(100);
    }

    /// Attaches completed/total segment counts.
    pub fn with_segments(mut self, completed: usize, total: usize) -> Self {
        self.segments = Some((completed.min(total), total));
        self
    }

    /// Attaches the active execution provider label.
    pub fn with_provider(mut self, provider: ProviderLabel) -> Self {
        self.provider = Some(provider);
        self
    }

    /// Overrides the rotating audiophile status phrase for this update.
    pub fn with_status(mut self, status: impl Into<String>) -> Self {
        self.status_override = Some(status.into());
        self
    }
}

/// Completed output metadata for a successfully reconstructed file.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct FileSummary {
    pub input_label: String,
    pub output_path: PathBuf,
    pub sample_rate_hz: Option<u32>,
    pub channels: Option<u16>,
    pub provider: Option<ProviderLabel>,
    pub elapsed: Option<Duration>,
    pub metadata_warning: Option<String>,
}

impl FileSummary {
    /// Creates a minimal summary with source label and saved FLAC path.
    pub fn new(input_label: impl Into<String>, output_path: impl Into<PathBuf>) -> Self {
        Self {
            input_label: input_label.into(),
            output_path: output_path.into(),
            sample_rate_hz: None,
            channels: None,
            provider: None,
            elapsed: None,
            metadata_warning: None,
        }
    }

    /// Attaches reconstructed audio format info (e.g., 44100 Hz, 2 channels).
    pub fn with_audio_format(mut self, sample_rate_hz: u32, channels: u16) -> Self {
        self.sample_rate_hz = Some(sample_rate_hz);
        self.channels = Some(channels);
        self
    }

    /// Attaches the effective execution provider used.
    pub fn with_provider(mut self, provider: ProviderLabel) -> Self {
        self.provider = Some(provider);
        self
    }

    /// Attaches wall-clock elapsed time.
    pub fn with_elapsed(mut self, elapsed: Duration) -> Self {
        self.elapsed = Some(elapsed);
        self
    }

    /// Attaches a non-fatal metadata warning.
    pub fn with_metadata_warning(mut self, warning: impl Into<String>) -> Self {
        self.metadata_warning = Some(warning.into());
        self
    }
}

/// A single failed file entry recorded in batch mode.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct BatchFailure {
    pub input_label: String,
    pub error: String,
}

impl BatchFailure {
    /// Creates a batch failure entry.
    pub fn new(input_label: impl Into<String>, error: impl Into<String>) -> Self {
        Self {
            input_label: input_label.into(),
            error: error.into(),
        }
    }
}

/// Rendering configuration controlling color, motion, and frame cadence.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct RenderConfig {
    pub color: ColorMode,
    pub motion: MotionMode,
    pub tick_interval: Duration,
}

impl Default for RenderConfig {
    fn default() -> Self {
        Self {
            color: ColorMode::Auto,
            motion: MotionMode::Auto,
            tick_interval: Duration::from_millis(75),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn file_progress_clamps_percentages_and_segments() {
        let mut progress = FileProgress::new("song.mp3", 145)
            .with_segments(9, 4)
            .with_provider(ProviderLabel::CoreMl);
        assert_eq!(progress.percent(), 100);
        assert_eq!(progress.segments, Some((4, 4)));
        assert_eq!(progress.provider, Some(ProviderLabel::CoreMl));

        progress.set_percent(255);
        assert_eq!(progress.percent(), 100);
        progress.set_percent(42);
        assert_eq!(progress.percent(), 42);
    }

    #[test]
    fn byte_progress_computes_bounded_percentage() {
        assert_eq!(ByteProgress::new(50, Some(100)).percent(), Some(50));
        assert_eq!(ByteProgress::new(150, Some(100)).percent(), Some(100));
        assert_eq!(ByteProgress::new(10, Some(0)).percent(), None);
        assert_eq!(ByteProgress::new(10, None).percent(), None);
    }

    #[test]
    fn fallback_notice_formats_plain_language_headline() {
        let notice = FallbackNotice::new(
            ProviderLabel::DirectMl,
            ProviderLabel::Cpu,
            "no compatible GPU adapter",
        );
        assert_eq!(
            notice.headline(),
            "DirectML unavailable, continuing on CPU (no compatible GPU adapter)"
        );

        let brief = FallbackNotice::new(ProviderLabel::CoreMl, ProviderLabel::Cpu, "  ");
        assert_eq!(brief.headline(), "CoreML unavailable, continuing on CPU");
    }
}
