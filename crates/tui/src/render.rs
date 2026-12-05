//! Pure deterministic Ratatui view renderers and Unicode-safe formatting helpers.

use std::time::Duration;

use ratatui::buffer::Buffer;
use ratatui::layout::Rect;
use ratatui::style::Modifier;
use ratatui::text::{Line, Span};
use ratatui::widgets::{Block, BorderType, Borders, Padding, Paragraph, Widget, Wrap};
use unicode_width::{UnicodeWidthChar, UnicodeWidthStr};

use crate::model::{
    BatchFailure, ByteProgress, CheckKind, CheckRow, FallbackNotice, FileProgress, FileSummary,
    HealthStatus,
};
use crate::shimmer::{active_phrase, shimmer_spans, spinner_glyph};
use crate::theme::Theme;

/// Fixed height for the inline single-file enhancement viewport.
pub const ENHANCE_SINGLE_HEIGHT: u16 = 3;
/// Fixed height for the inline batch enhancement viewport.
pub const ENHANCE_BATCH_HEIGHT: u16 = 5;
/// Fixed height for the versioned header banner.
pub const BANNER_HEIGHT: u16 = 4;

/// Immutable snapshot rendered into the live enhancement inline viewport.
#[derive(Clone, Debug, Default, Eq, PartialEq)]
pub struct EnhanceLiveState {
    pub active: Option<FileProgress>,
    pub fallback: Option<FallbackNotice>,
    pub total_files: usize,
    pub completed_files: usize,
    pub succeeded: usize,
    pub failed: usize,
}

impl EnhanceLiveState {
    /// Returns true when this session represents a multi-file folder batch.
    pub fn is_batch(&self) -> bool {
        self.total_files > 1
    }

    /// Fixed inline viewport height for this session mode.
    pub fn viewport_height(&self) -> u16 {
        if self.is_batch() {
            ENHANCE_BATCH_HEIGHT
        } else {
            ENHANCE_SINGLE_HEIGHT
        }
    }
}

/// Truncates `text` to at most `max_width` display columns, appending `…` if trimmed.
pub fn truncate_end(text: &str, max_width: usize) -> String {
    if max_width == 0 {
        return String::new();
    }
    if UnicodeWidthStr::width(text) <= max_width {
        return text.to_owned();
    }
    if max_width == 1 {
        return "…".to_owned();
    }

    let budget = max_width - 1;
    let mut out = String::new();
    let mut used = 0usize;
    for ch in text.chars() {
        let w = UnicodeWidthChar::width(ch).unwrap_or(0);
        if used + w > budget {
            break;
        }
        out.push(ch);
        used += w;
    }
    out.push('…');
    out
}

/// Truncates a path or long label in the middle so both prefix and filename stay visible.
pub fn truncate_middle(text: &str, max_width: usize) -> String {
    if max_width == 0 {
        return String::new();
    }
    if UnicodeWidthStr::width(text) <= max_width {
        return text.to_owned();
    }
    if max_width <= 3 {
        return truncate_end(text, max_width);
    }

    let budget = max_width - 1;
    let head_budget = budget / 2;
    let tail_budget = budget - head_budget;

    let mut head = String::new();
    let mut head_used = 0usize;
    for ch in text.chars() {
        let w = UnicodeWidthChar::width(ch).unwrap_or(0);
        if head_used + w > head_budget {
            break;
        }
        head.push(ch);
        head_used += w;
    }

    let mut tail_chars = Vec::new();
    let mut tail_used = 0usize;
    for ch in text.chars().rev() {
        let w = UnicodeWidthChar::width(ch).unwrap_or(0);
        if tail_used + w > tail_budget {
            break;
        }
        tail_chars.push(ch);
        tail_used += w;
    }
    tail_chars.reverse();

    let mut out = head;
    out.push('…');
    for ch in tail_chars {
        out.push(ch);
    }
    out
}

/// Formats a wall-clock duration concisely for track summaries.
pub fn format_duration(duration: Duration) -> String {
    let millis = duration.as_millis();
    if millis < 1_000 {
        format!("{millis}ms")
    } else if millis < 60_000 {
        format!("{:.1}s", duration.as_secs_f64())
    } else {
        let secs = duration.as_secs();
        format!("{}m {:02}s", secs / 60, secs % 60)
    }
}

/// Formats byte counts cleanly for asset download rows.
pub fn format_bytes(bytes: u64) -> String {
    const KB: f64 = 1024.0;
    const MB: f64 = 1024.0 * 1024.0;
    const GB: f64 = 1024.0 * 1024.0 * 1024.0;
    let value = bytes as f64;
    if bytes < 1024 {
        format!("{bytes} B")
    } else if value < MB {
        format!("{:.1} KB", value / KB)
    } else if value < GB {
        format!("{:.1} MB", value / MB)
    } else {
        format!("{:.2} GB", value / GB)
    }
}

