## Why

Both the in-process Rust reconstruction engine (`crates/core`) and the Codex-CLI-inspired inline terminal UI (`crates/tui`) are now implemented and verified, while `crates/cli` remains a `"Hello, world!"` stub. Building `crates/cli` as the Rust CLI entrypoint brings both crates together into a single native `audioreconstructor` executable with improved `enhance` ergonomics, versioned local asset caching, and default ONNX execution.

## What Changes

- Implement the `audioreconstructor` CLI binary in `crates/cli`, wiring directly into `audioreconstructor-core` (with its `onnx` feature enabled by default) and `audioreconstructor-tui` for all terminal rendering.
- Re-design the `enhance` command UX for low-friction single-file and folder workflows:
  - Make `--input` and `--output` optional: `audioreconstructor enhance test.mp3` writes `test_reconstructed.flac` next to the input file without requiring extra flags.
  - Passing a directory positionally (`audioreconstructor enhance test`) fails with a helpful message directing the user to `audioreconstructor enhance --folder test`.
  - Folder mode (`audioreconstructor enhance --folder test`) writes to a sibling `test_enhanced/` directory, appends `_enhanced` to every nested subfolder along the mirrored tree, and appends `_reconstructed.flac` to every output filename (e.g., `test/album/01.mp3` → `test_enhanced/album_enhanced/01_reconstructed.flac`), reusing one loaded ONNX model session across the entire batch.
  - Retain explicit `--input <FILE>` and `--output <PATH>` for custom input/output selection, plus `--provider <auto|cpu|coreml|directml>` (default `auto`).
- Preserve metadata faithfully via `crates/core` without modifying `crates/core` or `crates/tui`.
- Implement versioned local asset caching (`setup` and `doctor` commands, version `2.0.0`, SHA-256 manifest verification, retry/backoff downloads, atomic cache writes, old-version pruning, and local env/flag overrides for offline development and testing), keeping `packages/onnx/exported/{model.onnx,config.json}` in its current repository location.
- Update `.github/workflows/ci.yml` (`rust-checks` job) to install `libsndfile1-dev` and `pkg-config` so `cargo test --workspace --locked` builds and tests `crates/cli` with `onnx` enabled by default on CI.

## Capabilities

### New Capabilities

- `audioreconstructor-cli`: Defines the Rust CLI entrypoint commands (`setup`, `doctor`, `enhance`), redesigned single-file and folder naming/path ergonomics, versioned asset cache and integrity checks, in-process `crates/core` execution with `crates/tui` presentation, and test coverage expectations.

### Modified Capabilities

None.

## Impact

- Primary code changes live in `crates/cli` (and root `Cargo.lock` for CLI dependencies such as HTTPS/SHA-256/JSON).
- `.github/workflows/ci.yml` (`rust-checks`) installs `libsndfile1-dev` and `pkg-config` to support default `onnx` linking in `crates/cli`.
- `crates/core`, `crates/tui`, `crates/python-bindings`, `packages/cli`, `packages/onnx/exported/`, `DESIGN.md`, and release workflows remain untouched.
