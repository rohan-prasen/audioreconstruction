## Why

The Cargo workspace contains a placeholder `crates/tui` library crate with `ratatui` and `crossterm` already declared, while the upcoming Rust `audioreconstructor` CLI needs a clean, modern inline terminal UI to replace the legacy Python Rich rendering. Implementing `crates/tui` as a focused, self-contained library gives the CLI a tested, Codex-CLI-inspired inline presentation layer before CLI integration begins.

## What Changes

- Replace the placeholder scaffold in `crates/tui` with a self-contained inline TUI library built on `ratatui` and `crossterm`.
- Render an output-only inline terminal experience (`Viewport::Inline` plus scrollback commits via `insert_before`) with a Codex-CLI-inspired visual language: terminal-native monochrome chrome, clean semantic status colors (green success, amber/yellow warnings and provider fallbacks, red errors), and a horizontal shimmer highlight with rotating audiophile-friendly status phrases while progress advances.
- Provide semantic rendering APIs covering every `audioreconstructor` CLI workflow: versioned header banner (displaying caller-supplied version such as `2.0.0` from root `pyproject.toml`), `setup` and `doctor` status checklists with live download progress, single-file and multi-file folder `enhance` sessions with per-file progress bars and scrollback history, and standalone notes and error panels.
- Support automatic graceful degradation for non-TTY/piped output, `NO_COLOR`, reduced motion, and narrow terminals, plus deterministic headless rendering via `ratatui::backend::TestBackend`.
- Remove the unused `audioreconstructor-core` path dependency from `crates/tui/Cargo.toml` so `crates/tui` owns its own lightweight view-model types and stays decoupled from inference runtime features.

## Capabilities

### New Capabilities

- `audioreconstructor-tui`: Defines the inline terminal UI library's visual system, shimmer/status feedback, semantic session APIs (`banner`, `setup`/`doctor` checklists, single/batch `enhance` progress, summaries, notes, errors), terminal lifecycle safety, and non-TTY/`NO_COLOR` fallback behavior.

### Modified Capabilities

None.

## Impact

- Implementation is scoped strictly to `crates/tui` (library code, tests, and crate docs) and root `Cargo.lock` if dependency resolution changes.
- `crates/cli`, `crates/core`, `crates/python-bindings`, `packages/cli`, `DESIGN.md`, frontend apps, and CI/release workflows remain untouched.
- Intentionally departs from the web app's warm-sand palette in `DESIGN.md` in favor of a terminal-native Codex-CLI-inspired aesthetic, while preserving the audiophile-friendly plain-language voice and anti-DAW-clutter restraint from `PRODUCT.md`.
