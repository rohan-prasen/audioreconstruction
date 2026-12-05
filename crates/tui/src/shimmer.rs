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
mod tests {
    use super::*;

    #[test]
    fn shimmer_sweeps_peak_highlight_across_consecutive_frames() {
        let theme = Theme::new(true, true);
        let text = "Restoring lost harmonics…";
        let frame_a = shimmer_spans(text, 5, &theme);
        let frame_b = shimmer_spans(text, 8, &theme);

        assert!(frame_a.iter().any(|span| span.style == theme.shimmer_peak));
        assert!(frame_b.iter().any(|span| span.style == theme.shimmer_peak));
        assert_ne!(frame_a, frame_b);

        let rejoined: String = frame_a.iter().map(|s| s.content.as_ref()).collect();
        assert_eq!(rejoined, text);
    }

    #[test]
    fn reduced_motion_and_no_color_emit_static_unanimated_spans() {
        let reduced = Theme::new(true, false);
        let no_color = Theme::new(false, false);

        for theme in [reduced, no_color] {
            let f0 = shimmer_spans("Shaping stereo depth…", 0, &theme);
            let f7 = shimmer_spans("Shaping stereo depth…", 7, &theme);
            assert_eq!(f0.len(), 1);
            assert_eq!(f0, f7);
            assert_eq!(f0[0].style, theme.shimmer_base);
            assert_eq!(spinner_glyph(0, &theme), STATIC_GLYPH);
            assert_eq!(spinner_glyph(5, &theme), STATIC_GLYPH);
        }
    }

    #[test]
    fn active_phrase_honors_override_finalizing_and_rotation() {
        assert_eq!(
            active_phrase(0, 50, Some("Preparing audio…")),
            "Preparing audio…"
        );
        assert_eq!(active_phrase(0, 99, None), FINALIZING_PHRASE);
        assert_eq!(active_phrase(0, 10, None), ENHANCE_PHRASES[0]);
        assert_eq!(
            active_phrase(PHRASE_HOLD_FRAMES, 10, None),
            ENHANCE_PHRASES[1]
        );
    }
}
