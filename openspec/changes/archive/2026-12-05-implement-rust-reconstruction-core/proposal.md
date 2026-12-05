## Why

The Rust workspace has a placeholder core crate, while the Python ONNX worker contains the full audio reconstruction pipeline. A tested Rust library gives the monorepo an independently verifiable reconstruction engine before any command or release switches to it.

## What Changes

- Implement audio reconstruction as a Rust library in the existing `crates/core` workspace member. It accepts local ONNX assets and an audio file, then writes a reconstructed FLAC.
- Match the current model's input/output contract, audio decoding and preprocessing, segment inference, FLAC output, and ID3 metadata behavior. Qualify parity against `packages/onnx/inference.py` using the same assets and inputs.
- Support a reusable ONNX session, typed operation failures, and optional per-track progress for future callers. Qualify CPU execution on the current four target architectures and test accelerator selection and CPU fallback.
- Deliver the work in small, verified commits. Keep CLI integration, worker replacement, and public releases for separate changes.

## Capabilities

### New Capabilities

- `rust-reconstruction-core` defines the library's local model inputs, reconstruction behavior, output and metadata guarantees, failure reporting, and parity checks.

### Modified Capabilities

None.

## Impact

- Implementation is scoped to `crates/core` and its tests and documentation. Dependency resolution can update the root `Cargo.lock`.
- The existing CLI migration stays independent. The Python ONNX worker remains the shipped runtime and parity reference. The model and config format, bindings, APIs, frontend, and release pipeline stay as they are.
