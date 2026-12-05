//! PyO3 extension module bridging the Python `audioreconstructor` entrypoint to `crates/cli`.

use std::ffi::OsString;

use audioreconstructor::args::Cli;
use audioreconstructor::cache::DownloadConfig;
use audioreconstructor::engine::CoreEngine;
use audioreconstructor_tui::{RenderConfig, Tui};
use clap::Parser;

/// Parses `args` and executes the native Rust CLI in-process without calling `std::process::exit`.
pub fn run_cli_from_args<I, T>(args: I) -> i32
where
    I: IntoIterator<Item = T>,
    T: Into<OsString> + Clone,
{
    match Cli::try_parse_from(args) {
        Ok(cli) => {
            let tui = Tui::stdout(RenderConfig::default());
            let engine = CoreEngine;
            let download_cfg = DownloadConfig::default();
            audioreconstructor::run_cli(cli, &tui, &engine, &download_cfg)
        }
        Err(err) => {
            let _ = err.print();
            err.exit_code()
        }
    }
}

/// Native Python extension module imported as `audioreconstructor._core`.
#[cfg(not(test))]
#[pyo3::pymodule]
mod _core {
    use pyo3::prelude::*;

    /// Runs the `audioreconstructor` Rust CLI in-process, releasing the Python GIL while active.
    #[pyfunction]
    fn run_cli(py: Python<'_>, argv: Vec<String>) -> i32 {
        py.detach(|| crate::run_cli_from_args(argv))
    }

    /// Returns the compiled Rust CLI version string (e.g. `"2.0.0"`).
    #[pyfunction]
    fn cli_version() -> &'static str {
        audioreconstructor::CLI_VERSION
    }
}

#[cfg(test)]
#[path = "../tests/unit/lib.rs"]
mod tests;
