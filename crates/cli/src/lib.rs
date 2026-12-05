//! Native Rust CLI entrypoint library for `audioreconstructor`.

pub mod args;
pub mod cache;
pub mod commands;
pub mod engine;
pub mod paths;

use std::fmt;

use audioreconstructor_tui::Tui;

use crate::args::{Cli, Command};
use crate::cache::DownloadConfig;
use crate::engine::Engine;

/// Public CLI version matching the root `pyproject.toml` 2.0.0 release line.
pub const CLI_VERSION: &str = "2.0.0";

/// Expected CLI failure rendered cleanly through `audioreconstructor-tui`.
#[derive(Debug)]
pub enum CliError {
    Usage(String),
    Cache(String),
    Runtime(String),
    Io(String),
}

impl fmt::Display for CliError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Usage(msg) | Self::Cache(msg) | Self::Runtime(msg) | Self::Io(msg) => {
                f.write_str(msg)
            }
        }
    }
}

impl std::error::Error for CliError {}

/// Executes a parsed `Cli` command using the supplied `Tui`, `Engine`, and `DownloadConfig`.
pub fn run_cli(cli: Cli, tui: &Tui, engine: &dyn Engine, download_cfg: &DownloadConfig) -> i32 {
    match cli.command {
        Command::Setup(args) => commands::run_setup(&args, tui, download_cfg),
        Command::Doctor(args) => commands::run_doctor(&args, tui, engine),
        Command::Enhance(args) => commands::run_enhance(&args, tui, engine),
        Command::Version => {
            let _ = tui.note(&format!("audioreconstructor {CLI_VERSION}"));
            0
        }
    }
}
