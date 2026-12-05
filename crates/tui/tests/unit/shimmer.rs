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

#[test]
fn banner_shimmer_sweeps_across_logo_and_title_with_bounded_frames() {
    let theme = Theme::new(true, true);
    let total_cols = 47; // 26 logo + 3 gap + 18 title
    let frames = banner_shimmer_frame_count(total_cols);
    assert!((16..=24).contains(&frames), "unexpected frame count: {frames}");

    // Early frame peaks inside the Braille logo columns (0..26) while title stays at base.
    let early_logo = banner_shimmer_style(4, 1, 3, total_cols, &theme);
    let early_title = banner_shimmer_style(32, 1, 3, total_cols, &theme);
    assert_eq!(early_logo, theme.shimmer_peak);
    assert_eq!(early_title, theme.shimmer_base);

    // Later frame peaks inside the `audioreconstructor` title columns (29..47) while early logo dims.
    let late_logo = banner_shimmer_style(4, 1, 13, total_cols, &theme);
    let late_title = banner_shimmer_style(34, 1, 13, total_cols, &theme);
    assert_eq!(late_logo, theme.shimmer_base);
    assert_eq!(late_title, theme.shimmer_peak);

    // Spans preserve exact text and fall back cleanly when settled (`None`) or motion disabled.
    let active = banner_shimmer_spans(
        "audioreconstructor",
        29,
        1,
        Some(13),
        total_cols,
        theme.primary,
        &theme,
    );
    let rejoined: String = active.iter().map(|s| s.content.as_ref()).collect();
    assert_eq!(rejoined, "audioreconstructor");
    assert!(active.iter().any(|s| s.style == theme.shimmer_peak));

    let settled = banner_shimmer_spans(
        "audioreconstructor",
        29,
        1,
        None,
        total_cols,
        theme.primary,
        &theme,
    );
    assert_eq!(settled.len(), 1);
    assert_eq!(settled[0].style, theme.primary);

    for static_theme in [Theme::new(true, false), Theme::new(false, false)] {
        let spans = banner_shimmer_spans(
            "audioreconstructor",
            29,
            1,
            Some(13),
            total_cols,
            static_theme.primary,
            &static_theme,
        );
        assert_eq!(spans.len(), 1);
        assert_eq!(spans[0].style, static_theme.primary);
        assert_eq!(
            banner_shimmer_style(4, 1, 3, total_cols, &static_theme),
            static_theme.shimmer_base
        );
    }
}
