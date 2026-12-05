## Context

`crates/core` (`audioreconstructor-core`) provides validated model loading, in-process ONNX reconstruction, provider selection/fallback, atomic FLAC output, and ID3-to-Vorbis metadata preservation behind its `onnx` feature. `crates/tui` (`audioreconstructor-tui`) provides the Codex-CLI-inspired inline TUI (`Tui`, `LiveChecklist`, `LiveEnhance`, banner, error panel, plain-text fallback). `crates/cli` (`audioreconstructor`) is currently a 3-line `"Hello, world!"` stub. See [proposal.md](proposal.md) for motivation and user-specified requirements.

The checked-in model assets remain at `packages/onnx/exported/{model.onnx,config.json}` so existing `crates/core` tests, Git LFS tracking, and release workflows stay intact. End-user installations rely on versioned local caching (`2.0.0`).

## Goals / Non-Goals

**Goals:**
- Wire `crates/cli` directly to `audioreconstructor-core` (with `features = ["onnx"]` enabled by default) and `audioreconstructor-tui` as a thin, clean, heavily tested entrypoint.
- Deliver the re-thought `enhance` ergonomics (optional `--input`/`--output`, positional file next-to-input `<stem>_reconstructed.flac`, positional folder helpful error, `--folder` sibling `<dir>_enhanced` + `_enhanced` on every nested subfolder + `_reconstructed.flac` filenames, single-session reuse across batch files).
- Deliver versioned local asset caching (`setup` / `doctor`) with SHA-256 verification, live TUI download progress bars, retry/backoff, atomic writes, safe pruning, and local overrides for offline development and real-model testing.
- Keep `crates/core` and `crates/tui` completely untouched.

**Non-Goals:**
- Moving `packages/onnx/exported/{model.onnx,config.json}` to a root `model/` folder (deferred to a separate repo-structure change if ever desired).
- Editing `crates/core`, `crates/tui`, `packages/cli`, `crates/python-bindings`, `DESIGN.md`, or PyPI/GitHub Release publishing workflows (`build-matrix-deploy.yml`, `publish-pypi.yml`).
- Spawning the legacy Python PyInstaller worker subprocess.

## Decisions

### 1. Default ONNX in `crates/cli` + `libsndfile1-dev` in `ci.yml`

In `crates/cli/Cargo.toml`, depend on:
- `audioreconstructor-core = { version = "1.0.0", path = "../core", features = ["onnx"] }`
- `audioreconstructor-tui = { version = "1.0.0", path = "../tui" }`
- `clap = { version = "4.6.10", features = ["derive"] }`
- Already-locked crates from `Cargo.lock`: `serde`, `serde_json`, `sha2`, `hex`, `tempfile`
- One lightweight pure-Rust blocking HTTP client: `ureq` (with rustls + bundled webpki roots — zero system OpenSSL dependency, simple `Read` stream for chunked SHA-256 hashing and live `ByteProgress` updates in `crates/tui`).

Update `.github/workflows/ci.yml` (`rust-checks` job on `ubuntu-24.04`) to install `libsndfile1-dev` and `pkg-config` before `cargo test --workspace --locked`.

*Alternative considered:* Gating `crates/cli`'s engine behind an optional `onnx` feature. Rejected per user choice so `cargo run -p audioreconstructor` and `cargo test --workspace` exercise the real ONNX-enabled CLI crate by default.

### 2. Clean `Engine` trait boundary for heavy testing

Define a small internal trait inside `crates/cli/src/engine.rs`:
- `Engine::load(assets: &ResolvedAssets, provider: ProviderPreference) -> Result<Box<dyn LoadedModel>, CliError>`
- `LoadedModel::reconstruct_file(&mut self, input: &Path, output: &Path, on_progress: &mut dyn FnMut(Progress)) -> Result<FileOutcome, CliError>`
- `LoadedModel::self_test(&mut self) -> Result<SelfTestOutcome, CliError>`

Production uses `CoreEngine` (a thin ~80-line adapter directly wrapping `audioreconstructor_core::{Runtime, ReconstructionModel, ProviderPreference, Progress, ReconstructionReport}`).

