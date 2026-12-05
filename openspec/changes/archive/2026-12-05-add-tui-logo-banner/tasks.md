## 1. Braille Logo Asset Module

- [x] 1.1 Create `crates/tui/src/logo.rs` containing the pre-baked 26×6 Unicode Braille emblem (`LOGO_WIDTH`, `LOGO_HEIGHT`, `LOGO_ROWS`) derived from `public/dark-logo.svg` with a doc note on regeneration, and expose `pub mod logo;` in `crates/tui/src/lib.rs`; verify with unit tests in `crates/tui/tests/unit/logo.rs` asserting exact row count (`6`), uniform display width (`26` columns per row), non-empty Braille glyphs, and zero inline tests in `src/logo.rs`
- [x] 1.2 Confirm `crates/tui/Cargo.toml` adds zero new crate dependencies and `cargo check -p audioreconstructor-tui --locked` succeeds cleanly

## 2. Unified Banner Shimmer Wave

- [x] 2.1 Add pure, deterministic unified banner shimmer helpers (`banner_shimmer_style`, `banner_shimmer_frame_count`, and styled span helpers as needed) in `crates/tui/src/shimmer.rs` sweeping a single left-to-right highlight wave across combined emblem + title columns using `Theme`'s `shimmer_base`, `shimmer_mid`, and `shimmer_peak` tokens; verify with unit tests in `crates/tui/tests/unit/shimmer.rs` covering peak progression across logo columns into title columns, `NO_COLOR`/reduced-motion static fallback, and finite bounded frame count

## 3. Codex-Style Responsive Banner Renderer

- [x] 3.1 Extend `crates/tui/src/render.rs` with `BANNER_LOGO_HEIGHT` (`8`), `BANNER_LOGO_MIN_WIDTH` (`62`), `banner_height(width)`, and `render_banner_frame(area, buf, version, shimmer_frame, theme)` rendering the compact side-by-side Braille emblem + `audioreconstructor  v<version>` + plain-language subtitle inside a rounded `Color::Reset` card when `area.width >= BANNER_LOGO_MIN_WIDTH && area.height >= BANNER_LOGO_HEIGHT`, while keeping `render_banner(area, buf, version, theme)` as a settled wrapper and preserving the 4-line compact dot banner fallback on narrow viewports
- [x] 3.2 Update and expand `crates/tui/tests/unit/render.rs` to verify wide 80-col settled Braille banner output, `Color::Reset` background invariant, active shimmer frame styling advancing across both the emblem and `audioreconstructor` title, `NO_COLOR` monochrome rendering, and graceful narrow-viewport fallback at widths such as `36`, `48`, and `60` without panicking

## 4. Inline One-Shot Intro Playback & Session Wiring

- [x] 4.1 Update `Tui::banner(&self, version: &str)` in `crates/tui/src/session.rs` to factor a backend-generic `play_banner_intro<B: Backend>` helper that plays the bounded (~500–650ms) one-shot shimmer sweep inside `InlineTerminalGuard` when `theme.motion_enabled` is true, clears the transient inline viewport, and commits the settled banner to scrollback via `insert_before`; skip animation with zero delay when `NO_COLOR`, `REDUCED_MOTION`, or `TERM=dumb` is active, and keep `PlainStdout`/`PlainCustom` single-line plain-text output unchanged
- [x] 4.2 Add headless deterministic tests in `crates/tui/tests/unit/session.rs` driving `play_banner_intro` against `TestBackend` with `Duration::ZERO` and verifying plain-text `Tui::plain` banner output stays unchanged (single line, no Braille art, no ANSI codes)

## 5. Documentation & Workspace Verification

- [x] 5.1 Update `crates/tui/README.md` to document the Braille logo banner derived from `public/dark-logo.svg`, one-shot intro shimmer sweep, and narrow/reduced-motion/non-TTY fallbacks
- [x] 5.2 Run `cargo test -p audioreconstructor-tui --locked`, `cargo clippy -p audioreconstructor-tui --all-targets --locked -- -D warnings`, and verify `crates/cli` + `crates/core` remain untouched (`git diff --stat crates/cli crates/core` is empty) and `cargo test --workspace --locked` passes with zero wiring regressions
