# Audioreconstructor TUI

`audioreconstructor-tui` is the workspace's output-only inline terminal UI
library built on `ratatui` and `crossterm`. It provides a Codex-CLI-inspired
presentation layer for `crates/cli` with live progress bars, horizontal shimmer
status copy, structured `setup`/`doctor` checklists, and clean fallback output
for pipes and `NO_COLOR` environments.

## Visual conventions

- **Output-only inline rendering:** Uses `Viewport::Inline` and
  `Terminal::insert_before` so completed items scroll naturally into terminal
  history. Never switches to an alternate screen or enables raw input mode.
- **Terminal-native palette:** Leaves background fills at `Color::Reset` so
  output stays legible on both dark and light terminals. Reserves green for
  success (`✓`, `healthy`), amber/yellow for warnings and provider fallbacks
  (`!`), and red for errors (`✗`, error panels).
- **Brand logo banner & intro shimmer:** Renders a pre-baked 26×6 Unicode
  Braille representation of `public/dark-logo.svg` beside
  `audioreconstructor v<version>` and the plain-language subtitle inside a
  compact Codex-style rounded frame (8 lines tall on terminals `>= 62` columns).
  On motion-capable TTYs, plays a brief (~0.6s) unified one-shot shimmer sweep
  left-to-right across both the Braille emblem and title before committing the
  settled card to scrollback; degrades to a 4-line compact dot banner on narrow
  terminals (`< 62` columns), renders instantaneously with zero delay under
  `NO_COLOR` / `REDUCED_MOTION` / `TERM=dumb`, and stays clean single-line
  plain text on non-TTY streams.
- **Shimmer & audiophile copy:** Sweeps a subtle horizontal highlight across
  calm status phrases while a track is being restored, driven smoothly by an
  internal background ticker thread on interactive TTYs.
- **Automatic degradation:** Disables color and shimmer when `NO_COLOR` is set
  or `TERM=dumb`; disables shimmer when `REDUCED_MOTION=1`; emits clean,
  escape-free plain-text lines when stdout is piped or redirected.

## Usage

### Banner, note, and error panels

```rust
use audioreconstructor_tui::{RenderConfig, Tui};

let tui = Tui::stdout(RenderConfig::default());
tui.banner("2.0.0")?;
tui.note("Enhancing 4 file(s) from ./album")?;
tui.error("could not decode corrupted.mp3")?;
# Ok::<(), std::io::Error>(())
```

### `setup` / `doctor` checklist

```rust
use audioreconstructor_tui::{
    ByteProgress, CheckKind, CheckRow, HealthStatus, RenderConfig, Tui,
};

let tui = Tui::stdout(RenderConfig::default());
let mut checklist = tui.start_checklist()?;
checklist.set_active(CheckRow::new(
    "model",
    "Downloading model.onnx",
    CheckKind::Active {
        progress: Some(ByteProgress::new(34_000_000, Some(50_000_000))),
    },
    None,
));
checklist.commit(CheckRow::new(
    "model",
    "model.onnx",
    CheckKind::Pass,
    Some("sha256 verified".into()),
))?;
checklist.finish(Some(HealthStatus::Healthy))?;
# Ok::<(), std::io::Error>(())
```

### Single-file and batch `enhance`

```rust
use std::time::Duration;
use audioreconstructor_tui::{
    BatchFailure, FallbackNotice, FileProgress, FileSummary, ProviderLabel, RenderConfig, Tui,
};

let tui = Tui::stdout(RenderConfig::default());

// Single-file enhancement
let mut single = tui.start_enhance(1)?;
single.start_file("track.mp3", Some(ProviderLabel::Auto));
single.update_progress(
    FileProgress::new("track.mp3", 64)
        .with_segments(2, 3)
        .with_provider(ProviderLabel::CoreMl),
);
single.finish_file(
    FileSummary::new("track.mp3", "/music/track_reconstructed.flac")
        .with_audio_format(44_100, 2)
        .with_provider(ProviderLabel::CoreMl)
        .with_elapsed(Duration::from_millis(3200)),
)?;
single.finish()?;

// Recursive folder batch
let mut batch = tui.start_enhance(2)?;
batch.report_fallback(FallbackNotice::new(
    ProviderLabel::DirectMl,
    ProviderLabel::Cpu,
    "no compatible GPU adapter",
))?;
batch.finish_file(FileSummary::new("01.mp3", "enhanced/01.flac"))?;
batch.fail_file(BatchFailure::new("02.mp3", "unsupported format"))?;
batch.finish()?;
# Ok::<(), std::io::Error>(())
```

## Verify

```sh
cargo test -p audioreconstructor-tui --locked
cargo test -p audioreconstructor-tui --doc --locked
cargo clippy -p audioreconstructor-tui --all-targets --locked -- -D warnings
cargo test --workspace --locked
```
