use super::*;

#[test]
fn loads_the_current_export_config() {
    let path =
        Path::new(env!("CARGO_MANIFEST_DIR")).join("../../packages/onnx/exported/config.json");
    let config = ModelConfig::load(path).unwrap();
    assert_eq!(config.sample_rate(), 44_100);
    assert_eq!(config.segment_length(), 131_072);
    assert_eq!(config.channels(), 2);
}

#[test]
fn classifies_invalid_configs() {
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("config.json");
    assert!(matches!(
        ModelConfig::load(&path),
        Err(ConfigError::Read { .. })
    ));
    for data in [
        r#"{"sample_rate":44100,"in_channels":2}"#,
        r#"{"sample_rate":"44100","segment_length":1,"in_channels":2}"#,
        r#"{"sample_rate":44100,"segment_length":-1,"in_channels":2}"#,
    ] {
        fs::write(&path, data).unwrap();
        assert!(matches!(
            ModelConfig::load(&path),
            Err(ConfigError::Parse { .. })
        ));
    }
    for data in [
        r#"{"sample_rate":44100,"segment_length":1,"in_channels":0}"#.to_owned(),
        r#"{"sample_rate":0,"segment_length":1,"in_channels":2}"#.to_owned(),
        r#"{"sample_rate":44100,"segment_length":1,"in_channels":9}"#.to_owned(),
        r#"{"sample_rate":65536,"segment_length":1,"in_channels":2}"#.to_owned(),
        r#"{"sample_rate":655360,"segment_length":1,"in_channels":2}"#.to_owned(),
        format!(
            r#"{{"sample_rate":44100,"segment_length":{},"in_channels":2}}"#,
            usize::MAX
        ),
    ] {
        fs::write(&path, data).unwrap();
        assert!(matches!(
            ModelConfig::load(&path),
            Err(ConfigError::Dimensions { .. })
        ));
    }
}
