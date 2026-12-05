//! Non-TTY line-oriented plain-text fallback renderer.
//!
//! Emits concise, newline-delimited status and result lines with zero ANSI
//! escape sequences and no intermediate progress redraw spam.

use std::io::{self, Write};

use crate::model::{BatchFailure, CheckKind, CheckRow, FallbackNotice, FileSummary, HealthStatus};
use crate::render::{format_audio_meta, format_bytes, format_duration, format_version_tag};

/// Writes a plain-text versioned banner line.
pub fn write_banner(out: &mut dyn Write, version: &str) -> io::Result<()> {
    writeln!(
        out,
        "audioreconstructor {} — restore lossy audio to lossless FLAC",
        format_version_tag(version)
    )?;
    out.flush()
}

/// Writes a plain-text informational note.
pub fn write_note(out: &mut dyn Write, message: &str) -> io::Result<()> {
    writeln!(out, "{message}")?;
    out.flush()
}

/// Writes a plain-text error line.
pub fn write_error(out: &mut dyn Write, message: &str) -> io::Result<()> {
    writeln!(out, "error: {message}")?;
    out.flush()
}

/// Writes a plain-text checklist row.
pub fn write_check_row(out: &mut dyn Write, row: &CheckRow) -> io::Result<()> {
    let tag = match &row.kind {
        CheckKind::Pending => "[WAIT]",
        CheckKind::Active { .. } => "[WORK]",
        CheckKind::Cached => "[CACHED]",
        CheckKind::Pass => "[PASS]",
        CheckKind::Skip => "[SKIP]",
        CheckKind::Warn => "[WARN]",
        CheckKind::Fail => "[FAIL]",
    };

    match (&row.kind, row.detail.as_deref()) {
        (CheckKind::Active { progress: Some(bp) }, _) => match bp.total {
            Some(total) => writeln!(
                out,
                "{tag} {} ({} / {})",
                row.label,
                format_bytes(bp.downloaded),
                format_bytes(total)
            )?,
            None => writeln!(out, "{tag} {} ({})", row.label, format_bytes(bp.downloaded))?,
        },
        (_, Some(detail)) if !detail.trim().is_empty() => {
            writeln!(out, "{tag} {} — {}", row.label, detail.trim())?;
        }
        _ => writeln!(out, "{tag} {}", row.label)?,
    }
    out.flush()
}

/// Writes a plain-text final health status line.
pub fn write_health(out: &mut dyn Write, status: HealthStatus) -> io::Result<()> {
    let word = match status {
        HealthStatus::Healthy => "healthy",
        HealthStatus::Unhealthy => "unhealthy",
    };
    writeln!(out, "Status: {word}")?;
    out.flush()
}

/// Writes a plain-text provider fallback notice.
pub fn write_fallback(out: &mut dyn Write, notice: &FallbackNotice) -> io::Result<()> {
    writeln!(out, "warning: {}", notice.headline())?;
    out.flush()
}

/// Writes a plain-text completed-file line for batch runs.
pub fn write_file_done(out: &mut dyn Write, summary: &FileSummary) -> io::Result<()> {
    let meta = format_meta_suffix(summary);
    writeln!(
        out,
        "ok: {} -> {}{meta}",
        summary.input_label,
        summary.output_path.display()
    )?;
    if let Some(warning) = &summary.metadata_warning {
        writeln!(out, "warning: {warning}")?;
    }
    out.flush()
}

/// Writes a plain-text failed-file line for batch runs.
pub fn write_file_failed(out: &mut dyn Write, failure: &BatchFailure) -> io::Result<()> {
    writeln!(out, "failed: {} — {}", failure.input_label, failure.error)?;
    out.flush()
}

/// Writes a plain-text final result for single-file runs.
pub fn write_single_result(out: &mut dyn Write, summary: &FileSummary) -> io::Result<()> {
    let meta = format_meta_suffix(summary);
    writeln!(out, "Saved: {}{meta}", summary.output_path.display())?;
    if let Some(warning) = &summary.metadata_warning {
        writeln!(out, "warning: {warning}")?;
    }
    out.flush()
}

/// Writes a plain-text summary block for batch runs.
pub fn write_batch_summary(
    out: &mut dyn Write,
    succeeded: usize,
    failures: &[BatchFailure],
) -> io::Result<()> {
    writeln!(
        out,
        "Summary: {succeeded} restored, {} failed",
        failures.len()
    )?;
    for failure in failures {
        writeln!(out, "  - {} — {}", failure.input_label, failure.error)?;
    }
    out.flush()
}

fn format_meta_suffix(summary: &FileSummary) -> String {
    let mut parts = Vec::new();
    if let Some(audio) = format_audio_meta(summary.sample_rate_hz, summary.channels) {
        parts.push(audio);
    }
    if let Some(provider) = &summary.provider {
        parts.push(provider.to_string());
    }
    if let Some(elapsed) = summary.elapsed {
        parts.push(format_duration(elapsed));
    }
    if parts.is_empty() {
        String::new()
    } else {
        format!(" ({})", parts.join(", "))
    }
}

#[cfg(test)]
#[path = "../tests/unit/plain.rs"]
mod tests;
