# audioreconstructor-cli Specification

## Purpose

Provides the native Rust `audioreconstructor` command-line entrypoint in `crates/cli`, connecting in-process ONNX audio reconstruction (`crates/core`) with the Codex-CLI-inspired inline terminal UI (`crates/tui`), streamlined single-file and folder ergonomics, and versioned local asset caching.

## Requirements

### Requirement: Expose the versioned CLI entrypoint and delegate all UI to crates/tui

The CLI SHALL provide the `audioreconstructor` executable with global `-h`/`--help` and `-V`/`--version` flags reporting version `2.0.0`, and three subcommands: `setup`, `doctor`, and `enhance`. It SHALL render all banners, status checklists, progress bars, fallback notices, metadata warnings, summaries, and error panels exclusively through `audioreconstructor-tui` rather than implementing ad-hoc terminal formatting.

#### Scenario: Print version and top-level help

- **WHEN** a user runs `audioreconstructor --version` or `audioreconstructor --help`
- **THEN** `--version` prints `audioreconstructor 2.0.0` with exit code `0`
- **AND** `--help` lists `setup`, `doctor`, and `enhance` with concise descriptions

#### Scenario: Render failures cleanly without panicking

- **WHEN** a command fails due to invalid arguments, missing assets, or a reconstruction error
- **THEN** the CLI renders the error through `audioreconstructor-tui` and exits with a non-zero exit code without a Rust panic backtrace

### Requirement: Support zero-friction single-file enhance with optional flags

In `enhance`, both `--input` and `--output` SHALL be optional. When a user passes a single audio file positionally (`audioreconstructor enhance <FILE>`) or via `--input <FILE>` without `--output`, the CLI SHALL write `<stem>_reconstructed.flac` in the same directory as the input file. When `--output <PATH>` is provided for a single file, the CLI SHALL write to that custom path. When a user passes a directory positionally (`audioreconstructor enhance <DIR>`), the CLI SHALL exit non-zero with a clear helper message instructing them to use `--folder <DIR>`. The CLI SHALL reject missing targets or conflicting combinations of positional `<PATH>`, `--input`, and `--folder`.

#### Scenario: Positional file writes reconstructed FLAC next to input

- **WHEN** a user runs `audioreconstructor enhance music/original.mp3`
- **THEN** the CLI reconstructs the audio and writes `music/original_reconstructed.flac` without requiring `--input` or `--output`

#### Scenario: Positional directory produces a helpful --folder guidance error

- **WHEN** a user runs `audioreconstructor enhance album` where `album` is an existing directory
- **THEN** the CLI exits non-zero and prints a helper message advising `audioreconstructor enhance --folder album`

#### Scenario: Explicit --input and --output customize source and destination

- **WHEN** a user runs `audioreconstructor enhance --input original.mp3 --output custom/master.flac`
- **THEN** the CLI writes the reconstructed FLAC to `custom/master.flac`

#### Scenario: Reject conflicting target flags

- **WHEN** a user passes both a positional path and `--input`, or both `--input` and `--folder`, or omits all targets
- **THEN** the CLI rejects the invocation with a clear usage error and non-zero exit code

### Requirement: Process folders recursively into _enhanced trees with _reconstructed FLAC filenames

When invoked with `audioreconstructor enhance --folder <DIR>`, the CLI SHALL recursively discover supported audio files (`.mp3`, `.wav`, `.flac`, `.m4a`, `.ogg`, `.aac`, `.opus`, matched case-insensitively) in deterministic sorted order, skipping hidden files and directories (leading `.`) and skipping any directory whose name ends with `_enhanced`. By default it SHALL write outputs into a sibling directory `<DIR>_enhanced`, appending `_enhanced` to every nested subfolder name along the mirrored relative path and naming each output file `<stem>_reconstructed.flac`. When `--output <OUT_DIR>` is supplied with `--folder`, it SHALL use `<OUT_DIR>` as the output root while still appending `_enhanced` to nested subfolders and `_reconstructed.flac` to filenames.

#### Scenario: Nested folder tree receives _enhanced folders and _reconstructed filenames

- **WHEN** a user runs `audioreconstructor enhance --folder test` containing `test/intro.mp3` and `test/album/disc1/track.mp3`
- **THEN** the CLI writes `test_enhanced/intro_reconstructed.flac` and `test_enhanced/album_enhanced/disc1_enhanced/track_reconstructed.flac`
- **AND** ignores hidden entries and any existing `*_enhanced` directories

#### Scenario: Folder batch continues after an individual file error

- **WHEN** a folder contains one valid audio file and one unreadable file
- **THEN** the CLI reconstructs the valid file, records the failed file in the TUI summary, and exits with code `1`

### Requirement: Run in-process reconstruction via crates/core with default ONNX enabled

