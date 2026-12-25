use super::*;

#[test]
fn writes_clipped_pcm16_flac() {
    let directory = tempfile::tempdir().unwrap();
    let config = ModelConfig::load(
        Path::new(env!("CARGO_MANIFEST_DIR")).join("../../packages/onnx/exported/config.json"),
    )
    .unwrap();
    let path = directory.path().join("clipped.flac");
    write_flac(&path, &[vec![2.0, 0.25], vec![-2.0, -0.25]], config).unwrap();
    let mut info = sf::SF_INFO {
        frames: 0,
        samplerate: 0,
        channels: 0,
        format: 0,
        sections: 0,
        seekable: 0,
    };
    let file = SoundFile::open(&path, sf::SFM_READ, &mut info).unwrap();
    assert_eq!(
        (info.frames, info.channels, info.samplerate),
        (2, 2, 44_100)
    );
    assert_eq!(info.format, sf::SF_FORMAT_FLAC | sf::SF_FORMAT_PCM_16);
    let mut samples = [0_i16; 4];
    // Four interleaved samples provide space for two stereo frames.
    assert_eq!(
        unsafe { sf::sf_readf_short(file.pointer(), samples.as_mut_ptr(), 2) },
        2
    );
    assert_eq!(samples, [i16::MAX, i16::MIN, 8192, -8192]);
}

#[test]
fn normalization_preserves_balance_and_handles_silence() {
    let mut audio = [vec![0.0, -0.5], vec![0.0, 0.25]];
    assert_eq!(normalize(&mut audio).unwrap(), 0.5);
    assert_eq!(audio, [vec![0.0, -1.0], vec![0.0, 0.5]]);
    let mut silence = [vec![0.0], vec![0.0]];
    assert_eq!(normalize(&mut silence).unwrap(), 0.0);
    assert_eq!(silence, [vec![0.0], vec![0.0]]);
    assert!(normalize(&mut [vec![f32::INFINITY]]).is_err());
}

#[test]
fn restore_level_preserves_input_peak_and_balance() {
    // Quiet input (peak 0.1): reconstruction must come back quiet, with
    // the channel balance of the normalised model output intact.
    let mut quiet = [vec![0.0, -1.0], vec![0.0, 0.5]];
    restore_level(&mut quiet, 0.1);
    assert_eq!(quiet, [vec![0.0, -0.1], vec![0.0, 0.05]]);
    // Full-scale input is unchanged; silence stays silent.
    let mut loud = [vec![1.0, -0.5], vec![0.25, 0.0]];
    restore_level(&mut loud, 1.0);
    assert_eq!(loud, [vec![1.0, -0.5], vec![0.25, 0.0]]);
    let mut silence = [vec![0.0], vec![0.0]];
    restore_level(&mut silence, 0.0);
    assert_eq!(silence, [vec![0.0], vec![0.0]]);
}

#[test]
fn open_error_surfaces_libsndfile_detail() {
    let directory = tempfile::tempdir().unwrap();
    let missing = directory.path().join("missing.mp3");
    let mut info = sf::SF_INFO {
        frames: 0,
        samplerate: 0,
        channels: 0,
        format: 0,
        sections: 0,
        seekable: 0,
    };
    let error = match SoundFile::open(&missing, sf::SFM_READ, &mut info) {
        Ok(_) => panic!("missing file must not open"),
        Err(error) => error,
    };
    let message = error.to_string();
    assert!(message.contains("missing.mp3"), "{message}");
    // libsndfile's own explanation, not just the generic prefix.
    assert!(message.len() > "libsndfile could not open 'missing.mp3': ".len());
}
