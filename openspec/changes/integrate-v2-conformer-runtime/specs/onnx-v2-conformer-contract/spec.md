## Purpose

Defines the versioned ONNX export, JSON configuration contract, torch-free reference inference pipeline, numerical parity verification, and weight provenance metadata shared by all Audioreconstruction runtimes when serving `v2-conformer` or legacy `v1` models.

## ADDED Requirements

### Requirement: Export versioned v2-conformer and legacy v1 ONNX assets

The ONNX exporter SHALL detect the checkpoint architecture from the checkpoint configuration and export either a legacy `v1` waveform graph (`audio` -> `audio_out`, float32 `[batch, in_channels, segment_length]`) or a `v2-conformer` Mid/Side complex spectrogram graph (`spec` -> `spec_out`, float32 `[batch, 4, n_fft / 2 + 1, num_frames]`) with a dynamic batch axis at opset 18, alongside its matching `config.json`. For `v2-conformer` exports, the exporter SHALL prefer exponential-moving-average weights when present and SHALL verify dynamic-batch ONNX Runtime CPU parity across batch sizes 1, 3, and 8 within `1e-4` maximum absolute error unless verification is explicitly skipped.

#### Scenario: Export a v2-conformer checkpoint with dynamic batch parity

- **WHEN** the exporter runs on a `v2-conformer` checkpoint containing `ema_generator.safetensors` and `config.json`
- **THEN** it writes `model.onnx` with float32 `spec` and `spec_out` tensors of shape `[batch, 4, n_fft / 2 + 1, num_frames]` and copies the full `v2-conformer` `config.json` including `version`, STFT dimensions, and optional gate settings
- **AND** CPU parity verification passes across batch sizes 1, 3, and 8 with maximum absolute difference strictly below `1e-4`

#### Scenario: Export a legacy v1 checkpoint without breaking existing contract

- **WHEN** the exporter runs on a legacy `v1` checkpoint whose `config.json` omits `version` or sets `version` to `v1`
- **THEN** it writes `model.onnx` with float32 `audio` and `audio_out` tensors of shape `[batch, in_channels, segment_length]` and verifies CPU parity against the legacy generator

#### Scenario: Reject a checkpoint with failing ONNX parity

- **WHEN** ONNX Runtime output differs from reference PyTorch output by `1e-4` or more on a `v2-conformer` export
- **THEN** the exporter exits non-zero and reports the failing batch size and maximum absolute error

### Requirement: Dispatch v1 and v2-conformer configs in torch-free reference inference

The torch-free reference CLI SHALL inspect `config.json` to select the inference pipeline automatically. A config omitting `version` or declaring `v1` SHALL execute the legacy contiguous waveform-chunk pipeline (`audio` -> `audio_out`). A config declaring `v2-conformer` SHALL validate positive stereo `in_channels` (`2`), `sample_rate`, even `n_fft`, positive `hop_length` dividing `n_fft`, and even `num_frames`, and SHALL reject invalid or unknown `version` values before opening the destination output.

#### Scenario: Auto-dispatch a v2-conformer asset pair

- **WHEN** the reference CLI receives a `v2-conformer` `model.onnx` and `config.json` pair
- **THEN** it validates the `spec`/`spec_out` tensor contract `[batch, 4, n_fft / 2 + 1, num_frames]` and runs the spectrogram reconstruction pipeline while preserving its `PROGRESS <0-100>`, `DONE <path>`, and `ERROR <CODE> <msg>` stdout/stderr contract

#### Scenario: Reject an unsupported model version early

- **WHEN** `config.json` specifies an unrecognized `version` string or missing required STFT fields for `v2-conformer`
- **THEN** the reference CLI exits non-zero with a structured error before writing any output file

### Requirement: Execute deterministic Mid/Side STFT and 50% Hann spectrogram overlap-add

For `v2-conformer` inference, the torch-free reference pipeline SHALL normalize the full prepared stereo track by its global maximum absolute sample (returning exact silence untouched when the track peak is at or below `1e-6`), convert stereo `(L, R)` to unitary Mid/Side `(M = (L + R) / sqrt(2), S = (L - R) / sqrt(2))`, compute a float32 center-padded STFT with a periodic Hann window of length `n_fft` and hop `hop_length` (using reflect padding when track length exceeds `n_fft / 2` and zero padding otherwise), stack channels in `[M_re, M_im, S_re, S_im]` order, run fixed-size `num_frames` spectrogram windows with `hop_frames = num_frames / 2` padded on both sides and blended by a periodic Hann window whose overlapping weights sum identically to `1.0`, invert via matching centered periodic-Hann iSTFT to the exact original frame count, convert unitary Mid/Side back to `(L, R)`, and restore the original input peak before FLAC encoding and metadata preservation.

#### Scenario: Match PyTorch full-song v2 reference on arbitrary track lengths

- **WHEN** the torch-free reference CLI reconstructs a stereo track whose sample length is not a multiple of `hop_length` or `num_frames`
- **THEN** the reconstructed float32 waveform has the exact original sample length and matches the PyTorch `v2` full-song reference within `2e-4` maximum absolute difference

#### Scenario: Preserve pure silence and mono tracks cleanly

- **WHEN** the input track is all zeros or pure mono (`L == R`)
- **THEN** pure silence produces exact zero output with no `NaN` or `Inf` values, and pure mono inputs with `side_gate_ratio > 0` preserve zero stereo side energy

### Requirement: Record weight provenance and non-commercial research notice

Release and export artifacts produced from `v2-conformer` checkpoints trained on non-commercial research datasets (including MoisesDB `CC BY-NC-SA 4.0`) SHALL preserve schema-1 `manifest.json` asset integrity fields (`schemaVersion`, `version`, `releaseTag`, `files.<name>.{sha256,bytes}`) for existing CLI installers and SHALL record model provenance (`model_version`, generator and ONNX SHA-256 digests) and the non-commercial research dataset license notice in accompanying export/release metadata.

#### Scenario: Generate release manifest for v2-conformer assets

- **WHEN** release tooling generates `manifest.json` for a `v2-conformer` release containing `model.onnx`, `config.json`, and platform ONNX Runtime libraries
- **THEN** `manifest.json` remains valid schema version 1 with exact byte counts and SHA-256 digests for all five release assets
- **AND** export provenance metadata records the checkpoint digest, ONNX digest, and non-commercial research weight notice
