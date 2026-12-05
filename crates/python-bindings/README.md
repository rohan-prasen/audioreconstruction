# audioreconstructor

`audioreconstructor` is the native Rust command-line tool for Audioreconstruction's
ONNX audio super-resolution model, packaged for Python via Maturin and PyO3 (`abi3-py39`)
with zero third-party Python runtime dependencies.

The compiled extension runs audio decoding, resampling, ONNX inference, exact metadata
preservation, and the inline terminal UI in-process in Rust — no PyInstaller bundle,
no SciPy/NumPy runtime, and no per-file subprocess spawning.

## Install

```bash
pip install audioreconstructor
audioreconstructor setup
```

`setup` downloads `model.onnx`, `config.json`, and the platform ONNX Runtime shared
library from the GitHub Release matching the installed package version
(`audioreconstructor-v<version>`), verifies SHA-256 digests and byte sizes against
`manifest.json`, and caches them locally per version.

Supported platforms: 64-bit Linux (`x86_64`), 64-bit Windows (`x86_64`), and macOS
(Apple Silicon `arm64` and Intel `x86_64`). Python `>=3.10` is supported via a single
`abi3` wheel per platform.

## Use

Enhance a single file (writes `<stem>_reconstructed.flac` next to the input):

```bash
audioreconstructor enhance song.mp3
# -> ./song_reconstructed.flac
```

Use explicit `--input` and `--output` when you want a custom destination:

```bash
audioreconstructor enhance --input song.mp3 --output master/song.flac
```

Enhance an entire folder recursively:

```bash
audioreconstructor enhance --folder ./album
```

Reconstructed files are written into a mirrored `<folder>_enhanced` directory tree with
`_enhanced` appended to every nested subfolder and `_reconstructed.flac` appended to
every filename — e.g. `album/disc1/track.mp3` → `album_enhanced/disc1_enhanced/track_reconstructed.flac`.
The ONNX model is loaded once and reused across every file in the batch.

Select an execution provider explicitly when needed:

```bash
audioreconstructor enhance song.mp3 --provider cpu
```

`auto` is the default (`CoreML` → `CPU` on macOS, `DirectML` → `CPU` on Windows, `CPU`
on Linux). Both `audioreconstructor ...` and `python -m audioreconstructor ...` invoke
the same native Rust CLI.

## Verify installation

```bash
audioreconstructor doctor
```

`doctor` verifies the cached `manifest.json`, SHA-256 checksums for all cached assets,
and runs an in-process synthetic stereo ONNX reconstruction self-test. Exits `0` when
healthy and `1` otherwise.

## Cache locations

`setup` caches versioned assets under:

- Linux: `$XDG_CACHE_HOME/audioreconstructor/<version>` or `~/.cache/audioreconstructor/<version>`
- Windows: `%LOCALAPPDATA%\audioreconstructor\Cache\<version>`
- macOS: `~/Library/Caches/audioreconstructor/<version>`

Upgrading and re-running `setup` automatically prunes older cached version directories
once the new assets are verified. Override locations for offline/local workflows with
`--cache-dir`, `--model`, `--config`, `--ort` (or `AUDIORECONSTRUCTOR_*` env vars).

## Local development

Building from source requires Rust and `libsndfile` (`libsndfile1-dev` + `pkg-config`
on Debian/Ubuntu, or Homebrew `libsndfile` on macOS):

```bash
uv sync --locked
uv run audioreconstructor --version
uv run pytest crates/python-bindings/tests
```
