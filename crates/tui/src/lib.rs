//! Output-only inline terminal UI library for the Audioreconstructor CLI.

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
