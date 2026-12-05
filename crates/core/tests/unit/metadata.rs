use super::*;

#[test]
fn keeps_individual_genres_and_normalizes_reference_indices() {
    assert_eq!(parse_genres("(17)(174)Rock"), ["Rock", "Nu-Breakz"]);
    assert_eq!(
        parse_genres("(40)Alternative"),
        ["Alt. Rock", "Alternative"]
    );
    assert_eq!(parse_genres("RX"), ["Remix"]);
    assert_eq!(parse_genres("((Unknown"), ["(Unknown"]);
    assert_eq!(parse_genres("255"), ["Unknown"]);
}

#[test]
fn rejects_blocks_larger_than_the_flac_length_field() {
    assert!(check_block_size(MAX_BLOCK_SIZE, "cover").is_ok());
    assert!(check_block_size(MAX_BLOCK_SIZE + 1, "Vorbis comments").is_err());
}

#[test]
fn unreadable_source_tags_are_diagnostic_only() {
    let dir = tempfile::tempdir().unwrap();
    let source = dir.path().join("invalid.mp3");
    let output = dir.path().join("staged.flac");
    std::fs::write(&source, b"ID3\xff\0\0\0\0\0\0unsupported").unwrap();
    std::fs::write(&output, b"unchanged").unwrap();
    let warning = copy(&source, &output).unwrap().unwrap();
    assert!(warning.contains("metadata copy skipped"));
    assert_eq!(std::fs::read(output).unwrap(), b"unchanged");
}

#[test]
fn chooses_populated_front_cover_then_first_other_picture() {
    let mut tag = Tag::new();
    tag.add_frame(id3::frame::Picture {
        picture_type: PictureType::CoverFront,
        mime_type: "image/png".into(),
        description: "empty".into(),
        data: Vec::new(),
    });
    let back = id3::frame::Picture {
        picture_type: PictureType::CoverBack,
        mime_type: "image/png".into(),
        description: "back".into(),
        data: vec![1, 2],
    };
    tag.add_frame(back.clone());
    assert_eq!(chosen_picture(&tag), Some(&back));
    let front = id3::frame::Picture {
        description: "front".into(),
        picture_type: PictureType::CoverFront,
        data: vec![3, 4],
        ..back
    };
    tag.add_frame(front.clone());
    assert_eq!(chosen_picture(&tag), Some(&front));
}
