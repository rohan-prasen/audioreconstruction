use super::*;
use std::fs;

#[test]
fn parses_version_and_subcommands() {
    let err = Cli::try_parse_from(["audioreconstructor", "--version"]).unwrap_err();
    assert_eq!(err.kind(), clap::error::ErrorKind::DisplayVersion);
    assert!(err.to_string().contains("audioreconstructor 2.0.1"));

    let parsed = Cli::try_parse_from(["audioreconstructor", "enhance", "song.mp3"]).unwrap();
    match parsed.command {
        Command::Enhance(args) => {
            assert_eq!(args.path, Some(PathBuf::from("song.mp3")));
            assert_eq!(args.input, None);
            assert_eq!(args.output, None);
            assert_eq!(args.folder, None);
            assert_eq!(args.provider, ProviderArg::Auto);
        }
        other => panic!("expected enhance, got {other:?}"),
    }
}

#[test]
fn resolves_positional_file_next_to_input_and_guards_positional_folder() {
    let temp = tempfile::tempdir().unwrap();
    let nested = temp.path().join("music");
    fs::create_dir_all(&nested).unwrap();
    let song = nested.join("original.mp3");
    fs::write(&song, b"fake").unwrap();

    let args = EnhanceArgs {
        path: Some(song.clone()),
        ..EnhanceArgs::default()
    };
    assert_eq!(
        resolve_enhance_target(&args).unwrap(),
        EnhanceTarget::SingleFile {
            input: song.clone(),
            output: nested.join("original_reconstructed.flac"),
        }
    );

    let dir_args = EnhanceArgs {
        path: Some(nested.clone()),
        ..EnhanceArgs::default()
    };
    let err = resolve_enhance_target(&dir_args).unwrap_err();
    let msg = err.to_string();
    assert!(
        msg.contains("--folder"),
        "expected --folder hint, got: {msg}"
    );
}

#[test]
fn resolves_input_output_folder_and_rejects_conflicts() {
    let temp = tempfile::tempdir().unwrap();
    let dir = temp.path().join("test");
    fs::create_dir_all(&dir).unwrap();
    let song = dir.join("clip.mp3");
    fs::write(&song, b"fake").unwrap();

    // Explicit --input without --output
    let target = resolve_enhance_target(&EnhanceArgs {
        input: Some(song.clone()),
        ..EnhanceArgs::default()
    })
    .unwrap();
    assert_eq!(
        target,
        EnhanceTarget::SingleFile {
            input: song.clone(),
            output: dir.join("clip_reconstructed.flac"),
        }
    );

    // Explicit --input with custom --output
    let custom_out = temp.path().join("custom/master.flac");
    let target = resolve_enhance_target(&EnhanceArgs {
        input: Some(song.clone()),
        output: Some(custom_out.clone()),
        ..EnhanceArgs::default()
    })
    .unwrap();
    assert_eq!(
        target,
        EnhanceTarget::SingleFile {
            input: song.clone(),
            output: custom_out,
        }
    );

    // Folder without --output -> sibling test_enhanced
    let target = resolve_enhance_target(&EnhanceArgs {
        folder: Some(dir.clone()),
        ..EnhanceArgs::default()
    })
    .unwrap();
    assert_eq!(
        target,
        EnhanceTarget::Folder {
            input_root: dir.clone(),
            output_root: temp.path().join("test_enhanced"),
        }
    );

    // Folder with custom --output
    let custom_dir = temp.path().join("exports");
    let target = resolve_enhance_target(&EnhanceArgs {
        folder: Some(dir.clone()),
        output: Some(custom_dir.clone()),
        ..EnhanceArgs::default()
    })
    .unwrap();
    assert_eq!(
        target,
        EnhanceTarget::Folder {
            input_root: dir.clone(),
            output_root: custom_dir,
        }
    );

    // Missing target
    assert!(resolve_enhance_target(&EnhanceArgs::default()).is_err());

    // Conflicting positional + --input
    assert!(
        resolve_enhance_target(&EnhanceArgs {
            path: Some(song.clone()),
            input: Some(song.clone()),
            ..EnhanceArgs::default()
        })
        .is_err()
    );

    // Conflicting --input + --folder
    assert!(
        resolve_enhance_target(&EnhanceArgs {
            input: Some(song),
            folder: Some(dir),
            ..EnhanceArgs::default()
        })
        .is_err()
    );
}
