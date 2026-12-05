use super::*;

#[test]
fn preserves_channel_order_and_trims_the_padded_tail() {
    let path = tempfile::NamedTempFile::new().unwrap();
    std::fs::write(
        path.path(),
        r#"{"sample_rate":44100,"segment_length":2,"in_channels":2}"#,
    )
    .unwrap();
    let config = ModelConfig::load(path.path()).unwrap();
    for len in [1, 2, 3] {
        let mut audio = vec![vec![1.0; len], vec![-1.0; len]];
        let mut inputs = Vec::new();
        let mut seen = Vec::new();
        run_segments(
            &mut audio,
            config,
            Some(&mut |event| seen.push(event)),
            |input, output| {
                inputs.push(input.to_vec());
                output.copy_from_slice(input);
                Ok(())
            },
        )
        .unwrap();
        let expected_last = if len == 2 {
            [1.0, 1.0, -1.0, -1.0]
        } else {
            [1.0, 0.0, -1.0, 0.0]
        };
        assert_eq!(inputs.last().unwrap(), &expected_last);
        let total = len.div_ceil(2);
        assert_eq!(inputs.len(), total);
        assert_eq!(
            seen,
            (1..=total)
                .map(|completed_segments| Progress {
                    completed_segments,
                    total_segments: total,
                })
                .collect::<Vec<_>>()
        );
        assert_eq!(audio, [vec![1.0; len], vec![-1.0; len]]);
    }
    let mut audio = vec![vec![1.0], vec![-1.0]];
    assert!(matches!(
        run_segments(&mut audio, config, None, |_, output| {
            output[0] = f32::NAN;
            Err(ReconstructionError::Inference("invalid output".into()))
        }),
        Err(ReconstructionError::Inference(_))
    ));
    assert_eq!(audio, [vec![1.0], vec![-1.0]]);
}
