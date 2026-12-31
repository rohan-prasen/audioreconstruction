## Context

See `proposal.md` for motivation and promoted `audio-reconstruction-gan@v2-champion` (`Stage 2.6 soup70-e2-b1`) results.

Currently, three independent inference runtimes consume ONNX exports:
1. **`packages/onnx/`** (`export.py`, `inference.py`) — torch-free reference CLI (`numpy` + `scipy` + `onnxruntime`) and PyTorch exporter.
2. **`packages/gcp/`** (`src/gcp/{model/config.py,model/runtime.py,batcher.py,reconstruction.py,worker.py}`) — production Cloud Run L4 GPU ONNX worker (`numpy` + `scipy` + `onnxruntime-gpu==1.23.2`, torch-free).
3. **`crates/core/`** (`src/{config.rs,model.rs,segments.rs}`) — native Rust ONNX reconstruction library (`ort` dynamic-load API 20, `libsndfile`, `metaflac`, `id3`) powering `crates/cli/` and `crates/python-bindings/` (`audioreconstructor` on PyPI).

All three currently hardcode the legacy `v1` waveform contract:
- `config.json`: `{sample_rate, segment_length, in_channels}` (no `version` field).
- ONNX I/O: `audio` -> `audio_out`, float32 `[batch, 2, 131072]`.
- Framing: contiguous, non-overlapping waveform chunks.

The promoted `v2-conformer` model (`audio-reconstruction-gan@v2-champion`, commit `bb64f78`) uses a fundamentally different host-side DSP + tensor contract (canonical PyTorch reference in `packages/model/v2/stft.py` and `packages/model/v2/infer.py`):
- `config.json`: `version: "v2-conformer"`, `sample_rate: 44100`, `n_fft: 2048`, `hop_length: 512`, `num_frames: 256`, `in_channels: 2`, `frame_gate_power: 0.0012`, `side_gate_ratio: 1e-6`, plus architecture fields. Note: `frame_gate_power` and `side_gate_ratio` are already baked inside the exported ONNX graph (`BandSplitConformerGenerator.forward`), so host runtimes do not re-implement the gates.
- ONNX I/O: `spec` -> `spec_out`, float32 `[batch, 4, 1025, 256]` (dynamic batch axis, opset 18, `44.99 MB`).
- Host DSP pipeline: track-level peak normalize (`eps = 1e-6`) -> unitary stereo-to-Mid/Side (`1 / sqrt(2)`) -> centered float32 periodic-Hann STFT (`reflect` pad when `len > n_fft/2`, zero pad otherwise) -> `[M_re, M_im, S_re, S_im]` -> 50% periodic-Hann COLA spectrogram overlap-add (`window_frames = 256`, `hop_frames = 128`, padded by `hop_frames` left and `hop_frames + ((-total_frames) % hop_frames)` right) -> centered periodic-Hann iSTFT trimmed to exact input length -> unitary Mid/Side-to-stereo -> multiply by original input peak.

## Goals / Non-Goals

**Goals:**
- Support both legacy `v1` and `v2-conformer` ONNX exports in `packages/onnx/`, `packages/gcp/`, and `crates/core/` via automatic `config.json["version"]` dispatch, enabling zero-downtime cutover and instant asset-only rollback to `v1`.
- Keep `packages/onnx/inference.py` and `packages/gcp/` 100% torch-free (pure `numpy`/`scipy` STFT/iSTFT matching PyTorch `packages/model/v2/stft.py` within `< 1e-4` float32).
- Implement pure-Rust Mid/Side STFT/iSTFT + 50% periodic Hann COLA overlap-add in `crates/core/` matching Python ONNX output within `<= 2e-4` float32 (and matching `v2` PCM qualification budget) without breaking `--no-default-features` builds.
- Preserve dynamic cross-request GPU batching (`MAX_BATCH_SIZE = 8`, `MAX_WAIT_S = 0.25`) in `packages/gcp/` over `[4, 1025, 256]` spectrogram windows.
- Preserve schema-1 `manifest.json` compatibility for `crates/cli` while surfacing `MoisesDB` (`CC BY-NC-SA 4.0`) non-commercial provenance metadata.

