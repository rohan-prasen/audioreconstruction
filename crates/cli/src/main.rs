use std::process::ExitCode;

use audioreconstructor::args::Cli;
use audioreconstructor::cache::DownloadConfig;
use audioreconstructor::engine::CoreEngine;
use audioreconstructor::run_cli;
use audioreconstructor_tui::{RenderConfig, Tui};
use clap::Parser;

fn main() -> ExitCode {
    let cli = Cli::parse();
    let tui = Tui::stdout(RenderConfig::default());
    let engine = CoreEngine;
    let download_cfg = DownloadConfig::default();
    let code = run_cli(cli, &tui, &engine, &download_cfg);
    ExitCode::from(code as u8)
}
