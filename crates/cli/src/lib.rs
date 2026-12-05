//! Native Rust CLI entrypoint library for `audioreconstructor`.

pub mod args;
pub mod cache;
pub mod commands;
pub mod engine;
pub mod paths;

use std::fmt;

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
