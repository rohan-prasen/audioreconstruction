//! Output-only inline terminal UI library for the Audioreconstructor CLI.
//!
//! # Quick start
//!
//! ```
//! use std::time::Duration;
//! use audioreconstructor_tui::{
//!     CheckKind, CheckRow, FileProgress, FileSummary, HealthStatus, ProviderLabel, Tui,
//! };
//!
//! // In production callers use `Tui::stdout(RenderConfig::default())`.
//! let tui = Tui::plain(Box::new(Vec::<u8>::new()));
//! tui.banner("2.0.0")?;
//!
//! let mut checks = tui.start_checklist()?;
//! checks.commit(CheckRow::new(
//!     "model",
//!     "model.onnx",
//!     CheckKind::Pass,
//!     Some("sha256 verified".into()),
//! ))?;
//! checks.finish(Some(HealthStatus::Healthy))?;
//!
//! let mut enhance = tui.start_enhance(1)?;
//! enhance.start_file("track.mp3", Some(ProviderLabel::CoreMl));
//! enhance.update_progress(
//!     FileProgress::new("track.mp3", 100)
//!         .with_segments(2, 2)
//!         .with_provider(ProviderLabel::CoreMl),
//! );
//! enhance.finish_file(
//!     FileSummary::new("track.mp3", "track.flac")
//!         .with_audio_format(44_100, 2)
//!         .with_provider(ProviderLabel::CoreMl)
//!         .with_elapsed(Duration::from_secs(2)),
//! )?;
//! enhance.finish()?;
//! # Ok::<(), std::io::Error>(())
//! ```

pub mod logo;
pub mod model;
pub mod plain;
pub mod render;
pub mod session;
pub mod shimmer;
pub mod theme;

pub use model::{
    BatchFailure, ByteProgress, CheckKind, CheckRow, FallbackNotice, FileProgress, FileSummary,
    HealthStatus, ProviderLabel, RenderConfig,
};
pub use session::{LiveChecklist, LiveEnhance, Tui};
pub use theme::{ColorMode, MotionMode, Theme};