The CLI crate SHALL enable `audioreconstructor-core`'s `onnx` feature by default and perform reconstruction in-process without spawning a Python worker subprocess. It SHALL map `--provider` (`auto`, `cpu`, `coreml`, `directml`; default `auto`) to `ProviderPreference`, load a single `Runtime` and `ReconstructionModel` per `enhance` run, and reuse that loaded model across every file in a folder batch. It SHALL forward live segment progress, active provider, provider fallback notices, and metadata warnings to `audioreconstructor-tui`, relying on `crates/core` for metadata preservation without altering source tags.

#### Scenario: Folder batch reuses a single loaded model session and preserves metadata

- **WHEN** `audioreconstructor enhance --folder <DIR>` processes multiple tagged MP3 files
- **THEN** the CLI opens the ONNX model once, reuses the session for all files, forwards segment progress and diagnostics to the TUI, and produces reconstructed FLACs with preserved metadata

#### Scenario: Provider fallback and metadata warnings surface through the TUI

- **WHEN** `crates/core` falls back from an accelerator to CPU or reports a metadata warning during enhancement
- **THEN** the CLI reports the fallback notice and metadata warning to the active `LiveEnhance` session without failing the track

### Requirement: Cache versioned model and runtime assets with integrity verification

The CLI SHALL store downloaded model and runtime assets under an OS-standard user cache directory keyed by CLI version (`2.0.0`) so unchanged assets are reused across runs without re-downloading. `setup` SHALL fetch and validate `manifest.json` (schema version 1, matching version and release tag `audioreconstructor-v<version>`), skip already-valid cached files (`model.onnx`, `config.json`, and the platform ONNX Runtime shared library), download missing or invalid assets via temporary staging files with live download byte progress in `LiveChecklist`, retry transient network/5xx failures with backoff while failing fast on 4xx responses, verify byte size and SHA-256 before atomic replacement, and prune older versioned cache directories without following symlinks. The CLI SHALL also accept explicit local path overrides via flags or environment variables for offline development and testing.

#### Scenario: Setup reuses valid cached assets without re-downloading

- **WHEN** a user runs `audioreconstructor setup` after valid versioned assets are already cached
- **THEN** `setup` verifies their SHA-256 digests, reports them as cached in the checklist, and performs no redundant asset downloads

#### Scenario: Corrupt download fails verification and preserves existing cache

- **WHEN** a downloaded asset does not match the manifest byte size or SHA-256 digest
- **THEN** `setup` deletes the staged temporary file, reports the verification failure, leaves any previously valid cached file untouched, and exits non-zero

### Requirement: Verify installation health with an in-process doctor self-test

`audioreconstructor doctor` SHALL check the current platform target, cached manifest validity, byte size and SHA-256 integrity of cached assets (or explicitly overridden local assets), and execute an in-process `crates/core` self-test reconstructing a synthetic stereo waveform. It SHALL report each step through `LiveChecklist` with a final `HealthStatus::Healthy` (exit code `0`) or `HealthStatus::Unhealthy` (exit code `1`), skipping the self-test when prerequisite assets are missing or invalid.

#### Scenario: Healthy installation passes all checks and in-process self-test

- **WHEN** all required assets pass integrity checks and in-process synthetic reconstruction succeeds
- **THEN** `doctor` reports every check as passed, displays `Status  healthy`, and exits with code `0`

#### Scenario: Missing or corrupt asset marks installation unhealthy

- **WHEN** `manifest.json` or a required cached asset is missing or fails SHA-256 verification
- **THEN** `doctor` marks the failing check in red, skips the runtime self-test, displays `Status  unhealthy`, and exits with code `1`

### Requirement: Verify CLI behavior thoroughly across unit, integration, and CI tests

The CLI SHALL include comprehensive automated tests covering argument parsing and flag conflict errors, single-file and nested `_enhanced`/`_reconstructed.flac` path mapping, recursive discovery filtering, manifest/cache/download/retry/pruning behavior against a local mock HTTP server, TUI integration via a deterministic mock engine, and real-model in-process ONNX integration tests exercising `enhance` and `doctor` end-to-end. Repository CI (`rust-checks`) SHALL provision `libsndfile` so default `cargo test --workspace --locked` compiles and tests `crates/cli` with ONNX enabled.

#### Scenario: Default workspace tests pass with ONNX enabled in crates/cli

- **WHEN** `cargo test --workspace --locked` runs in an environment with `libsndfile` installed (including CI)
- **THEN** all `crates/cli` unit and mock-engine tests pass alongside `crates/core` and `crates/tui`

#### Scenario: Real-model CLI integration test verifies end-to-end reconstruction

- **WHEN** the real-model CLI integration suite runs with the checked-in `packages/onnx/exported/{model.onnx,config.json}` and a local ONNX Runtime shared library
- **THEN** positional single-file `enhance`, `--input`/`--output`, nested `--folder` `_enhanced`/`_reconstructed.flac` conversion with metadata checks, and `doctor` self-test all succeed
