use super::*;
use crate::model::{ByteProgress, CheckKind};
use ratatui::backend::TestBackend;

#[derive(Clone, Default)]
struct SharedBuf(Arc<Mutex<Vec<u8>>>);

impl Write for SharedBuf {
    fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
        self.0.lock().unwrap().extend_from_slice(buf);
        Ok(buf.len())
    }

    fn flush(&mut self) -> io::Result<()> {
        Ok(())
    }
}

impl SharedBuf {
    fn as_string(&self) -> String {
        String::from_utf8(self.0.lock().unwrap().clone()).unwrap()
    }
}

#[test]
fn plain_tui_runs_banner_checklist_single_and_batch_synchronously() {
    let sink = SharedBuf::default();
    let tui = Tui::plain(Box::new(sink.clone()));
    assert!(!tui.is_interactive());

    tui.banner("2.0.0").unwrap();
    tui.note("Starting checks").unwrap();

    let mut checklist = tui.start_checklist().unwrap();
    checklist.set_active(CheckRow::new(
        "model",
        "Downloading model.onnx",
        CheckKind::Active {
            progress: Some(ByteProgress::new(500, Some(1000))),
        },
        None,
    ));
    checklist
        .commit(CheckRow::new(
            "model",
            "model.onnx",
            CheckKind::Pass,
            Some("verified".into()),
        ))
        .unwrap();
    checklist.finish(Some(HealthStatus::Healthy)).unwrap();

    let mut single = tui.start_enhance(1).unwrap();
    single.start_file("song.mp3", Some(ProviderLabel::Auto));
    single.update_progress(FileProgress::new("song.mp3", 50));
    single
        .report_fallback(FallbackNotice::new(
            ProviderLabel::DirectMl,
            ProviderLabel::Cpu,
            "headless VM",
        ))
        .unwrap();
    single
        .finish_file(
            FileSummary::new("song.mp3", "/music/song.flac")
                .with_audio_format(44_100, 2)
                .with_provider(ProviderLabel::Cpu)
                .with_metadata_warning("no tags"),
        )
        .unwrap();
    single.finish().unwrap();

    let mut batch = tui.start_enhance(2).unwrap();
    batch
        .finish_file(FileSummary::new("a.mp3", "/out/a.flac"))
        .unwrap();
    batch
        .fail_file(BatchFailure::new("b.mp3", "corrupt"))
        .unwrap();
    batch.finish().unwrap();

    tui.error("disk full").unwrap();

    let output = sink.as_string();
    assert!(!output.contains('\x1b'));
    assert!(output.contains("audioreconstructor v2.0.0"));
    assert!(output.contains("[PASS] model.onnx — verified"));
    assert!(output.contains("Status: healthy"));
    assert!(output.contains("Saved: /music/song.flac"));
    assert!(output.contains("warning: no tags"));
    assert!(output.contains("Summary: 1 restored, 1 failed"));
    assert!(output.contains("error: disk full"));
}

#[test]
fn interactive_enhance_loop_handles_ticks_finish_and_disconnect_cleanly() {
    let backend = TestBackend::new(80, 10);
    let mut terminal = Terminal::new(backend).unwrap();
    let (tx, rx) = mpsc::channel();
    let theme = Theme::new(true, true);

    tx.send(EnhanceEvent::StartFile {
        label: "track.mp3".into(),
        provider: Some(ProviderLabel::CoreMl),
    })
    .unwrap();
    tx.send(EnhanceEvent::Progress(
        FileProgress::new("track.mp3", 50).with_provider(ProviderLabel::CoreMl),
    ))
    .unwrap();
    tx.send(EnhanceEvent::FinishFile(
        FileSummary::new("track.mp3", "/out/track.flac").with_provider(ProviderLabel::CoreMl),
    ))
    .unwrap();
    tx.send(EnhanceEvent::Finish).unwrap();

    let state = EnhanceLiveState {
        total_files: 1,
        ..EnhanceLiveState::default()
    };
    run_enhance_loop(&mut terminal, state, rx, theme, Duration::from_millis(5));

    // Disconnected sender exits cleanly without hanging or panicking.
    let (tx2, rx2) = mpsc::channel::<EnhanceEvent>();
    drop(tx2);
    let state2 = EnhanceLiveState {
        total_files: 1,
        ..EnhanceLiveState::default()
    };
    run_enhance_loop(&mut terminal, state2, rx2, theme, Duration::from_millis(5));
}