/// Formats audio sample rate and channel count in plain language (e.g. `44.1 kHz · stereo`).
pub fn format_audio_meta(sample_rate_hz: Option<u32>, channels: Option<u16>) -> Option<String> {
    let mut parts = Vec::new();
    if let Some(rate) = sample_rate_hz {
        if rate.is_multiple_of(1000) {
            parts.push(format!("{} kHz", rate / 1000));
        } else {
            parts.push(format!("{:.1} kHz", f64::from(rate) / 1000.0));
        }
    }
    if let Some(ch) = channels {
        let label = match ch {
            1 => "mono".to_owned(),
            2 => "stereo".to_owned(),
            n => format!("{n}ch"),
        };
        parts.push(label);
    }
    if parts.is_empty() {
        None
    } else {
        Some(parts.join(" · "))
    }
}

/// Renders a crisp Codex-style inline progress bar using `━` (filled) and `─` (track).
pub fn progress_bar_spans(percent: u8, width: usize, theme: &Theme) -> Vec<Span<'static>> {
    if width == 0 {
        return Vec::new();
    }
    let clamped = usize::from(percent.min(100));
    let filled = (clamped * width + 50) / 100;
    let filled = filled.min(width);
    let empty = width - filled;

    let fill_style = if clamped >= 100 {
        theme.progress_complete
    } else {
        theme.progress_fill
    };

    let mut spans = Vec::with_capacity(2);
    if filled > 0 {
        spans.push(Span::styled("━".repeat(filled), fill_style));
    }
    if empty > 0 {
        spans.push(Span::styled("─".repeat(empty), theme.track));
    }
    spans
}

/// Normalizes a version label so `"2.0.0"` and `"v2.0.0"` both render as `"v2.0.0"`.
pub fn format_version_tag(version: &str) -> String {
    let trimmed = version.trim().trim_start_matches(['v', 'V']);
    format!("v{trimmed}")
}

/// Renders the compact rounded header banner (`audioreconstructor`, version, subtitle).
pub fn render_banner(area: Rect, buf: &mut Buffer, version: &str, theme: &Theme) {
    if area.width < 4 || area.height < 3 {
        return;
    }
    let version_tag = format_version_tag(version);
    let subtitle = "restore lossy audio to lossless FLAC";
    let desired_width = (subtitle.len() + 10).max(48) as u16;
    let box_area = Rect {
        width: area.width.min(desired_width),
        height: area.height.min(BANNER_HEIGHT),
        ..area
    };

    let inner_width = usize::from(box_area.width.saturating_sub(6));
    let title_budget = inner_width.saturating_sub(version_tag.len() + 4);
    let title_text = truncate_end("audioreconstructor", title_budget.max(4));
    let sub_text = truncate_end(subtitle, inner_width.saturating_sub(2));

    let lines = vec![
        Line::from(vec![
            Span::styled("● ", theme.success),
            Span::styled(title_text, theme.primary),
            Span::styled(format!("  {version_tag}"), theme.muted),
        ]),
        Line::from(vec![Span::raw("  "), Span::styled(sub_text, theme.muted)]),
    ];

    let block = Block::default()
        .borders(Borders::ALL)
        .border_type(BorderType::Rounded)
        .border_style(theme.border)
        .padding(Padding::horizontal(1));
    Paragraph::new(lines).block(block).render(box_area, buf);
}

/// Computes the rendered height of a standalone note line for a given terminal width.
pub fn note_height(message: &str, width: u16) -> u16 {
    wrapped_line_count(message, width.saturating_sub(2).max(1)).max(1)
}

/// Renders a calm, indented informational note.
pub fn render_note(area: Rect, buf: &mut Buffer, message: &str, theme: &Theme) {
    if area.width == 0 || area.height == 0 {
        return;
    }
    let indent_area = Rect {
        x: area.x.saturating_add(2.min(area.width)),
        width: area.width.saturating_sub(2),
        ..area
    };
    Paragraph::new(Line::from(Span::styled(message.to_owned(), theme.muted)))
        .wrap(Wrap { trim: false })
        .render(indent_area, buf);
}

/// Computes the rendered height of an error panel for a given terminal width.
pub fn error_height(message: &str, width: u16) -> u16 {
    let box_width = width.min(76);
    let inner_width = box_width.saturating_sub(4).max(1);
    wrapped_line_count(message, inner_width).saturating_add(2)
}

