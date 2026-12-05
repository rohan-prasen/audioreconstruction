//! Clap argument definitions and `enhance` target validation.

use std::path::{Path, PathBuf};

use audioreconstructor_core::ProviderPreference;
use audioreconstructor_tui::ProviderLabel;
use clap::{Args, Parser, Subcommand, ValueEnum};

use crate::paths::{default_folder_output, default_single_output};
use crate::{CLI_VERSION, CliError};

/// Top-level `audioreconstructor` CLI parser.
#[derive(Debug, Parser)]
#[command(
    name = "audioreconstructor",
    version = CLI_VERSION,
    about = "Restore lossy audio into high-fidelity lossless FLAC using ONNX.",
    propagate_version = false
)]
pub struct Cli {
    #[command(subcommand)]
    pub command: Command,
}

/// Supported top-level subcommands.
#[derive(Debug, Subcommand)]
pub enum Command {
    /// Download and verify versioned model and runtime assets into the local cache.
    Setup(SetupArgs),
    /// Verify cached assets and run an in-process reconstruction self-test.
    Doctor(DoctorArgs),
    /// Reconstruct lossy audio into high-fidelity lossless FLAC.
    Enhance(EnhanceArgs),
}

/// Shared asset override and cache location arguments.
#[derive(Clone, Debug, Default, Args)]
pub struct AssetOverrideArgs {
    /// Override the root cache directory.
    #[arg(long = "cache-dir", value_name = "DIR")]
    pub cache_dir: Option<PathBuf>,

    /// Explicit path to a local ONNX model file (`model.onnx`).
    #[arg(long = "model", value_name = "FILE")]
    pub model: Option<PathBuf>,

    /// Explicit path to a local model config JSON (`config.json`).
    #[arg(long = "config", value_name = "FILE")]
    pub config: Option<PathBuf>,

    /// Explicit path to a local ONNX Runtime shared library.
    #[arg(long = "ort", value_name = "FILE")]
    pub ort: Option<PathBuf>,
}

/// Arguments for `audioreconstructor setup`.
#[derive(Clone, Debug, Default, Args)]
pub struct SetupArgs {
    /// Override the root cache directory.
    #[arg(long = "cache-dir", value_name = "DIR")]
    pub cache_dir: Option<PathBuf>,
}

/// Arguments for `audioreconstructor doctor`.
#[derive(Clone, Debug, Default, Args)]
pub struct DoctorArgs {
    #[command(flatten)]
    pub assets: AssetOverrideArgs,
}

/// Execution provider choices accepted on the command line.
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq, ValueEnum)]
pub enum ProviderArg {
    #[default]
    Auto,
    Cpu,
    Coreml,
    Directml,
}

impl From<ProviderArg> for ProviderPreference {
    fn from(value: ProviderArg) -> Self {
        match value {
            ProviderArg::Auto => Self::Auto,
            ProviderArg::Cpu => Self::Cpu,
            ProviderArg::Coreml => Self::CoreMl,
            ProviderArg::Directml => Self::DirectMl,
        }
    }
}

impl From<ProviderArg> for ProviderLabel {
    fn from(value: ProviderArg) -> Self {
        match value {
            ProviderArg::Auto => Self::Auto,
            ProviderArg::Cpu => Self::Cpu,
            ProviderArg::Coreml => Self::CoreMl,
            ProviderArg::Directml => Self::DirectMl,
        }
    }
}

/// Arguments for `audioreconstructor enhance`.
#[derive(Clone, Debug, Default, Args)]
pub struct EnhanceArgs {
    /// Positional audio file path (writes `<stem>_reconstructed.flac` next to the input).
    #[arg(value_name = "FILE")]
    pub path: Option<PathBuf>,

    /// Explicit input audio file path.
    #[arg(short = 'i', long = "input", value_name = "FILE")]
    pub input: Option<PathBuf>,

    /// Recursively enhance all supported audio files inside a folder.
    #[arg(short = 'f', long = "folder", value_name = "DIR")]
    pub folder: Option<PathBuf>,

    /// Custom output FLAC file path (for single-file mode) or output root directory (for `--folder`).
    #[arg(short = 'o', long = "output", value_name = "PATH")]
    pub output: Option<PathBuf>,

    /// ONNX execution provider preference.
    #[arg(long = "provider", value_enum, default_value_t = ProviderArg::Auto)]
    pub provider: ProviderArg,

    #[command(flatten)]
    pub assets: AssetOverrideArgs,
}

/// Validated target for `audioreconstructor enhance`.
#[derive(Clone, Debug, Eq, PartialEq)]
pub enum EnhanceTarget {
    SingleFile {
        input: PathBuf,
        output: PathBuf,
    },
    Folder {
        input_root: PathBuf,
        output_root: PathBuf,
    },
}

/// Validates `enhance` arguments and resolves concrete single-file or folder targets.
pub fn resolve_enhance_target(args: &EnhanceArgs) -> Result<EnhanceTarget, CliError> {
    let source_count = usize::from(args.path.is_some())
        + usize::from(args.input.is_some())
        + usize::from(args.folder.is_some());

    if source_count == 0 {
        return Err(CliError::Usage(
            "Provide an audio file path, --input <FILE>, or --folder <DIR>.".into(),
        ));
    }
    if source_count > 1 {
        return Err(CliError::Usage(
            "Provide only one target: a positional file path, --input <FILE>, or --folder <DIR>."
                .into(),
        ));
    }

    if let Some(folder) = &args.folder {
        validate_existing_dir(folder)?;
        let output_root = match &args.output {
            Some(custom) => custom.clone(),
            None => default_folder_output(folder)?,
        };
        return Ok(EnhanceTarget::Folder {
            input_root: folder.clone(),
            output_root,
        });
    }

    let file = args
        .path
        .as_ref()
        .or(args.input.as_ref())
        .expect("validated exactly one source");
    validate_single_file_target(file)?;
    let output = match &args.output {
        Some(custom) => custom.clone(),
        None => default_single_output(file)?,
    };
    Ok(EnhanceTarget::SingleFile {
        input: file.clone(),
        output,
    })
}

fn validate_single_file_target(path: &Path) -> Result<(), CliError> {
    if !path.exists() {
        return Err(CliError::Usage(format!(
            "Input file does not exist: {}",
            path.display()
        )));
    }
    if path.is_dir() {
        return Err(CliError::Usage(format!(
            "'{}' is a folder. Use 'audioreconstructor enhance --folder {}' to process a folder.",
            path.display(),
            path.display()
        )));
    }
    Ok(())
}

fn validate_existing_dir(path: &Path) -> Result<(), CliError> {
    if !path.exists() {
        return Err(CliError::Usage(format!(
            "Folder does not exist: {}",
            path.display()
        )));
    }
    if !path.is_dir() {
        return Err(CliError::Usage(format!(
            "'{}' is a file, not a folder. Run 'audioreconstructor enhance {}' instead.",
            path.display(),
            path.display()
        )));
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;

    #[test]
    fn parses_version_and_subcommands() {
        let err = Cli::try_parse_from(["audioreconstructor", "--version"]).unwrap_err();
        assert_eq!(err.kind(), clap::error::ErrorKind::DisplayVersion);
        assert!(err.to_string().contains("audioreconstructor 2.0.0"));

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
        assert!(msg.contains("--folder"), "expected --folder hint, got: {msg}");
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
}
