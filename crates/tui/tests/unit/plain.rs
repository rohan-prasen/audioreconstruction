use super::*;
use crate::model::{ByteProgress, ProviderLabel};
use std::time::Duration;

#[test]
fn plain_output_contains_all_outcomes_and_zero_ansi_escapes() {
    let mut buf: Vec<u8> = Vec::new();
    write_banner(&mut buf, "2.0.0").unwrap();
    write_note(&mut buf, "Enhancing 2 file(s)").unwrap();
    write_check_row(
        &mut buf,
        &CheckRow::new(
            "model",
            "Downloading model.onnx",
            CheckKind::Active {
                progress: Some(ByteProgress::new(1024, Some(2048))),
            },
            None,
        ),
    )
    .unwrap();
    write_check_row(
        &mut buf,
        &CheckRow::new(
            "model",
            "model.onnx",
            CheckKind::Pass,
            Some("sha256 verified".into()),
        ),
    )
    .unwrap();
    write_health(&mut buf, HealthStatus::Healthy).unwrap();
    write_fallback(
        &mut buf,
        &FallbackNotice::new(ProviderLabel::DirectMl, ProviderLabel::Cpu, "no GPU"),
    )
    .unwrap();
    let summary = FileSummary::new("track.mp3", "/tmp/track.flac")
        .with_audio_format(44_100, 2)
        .with_provider(ProviderLabel::Cpu)
        .with_elapsed(Duration::from_millis(1500))
        .with_metadata_warning("no ID3 tags");
    write_single_result(&mut buf, &summary).unwrap();
    let failures = vec![BatchFailure::new("corrupt.mp3", "invalid stream")];
    write_file_failed(&mut buf, &failures[0]).unwrap();
    write_batch_summary(&mut buf, 1, &failures).unwrap();
    write_error(&mut buf, "fatal error").unwrap();

    let text = String::from_utf8(buf).unwrap();
    assert!(
        !text.contains('\x1b'),
        "plain renderer emitted ANSI escape: {text:?}"
    );
    assert!(text.contains("audioreconstructor v2.0.0"));
    assert!(text.contains("[PASS] model.onnx — sha256 verified"));
    assert!(text.contains("Status: healthy"));
    assert!(text.contains("warning: DirectML unavailable, continuing on CPU (no GPU)"));
    assert!(text.contains("Saved: /tmp/track.flac (44.1 kHz · stereo, CPU, 1.5s)"));
    assert!(text.contains("warning: no ID3 tags"));
    assert!(text.contains("Summary: 1 restored, 1 failed"));
    assert!(text.contains("error: fatal error"));
}