/// Renders a standalone error panel styled in red on color-capable terminals.
pub fn render_error(area: Rect, buf: &mut Buffer, message: &str, theme: &Theme) {
    if area.width < 4 || area.height < 3 {
        return;
    }
    let box_area = Rect {
        width: area.width.min(76),
        ..area
    };
    let block = Block::default()
        .title(Span::styled(
            " Error ",
            theme.error.add_modifier(Modifier::BOLD),
        ))
        .borders(Borders::ALL)
        .border_type(BorderType::Rounded)
        .border_style(theme.error_border)
        .padding(Padding::horizontal(1));
    Paragraph::new(Line::from(Span::styled(message.to_owned(), theme.error)))
        .wrap(Wrap { trim: false })
        .block(block)
        .render(box_area, buf);
}

/// Renders a single `setup` / `doctor` checklist row.
pub fn render_check_row(area: Rect, buf: &mut Buffer, row: &CheckRow, frame: u64, theme: &Theme) {
    if area.width == 0 || area.height == 0 {
        return;
    }
    let width = usize::from(area.width);
    let line = match &row.kind {
        CheckKind::Pending => build_static_check_line(
            "○",
            theme.muted,
            &row.label,
            theme.muted,
            row.detail.as_deref(),
            theme.muted,
            width,
        ),
        CheckKind::Cached => build_static_check_line(
            "✓",
            theme.success,
            &row.label,
            theme.body,
            row.detail.as_deref().or(Some("cached")),
            theme.muted,
            width,
        ),
        CheckKind::Pass => build_static_check_line(
            "✓",
            theme.success,
            &row.label,
            theme.body,
            row.detail.as_deref(),
            theme.muted,
            width,
        ),
        CheckKind::Skip => build_static_check_line(
            "–",
            theme.muted,
            &row.label,
            theme.muted,
            row.detail.as_deref(),
            theme.muted,
            width,
        ),
        CheckKind::Warn => build_static_check_line(
            "!",
            theme.warning,
            &row.label,
            theme.body,
            row.detail.as_deref(),
            theme.warning,
            width,
        ),
        CheckKind::Fail => build_static_check_line(
            "✗",
            theme.error,
            &row.label,
            theme.error,
            row.detail.as_deref(),
            theme.error,
            width,
        ),
        CheckKind::Active { progress } => build_active_check_line(
            &row.label,
            row.detail.as_deref(),
            *progress,
            frame,
            theme,
            width,
        ),
    };
    Paragraph::new(line).render(area, buf);
}

/// Renders the final `setup` / `doctor` overall health status line.
pub fn render_health_line(area: Rect, buf: &mut Buffer, status: HealthStatus, theme: &Theme) {
    if area.width == 0 || area.height == 0 {
        return;
    }
    let (word, style) = match status {
        HealthStatus::Healthy => ("healthy", theme.success.add_modifier(Modifier::BOLD)),
        HealthStatus::Unhealthy => ("unhealthy", theme.error.add_modifier(Modifier::BOLD)),
    };
    let line = Line::from(vec![
        Span::raw("  "),
        Span::styled("Status  ", theme.muted),
        Span::styled(word, style),
    ]);
    Paragraph::new(line).render(area, buf);
}

/// Renders the live inline enhancement viewport (shimmer status, progress bar, fallback, batch footer).
pub fn render_enhance_live(
    area: Rect,
    buf: &mut Buffer,
    state: &EnhanceLiveState,
    frame: u64,
    theme: &Theme,
) {
    if area.width == 0 || area.height == 0 {
        return;
    }
    let width = usize::from(area.width);
    let mut lines: Vec<Line<'static>> = Vec::with_capacity(usize::from(state.viewport_height()));

    if let Some(active) = &state.active {
        let spin = spinner_glyph(frame, theme);
        let phrase = active_phrase(frame, active.percent(), active.status_override.as_deref());
        let phrase_budget = width.saturating_sub(5);
        let phrase_text = truncate_end(phrase, phrase_budget);

        let mut line1 = vec![
            Span::raw("  "),
            Span::styled(spin, theme.progress_fill),
            Span::raw("  "),
        ];
        line1.extend(shimmer_spans(&phrase_text, frame, theme));
        lines.push(Line::from(line1));

        lines.push(build_track_progress_line(active, width, theme));
    } else {
        let spin = spinner_glyph(frame, theme);
        let mut line1 = vec![
            Span::raw("  "),
            Span::styled(spin, theme.progress_fill),
            Span::raw("  "),
        ];
        let idle = truncate_end("Preparing audio…", width.saturating_sub(5));
        line1.extend(shimmer_spans(&idle, frame, theme));
        lines.push(Line::from(line1));
        lines.push(Line::raw(""));
    }

    if let Some(fallback) = &state.fallback {
        let text = truncate_end(&fallback.headline(), width.saturating_sub(7));
        lines.push(Line::from(vec![
            Span::raw("     "),
            Span::styled("└ ", theme.warning),
            Span::styled(text, theme.warning),
        ]));
    } else {
        lines.push(Line::raw(""));
    }

    if state.is_batch() {
        let rule_width = width.saturating_sub(2).min(64);
        lines.push(Line::from(vec![
            Span::raw("  "),
            Span::styled("─".repeat(rule_width), theme.border),
        ]));
        let current =
            (state.completed_files + usize::from(state.active.is_some())).min(state.total_files);
        let mut footer = if width >= 52 {
            vec![
                Span::raw("  "),
                Span::styled("Restoring  ", theme.primary),
                Span::styled(
                    format!("{current} / {} files", state.total_files),
                    theme.body,
                ),
                Span::styled("  ·  ", theme.muted),
                Span::styled(format!("{} saved", state.succeeded), theme.success),
            ]
        } else {
            vec![
                Span::raw("  "),
                Span::styled(format!("{current}/{}", state.total_files), theme.primary),
                Span::styled(" · ", theme.muted),
                Span::styled(format!("{} saved", state.succeeded), theme.success),
            ]
        };
        if state.failed > 0 {
            footer.push(Span::styled(" · ", theme.muted));
            footer.push(Span::styled(
                format!("{} failed", state.failed),
                theme.error,
            ));
        }
        lines.push(Line::from(footer));
    }

    Paragraph::new(lines).render(area, buf);
}