Unit and command-flow tests inject a deterministic `MockEngine` (simulating multi-segment progress, `CoreMl`/`DirectMl` → `Cpu` fallback, metadata warnings, and per-file errors) alongside `Tui::plain(...)`, verifying every CLI command, exit code, and rendered transcript quickly without needing ONNX Runtime DLLs.

In addition, real-model integration tests in `crates/cli/tests/integration.rs` execute `CoreEngine` against `packages/onnx/exported/{model.onnx,config.json}` and `AUDIORECONSTRUCTOR_TEST_ORT` to prove true end-to-end single-file, nested-folder `_enhanced`/`_reconstructed.flac`, metadata preservation, and `doctor` self-test execution!

### 3. Re-thought `enhance` argument resolution & path mapping

CLI definition in `crates/cli/src/args.rs`:
```text
audioreconstructor [--version | -V] [--help | -h]
  setup [--cache-dir <DIR>]
  doctor [--cache-dir <DIR>] [--model <FILE>] [--config <FILE>] [--ort <FILE>]
  enhance [PATH] [--input <FILE>] [--folder <DIR>] [--output <PATH>]
          [--provider <auto|cpu|coreml|directml>]
          [--cache-dir <DIR>] [--model <FILE>] [--config <FILE>] [--ort <FILE>]
```

Target resolution rules (`resolve_enhance_target`):
1. Reject if more than one of `PATH`, `--input`, or `--folder` is supplied, or if none is supplied.
2. If positional `PATH` is given:
   - If `!path.exists()` → `CliError`: input path does not exist.
   - If `path.is_dir()` → `CliError`: `"'<path>' is a folder. Use 'audioreconstructor enhance --folder <path>' to enhance all audio files in a folder."`
   - Otherwise → Single-file mode with `input = path`, `output = output_opt.unwrap_or_else(|| default_single_output(&path))`.
3. If `--input <FILE>` is given:
   - Validate exists and is a file (if directory, give the same helpful `--folder` hint).
   - Single-file mode with `output = output_opt.unwrap_or_else(|| default_single_output(&file))`.
4. If `--folder <DIR>` is given:
   - Validate exists and is a directory.
   - Folder mode with `output_root = output_opt.unwrap_or_else(|| default_folder_output(&dir))`.

Output path rules (`crates/cli/src/paths.rs`):
- `default_single_output(input: &Path) -> PathBuf`:
  - Takes `input.file_stem()`, appends `_reconstructed.flac`, and places it in `input.parent()` (next to the input file!).
  - Example: `original.mp3` → `original_reconstructed.flac`; `music/track.wav` → `music/track_reconstructed.flac`.
- `default_folder_output(folder: &Path) -> PathBuf`:
  - Strips trailing separators (normalizing `./test/` → `./test`), appends `_enhanced` to the folder's final component, placed in `folder.parent()` (sibling directory!).
  - Example: `test` → `test_enhanced`; `/music/library` → `/music/library_enhanced`.
- `folder_output_path(src: &Path, input_root: &Path, output_root: &Path) -> PathBuf`:
  - Computes `rel = src.strip_prefix(input_root)`.
  - For every directory component `dir` in `rel.parent()`, appends `_enhanced` to `dir` (so `album/disc1` → `album_enhanced/disc1_enhanced`).
  - Appends `<stem>_reconstructed.flac` as the final filename.
  - Example: `test/album/disc1/01.mp3` → `test_enhanced/album_enhanced/disc1_enhanced/01_reconstructed.flac`.
- Recursive discovery (`discover_audio_files`):
  - Walks `input_root` recursively in deterministic sorted order.
  - Skips any path component starting with `.` (hidden files/dirs) or ending with `_enhanced` (prevents reprocessing if an `_enhanced` folder sits inside the tree).
  - Case-insensitive extension filter matching `packages/cli/batch.py`: `.mp3`, `.wav`, `.flac`, `.m4a`, `.ogg`, `.aac`, `.opus`.

### 4. Versioned asset cache & ONNX Runtime provisioning

