use super::*;

#[test]
fn failed_output_finalization_leaves_existing_files_and_cleans_staging() {
    let directory = tempfile::tempdir().unwrap();
    let input = directory.path().join("input.wav");
    let destination = directory.path().join("output.flac");
    fs::write(&input, b"source").unwrap();
    fs::write(&destination, b"previous FLAC").unwrap();
    let source = same_file::Handle::from_path(&input).unwrap();
    let error = publish_output(&source, &destination, |staged| {
        fs::write(staged, b"partial FLAC")?;
        Err::<(), _>(io::Error::other("finalization failed"))
    })
    .unwrap_err();
    assert_eq!(error.to_string(), "finalization failed");
    assert_eq!(fs::read(&input).unwrap(), b"source");
    assert_eq!(fs::read(&destination).unwrap(), b"previous FLAC");
    assert_eq!(directory.path().read_dir().unwrap().count(), 2);
}

#[test]
fn rejects_incorrect_tensor_contracts() {
    let tensor = |ty| ValueType::Tensor {
        ty,
        shape: [1_i64, 2, 3].into(),
        dimension_symbols: ort::value::SymbolicDimensions::empty(3),
    };
    for outlet in [
        Outlet::new("wrong", tensor(TensorElementType::Float32)),
        Outlet::new("audio", tensor(TensorElementType::Int16)),
    ] {
        assert!(matches!(
            validate_outlet(&[outlet], "audio", [1, 2, 3]),
            Err(ReconstructionError::Model(_))
        ));
    }
    let mut output = [0.0; 6];
    assert!(matches!(
        copy_output(&[1, 3, 2], &[1.0; 6], [1, 2, 3], &mut output),
        Err(ReconstructionError::Inference(_))
    ));
    assert_eq!(output, [0.0; 6]);
    assert!(matches!(
        copy_output(&[1, 2, 3], &[f32::NAN; 6], [1, 2, 3], &mut output),
        Err(ReconstructionError::Inference(_))
    ));
    assert_eq!(output, [0.0; 6]);
}

#[test]
fn missing_runtime_returns_a_typed_error() {
    let dir = tempfile::tempdir().unwrap();
    assert!(matches!(
        Runtime::load(dir.path().join("missing")),
        Err(ReconstructionError::Runtime(_))
    ));
}

#[test]
#[ignore = "requires AUDIORECONSTRUCTOR_TEST_ORT with the native library path"]
fn runs_current_export_and_reuses_session() {
    let runtime = Runtime::load(std::env::var_os("AUDIORECONSTRUCTOR_TEST_ORT").unwrap()).unwrap();
    let assets = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../packages/onnx/exported");
    let config_path = assets.join("config.json");
    let model_path = assets.join("model.onnx");
    let mut model = runtime
        .load_model(&model_path, &config_path, ProviderPreference::Cpu)
        .unwrap();
    let config = model.config();
    for len in [7, config.segment_length() + 1] {
        assert!(matches!(
            model.reconstruct_prepared(&mut [], None),
            Err(ReconstructionError::Input(_))
        ));
        let mut channels = vec![vec![0.25; len], vec![-0.5; len]];
        let mut seen = Vec::new();
        model
            .reconstruct_prepared(&mut channels, Some(&mut |progress| seen.push(progress)))
            .unwrap();
        assert!(channels.iter().all(|channel| channel.len() == len));
        assert!(channels.iter().flatten().all(|sample| sample.is_finite()));
        assert_eq!(seen.len(), len.div_ceil(config.segment_length()));
    }
    let dir = tempfile::tempdir().unwrap();
    let unrelated = dir.path().join("not-a-runtime");
    fs::write(&unrelated, b"plain file").unwrap();
    assert!(matches!(
        Runtime::load(unrelated),
        Err(ReconstructionError::Runtime(_))
    ));
    let mismatched = dir.path().join("config.json");
    fs::write(
        &mismatched,
        r#"{"sample_rate":44100,"segment_length":10,"in_channels":2}"#,
    )
    .unwrap();
    assert!(matches!(
        runtime.load_model(model_path, mismatched, ProviderPreference::Cpu),
        Err(ReconstructionError::Model(_))
    ));
    assert!(matches!(
        runtime.load_model(
            dir.path().join("missing"),
            config_path,
            ProviderPreference::Cpu
        ),
        Err(ReconstructionError::Asset { .. })
    ));
}

#[cfg(any(target_os = "macos", target_os = "windows"))]
#[test]
#[ignore = "requires a native accelerator runtime via AUDIORECONSTRUCTOR_TEST_ORT"]
fn preferred_accelerator_executes_model_nodes() {
    let runtime = Runtime::load(std::env::var_os("AUDIORECONSTRUCTOR_TEST_ORT").unwrap()).unwrap();
    let assets = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../packages/onnx/exported");
    let directory = tempfile::tempdir().unwrap();
    let provider = ProviderPreference::Auto.preferred(std::env::consts::OS);
    let provider_name = match provider {
        Provider::CoreMl => ep::CoreML::NAME,
        Provider::DirectMl => ep::DirectML::NAME,
        Provider::Cpu => unreachable!("run this test on an accelerator target"),
    };
    let builder = Session::builder(&runtime.environment)
        .unwrap()
        .with_profiling(directory.path().join("provider"))
        .unwrap();
    let mut session = configure_provider(builder, provider, &runtime.library)
        .unwrap()
        .commit_from_file(assets.join("model.onnx"))
        .unwrap();
    let config = ModelConfig::load(assets.join("config.json")).unwrap();
    let shape = tensor_shape(config);
    let mut output = vec![0.0; shape.iter().product()];
    let input = vec![0.25; output.len()];
    run_segment(&mut session, shape, &input, &mut output).unwrap();
    let trace = fs::read_to_string(session.end_profiling().unwrap()).unwrap();
    let events: Vec<serde_json::Value> = serde_json::from_str(&trace).unwrap();
    let count = events
        .iter()
        .filter(|event| event["args"]["provider"] == provider_name)
        .count();
    assert!(count > 0, "no ONNX nodes executed using {provider_name}");
    eprintln!("{provider_name} dispatched {count} profiled node events");
}