/// Renders a single committed scrollback row for a completed file in a batch run.
pub fn render_file_done_row(area: Rect, buf: &mut Buffer, summary: &FileSummary, theme: &Theme) {
    if area.width == 0 || area.height == 0 {
        return;
    }
    let width = usize::from(area.width);
    let elapsed_str = summary
        .elapsed
        .map(|d| format!("  {}", format_duration(d)))
        .unwrap_or_default();
    let out_display = summary.output_path.display().to_string();
    let combined = format!("{} → {}", summary.input_label, out_display);
    let budget = width.saturating_sub(5 + UnicodeWidthStr::width(elapsed_str.as_str()));
    let shown = truncate_middle(&combined, budget);

    let mut spans = vec![
        Span::raw("  "),
        Span::styled("✓", theme.success),
        Span::raw("  "),
        Span::styled(shown, theme.body),
    ];
    if !elapsed_str.is_empty() {
        spans.push(Span::styled(elapsed_str, theme.muted));
    }
    Paragraph::new(Line::from(spans)).render(area, buf);
}

/// Renders a single committed scrollback row for a failed file in a batch run.
pub fn render_file_failed_row(area: Rect, buf: &mut Buffer, failure: &BatchFailure, theme: &Theme) {
    if area.width == 0 || area.height == 0 {
        return;
    }
    let width = usize::from(area.width);
    let budget = width.saturating_sub(5);
    let label_budget = (budget / 2).max(8).min(budget);
    let label = truncate_middle(&failure.input_label, label_budget);
    let sep = " — ";
    let err_budget = budget
        .saturating_sub(UnicodeWidthStr::width(label.as_str()))
        .saturating_sub(UnicodeWidthStr::width(sep));
    let err = truncate_end(&failure.error, err_budget);

    let spans = vec![
        Span::raw("  "),
        Span::styled("✗", theme.error),
        Span::raw("  "),
        Span::styled(label, theme.body),
        Span::styled(sep, theme.muted),
        Span::styled(err, theme.error),
    ];
    Paragraph::new(Line::from(spans)).render(area, buf);
}

/// Renders a committed warning subline (e.g., provider fallback or metadata warning).
pub fn render_warning_subline(area: Rect, buf: &mut Buffer, message: &str, theme: &Theme) {
    if area.width == 0 || area.height == 0 {
        return;
    }
    let width = usize::from(area.width);
    let text = truncate_end(message, width.saturating_sub(7));
    let line = Line::from(vec![
        Span::raw("     "),
        Span::styled("! ", theme.warning),
        Span::styled(text, theme.warning),
    ]);
    Paragraph::new(line).render(area, buf);
}

/// Computes the scrollback height of a single-file saved result block.
pub fn single_result_height(summary: &FileSummary) -> u16 {
    let has_meta = format_single_meta_line(summary).is_some();
    let has_warning = summary.metadata_warning.is_some();
    1 + u16::from(has_meta) + u16::from(has_warning)
}

