use super::*;

#[test]
fn file_progress_clamps_percentages_and_segments() {
    let mut progress = FileProgress::new("song.mp3", 145)
        .with_segments(9, 4)
        .with_provider(ProviderLabel::CoreMl);
    assert_eq!(progress.percent(), 100);
    assert_eq!(progress.segments, Some((4, 4)));
    assert_eq!(progress.provider, Some(ProviderLabel::CoreMl));

    progress.set_percent(255);
    assert_eq!(progress.percent(), 100);
    progress.set_percent(42);
    assert_eq!(progress.percent(), 42);
}

#[test]
fn byte_progress_computes_bounded_percentage() {
    assert_eq!(ByteProgress::new(50, Some(100)).percent(), Some(50));
    assert_eq!(ByteProgress::new(150, Some(100)).percent(), Some(100));
    assert_eq!(ByteProgress::new(10, Some(0)).percent(), None);
    assert_eq!(ByteProgress::new(10, None).percent(), None);
}

#[test]
fn fallback_notice_formats_plain_language_headline() {
    let notice = FallbackNotice::new(
        ProviderLabel::DirectMl,
        ProviderLabel::Cpu,
        "no compatible GPU adapter",
    );
    assert_eq!(
        notice.headline(),
        "DirectML unavailable, continuing on CPU (no compatible GPU adapter)"
    );

    let brief = FallbackNotice::new(ProviderLabel::CoreMl, ProviderLabel::Cpu, "  ");
    assert_eq!(brief.headline(), "CoreML unavailable, continuing on CPU");
}
