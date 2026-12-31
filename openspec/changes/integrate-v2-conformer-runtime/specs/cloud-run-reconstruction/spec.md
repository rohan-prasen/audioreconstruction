## ADDED Requirements

### Requirement: Cloud Run worker supports v2-conformer spectrogram batching with v1 compatibility

The Cloud Run GPU worker (`packages/gcp/`) SHALL remain torch-free and SHALL inspect `config.json` on startup to dispatch between legacy `v1` waveform models (`audio` -> `audio_out`, float32 `[batch, in_channels, segment_length]`) and `v2-conformer` Mid/Side complex spectrogram models (`spec` -> `spec_out`, float32 `[batch, 4, n_fft / 2 + 1, num_frames]`), requiring a dynamic batch axis in both modes. Startup readiness SHALL require a successful warmup inference pass using the active model's tensor contract before reporting healthy. During reconstruction, the worker SHALL dynamically batch concurrent inference units (waveform segments for `v1`, `num_frames` spectrogram windows for `v2-conformer`) up to `MAX_BATCH_SIZE` (`8`) across concurrent jobs and files, execute the exact `onnx-v2-conformer-contract` Mid/Side STFT, 50% periodic Hann COLA overlap-add, centered iSTFT, and track-level peak restoration for `v2-conformer` tracks, and reject incompatible model/config pairs at startup rather than serving partial or corrupted outputs.

#### Scenario: Startup warmup and readiness with v2-conformer model assets

- **WHEN** the Cloud Run worker starts with `v2-conformer` `model.onnx` and `config.json` assets (dynamic batch `[batch, 4, 1025, 256]`)
- **THEN** it validates the `spec`/`spec_out` dynamic-batch contract, executes a warmup pass on the active execution provider, and reports `GET /health-check` healthy only after warmup succeeds

#### Scenario: Concurrent requests dynamically batch v2-conformer spectrogram windows

- **WHEN** multiple files are reconstructed concurrently on the Cloud Run worker under a `v2-conformer` model
- **THEN** spectrogram windows from active files are dynamically batched up to `MAX_BATCH_SIZE`, returned to their owning tracks without cross-track bleed, overlap-added via 50% periodic Hann COLA, peak-restored, and written as tagged FLACs matching the reference within the parity budget

#### Scenario: Roll back to legacy v1 model assets without code changes

- **WHEN** the Cloud Run worker starts with legacy `v1` `model.onnx` and `config.json` assets
- **THEN** it validates the `audio`/`audio_out` dynamic-batch contract and serves legacy waveform-chunk reconstruction with no code or image-dependency changes

#### Scenario: Reject mismatched v2-conformer config and ONNX graph at startup

- **WHEN** the worker is given a `v2-conformer` `config.json` paired with a legacy `v1` `model.onnx` (or a static-batch ONNX export)
- **THEN** startup validation fails clearly and `GET /health-check` returns HTTP 503 rather than accepting reconstruction tasks