/// Renders the final committed result block for a single-file enhancement.
pub fn render_single_result(area: Rect, buf: &mut Buffer, summary: &FileSummary, theme: &Theme) {
    if area.width == 0 || area.height == 0 {
        return;
    }
    let width = usize::from(area.width);
    let path_str = summary.output_path.display().to_string();
    let path_shown = truncate_middle(&path_str, width.saturating_sub(12));

    let mut lines = vec![Line::from(vec![
        Span::raw("  "),
        Span::styled("✓", theme.success),
        Span::raw("  "),
        Span::styled("Saved  ", theme.primary),
        Span::styled(path_shown, theme.muted),
    ])];

    if let Some(meta) = format_single_meta_line(summary) {
        lines.push(Line::from(vec![
            Span::raw("     "),
            Span::styled(truncate_end(&meta, width.saturating_sub(5)), theme.muted),
        ]));
    }
    if let Some(warning) = &summary.metadata_warning {
        lines.push(Line::from(vec![
            Span::raw("     "),
            Span::styled("! ", theme.warning),
            Span::styled(
                truncate_end(warning, width.saturating_sub(7)),
                theme.warning,
            ),
        ]));
    }

    Paragraph::new(lines).render(area, buf);
}

/// Computes the height of the final batch summary panel.
pub fn batch_summary_height(failures: &[BatchFailure]) -> u16 {
    let base = 4u16; // top border + succeeded + failed + bottom border
    if failures.is_empty() {
        base
    } else {
        base.saturating_add(1).saturating_add(failures.len() as u16)
    }
}

/// Renders the final committed summary card for a multi-file folder batch.
pub fn render_batch_summary(
    area: Rect,
    buf: &mut Buffer,
    succeeded: usize,
    failures: &[BatchFailure],
    theme: &Theme,
) {
    if area.width < 4 || area.height < 4 {
        return;
    }
    let box_width = area.width.min(72);
    let box_area = Rect {
        width: box_width,
        ..area
    };
    let inner_width = usize::from(box_width.saturating_sub(4));

    let mut lines = vec![
        Line::from(vec![
            Span::styled("✓", theme.success),
            Span::raw("  "),
            Span::styled(format!("{succeeded} restored"), theme.primary),
        ]),
        Line::from(vec![
            Span::styled(
                "✗",
                if failures.is_empty() {
                    theme.muted
                } else {
                    theme.error
                },
            ),
            Span::raw("  "),
            Span::styled(
                format!("{} failed", failures.len()),
                if failures.is_empty() {
                    theme.muted
                } else {
                    theme.error
                },
            ),
        ]),
    ];

    if !failures.is_empty() {
        lines.push(Line::raw(""));
        for failure in failures {
            let entry = format!("{} — {}", failure.input_label, failure.error);
            let shown = truncate_end(&entry, inner_width.saturating_sub(4));
            lines.push(Line::from(vec![
                Span::raw("  "),
                Span::styled("• ", theme.error),
                Span::styled(shown, theme.muted),
            ]));
        }
    }

    let border_style = if succeeded == 0 && !failures.is_empty() {
        theme.error_border
    } else {
        theme.border
    };
    let block = Block::default()
        .title(Span::styled(" Summary ", theme.primary))
        .borders(Borders::ALL)
        .border_type(BorderType::Rounded)
        .border_style(border_style)
        .padding(Padding::horizontal(1));
    Paragraph::new(lines).block(block).render(box_area, buf);
}

fn format_single_meta_line(summary: &FileSummary) -> Option<String> {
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
        None
    } else {
        Some(parts.join(" · "))
    }
}

fn build_track_progress_line(active: &FileProgress, width: usize, theme: &Theme) -> Line<'static> {
    let pct = format!("{:>3}%", active.percent());
    let seg_str = active
        .segments
        .map(|(done, total)| format!(" ({done}/{total})"))
        .unwrap_or_default();
    let prov_str = active
        .provider
        .as_ref()
        .map(|p| format!(" · {p}"))
        .unwrap_or_default();

    // Reserve prefix (`     `, 5 cols) and suffix (`  100%` + optional segments/provider).
    let prefix_w = 5usize;
    let suffix_full = format!("  {pct}{seg_str}{prov_str}");
    let suffix_compact = format!("  {pct}");
    let use_full_suffix = width >= prefix_w + 18 + UnicodeWidthStr::width(suffix_full.as_str());
    let suffix_w = if use_full_suffix {
        UnicodeWidthStr::width(suffix_full.as_str())
    } else {
        UnicodeWidthStr::width(suffix_compact.as_str())
    };

    let available = width.saturating_sub(prefix_w + suffix_w);
    let (label_w, bar_w) = if available >= 22 {
        let bar = (available / 2).clamp(10, 28);
        let label = available.saturating_sub(bar + 2);
        (label, bar)
    } else if available >= 10 {
        let bar = 6usize;
        let label = available.saturating_sub(bar + 2);
        (label, bar)
    } else {
        (available, 0)
    };

    let shown_label = truncate_middle(&active.label, label_w);
    let pad = label_w.saturating_sub(UnicodeWidthStr::width(shown_label.as_str()));

    let mut spans = vec![
        Span::raw("     "),
        Span::styled(shown_label, theme.body),
        Span::raw(" ".repeat(pad)),
    ];
    if bar_w > 0 {
        spans.push(Span::raw("  "));
        spans.extend(progress_bar_spans(active.percent(), bar_w, theme));
    }
    spans.push(Span::styled(format!("  {pct}"), theme.muted));
    if use_full_suffix {
        if !seg_str.is_empty() {
            spans.push(Span::styled(seg_str, theme.muted));
        }
        if !prov_str.is_empty() {
            spans.push(Span::styled(prov_str, theme.badge));
        }
    }
    Line::from(spans)
}

