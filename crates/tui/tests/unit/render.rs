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
    assert!(banner_text.contains("estimate the detail MP3 threw away"));
    assert!(banner_text.contains('╭'));
    // Green indicator dot inside the compact narrow banner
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
fn wide_banner_renders_braille_logo_reset_bg_shimmer_and_narrow_fallbacks() {
    let color_theme = Theme::new(true, true);
    assert_eq!(banner_height(80), BANNER_LOGO_HEIGHT);
    assert_eq!(banner_height(60), BANNER_HEIGHT);

    // Wide 80-col settled banner renders the 26x6 Braille emblem alongside title + subtitle.
    let (wide_text, wide_buf) = render_to_text(80, BANNER_LOGO_HEIGHT, |area, buf| {
        render_banner(area, buf, "2.0.0", &color_theme)
    });
    assert!(wide_text.contains('╭'));
    assert!(wide_text.contains('╰'));
    assert!(wide_text.contains("audioreconstructor"));
    assert!(wide_text.contains("v2.0.0"));
    assert!(wide_text.contains("MP3 in → reconstructed FLAC out"));
    assert!(
        wide_text.contains(crate::logo::LOGO_ROWS[1]),
        "wide banner missing Braille emblem row: {wide_text}"
    );
    // Every cell preserves Color::Reset background so light and dark terminals stay legible.
    for y in 0..BANNER_LOGO_HEIGHT {
        for x in 0..80 {
            assert_eq!(wide_buf[(x, y)].bg, Color::Reset);
        }
    }

    // Active shimmer sweeps across logo columns early and across title columns later.
    let (_, early_buf) = render_to_text(80, BANNER_LOGO_HEIGHT, |area, buf| {
        render_banner_frame(area, buf, "2.0.0", Some(3), &color_theme)
    });
    let (_, late_buf) = render_to_text(80, BANNER_LOGO_HEIGHT, |area, buf| {
        render_banner_frame(area, buf, "2.0.0", Some(13), &color_theme)
    });
    // Row 2 inside border (y = 2) holds logo row 1 starting at x = 2 and title starting at x = 31.
    assert!(
        early_buf[(6, 2)].modifier.contains(Modifier::BOLD),
        "expected early shimmer peak on logo glyph"
    );
    assert!(
        !early_buf[(36, 2)].modifier.contains(Modifier::BOLD),
        "expected title not yet bold on early shimmer frame"
    );
    assert!(
        late_buf[(36, 2)].modifier.contains(Modifier::BOLD),
        "expected late shimmer peak on audioreconstructor title"
    );
    assert!(
        !late_buf[(6, 2)].modifier.contains(Modifier::BOLD),
        "expected early logo glyph dimmed after wave passed"
    );

    // NO_COLOR renders monochrome without ANSI colors and ignores shimmer frames.
    let no_color = Theme::new(false, false);
    let (mono_a, mono_buf_a) = render_to_text(80, BANNER_LOGO_HEIGHT, |area, buf| {
        render_banner_frame(area, buf, "2.0.0", Some(3), &no_color)
    });
    let (_, mono_buf_b) = render_to_text(80, BANNER_LOGO_HEIGHT, |area, buf| {
        render_banner_frame(area, buf, "2.0.0", None, &no_color)
    });
    assert!(mono_a.contains(crate::logo::LOGO_ROWS[0]));
    assert_eq!(mono_buf_a, mono_buf_b);
    for y in 0..BANNER_LOGO_HEIGHT {
        for x in 0..80 {
            assert_eq!(mono_buf_a[(x, y)].fg, Color::Reset);
            assert_eq!(mono_buf_a[(x, y)].bg, Color::Reset);
        }
    }

    // Narrow viewports fall back cleanly to the compact dot header without panicking.
    for width in [36u16, 48, 60] {
        let h = banner_height(width);
        let (narrow_text, _) = render_to_text(width, h, |area, buf| {
            render_banner_frame(area, buf, "2.0.0", Some(2), &color_theme)
        });
        assert!(narrow_text.contains('●'), "width {width} missing dot");
        assert!(narrow_text.contains("v2.0.0"), "width {width} missing version");
        assert!(
            !narrow_text.contains(crate::logo::LOGO_ROWS[1]),
            "width {width} should not draw wide Braille logo"
        );
    }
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
