# Audioreconstructor CLI

`audioreconstructor` is the native Rust CLI entrypoint connecting in-process
ONNX reconstruction (`crates/core`, with `onnx` enabled by default) and the
Codex-CLI-inspired inline terminal UI (`crates/tui`).

## Commands

```sh
# Print version or help
audioreconstructor --version
audioreconstructor --help
audioreconstructor enhance --help

# Download and cache versioned model + ONNX Runtime assets (v2.0.1)
audioreconstructor setup

# Verify cached assets and run an in-process reconstruction self-test
audioreconstructor doctor

# Zero-friction single file -> writes <dir>/original_reconstructed.flac
audioreconstructor enhance original.mp3

# Explicit input and custom output path
audioreconstructor enhance --input original.mp3 --output master.flac

# Recursive folder -> writes sibling <folder>_enhanced/ with _enhanced on every
# nested subfolder and _reconstructed.flac on every file
audioreconstructor enhance --folder test
audioreconstructor enhance --folder test --output custom_out
```

Passing a directory positionally (`audioreconstructor enhance test`) exits with
a helper error directing you to `audioreconstructor enhance --folder test`.

## Versioned cache & local overrides

Assets are cached per version (`2.0.1`) and verified via SHA-256 against
`manifest.json` so unchanged models are never re-downloaded:

- **Linux:** `$XDG_CACHE_HOME/audioreconstructor/2.0.1` (or `~/.cache/audioreconstructor/2.0.1`)
- **macOS:** `~/Library/Caches/audioreconstructor/2.0.1`
- **Windows:** `%LOCALAPPDATA%\audioreconstructor\Cache\2.0.1`

For offline development or testing against the checked-in model in
`packages/onnx/exported/`, override paths with CLI flags or environment
variables:

| Override | Flag | Environment variable |
| --- | --- | --- |
| Cache root | `--cache-dir <DIR>` | `AUDIORECONSTRUCTOR_CACHE_DIR` |
| ONNX model | `--model <FILE>` | `AUDIORECONSTRUCTOR_MODEL` |
| Model config | `--config <FILE>` | `AUDIORECONSTRUCTOR_CONFIG` |
| ONNX Runtime library | `--ort <FILE>` | `AUDIORECONSTRUCTOR_ORT` |
| Release download base URL | — | `AUDIORECONSTRUCTOR_RELEASE_BASE_URL` |

## Build & test prerequisites

`crates/cli` enables `audioreconstructor-core/onnx` by default, so `libsndfile`
must be available to the linker (`libsndfile1-dev` + `pkg-config` on Debian/Ubuntu,
Homebrew or `_soundfile_data` on macOS, or `vcpkg install libsndfile:x64-windows`
on Windows).

```sh
# Unit & mock-engine CLI integration tests
cargo test -p audioreconstructor --locked

# Real-model in-process ONNX end-to-end tests
AUDIORECONSTRUCTOR_TEST_ORT=/absolute/path/to/libonnxruntime \
  cargo test -p audioreconstructor --test onnx_e2e --locked -- --ignored --nocapture

# Full workspace checks
cargo fmt --check
cargo clippy -p audioreconstructor --all-targets --locked -- -D warnings
cargo test --workspace --locked
```