fn build_static_check_line(
    glyph: &'static str,
    glyph_style: ratatui::style::Style,
    label: &str,
    label_style: ratatui::style::Style,
    detail: Option<&str>,
    detail_style: ratatui::style::Style,
    width: usize,
) -> Line<'static> {
    let available = width.saturating_sub(5);
    let mut spans = vec![
        Span::raw("  "),
        Span::styled(glyph, glyph_style),
        Span::raw("  "),
    ];
    if let Some(detail) = detail.map(str::trim).filter(|s| !s.is_empty()) {
        let label_budget = (available / 2).clamp(8, 28).min(available);
        let shown_label = truncate_end(label, label_budget);
        let used = UnicodeWidthStr::width(shown_label.as_str());
        let detail_budget = available.saturating_sub(used + 2);
        spans.push(Span::styled(shown_label, label_style));
        if detail_budget > 0 {
            spans.push(Span::raw("  "));
            spans.push(Span::styled(
                truncate_end(detail, detail_budget),
                detail_style,
            ));
        }
    } else {
        spans.push(Span::styled(truncate_end(label, available), label_style));
    }
    Line::from(spans)
}

fn build_active_check_line(
    label: &str,
    detail: Option<&str>,
    progress: Option<ByteProgress>,
    frame: u64,
    theme: &Theme,
    width: usize,
) -> Line<'static> {
    let spin = spinner_glyph(frame, theme);
    let available = width.saturating_sub(5);
    let mut spans = vec![
        Span::raw("  "),
        Span::styled(spin, theme.progress_fill),
        Span::raw("  "),
    ];

    if let Some(bp) = progress {
        let bytes_str = match bp.total {
            Some(total) => format!(
                " ({} / {})",
                format_bytes(bp.downloaded),
                format_bytes(total)
            ),
            None => format!(" ({})", format_bytes(bp.downloaded)),
        };
        if let Some(pct) = bp.percent() {
            let suffix = format!("  {pct:>3}%{bytes_str}");
            let suffix_w = UnicodeWidthStr::width(suffix.as_str());
            let body_w = available.saturating_sub(suffix_w);
            let bar_w = if body_w >= 20 {
                16
            } else if body_w >= 12 {
                8
            } else {
                0
            };
            let label_w = body_w.saturating_sub(if bar_w > 0 { bar_w + 2 } else { 0 });
            let shown_label = truncate_end(label, label_w);
            let pad = label_w.saturating_sub(UnicodeWidthStr::width(shown_label.as_str()));

            spans.extend(shimmer_spans(&shown_label, frame, theme));
            spans.push(Span::raw(" ".repeat(pad)));
            if bar_w > 0 {
                spans.push(Span::raw("  "));
                spans.extend(progress_bar_spans(pct, bar_w, theme));
            }
            spans.push(Span::styled(suffix, theme.muted));
            return Line::from(spans);
        }
        let label_w = available.saturating_sub(UnicodeWidthStr::width(bytes_str.as_str()));
        spans.extend(shimmer_spans(&truncate_end(label, label_w), frame, theme));
        spans.push(Span::styled(bytes_str, theme.muted));
        return Line::from(spans);
    }

    if let Some(detail) = detail.map(str::trim).filter(|s| !s.is_empty()) {
        let label_budget = (available / 2).clamp(10, 30).min(available);
        let shown_label = truncate_end(label, label_budget);
        let used = UnicodeWidthStr::width(shown_label.as_str());
        let detail_budget = available.saturating_sub(used + 2);
        spans.extend(shimmer_spans(&shown_label, frame, theme));
        if detail_budget > 0 {
            spans.push(Span::raw("  "));
            spans.push(Span::styled(
                truncate_end(detail, detail_budget),
                theme.muted,
            ));
        }
    } else {
        spans.extend(shimmer_spans(&truncate_end(label, available), frame, theme));
    }
    Line::from(spans)
}

