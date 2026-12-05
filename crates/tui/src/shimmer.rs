//! Horizontal shimmer highlight, spinner frames, and rotating audiophile copy.

use ratatui::style::Style;
use ratatui::text::Span;

use crate::theme::Theme;

const SPINNER_FRAMES: [&str; 10] = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"];
const STATIC_GLYPH: &str = "•";
const PHRASE_HOLD_FRAMES: u64 = 56;
const FINALIZING_PHRASE: &str = "Writing lossless FLAC…";
const SWEEP_PAUSE_FRAMES: usize = 12;

/// Curated audiophile-friendly status phrases cycled calmly during active work.
pub const ENHANCE_PHRASES: [&str; 5] = [
    "Restoring lost harmonics…",
    "Rebuilding high-frequency detail…",
    "Shaping stereo depth…",
    "Refining transient clarity…",
    "Polishing lossless output…",
];

/// Returns the active spinner glyph for `frame`, or a calm static dot when motion is off.
pub fn spinner_glyph(frame: u64, theme: &Theme) -> &'static str {
    if !theme.motion_enabled {
        return STATIC_GLYPH;
    }
    SPINNER_FRAMES[(frame as usize) % SPINNER_FRAMES.len()]
}

/// Picks the active status phrase for an enhancement frame.
pub fn active_phrase(frame: u64, percent: u8, override_text: Option<&str>) -> &str {
    if let Some(custom) = override_text.map(str::trim).filter(|s| !s.is_empty()) {
        return custom;
    }
    if percent >= 98 {
        return FINALIZING_PHRASE;
    }
    let idx = ((frame / PHRASE_HOLD_FRAMES) as usize) % ENHANCE_PHRASES.len();
    ENHANCE_PHRASES[idx]
}

/// Builds styled `Span`s with a Codex-CLI-style horizontal highlight sweep across `text`.
///
/// When `theme.motion_enabled` is false (reduced motion, `NO_COLOR`, or non-TTY),
/// returns a single static span with no sweep animation.
pub fn shimmer_spans(text: &str, frame: u64, theme: &Theme) -> Vec<Span<'static>> {
    if text.is_empty() {
        return Vec::new();
    }
    if !theme.motion_enabled {
        return vec![Span::styled(text.to_owned(), theme.shimmer_base)];
    }

    let chars: Vec<char> = text.chars().collect();
    let len = chars.len();
    let cycle = len + 6 + SWEEP_PAUSE_FRAMES;
    let pos = (frame as usize) % cycle;

    // During the trailing pause window, hold calmly at the base style.
    if pos >= len + 6 {
        return vec![Span::styled(text.to_owned(), theme.shimmer_base)];
    }

    let center = pos as isize - 3;
    let mut spans: Vec<Span<'static>> = Vec::new();
    let mut run = String::new();
    let mut run_style: Option<Style> = None;

    for (idx, ch) in chars.into_iter().enumerate() {
        let dist = (idx as isize - center).unsigned_abs();
        let style = match dist {
            0..=1 => theme.shimmer_peak,
            2 => theme.shimmer_mid,
            _ => theme.shimmer_base,
        };
        if run_style == Some(style) {
            run.push(ch);
        } else {
            if let Some(prev) = run_style.replace(style) {
                spans.push(Span::styled(std::mem::take(&mut run), prev));
            }
            run.push(ch);
        }
    }
    if let Some(style) = run_style {
        spans.push(Span::styled(run, style));
    }
    spans
}

#[cfg(test)]
#[path = "../tests/unit/shimmer.rs"]
mod tests;
