## 1. Crate boundary, theme tokens, and view-model types

- [ ] 1.1 Remove the unused `audioreconstructor-core` dependency from `crates/tui/Cargo.toml` (adding `unicode-width` if needed from existing locked versions) and replace the placeholder `add` function with the module layout (`theme`, `shimmer`, `model`, `render`, `plain`, `session`). Verify `cargo test --workspace --locked` compiles cleanly with no `audioreconstructor-tui` unused-dependency warnings.
- [ ] 1.2 Implement `Theme`, `ColorMode` (`Auto`, `Enabled`, `Disabled`), `MotionMode` (`Auto`, `Enabled`, `Reduced`), and `NO_COLOR` / TTY detection in `crates/tui/src/theme.rs` using terminal-native neutrals (`Color::Reset`), green success, amber/yellow warnings, and red errors with no hard-coded background fills. Verify unit tests cover color-enabled, `NO_COLOR`, and reduced-motion token resolution.
- [ ] 1.3 Define the self-contained public view-model types (`ProviderLabel`, `FallbackNotice`, `ByteProgress`, `FileProgress`, `FileSummary`, `BatchFailure`, `CheckKind`, `CheckRow`, `HealthStatus`, `RenderConfig`) in `crates/tui/src/model.rs`. Verify progress percentages clamp safely to `0..=100` and all public types derive `Debug`/`Clone` cleanly via unit tests.

## 2. Shimmer engine, rotating audiophile copy, and layout truncation

- [ ] 2.1 Implement the spinner frames, rotating audiophile status phrases, and horizontal shimmer sweep `Span` builder in `crates/tui/src/shimmer.rs`. Verify unit tests confirm the highlight band sweeps smoothly across frames in motion-enabled mode, respects caller status overrides, and emits static un-animated spans under reduced motion or `NO_COLOR`.
- [ ] 2.2 Implement Unicode-width-aware truncation and formatting helpers (elapsed duration, byte sizes, segment ratios, track labels) in `crates/tui/src/render.rs`. Verify unit tests cover ASCII, accented Unicode (`"Über test — extended mix.mp3"`), CJK wide characters, and extreme narrow widths (20 and 36 columns) without panicking.

## 3. Pure Ratatui view renderers (headless `TestBackend` verified)

- [ ] 3.1 Implement the compact rounded header banner (`audioreconstructor`, caller-supplied version e.g. `v2.0.0`, plain-language subtitle) and standalone `note` and `error` panels in `crates/tui/src/render.rs`. Verify `TestBackend` snapshot tests confirm exact text, green/red/neutral styling, and `NO_COLOR` fallback.
- [ ] 3.2 Implement `setup` / `doctor` checklist rendering (pending, active/downloading with byte progress bar, cached, pass, skip, warn, fail rows, plus `healthy`/`unhealthy` footer) in `crates/tui/src/render.rs`. Verify `TestBackend` tests check every `CheckKind` state and final health styling.
- [ ] 3.3 Implement single-file and multi-file folder `enhance` live viewport rendering (shimmer status line, bounded progress bar, percentage, optional segment count, provider badge, amber fallback subline, batch progress footer) and scrollback commit blocks (completed file row, failed file row, single-file saved result with metadata warning, and batch summary panel) in `crates/tui/src/render.rs`. Verify `TestBackend` tests check single-file, batch, fallback, metadata warning, failure summary, and narrow widths (36, 60, 80, 120 cols).

## 4. Non-TTY plain-text fallback and inline live session driver

- [ ] 4.1 Implement the line-oriented plain-text renderer in `crates/tui/src/plain.rs` for non-TTY/piped writers covering banner, note, error, checklist rows + health status, and single/batch enhance outcomes (warnings, fallbacks, saved paths, failures, summaries) with zero ANSI escape sequences and no intermediate progress redraw spam. Verify unit tests writing into an in-memory `Vec<u8>` buffer assert absence of `\x1b` escapes and presence of all outcomes.
- [ ] 4.2 Implement the `Tui` entrypoint and live session handles (`LiveEnhance`, `LiveChecklist`) in `crates/tui/src/session.rs` and `crates/tui/src/lib.rs`, using `Viewport::Inline` + `Terminal::insert_before`, a single background `recv_timeout` render ticker thread on interactive TTYs (no raw mode, no alternate screen), and an RAII `Drop` guard that stops the ticker, clears the live viewport, commits final output, and restores cursor visibility. Verify lifecycle unit tests cover explicit finish, early drop cleanup, non-TTY synchronous execution, and channel disconnect safety.

## 5. Crate documentation, verification, and boundary check

- [ ] 5.1 Write `crates/tui/README.md` documenting the library API, Codex-CLI visual conventions, `NO_COLOR`/non-TTY behavior, and concise usage examples for `crates/cli` (`banner("2.0.0")`, `setup`/`doctor` checklist, single/batch `enhance`, and `error`). Verify doc-tests (`cargo test -p audioreconstructor-tui --doc --locked`) compile cleanly.
- [ ] 5.2 Run `cargo fmt --check`, `cargo clippy -p audioreconstructor-tui --all-targets --locked -- -D warnings`, `cargo test --workspace --locked`, and `openspec validate implement-rust-tui-library --strict`. Review `git diff --stat` to confirm changes remain strictly within `crates/tui` (and `Cargo.lock` if updated), with `crates/cli`, `crates/core`, `packages/cli`, `DESIGN.md`, and CI workflows untouched.
