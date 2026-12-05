use std::{f64::consts::PI, io};

/// The generator's reference uses a Kaiser-windowed FIR and zero padding.
pub(crate) fn polyphase(channels: &mut [Vec<f32>], rate: u32, target: u32) -> io::Result<()> {
    if rate == target {
        return Ok(());
    }
    let (up, down) = bounded_ratio(target, rate);
    if up == 0 {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "invalid resampling ratio",
        ));
    }
    let span = up.max(down);
    let half = 10 * span;
    let cutoff = 1.0 / span as f64;
    let window_scale = bessel_i0(5.0);
    let mut kernel: Vec<_> = (0..=2 * half)
        .map(|index| {
            let distance = index as f64 - half as f64;
            let phase = PI * cutoff * distance;
            let sinc = if phase == 0.0 {
                1.0
            } else {
                phase.sin() / phase
            };
            let relative = distance / half as f64;
            let weight = bessel_i0(5.0 * (1.0 - relative * relative).sqrt());
            cutoff * sinc * weight / window_scale
        })
        .collect();
    let gain: f64 = kernel.iter().sum();
    for value in &mut kernel {
        *value = ((*value / gain) as f32 * up as f32) as f64;
    }
    for data in channels {
        let length = data
            .len()
            .checked_mul(up)
            .filter(|length| length.checked_add(half).is_some())
            .ok_or_else(|| io::Error::new(io::ErrorKind::InvalidData, "invalid resampling size"))?;
        let frames = length.div_ceil(down);
        let mut resampled = Vec::new();
        resampled
            .try_reserve_exact(frames)
            .map_err(io::Error::other)?;
        for index in 0..frames {
            // scipy removes the FIR's group delay before keeping the output.
            let position = index * down + half;
            let first = position.saturating_sub(2 * half).div_ceil(up);
            let last = (position / up).min(data.len() - 1);
            let mut value = 0.0_f32;
            for (sample, &input) in data.iter().enumerate().take(last + 1).skip(first) {
                value += input * kernel[position - sample * up] as f32;
            }
            resampled.push(value);
        }
        *data = resampled;
    }
    Ok(())
}

fn bessel_i0(value: f64) -> f64 {
    let mut sum = 1.0;
    let mut term = 1.0;
    for n in 1..=24 {
        term *= (value / (2 * n) as f64).powi(2);
        sum += term;
        if term <= sum * f64::EPSILON {
            break;
        }
    }
    sum
}

/// Nearest continued-fraction convergent with the reference's denominator cap.
fn bounded_ratio(target: u32, rate: u32) -> (usize, usize) {
    const LIMIT: u64 = 1000;
    let (target, rate) = (u64::from(target), u64::from(rate));
    let (mut numerator, mut denominator) = (target, rate);
    let (mut p0, mut q0, mut p1, mut q1) = (0, 1, 1, 0);
    while denominator != 0 {
        let quotient = numerator / denominator;
        let q2 = q0 + quotient * q1;
        if q2 > LIMIT {
            let step = (LIMIT - q0) / q1;
            let other = (p0 + step * p1, q0 + step * q1);
            let error = (p1 * rate).abs_diff(target * q1);
            let other_error = (other.0 * rate).abs_diff(target * other.1);
            return if error * other.1 <= other_error * q1 {
                (p1 as usize, q1 as usize)
            } else {
                (other.0 as usize, other.1 as usize)
            };
        }
        (p0, q0, p1, q1) = (p1, q1, p0 + quotient * p1, q2);
        (numerator, denominator) = (denominator, numerator % denominator);
    }
    (p1 as usize, q1 as usize)
}

#[cfg(test)]
mod tests {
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
}