#[test]
fn interactive_checklist_loop_handles_active_commit_finish_and_abort() {
    let backend = TestBackend::new(80, 10);
    let mut guard = InlineTerminalGuard::new(backend, 1).unwrap();
    let (tx, rx) = mpsc::channel();
    let theme = Theme::new(true, true);

    tx.send(ChecklistEvent::SetActive(CheckRow::new(
        "model",
        "Downloading model.onnx",
        CheckKind::Active {
            progress: Some(ByteProgress::new(50, Some(100))),
        },
        None,
    )))
    .unwrap();
    tx.send(ChecklistEvent::Commit(CheckRow::new(
        "model",
        "model.onnx",
        CheckKind::Pass,
        Some("verified".into()),
    )))
    .unwrap();
    tx.send(ChecklistEvent::Finish(Some(HealthStatus::Healthy)))
        .unwrap();

    run_checklist_loop(&mut guard.terminal, rx, theme, Duration::from_millis(5));
    drop(guard);

    let (tx2, rx2) = mpsc::channel();
    tx2.send(ChecklistEvent::Abort).unwrap();
    let mut guard2 = InlineTerminalGuard::new(TestBackend::new(80, 10), 1).unwrap();
    run_checklist_loop(&mut guard2.terminal, rx2, theme, Duration::from_millis(5));
    drop(guard2);
}

#[test]
fn early_drop_of_plain_sessions_does_not_panic_or_emit_incomplete_summary() {
    let sink = SharedBuf::default();
    let tui = Tui::plain(Box::new(sink.clone()));
    {
        let mut enhance = tui.start_enhance(3).unwrap();
        enhance.start_file("a.mp3", Some(ProviderLabel::Cpu));
        // Dropped early without calling finish()
    }
    {
        let mut checklist = tui.start_checklist().unwrap();
        checklist.set_active(CheckRow::new(
            "x",
            "Working",
            CheckKind::Active { progress: None },
            None,
        ));
        // Dropped early without calling finish()
    }
    assert!(sink.as_string().is_empty());
}

#[test]
fn banner_intro_plays_bounded_shimmer_sweep_and_skips_when_motion_disabled() {
    let width = 80u16;
    let height = banner_height(width);

    // Motion enabled plays the bounded intro shimmer sequence cleanly against TestBackend.
    let motion_theme = Theme::new(true, true);
    let backend = TestBackend::new(width, height + 2);
    let mut guard = InlineTerminalGuard::new(backend, height).unwrap();
    let frames = play_banner_intro(
        &mut guard.terminal,
        "2.0.0",
        height,
        width,
        motion_theme,
        Duration::ZERO,
    )
    .unwrap();
    assert_eq!(
        frames,
        banner_shimmer_frame_count(banner_shimmer_columns(width))
    );
    drop(guard);

    // Reduced motion / NO_COLOR renders 0 shimmer frames and commits immediately.
    for static_theme in [Theme::new(true, false), Theme::new(false, false)] {
        let backend = TestBackend::new(width, height + 2);
        let mut guard = InlineTerminalGuard::new(backend, height).unwrap();
        let frames = play_banner_intro(
            &mut guard.terminal,
            "2.0.0",
            height,
            width,
            static_theme,
            Duration::ZERO,
        )
        .unwrap();
        assert_eq!(frames, 0);
        drop(guard);
    }

    // Plain non-TTY banner stays single-line ASCII without Braille art or ANSI escapes.
    let sink = SharedBuf::default();
    let tui = Tui::plain(Box::new(sink.clone()));
    tui.banner("2.0.0").unwrap();
    let plain_out = sink.as_string();
    assert_eq!(plain_out.lines().count(), 1);
    assert!(plain_out.contains("audioreconstructor v2.0.0"));
    assert!(!plain_out.contains('\x1b'));
    assert!(
        !plain_out
            .chars()
            .any(|ch| ('\u{2800}'..='\u{28FF}').contains(&ch)),
        "plain banner must not emit Braille art: {plain_out}"
    );
}

#[test]
fn banner_border_survives_following_checklist() {
    for width in [60, 80] {
        let height = banner_height(width);
        for motion in [false, true] {
            let theme = Theme::new(true, motion);
            let mut banner = InlineTerminalGuard::new(TestBackend::new(width, 30), height).unwrap();
            play_banner_intro(
                &mut banner.terminal,
                "2.0.0",
                height,
                width,
                theme,
                Duration::ZERO,
            )
            .unwrap();
            banner.terminal.clear().unwrap();
            // TestBackend does not move its cursor while drawing; real terminals do.
            let last_inserted_row = banner.terminal.get_frame().area().y.saturating_sub(1);
            banner
                .terminal
                .backend_mut()
                .set_cursor_position((0, last_inserted_row))
                .unwrap();
            let backend = banner.terminal.backend().clone();
            drop(banner);

            let mut checklist = InlineTerminalGuard::new(backend, 1).unwrap();
            let (tx, rx) = mpsc::channel();
            tx.send(ChecklistEvent::Commit(CheckRow::new(
                "model",
                "model.onnx",
                CheckKind::Pass,
                None,
            )))
            .unwrap();
            tx.send(ChecklistEvent::Finish(None)).unwrap();
            run_checklist_loop(&mut checklist.terminal, rx, theme, Duration::ZERO);
            let screen = checklist.terminal.backend().buffer();
            assert!(
                (0..30).any(|y| (0..width).any(|x| screen[(x, y)].symbol() == "╰")),
                "missing bottom border at width {width}, motion {motion}"
            );
        }
    }
}