fn wrapped_line_count(text: &str, max_width: u16) -> u16 {
    let max_width = usize::from(max_width.max(1));
    let mut total = 0usize;
    for raw_line in text.split('\n') {
        let w = UnicodeWidthStr::width(raw_line);
        total += w.max(1).div_ceil(max_width);
    }
    total.max(1) as u16
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::model::ProviderLabel;
    use ratatui::Terminal;
    use ratatui::backend::TestBackend;
    use ratatui::style::Color;

    fn render_to_text(
        width: u16,
        height: u16,
        draw: impl FnOnce(Rect, &mut Buffer),
    ) -> (String, Buffer) {
        let backend = TestBackend::new(width, height);
        let mut terminal = Terminal::new(backend).unwrap();
        terminal
            .draw(|f| {
                let area = f.area();
                draw(area, f.buffer_mut());
            })
            .unwrap();
        let buffer = terminal.backend().buffer().clone();
        let mut out = String::new();
        for y in 0..height {
            for x in 0..width {
                out.push_str(buffer[(x, y)].symbol());
            }
            out.push('\n');
        }
        (out, buffer)
    }

    #[test]
    fn truncates_ascii_accented_and_cjk_safely_at_narrow_widths() {
        let accented = "Über test — extended mix.mp3";
        for width in [0, 1, 8, 20, 36] {
            let end = truncate_end(accented, width);
            assert!(UnicodeWidthStr::width(end.as_str()) <= width);
            let mid = truncate_middle(accented, width);
            assert!(UnicodeWidthStr::width(mid.as_str()) <= width);
        }

        let cjk = "音楽テスト_高音質ミックス.flac";
        for width in [0, 1, 5, 10, 16, 20] {
            let end = truncate_end(cjk, width);
            assert!(UnicodeWidthStr::width(end.as_str()) <= width);
            let mid = truncate_middle(cjk, width);
            assert!(UnicodeWidthStr::width(mid.as_str()) <= width);
        }
        assert_eq!(truncate_end("short.mp3", 20), "short.mp3");
    }

    #[test]
    fn formats_durations_bytes_and_audio_meta() {
        assert_eq!(format_duration(Duration::from_millis(420)), "420ms");
        assert_eq!(format_duration(Duration::from_millis(3200)), "3.2s");
        assert_eq!(format_duration(Duration::from_secs(74)), "1m 14s");

        assert_eq!(format_bytes(512), "512 B");
        assert_eq!(format_bytes(2048), "2.0 KB");
        assert_eq!(format_bytes(35_861_299), "34.2 MB");

        assert_eq!(
            format_audio_meta(Some(44_100), Some(2)).as_deref(),
            Some("44.1 kHz · stereo")
        );
        assert_eq!(
            format_audio_meta(Some(48_000), Some(1)).as_deref(),
            Some("48 kHz · mono")
        );
        assert_eq!(format_audio_meta(None, None), None);
    }

    #[test]
    fn progress_bar_switches_to_complete_style_at_100_percent() {
        let theme = Theme::new(true, true);
        let half = progress_bar_spans(50, 10, &theme);
        assert_eq!(half.len(), 2);
        assert_eq!(half[0].style, theme.progress_fill);
        assert_eq!(half[1].style, theme.track);

        let done = progress_bar_spans(100, 10, &theme);
        assert_eq!(done.len(), 1);
        assert_eq!(done[0].style, theme.progress_complete);
    }

    #[test]
    fn banner_and_error_panel_render_with_semantic_colors_and_no_color() {
        let color_theme = Theme::new(true, true);
        let (banner_text, banner_buf) = render_to_text(60, BANNER_HEIGHT, |area, buf| {
            render_banner(area, buf, "2.0.0", &color_theme)
        });
        assert!(banner_text.contains("audioreconstructor"));
        assert!(banner_text.contains("v2.0.0"));
        assert!(banner_text.contains("restore lossy audio to lossless FLAC"));
        assert!(banner_text.contains('╭'));
        // Green indicator dot inside the banner
        assert_eq!(banner_buf[(2, 1)].symbol(), "●");
        assert_eq!(banner_buf[(2, 1)].fg, Color::Green);

        let (err_text, err_buf) = render_to_text(60, 4, |area, buf| {
            render_error(area, buf, "could not decode audio file", &color_theme)
        });
        assert!(err_text.contains("Error"));
        assert!(err_text.contains("could not decode audio file"));
        assert_eq!(err_buf[(0, 0)].fg, Color::Red);

        let no_color = Theme::new(false, false);
        let (plain_err_text, plain_err_buf) = render_to_text(60, 4, |area, buf| {
            render_error(area, buf, "could not decode audio file", &no_color)
        });
        assert!(plain_err_text.contains("could not decode audio file"));
        assert_eq!(plain_err_buf[(0, 0)].fg, Color::Reset);
    }

    #[test]
    fn checklist_renders_every_state_and_health_footer() {
        let theme = Theme::new(true, true);
        let rows = [
            CheckRow::new("a", "model.onnx", CheckKind::Pending, None),
            CheckRow::new(
                "b",
                "Downloading model.onnx",
                CheckKind::Active {
                    progress: Some(ByteProgress::new(34_000_000, Some(50_000_000))),
                },
                None,
            ),
            CheckRow::new(
                "c",
                "config.json",
                CheckKind::Cached,
                Some("sha256 verified".into()),
            ),
            CheckRow::new("d", "Self-test", CheckKind::Pass, Some("CoreML".into())),
            CheckRow::new(
                "e",
                "Legacy cache",
                CheckKind::Skip,
                Some("not present".into()),
            ),
            CheckRow::new("f", "GPU probe", CheckKind::Warn, Some("using CPU".into())),
            CheckRow::new(
                "g",
                "Runtime",
                CheckKind::Fail,
                Some("missing library".into()),
            ),
        ];

        let (text, buf) = render_to_text(80, 9, |area, buf| {
            for (idx, row) in rows.iter().enumerate() {
                let row_area = Rect::new(0, idx as u16, area.width, 1);
                render_check_row(row_area, buf, row, 4, &theme);
            }
            render_health_line(
                Rect::new(0, 7, area.width, 1),
                buf,
                HealthStatus::Healthy,
                &theme,
            );
            render_health_line(
                Rect::new(0, 8, area.width, 1),
                buf,
                HealthStatus::Unhealthy,
                &theme,
            );
        });

        assert!(text.contains("model.onnx"));
        assert!(text.contains("68%"));
        assert!(text.contains("sha256 verified"));
        assert!(text.contains("Self-test"));
        assert!(text.contains("missing library"));
        assert!(text.contains("Status  healthy"));
        assert!(text.contains("Status  unhealthy"));

        // Verify semantic glyph colors on pass/warn/fail rows
        assert_eq!(buf[(2, 2)].fg, Color::Green);
        assert_eq!(buf[(2, 5)].fg, Color::Yellow);
        assert_eq!(buf[(2, 6)].fg, Color::Red);
    }

    #[test]
    fn enhance_live_renders_single_batch_fallback_and_narrow_unicode() {
        let theme = Theme::new(true, true);
        let state = EnhanceLiveState {
            active: Some(
                FileProgress::new("Über test — extended mix.mp3", 68)
                    .with_segments(2, 3)
                    .with_provider(ProviderLabel::Cpu),
            ),
            fallback: Some(FallbackNotice::new(
                ProviderLabel::DirectMl,
                ProviderLabel::Cpu,
                "no GPU adapter",
            )),
            total_files: 12,
            completed_files: 3,
            succeeded: 2,
            failed: 1,
        };

        for width in [36, 60, 80, 120] {
            let (text, buf) = render_to_text(width, ENHANCE_BATCH_HEIGHT, |area, buf| {
                render_enhance_live(area, buf, &state, 6, &theme)
            });
            assert!(
                text.contains("68%"),
                "width {width} missing percent: {text}"
            );
            if width >= 52 {
                assert!(
                    text.contains("Restoring"),
                    "width {width} missing batch footer"
                );
            } else {
                assert!(
                    text.contains("4/12"),
                    "width {width} missing compact batch counter"
                );
            }
            assert!(text.contains("2 saved"));
            assert!(text.contains("1 failed"));
            // Amber fallback subline on row 2
            assert_eq!(buf[(5, 2)].fg, Color::Yellow);
        }

        // Single-file saved summary + metadata warning
        let summary = FileSummary::new("track.mp3", "/music/enhanced/track.flac")
            .with_audio_format(44_100, 2)
            .with_provider(ProviderLabel::CoreMl)
            .with_elapsed(Duration::from_millis(3200))
            .with_metadata_warning("no ID3 tags found");
        let (single_text, single_buf) =
            render_to_text(80, single_result_height(&summary), |area, buf| {
                render_single_result(area, buf, &summary, &theme)
            });
        assert!(single_text.contains("Saved"));
        assert!(single_text.contains("44.1 kHz · stereo · CoreML · 3.2s"));
        assert!(single_text.contains("no ID3 tags found"));
        assert_eq!(single_buf[(2, 0)].fg, Color::Green);
        assert_eq!(single_buf[(5, 2)].fg, Color::Yellow);

        // Batch summary with failure list
        let failures = vec![BatchFailure::new("bad.mp3", "could not decode")];
        let (batch_text, _) = render_to_text(72, batch_summary_height(&failures), |area, buf| {
            render_batch_summary(area, buf, 11, &failures, &theme)
        });
        assert!(batch_text.contains("Summary"));
        assert!(batch_text.contains("11 restored"));
        assert!(batch_text.contains("1 failed"));
        assert!(batch_text.contains("bad.mp3 — could not decode"));
    }
}