Asset resolution order (`crates/cli/src/cache.rs`):
1. Explicit CLI flag (`--model`, `--config`, `--ort`)
2. Environment variable (`AUDIORECONSTRUCTOR_MODEL`, `AUDIORECONSTRUCTOR_CONFIG`, `AUDIORECONSTRUCTOR_ORT`)
3. Versioned cache directory (`<cache_root>/<CLI_VERSION>/`, where `CLI_VERSION = "2.0.0"`):
   - Linux: `$XDG_CACHE_HOME/audioreconstructor/2.0.0` or `~/.cache/audioreconstructor/2.0.0`
   - macOS: `~/Library/Caches/audioreconstructor/2.0.0`
   - Windows: `%LOCALAPPDATA%\audioreconstructor\Cache\2.0.0`
   - Overridable via `--cache-dir` or `AUDIORECONSTRUCTOR_CACHE_DIR`.

Platform ONNX Runtime asset names in `manifest.json` (schema v1, tag `audioreconstructor-v2.0.0`):
- macOS arm64 / x86-64: `libonnxruntime-macos-universal2.dylib` (stored locally as `libonnxruntime.dylib`)
- Linux x86-64: `libonnxruntime-linux-amd64.so` (stored locally as `libonnxruntime.so`)
- Windows x86-64: `onnxruntime-windows-amd64.dll` (stored locally as `onnxruntime.dll`)
- Shared across all targets: `model.onnx` and `config.json`.

`setup` reads or downloads `manifest.json`, checks each required asset's byte size and SHA-256, skips valid cached files (`CheckKind::Cached`), streams missing/corrupt files to `.part` temporary files in the cache directory while updating `LiveChecklist` (`CheckKind::Active { progress: Some(ByteProgress) }`), retries up to 3 times with linear 1s/2s backoff on transient 5xx/network errors (failing immediately on 4xx), verifies size + SHA-256 before atomic rename (`persist`), and prunes older version-shaped sibling directories (`^\d+\.\d+...`) without following symlinks. Download base URL defaults to `https://github.com/rohan-prasen/audioreconstruction/releases/download` and is overridable via `AUDIORECONSTRUCTOR_RELEASE_BASE_URL` for local mock-HTTP testing!

### 5. Module structure inside `crates/cli/src/`

```text
crates/cli/
├── Cargo.toml
├── README.md
├── src/
│   ├── main.rs      # Minimal entrypoint: parse args, run command, exit code
│   ├── lib.rs       # Testable run_cli(...) facade & CliError
│   ├── args.rs      # Clap definitions + enhance target/conflict validation
│   ├── paths.rs     # Next-to-input naming, _enhanced subfolder tree mapping, recursive discovery
│   ├── cache.rs     # Target detection, OS cache root, manifest v1, SHA-256, ureq download/retry, pruning
│   ├── engine.rs    # Engine/LoadedModel traits + CoreEngine adapter over audioreconstructor-core
│   └── commands.rs  # setup, doctor, enhance orchestration wired to audioreconstructor-tui
└── tests/
    ├── cli_flows.rs # End-to-end command tests with MockEngine, mock HTTP server, and plain TUI
    └── onnx_e2e.rs  # Real-model in-process ONNX integration tests (ignored unless AUDIORECONSTRUCTOR_TEST_ORT is set)
```

## Risks / Trade-offs

- **Default `onnx` feature requires `libsndfile` during `cargo test --workspace`** → Add `libsndfile1-dev` + `pkg-config` to `ci.yml` (`rust-checks`), and document local setup cleanly in `crates/cli/README.md`.
- **Two files in the same folder with different extensions sharing a stem (e.g., `track.mp3` and `track.wav`) map to the same `track_reconstructed.flac`** → Process in deterministic sorted order (matching `packages/cli`) and document the overwrite behavior; test explicitly in unit tests.
- **Directory name trailing slashes or `.` / `..` on `--folder`** → Canonicalize/normalize the folder path before computing `<folder>_enhanced` so `enhance --folder ./test/` cleanly produces `test_enhanced` (not `._enhanced` or broken paths).
- **DirectML companion DLL on Windows** → When loading an ONNX Runtime DLL from cache or `--ort`, `crates/core` already handles `Auto` GPU-to-CPU fallback cleanly if a GPU adapter is absent, and `doctor` surfaces the effective provider or fallback clearly through `LiveChecklist`.