**Non-Goals:**
- Modifying legacy Modal PyTorch deployment (`packages/api/`) or local dev server (`packages/backend/`).
- Changing `packages/model/v2/` training architecture, weights, or graduation gates.
- Moving STFT/iSTFT inside the ONNX graph (complex STFT/iSTFT ONNX ops have weak CoreML/DirectML support and prevent continuous full-song overlap-add across spectrogram frames).
- Changing FLAC output bit depth from `PCM_16` (preserving existing `rust-reconstruction-core` and `packages/gcp` storage/client expectations).

## Decisions

### 1. Host-side DSP vs In-Graph STFT/iSTFT
- **Choice:** Keep Mid/Side STFT, 50% Hann spectrogram overlap-add, and iSTFT on the host (`numpy`/`scipy` in Python; pure Rust FFT in `crates/core/`), matching `packages/model/v2/stft.py` verbatim.
- **Rationale:** `torch.onnx.export` of `BandSplitConformerGenerator` (`spec` -> `spec_out`) is already verified opset 18 with `< 1e-4` CPU parity using only standard real-valued tensor ops (MatMul, Conv, LayerNorm, Sqrt, Add, Mul, Div, Softmax). Moving STFT/iSTFT into ONNX would require `DFT`/`STFT` opsets poorly supported by CoreML/DirectML and would force chunk-boundary waveform seams instead of continuous full-song spectrogram overlap-add.
- **Alternative considered:** Waveform wrapper inside ONNX. Rejected due to accelerator incompatibility and boundary discontinuity regressions.

### 2. Versioned `config.json` Auto-Dispatch (`v1` vs `v2-conformer`)
- **Choice:** Dispatch on `config.json.get("version", "v1")` across `packages/onnx/`, `packages/gcp/`, and `crates/core/`.
  - `v1` (missing or `"v1"`): requires `{sample_rate, segment_length, in_channels}`; validates `audio`/`audio_out` `[B, C, L]`.
  - `v2-conformer`: requires `{sample_rate, in_channels == 2, n_fft (even), hop_length (divides n_fft), num_frames (even)}`; derives `n_freqs = n_fft // 2 + 1` and `hop_frames = num_frames // 2`; validates `spec`/`spec_out` `[B, 4, n_freqs, num_frames]`.
  - Any other `version` string fails fast at config load.
- **Rationale:** Preserves 100% compatibility with all existing v1 unit/integration fixtures and allows immediate rollback on Cloud Run or CLI simply by swapping `model.onnx` + `config.json`.
- **Alternative considered:** Breaking cutover removing v1 support. Rejected because rollback and regression bisecting require running v1 assets cleanly.

### 3. Exact Mathematical Equivalence Between PyTorch, NumPy/SciPy, and Rust STFT/iSTFT
- **Choice:** Implement the exact `torch.stft` / `torch.istft` formula explicitly in both Python (`numpy.fft.rfft` / `irfft`) and Rust (`realfft` over `rustfft`, behind the `onnx` Cargo feature) rather than calling `scipy.signal.stft` / `istft` with mismatched default scaling/boundary conventions:
  1. Periodic Hann window: `w[n] = 0.5 * (1 - cos(2 * pi * n / N))` for `n = 0..N-1` in `f32` (matches `torch.hann_window(N, periodic=True)` identically).
  2. Center padding: pad `pad = n_fft // 2` on both sides with `reflect` when `len > pad` (mirroring edge samples without repeating endpoints, identical to PyTorch `F.pad(..., mode="reflect")`), or `constant` zeros when `len <= pad`.
  3. Forward unnormalized `rfft` per frame (`step = hop_length`, `n_frames = 1 + (padded_len - n_fft) // hop_length`).
  4. Spectrogram COLA overlap-add: pad spectrogram along time with `hop_frames = num_frames // 2` zeros left and `hop_frames + ((-n_frames) % hop_frames)` zeros right; blend each `[4, n_freqs, num_frames]` output window with periodic Hann of length `num_frames` (note: `hann(n) + hann(n + N/2) == 1.0` identically for even `N`); slice `[hop_frames .. hop_frames + n_frames]`.
  5. Inverse centered iSTFT: unnormalized `irfft` (dividing by `n_fft`), multiply by `w[n]`, overlap-add into buffer of size `n_fft + (n_frames - 1) * hop_length`, divide by `sum(w^2)` envelope (for `n_fft = 2048, hop = 512`, interior envelope is constant `1.5`), and slice `[pad .. pad + orig_len]`.
