## Why

The Rust `audioreconstructor` CLI currently opens with a plain text header (`● audioreconstructor v2.0.0`) inside `crates/tui`, missing the project's recognizable brand identity from `public/dark-logo.svg`. Upgrading the header banner to render the actual Audioreconstructor emblem in a Codex-CLI-style rounded card with a crisp startup shimmer wave gives the CLI an immediately distinctive, high-craft terminal identity without adding binary bloat or changing any CLI/core wiring.

## What Changes

- Bake a static, zero-dependency 26×6 Unicode Braille representation of the Audioreconstructor emblem from `public/dark-logo.svg` (fragmented lossy squares flowing into three interwoven soundwaves) into `crates/tui` (`crates/tui/src/logo.rs`) rather than bundling or parsing the 1.27 MB Canva SVG at runtime.
- Upgrade the interactive header banner in `crates/tui` to a compact side-by-side Codex-CLI-style rounded card (~8 lines tall) pairing the Braille logo on the left with `audioreconstructor v<version>` and the plain-language subtitle on the right, while preserving `Color::Reset` terminal-native backgrounds so it stays legible on both light and dark themes.
- Add a unified left-to-right one-shot intro shimmer sweep (~500–650ms) across both the logo mark and the `audioreconstructor` title inside `Viewport::Inline` when interactive motion is enabled, clearing the transient animation and committing the settled banner into scrollback cleanly.
- Preserve instant, zero-delay static rendering when `NO_COLOR` or `REDUCED_MOTION` is set, graceful degradation to the compact dot header (`● audioreconstructor v<version>`) on narrow terminals (`< 62` columns), and clean single-line plain-text output on non-TTY/piped streams.
- Keep `Tui::banner(&self, version: &str) -> io::Result<()>` and all existing `crates/tui` public APIs backward-compatible so `crates/cli` and `crates/core` require zero code changes.

## Capabilities

### New Capabilities

<!-- None: this change extends the existing audioreconstructor-tui capability. -->

### Modified Capabilities

- `audioreconstructor-tui`: Updates the versioned header banner requirement to render the compact side-by-side Braille emblem derived from `public/dark-logo.svg`, animate a unified one-shot intro shimmer sweep across the logo and title on motion-capable TTYs, degrade cleanly to a compact dot header on narrow viewports, and remain instant and static under `NO_COLOR`, `REDUCED_MOTION`, or non-TTY output.

## Impact

- **Affected crate:** `crates/tui` (`src/logo.rs`, `src/shimmer.rs`, `src/render.rs`, `src/session.rs`, `src/lib.rs`, `README.md`, and unit tests under `crates/tui/tests/unit/`).
- **Unchanged crates & wiring:** `crates/cli` and `crates/core` require zero edits; `Tui::banner(&self, version: &str)` keeps its exact signature and behavior on plain/non-TTY targets, preserving all existing CLI tests (`tests/cli_flows.rs`, `tests/onnx_e2e.rs`).
- **Dependencies & binary size:** Zero new crate dependencies; pre-baked static logo rows add <2 KB to the compiled binary instead of embedding the 1.27 MB SVG asset.
