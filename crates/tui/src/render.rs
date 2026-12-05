//! Pure deterministic Ratatui view renderers and Unicode-safe formatting helpers.

use std::time::Duration;

use ratatui::text::Span;
use unicode_width::{UnicodeWidthChar, UnicodeWidthStr};

use crate::theme::Theme;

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
        if rate % 1000 == 0 {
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

#[cfg(test)]
mod formatting_tests {
    use super::*;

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
}
