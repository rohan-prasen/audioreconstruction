use super::*;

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
    let mut model = runtime.load_model(&model_path, &config_path).unwrap();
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
    let mismatched = dir.path().join("config.json");
    fs::write(
        &mismatched,
        r#"{"sample_rate":44100,"segment_length":10,"in_channels":2}"#,
    )
    .unwrap();
    assert!(matches!(
        runtime.load_model(model_path, mismatched),
        Err(ReconstructionError::Model(_))
    ));
    assert!(matches!(
        runtime.load_model(dir.path().join("missing"), config_path),
        Err(ReconstructionError::Asset { .. })
    ));
}