- **Rationale:** `scipy.signal.stft` defaults to `scaling="spectrum"` (`1 / sum(w)`) and different edge padding; writing the 30-line explicit `np.fft.rfft`/`irfft` implementation in Python (shared via a clean DSP helper in `packages/onnx` and copied/kept lockstep in `packages/gcp` since `packages/gcp` is standalone for Docker builds) and mirroring the exact same 30 lines in `crates/core/src/stft.rs` with `realfft` guarantees `< 1e-5` STFT/iSTFT roundtrip parity across PyTorch, NumPy, and Rust!
- **Alternative considered:** Using `scipy.signal.stft(..., scaling="psd")` with manual rescaling. Rejected because subtle edge-frame count and reflect-padding differences between SciPy versions cause frame-count mismatches on arbitrary track lengths.

### 4. Dynamic Batching in Cloud Run Worker (`packages/gcp/`)
- **Choice:** Parameterize `InferenceBatcher` by `(input_name, output_name, item_shape)` read from `ModelConfig`:
  - For `v1`: `("audio", "audio_out", (in_channels, segment_length))`.
  - For `v2-conformer`: `("spec", "spec_out", (4, n_freqs, num_frames))`.
  - `Reconstructor._reconstruct_v2` computes the full-song Mid/Side spectrogram once on a worker thread (`asyncio.to_thread`), slices padded `[4, 1025, 256]` windows, submits them through `InferenceBatcher` in `MAX_BATCH_SIZE` (`8`) waves (identical concurrency and timeout structure as v1, allowing concurrent jobs to share GPU batches), accumulates the periodic-Hann COLA sum, and runs centered iSTFT + peak restore + FLAC encode on a worker thread.
- **VRAM budget on Cloud Run L4 (24 GB) / T4 (16 GB):** A batch of 8 `[4, 1025, 256]` float32 tensors is only `33.6 MB`, and full-song spectrogram storage for a 7-minute stereo track (`420s`, `~36,200` frames) is `4 * 1025 * 36200 * 4 B ≈ 593 MB` RAM (~280 windows ≈ 35 batches of 8, completing in ~`4–6s` on an L4 GPU!).
- **Alternative considered:** Streaming sub-song waveform chunks through `v2-conformer`. Rejected because chunk boundaries would break continuous STFT/Hann COLA and diverge from the qualified Gate 2.6 full-song evaluation protocol.

### 5. Rust Dynamic Batch Validation & CoreML/DirectML Fallback (`crates/core/`)
- **Choice:** Update `validate_outlet` in `crates/core/src/model.rs` to accept either `-1` (dynamic batch axis, as exported by `export.py` and `band_split.export_v2_onnx`) or `1` in dimension 0, while strictly matching trailing dimensions (`[C, L]` for v1; `[4, n_freqs, num_frames]` for v2). Keep `batch_size = 1` per window in `crates/core` for predictable low memory usage on laptops, reusing the existing `ProviderSession` automatic fallback-to-CPU mechanism if CoreML or DirectML rejects a `v2-conformer` Conformer operator (e.g., `Sqrt`/`LayerNorm`/attention shape) at session open OR mid-track on window `k`.
- **Fallback behavior during overlap-add:** Since each window output is accumulated immediately into the pre-allocated COLA spectrogram buffer before advancing to window `k + 1`, a CoreML/DirectML fallback on window `k` cleanly retries window `k` on CPU and preserves windows `0..k-1` identically to `v1` segment fallback.

