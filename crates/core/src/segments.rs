use crate::{ModelConfig, ReconstructionError};

/// Progress for one track. A completed last segment precedes output publication.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Progress {
    pub completed_segments: usize,
    pub total_segments: usize,
}

pub(crate) fn run_segments(
    channels: &mut [Vec<f32>],
    config: ModelConfig,
    mut progress: Option<&mut dyn FnMut(Progress)>,
    mut run: impl FnMut(&[f32], &mut [f32]) -> Result<(), ReconstructionError>,
) -> Result<(), ReconstructionError> {
    let frames = channels.first().map_or(0, Vec::len);
    if frames == 0
        || channels.len() != config.channels()
        || channels.iter().any(|channel| channel.len() != frames)
        || channels.iter().flatten().any(|sample| !sample.is_finite())
    {
        return Err(ReconstructionError::Input(
            "expected nonempty, finite PCM with the model's channel count".into(),
        ));
    }
    let segment = config.segment_length();
    let total_segments = frames.div_ceil(segment);
    let mut input = vec![0.0; channels.len() * segment];
    let mut output = vec![0.0; input.len()];
    for (index, start) in (0..frames).step_by(segment).enumerate() {
        let count = segment.min(frames - start);
        for (channel, chunk) in channels.iter().zip(input.chunks_exact_mut(segment)) {
            chunk[..count].copy_from_slice(&channel[start..start + count]);
            chunk[count..].fill(0.0);
        }
        run(&input, &mut output)?;
        if output.iter().any(|sample| !sample.is_finite()) {
            return Err(ReconstructionError::Inference(
                "output tensor contains a non-finite sample".into(),
            ));
        }
        for (channel, chunk) in channels.iter_mut().zip(output.chunks_exact(segment)) {
            channel[start..start + count].copy_from_slice(&chunk[..count]);
        }
        if let Some(observer) = progress.as_deref_mut() {
            observer(Progress {
                completed_segments: index + 1,
                total_segments,
            });
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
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
                Ok(())
            }),
            Err(ReconstructionError::Inference(_))
        ));
        assert_eq!(audio, [vec![1.0], vec![-1.0]]);
    }
}
