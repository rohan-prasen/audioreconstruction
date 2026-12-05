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