### 6. Dependency & Test Hygiene
- **Rust (`crates/core/Cargo.toml`):** Add `realfft = "3"` (which pulls pure-Rust `rustfft`, MIT/Apache-2.0, zero C/system deps) as an optional dependency enabled only under the `onnx` feature so `--no-default-features` builds remain lightweight.
- **Test layout (`AGENTS.md` constraint):** Keep all unit tests strictly under `tests/` (`crates/core/tests/unit/stft.rs` linked via `#[cfg(test)] #[path = "../tests/unit/stft.rs"] mod tests;`, `packages/onnx/tests/`, `packages/gcp/tests/`) — never inline `#[cfg(test)] mod tests { ... }` in `src/` files.
- **Provenance & License:** Ship `export_manifest.json` / release notes documenting `audio-reconstruction-gan@v2-champion`, SHA-256 digests, and the `MoisesDB` (`CC BY-NC-SA 4.0`, non-commercial research use) weight notice while keeping `manifest.json` at `schemaVersion: 1`.

## Risks / Trade-offs

- **[Risk] CoreML or DirectML execution provider rejects or degrades accuracy on `v2-conformer` attention/compression ops** → **Mitigation:** `ProviderSession` already falls back automatically to `CPUExecutionProvider` on session init or inference failure, and qualification tests explicitly measure both CPU parity (`<= 2e-4` float32) and native accelerator parity/fallback status on macOS before release.
- **[Risk] Subtle FFT / reflect-padding / Hann window discrepancy between PyTorch, NumPy, and Rust (`realfft`) causes phase drift or length mismatch** → **Mitigation:** Specify exact explicit formulas (no black-box `scipy.signal.stft` defaults), test STFT→iSTFT roundtrip on odd, short (`< n_fft/2`), and long lengths in both Python and Rust, and qualify full-song `crates/core` output directly against `packages/onnx` on fixed real-model fixtures (`<= 2e-4` float32).
- **[Risk] 7-minute track spectrogram memory spike (~600 MB per active song) under 16 concurrent users on Cloud Run** → **Mitigation:** `packages/gcp/worker.py` processes one file sequentially per active worker slot and releases intermediate spectrogram arrays immediately after iSTFT (`del spec, out_spec`); peak RSS per active file stays well under Cloud Run L4 instance memory (`>= 16 GB`), and memory usage on a 7-minute track is verified during qualification.
- **[Risk] Non-commercial license (`MoisesDB CC BY-NC-SA 4.0`) applies to `v2-champion` weights** → **Mitigation:** Document non-commercial research terms explicitly in export metadata, README/release notes, and OpenSpec docs; because the runtime contract is purely weight-agnostic, commercially licensed weights trained on the same `v2-conformer` architecture can drop in later with zero runtime code changes.

## Migration Plan

1. **Stage 1 — Python ONNX Reference (`packages/onnx/`):** Implement v1/v2 dispatch in `export.py` and `inference.py`, verify exact parity (`< 2e-4`) against `packages/model/v2/infer.py` using promoted `audio-reconstruction-gan@v2-champion`, and export `model.onnx` + `config.json`.
2. **Stage 2 — Cloud Run Worker (`packages/gcp/`):** Implement v1/v2 dispatch and spectrogram-window dynamic batching in `packages/gcp/`, verify unit tests with both v1 and v2 synthetic/real assets, verify Docker build (`packages/gcp/Dockerfile`) stays torch-free, and stage `model-assets/` from the verified ONNX export.
3. **Stage 3 — Native Rust Core & CLI (`crates/core/`, `crates/cli/`, `crates/python-bindings/`):** Implement `stft.rs` + v1/v2 `ModelConfig` and `ReconstructionModel` dispatch in `crates/core/`, qualify CPU + CoreML parity against `packages/onnx/inference.py` on identical `v2-conformer` model bytes, update real-model CLI integration tests, and bump release version in lockstep when publishing a new `audioreconstructor-v<version>` GitHub Release + PyPI wheel.
4. **Rollback Strategy:** Because all three runtimes retain full `v1` auto-dispatch (`config.json` without `version`), rolling back Cloud Run or CLI assets to `v1` requires only replacing `model.onnx` + `config.json` with the archived `@v1-baseline` export — zero code revert needed.
