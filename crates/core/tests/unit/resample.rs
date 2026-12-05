use super::*;

#[test]
fn matches_the_reference_rate_ratios_and_impulse() {
    assert_eq!(bounded_ratio(44_100, 48_000), (147, 160));
    assert_eq!(bounded_ratio(44_100, 32_000), (441, 320));
    assert_eq!(bounded_ratio(44_100, 47_999), (837, 911));
    let mut audio = [vec![1.0, 0.0, 0.0]];
    polyphase(&mut audio, 48_000, 44_100).unwrap();
    assert_eq!(audio[0].len(), 3);
    assert!((audio[0][0] - 0.91937).abs() < 0.00002);
    assert!(audio[0][1..].iter().all(|sample| sample.abs() < 1e-6));
    let unchanged = audio.clone();
    polyphase(&mut audio, 44_100, 44_100).unwrap();
    assert_eq!(audio, unchanged);

    let mut audio = [vec![0.0, 1.0, 0.0, -0.5]];
    polyphase(&mut audio, 48_000, 44_100).unwrap();
    for (&sample, expected) in
        audio[0]
            .iter()
            .zip([0.04795795, 0.96316046, -0.1989693, -0.38330713])
    {
        assert!((sample - expected).abs() < 1e-6);
    }
}
