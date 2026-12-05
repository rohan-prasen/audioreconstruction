# Audioreconstructor core

`audioreconstructor-core` is the workspace's Rust library for reconstructing
local audio into 16-bit FLAC with the existing ONNX export. Enable its `onnx`
Cargo feature to expose the reconstruction API. The default workspace build
can use the config reader and does not require the native runtime libraries.

## Native prerequisites

- Provision a local ONNX Runtime shared library with API 20 or newer. The
  reference and parity tests use ONNX Runtime 1.20.1. The first successful
  runtime load selects the ONNX Runtime image for the process.
- Make libsndfile 1.2.x available to both the linker and the runtime loader.
  On macOS and Linux, the bindings use `pkg-config` to locate libsndfile. On
  Windows they can use vcpkg. Enable the codecs your libsndfile build needs
  for the inputs you plan to support.
- Use the matching `model.onnx` and `config.json` from `packages/onnx/exported`
  or from the same published model asset set.

## Reconstruct a file

```rust
use audioreconstructor_core::{ProviderPreference, ReconstructionError, Runtime};
use std::path::Path;

fn reconstruct(
    runtime_library: &Path,
    model_path: &Path,
    config_path: &Path,
    source: &Path,
    destination: &Path,
) -> Result<(), ReconstructionError> {
    let runtime = Runtime::load(runtime_library)?;
    let mut model = runtime.load_model(model_path, config_path, ProviderPreference::Auto)?;
    let mut progress = |event: audioreconstructor_core::Progress| {
        eprintln!("{}/{}", event.completed_segments, event.total_segments);
    };
    let report = model.reconstruct_file(source, destination, Some(&mut progress))?;
    if let Some(fallback) = report.fallback {
        eprintln!("Fell back to CPU from {:?} ({})", fallback.attempted, fallback.reason);
    }
    if let Some(warning) = report.metadata_warning {
        eprintln!("{warning}");
    }
    Ok(())
}
```

Reuse the loaded model for successive calls to `reconstruct_file`. Pass
`None` for progress when callers only need the final result. The library
finishes and tags a temporary FLAC before replacing the destination. Create
the destination's parent directory first.

`Auto` prefers Core ML on macOS, DirectML on Windows, and CPU elsewhere.
`Cpu` always uses CPU. `CoreMl` and `DirectMl` request the corresponding
provider and allow CPU fallback. The report names the session's configured
provider and describes any session fallback. ONNX Runtime can still assign
individual operators to CPU within an accelerator session.

## Verify

Run these commands from the monorepo root. Prepare the Python workspace and
FFmpeg to generate fixtures. Set the ONNX library path for your OS and make
libsndfile available to the linker and loader before running Cargo.

```sh
cargo test --workspace --locked
export AUDIORECONSTRUCTOR_TEST_ORT=/absolute/path/to/libonnxruntime
export AUDIORECONSTRUCTOR_TEST_FIXTURES="$(mktemp -d)"
python crates/core/tests/reference.py "$AUDIORECONSTRUCTOR_TEST_FIXTURES"
cargo test -p audioreconstructor-core --features onnx --locked -- \
  --include-ignored --skip preferred_accelerator_executes_model_nodes
python crates/core/tests/reference.py "$AUDIORECONSTRUCTOR_TEST_FIXTURES" --compare
```

With an accelerator-enabled runtime and compatible host, also run the
separate provider trace test. It requires observed execution-provider events.

```sh
cargo test -p audioreconstructor-core --features onnx --locked \
  preferred_accelerator_executes_model_nodes -- --ignored --nocapture
```

### Windows x86-64

Run the CPU tests on a Windows host with the native x64 Rust toolchain,
the Python reference environment, FFmpeg, and the ONNX Runtime 1.20.1
DLL. The fixture set needs a libsndfile build with MP3, Vorbis, and Opus
decoding. With a vcpkg installation and environment variable `VCPKG_ROOT`
set, the PowerShell equivalent is:

```powershell
& "$env:VCPKG_ROOT\vcpkg.exe" install libsndfile:x64-windows
$env:VCPKGRS_DYNAMIC = "1"
$env:PATH = "$env:VCPKG_ROOT\installed\x64-windows\bin;$env:PATH"
$env:AUDIORECONSTRUCTOR_TEST_ORT = "C:\path\to\onnxruntime.dll"
$env:AUDIORECONSTRUCTOR_TEST_FIXTURES = Join-Path $env:TEMP ("audioreconstructor-" + [guid]::NewGuid())
python crates/core/tests/reference.py "$env:AUDIORECONSTRUCTOR_TEST_FIXTURES"
cargo test -p audioreconstructor-core --features onnx --locked -- --include-ignored --skip preferred_accelerator_executes_model_nodes
python crates/core/tests/reference.py "$env:AUDIORECONSTRUCTOR_TEST_FIXTURES" --compare
```

The file conversion test exercises replacement of an existing destination
and verifies the source survives an alias or publication error. To qualify
DirectML on compatible hardware, set `AUDIORECONSTRUCTOR_TEST_ORT` to a
DirectML-enabled ONNX Runtime DLL (with its companion libraries present)
and run the provider trace command above. The trace must contain
`DmlExecutionProvider` node events.

Unit tests and fixture scripts live under [tests](tests/). See the
[reference and acceptance budgets](tests/reference.md) for recorded platform
coverage and limits.
