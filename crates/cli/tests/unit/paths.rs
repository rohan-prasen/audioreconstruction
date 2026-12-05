use super::*;

#[test]
fn single_output_places_reconstructed_flac_next_to_input() {
    assert_eq!(
        default_single_output(Path::new("original.mp3")).unwrap(),
        PathBuf::from("original_reconstructed.flac")
    );
    assert_eq!(
        default_single_output(Path::new("music/album/Über test.MP3")).unwrap(),
        PathBuf::from("music/album/Über test_reconstructed.flac")
    );
}

#[test]
fn folder_output_appends_enhanced_to_root_and_every_nested_subfolder() {
    assert_eq!(
        default_folder_output(Path::new("test")).unwrap(),
        PathBuf::from("test_enhanced")
    );
    assert_eq!(
        default_folder_output(Path::new("./test/")).unwrap(),
        PathBuf::from("test_enhanced")
    );
    assert_eq!(
        default_folder_output(Path::new("/music/library/")).unwrap(),
        PathBuf::from("/music/library_enhanced")
    );

    let root = Path::new("/music/test");
    let out_root = default_folder_output(root).unwrap();
    assert_eq!(out_root, PathBuf::from("/music/test_enhanced"));

    // Direct child file
    assert_eq!(
        folder_output_path(Path::new("/music/test/intro.mp3"), root, &out_root).unwrap(),
        PathBuf::from("/music/test_enhanced/intro_reconstructed.flac")
    );

    // Multi-level nested subfolders all get `_enhanced`
    assert_eq!(
        folder_output_path(
            Path::new("/music/test/album/disc1/01-track.wav"),
            root,
            &out_root
        )
        .unwrap(),
        PathBuf::from(
            "/music/test_enhanced/album_enhanced/disc1_enhanced/01-track_reconstructed.flac"
        )
    );

    // Custom output root still suffixes nested subfolders and filenames
    assert_eq!(
        folder_output_path(
            Path::new("/music/test/album/Über.mp3"),
            root,
            Path::new("/exports")
        )
        .unwrap(),
        PathBuf::from("/exports/album_enhanced/Über_reconstructed.flac")
    );
}

#[test]
fn discovery_sorts_deterministically_and_skips_hidden_and_enhanced_dirs() {
    let temp = tempfile::tempdir().unwrap();
    let root = temp.path().join("library");
    fs::create_dir_all(root.join("album/disc1")).unwrap();
    fs::create_dir_all(root.join(".hidden_dir")).unwrap();
    fs::create_dir_all(root.join("album_enhanced")).unwrap();
    fs::create_dir_all(root.join("nested/sub_enhanced")).unwrap();

    fs::write(root.join("b.MP3"), b"1").unwrap();
    fs::write(root.join("a.flac"), b"2").unwrap();
    fs::write(root.join("a.wav"), b"3").unwrap();
    fs::write(root.join("notes.txt"), b"ignore").unwrap();
    fs::write(root.join(".dotfile.mp3"), b"ignore").unwrap();
    fs::write(root.join(".hidden_dir/secret.mp3"), b"ignore").unwrap();
    fs::write(
        root.join("album_enhanced/old_reconstructed.flac"),
        b"ignore",
    )
    .unwrap();
    fs::write(root.join("nested/sub_enhanced/old.mp3"), b"ignore").unwrap();
    fs::write(root.join("album/disc1/01.Opus"), b"4").unwrap();

    let found = discover_audio_files(&root).unwrap();
    let relative: Vec<PathBuf> = found
        .iter()
        .map(|p| p.strip_prefix(&root).unwrap().to_path_buf())
        .collect();
    assert_eq!(
        relative,
        vec![
            PathBuf::from("a.flac"),
            PathBuf::from("a.wav"),
            PathBuf::from("album/disc1/01.Opus"),
            PathBuf::from("b.MP3"),
        ]
    );
}
