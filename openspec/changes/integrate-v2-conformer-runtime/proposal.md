## Why

`audio-reconstruction-gan@v2-champion` (`Stage 2.6 soup70-e2-b1`, MLflow Version 2) replaces the legacy v1 1D waveform U-Net with a Band-Split Complex-STFT Dual-Path Conformer (`11.61M` params, `44.99 MB` ONNX opset 18) that passes MoisesDB 128k (`+0.1234 dB`, 48/48) and 320k (`+0.0050 dB`, 36/48, `50.6%` HF19.5 closure), passes MoisesDB 256k V2 qualification (`5/5` gates), passes Wikimedia OOD 128k (`6/6`, zero overshoot across all 24 OOD pairs), and cuts quiet-passage and mono side-channel regressions by 6×–10×. However, all three shipping ONNX runtimes (`packages/onnx/`, `packages/gcp/`, and `crates/core/`) currently hardcode the legacy v1 waveform tensor contract (`audio`/`audio_out`, `[B, 2, 131072]`) and cannot load or run `v2-conformer` exports (`spec`/`spec_out`, `[B, 4, 1025, 256]`).

## What Changes

- **Versioned ONNX export & torch-free reference runtime (`packages/onnx/`):** Extend `export.py` and `inference.py` to export and run `version: "v2-conformer"` checkpoints (`spec`/`spec_out`, float32 `[B, 4, 1025, 256]`) using track-level peak normalization, unitary Mid/Side complex STFT (`n_fft=2048`, `hop_length=512`, periodic Hann window), and 50% periodic Hann spectrogram overlap-add (COLA), while retaining automatic dispatch for legacy v1 waveform exports (`config.json` without `version` or `version: "v1"`).
- **Cloud Run L4 ONNX worker (`packages/gcp/`):** Extend `ModelConfig`, `load_session`, `InferenceBatcher`, and `Reconstructor` to auto-dispatch between v1 waveform chunks and `v2-conformer` spectrogram windows (`[B, 4, 1025, 256]`), batching spectrogram windows across concurrent requests on GPU without adding PyTorch to the container image.
- **Native Rust reconstruction core (`crates/core/`):** Extend `ModelConfig`, `ReconstructionModel`, and ONNX session validation to support both v1 waveform exports and `v2-conformer` Mid/Side complex STFT exports with pure-Rust FFT/iFFT + 50% Hann spectrogram overlap-add qualified against the Python reference within `< 1e-4` (float32) / documented PCM parity budget, including dynamic batch axis validation (`-1` or `1`) and per-window progress reporting.
- **Provenance & non-commercial weight notice:** Record model version, generator/ONNX SHA-256 provenance, and the `MoisesDB` (`CC BY-NC-SA 4.0`, non-commercial research use) license notice in export/release metadata and documentation without changing the schema-1 `manifest.json` file-integrity format required by `crates/cli`.
- **Non-goals:** Legacy Modal PyTorch API (`packages/api/`) and dev server (`packages/backend/`) remain untouched per `cloud-run-reconstruction`'s legacy Modal independence requirement. Existing v1 graduation gates, MLflow `@v1-baseline`, and training code under `packages/model/v2/` remain unchanged.

## Capabilities

### New Capabilities
- `onnx-v2-conformer-contract`: Versioned ONNX export, `config.json` v1/v2 dispatch schema, torch-free Python reference Mid/Side STFT + 50% Hann COLA inference, opset 18 parity verification (`< 1e-4`), and non-commercial weight provenance metadata in `packages/onnx/`.

### Modified Capabilities
- `rust-reconstruction-core`: Extend local model/config validation, inference pipeline, and reference parity qualification in `crates/core/` to support `v2-conformer` Mid/Side complex STFT ONNX exports (`spec`/`spec_out`, dynamic batch `[B, 4, n_fft/2+1, num_frames]`, 50% Hann spectrogram overlap-add) alongside existing legacy v1 waveform exports.
- `cloud-run-reconstruction`: Extend Cloud Run L4 GPU worker model loading, startup warmup, and dynamic batching in `packages/gcp/` to support `v2-conformer` spectrogram-window batching with v1 backward compatibility while keeping `packages/gcp/` torch-free and preserving legacy Modal (`packages/api/`) independence.

## Impact

- **Python packages:** `packages/onnx/{export.py,inference.py,test_*.py}`, `packages/gcp/src/gcp/{model/config.py,model/runtime.py,batcher.py,reconstruction.py}` and `packages/gcp/tests/`.
- **Rust crates:** `crates/core/{Cargo.toml,src/{config.rs,model.rs,segments.rs},tests/}` (adds a pure-Rust real FFT crate such as `realfft`/`rustfft` behind the `onnx` feature; `Cargo.lock` updated during apply), plus `crates/cli` real-model integration tests exercising `v2-conformer` assets.
- **Model assets & releases:** `packages/onnx/exported/` (or release staging), `packages/gcp/model-assets/` (Docker build inputs), and GitHub Release asset staging (`generate_manifest.py`) for `audioreconstructor-v<version>` using `audio-reconstruction-gan@v2-champion` (`44.99 MB`, smaller than v1's `~112 MB` U-Net).
- **Licensing / compliance:** `audio-reconstruction-gan@v2-champion` was trained on `MoisesDB` (`CC BY-NC-SA 4.0`, non-commercial research use) plus curated open-license packs; production/public deployment of v2 weights must carry this non-commercial notice (or swap to commercially licensed weights via the same v2 runtime contract).
