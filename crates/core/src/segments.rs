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
#[path = "../tests/unit/segments.rs"]
mod tests;
