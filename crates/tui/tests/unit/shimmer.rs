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
