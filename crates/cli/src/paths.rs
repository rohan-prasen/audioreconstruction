//! Path mapping and recursive audio discovery for single-file and folder enhancement.

use std::fs;
use std::path::{Component, Path, PathBuf};

use crate::CliError;

/// Supported audio extensions (matched case-insensitively).
pub const AUDIO_EXTENSIONS: &[&str] = &["mp3", "wav", "flac", "m4a", "ogg", "aac", "opus"];

/// Suffix appended to output directories and nested subfolders in `--folder` mode.
pub const ENHANCED_DIR_SUFFIX: &str = "_enhanced";

/// Suffix appended to reconstructed output filenames before `.flac`.
pub const RECONSTRUCTED_FILE_SUFFIX: &str = "_reconstructed.flac";

/// Computes `<stem>_reconstructed.flac` in the same directory as `input`.
pub fn default_single_output(input: &Path) -> Result<PathBuf, CliError> {
    let filename = reconstructed_filename(input)?;
    Ok(match input.parent() {
        Some(parent) if !parent.as_os_str().is_empty() => parent.join(filename),
        _ => PathBuf::from(filename),
    })
}

/// Computes the sibling `<folder>_enhanced` output root for `--folder`.
pub fn default_folder_output(folder: &Path) -> Result<PathBuf, CliError> {
    let normalized = normalize_folder_path(folder)?;
    let name = normalized
        .file_name()
        .and_then(|s| s.to_str())
        .filter(|s| !s.is_empty())
        .ok_or_else(|| CliError::Usage(format!("Invalid folder path: {}", folder.display())))?;
    let out_name = format!("{name}{ENHANCED_DIR_SUFFIX}");
    Ok(match normalized.parent() {
        Some(parent) if !parent.as_os_str().is_empty() => parent.join(out_name),
        _ => PathBuf::from(out_name),
    })
}

/// Maps `src` beneath `input_root` into `output_root`, appending `_enhanced` to every
/// nested subfolder and `_reconstructed.flac` to the output filename.
pub fn folder_output_path(
    src: &Path,
    input_root: &Path,
    output_root: &Path,
) -> Result<PathBuf, CliError> {
    let relative = src.strip_prefix(input_root).map_err(|_| {
        CliError::Usage(format!(
            "File '{}' is not inside folder '{}'",
            src.display(),
            input_root.display()
        ))
    })?;

    let mut out = output_root.to_path_buf();
    if let Some(rel_parent) = relative.parent() {
        for component in rel_parent.components() {
            if let Component::Normal(segment) = component {
                let name = segment.to_str().ok_or_else(|| {
                    CliError::Usage(format!("Non-UTF-8 directory name in '{}'", src.display()))
                })?;
                out.push(format!("{name}{ENHANCED_DIR_SUFFIX}"));
            }
        }
    }
    out.push(reconstructed_filename(src)?);
    Ok(out)
}

/// Recursively discovers supported audio files under `folder` in deterministic sorted order.
///
/// Skips hidden files and directories (leading `.`), any directory ending in `_enhanced`,
/// and does not descend into directory symlinks.
pub fn discover_audio_files(folder: &Path) -> Result<Vec<PathBuf>, CliError> {
    let mut files = Vec::new();
    walk_folder(folder, &mut files)?;
    files.sort();
    Ok(files)
}

fn walk_folder(dir: &Path, out: &mut Vec<PathBuf>) -> Result<(), CliError> {
    let entries = fs::read_dir(dir).map_err(|err| {
        CliError::Io(format!("Could not read directory '{}': {err}", dir.display()))
    })?;
    let mut paths: Vec<PathBuf> = Vec::new();
    for entry in entries {
        let entry = entry.map_err(|err| {
            CliError::Io(format!("Could not read entry in '{}': {err}", dir.display()))
        })?;
        paths.push(entry.path());
    }
    paths.sort();

    for path in paths {
        let Some(name) = path.file_name().and_then(|s| s.to_str()) else {
            continue;
        };
        if name.starts_with('.') {
            continue;
        }
        let meta = fs::symlink_metadata(&path).map_err(|err| {
            CliError::Io(format!("Could not inspect '{}': {err}", path.display()))
        })?;
        if meta.file_type().is_symlink() {
            // Allow symlinked audio files, skip symlinked directories to avoid cycles.
            if path.is_file() && is_supported_audio(&path) {
                out.push(path);
            }
            continue;
        }
        if meta.is_dir() {
            if name.ends_with(ENHANCED_DIR_SUFFIX) {
                continue;
            }
            walk_folder(&path, out)?;
        } else if meta.is_file() && is_supported_audio(&path) {
            out.push(path);
        }
    }
    Ok(())
}

/// Returns true if `path` has a supported audio extension (case-insensitive).
pub fn is_supported_audio(path: &Path) -> bool {
    path.extension()
        .and_then(|ext| ext.to_str())
        .is_some_and(|ext| {
            AUDIO_EXTENSIONS
                .iter()
                .any(|allowed| ext.eq_ignore_ascii_case(allowed))
        })
}

fn reconstructed_filename(input: &Path) -> Result<String, CliError> {
    let stem = input
        .file_stem()
        .and_then(|s| s.to_str())
        .filter(|s| !s.is_empty())
        .ok_or_else(|| CliError::Usage(format!("Invalid input filename: {}", input.display())))?;
    Ok(format!("{stem}{RECONSTRUCTED_FILE_SUFFIX}"))
}

fn normalize_folder_path(folder: &Path) -> Result<PathBuf, CliError> {
    // Strip trailing separators and `.` segments cleanly; canonicalize bare `.` / `..`.
    let cleaned: PathBuf = folder
        .components()
        .filter(|c| !matches!(c, Component::CurDir))
        .collect();
    if cleaned.file_name().is_some()
        && !matches!(cleaned.components().next_back(), Some(Component::ParentDir))
    {
        Ok(cleaned)
    } else {
        folder.canonicalize().map_err(|err| {
            CliError::Usage(format!(
                "Could not resolve folder '{}': {err}",
                folder.display()
            ))
        })
    }
}

#[cfg(test)]
mod tests {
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
        fs::write(root.join("album_enhanced/old_reconstructed.flac"), b"ignore").unwrap();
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
}
