## MODIFIED Requirements

### Requirement: Load and validate local model assets

The library SHALL accept explicit paths to an existing ONNX model and its JSON config and SHALL operate locally once its runtime is available. It SHALL inspect `version` in `config.json` to dispatch between legacy `v1` waveform exports (when `version` is omitted or `"v1"`) and `v2-conformer` Mid/Side complex spectrogram exports (when `version` is `"v2-conformer"`), permit unrelated export fields, and reject unsupported versions, missing, zero, or invalid values, and incompatible model tensor contracts before processing a file. For legacy `v1` exports, it SHALL read `sample_rate`, `segment_length`, and `in_channels` and validate float32 `audio` input and `audio_out` output with shape `[batch, in_channels, segment_length]` (accepting a dynamic batch axis or static batch size `1`). For `v2-conformer` exports, it SHALL read `sample_rate`, `in_channels` (`2`), even `n_fft`, positive `hop_length` dividing `n_fft`, and even `num_frames`, and SHALL validate float32 `spec` input and `spec_out` output with shape `[batch, 4, n_fft / 2 + 1, num_frames]` (accepting a dynamic batch axis or static batch size `1`). Callers SHALL receive a distinguishable error for an invalid config, missing asset, or incompatible model.

#### Scenario: Load a current exported asset pair

- **WHEN** the caller passes the checked-in legacy `v1` ONNX model and its matching config
- **THEN** the library loads the pair without modifying or fetching either asset
- **AND** derives the audio sample rate, channel count, and segment size from the config

#### Scenario: Load a v2-conformer exported asset pair

- **WHEN** the caller passes a `v2-conformer` ONNX model (`spec` / `spec_out` with dynamic batch axis) and its matching config (`version: "v2-conformer"`, `n_fft: 2048`, `hop_length: 512`, `num_frames: 256`)
- **THEN** the library validates the 4D float32 tensor contract `[batch, 4, 1025, 256]` and initializes the reusable session without modifying or fetching either asset

#### Scenario: Reject a mismatched pair early

- **WHEN** the config specifies an unsupported `version`, invalid STFT dimensions, or tensor dimensions incompatible with the model's tensor names, element type, or shape
- **THEN** initialization returns a model compatibility or config error before a reconstruction destination is opened

### Requirement: Reconstruct each frame with the existing model

The library SHALL reconstruct the full prepared waveform using the pipeline matching the loaded model version, preserve channel order and exact prepared frame count, and report an inference error for a failed run or invalid tensor output. For legacy `v1` exports, it SHALL run contiguous, non-overlapping waveform segments in order, pad only the final short segment with zeros, and truncate output to the actual frames of each segment. For `v2-conformer` exports, it SHALL return all-zero silence untouched when track peak is at or below `1e-6`, otherwise convert stereo `(L, R)` to unitary Mid/Side, compute a centered float32 periodic-Hann STFT (`n_fft`, `hop_length`, reflect-padded when frames exceed `n_fft / 2` and zero-padded otherwise) in `[M_re, M_im, S_re, S_im]` channel order, run overlapping `num_frames` spectrogram windows with `hop_frames = num_frames / 2` padded on both sides and blended by a periodic Hann COLA window, invert via matching centered periodic-Hann iSTFT to the exact prepared frame count, and convert unitary Mid/Side back to `(L, R)`. If progress is requested, it SHALL report completed and total inference units (waveform segments for `v1`, spectrogram windows for `v2-conformer`) per track, with monotonic progress from the first completed unit. A final-unit progress update SHALL be distinct from successful completion of the FLAC write.

#### Scenario: Process a track one frame longer than a segment

- **WHEN** the prepared waveform contains one full segment and one additional frame under a legacy `v1` model
- **THEN** the library processes two segments, reports two completions if requested, and writes exactly the original prepared frame count in the original order

#### Scenario: Process a track with an exact segment boundary

- **WHEN** the waveform has an exact multiple of the configured segment length under a legacy `v1` model
- **THEN** no extra inference segment is run and the output contains exactly the prepared frames

#### Scenario: Process a v2-conformer track with arbitrary length and seamless overlap-add

- **WHEN** the prepared stereo waveform has an arbitrary length (including shorter than `n_fft / 2` or not aligned to `hop_length` or `num_frames`) under a `v2-conformer` model
- **THEN** the library processes all overlapping spectrogram windows in order, reports monotonic per-window completions if requested, and writes a finite stereo waveform of the exact prepared frame count without boundary discontinuities

#### Scenario: Recover on a subsequent v2-conformer window after accelerator failure

- **WHEN** an accelerated provider succeeds on the first `v2-conformer` spectrogram window and fails on a subsequent window
- **THEN** the library falls back to CPU for the failed window, preserves already-accumulated overlap-add state for prior windows, and completes the remaining windows on CPU

### Requirement: Qualify waveform and metadata parity

The library SHALL be compared with the Python ONNX reference using fixed audio fixtures and identical model/config bytes for both supported model contracts (`v1` and `v2-conformer`). CPU qualification SHALL check the output rate, channel order, exact reference frame count, finite decoded samples, boundary and final frames (including STFT/iSTFT and 50% Hann COLA overlap-add boundaries for `v2-conformer`), and metadata and artwork. Numerical waveform comparisons SHALL use a documented per-fixture acceptance budget established from the reference before candidate evaluation (including `<= 2e-4` float32 max abs diff for `v2-conformer` DSP roundtrip and full-track CPU parity against the Python ONNX reference). Native provider assertions SHALL distinguish an accelerator that actually ran from an automatic CPU fallback.

#### Scenario: Qualify alternate sample rates, segment boundaries, and metadata

- **WHEN** both implementations process the same deterministic fixture set, including alternate sample rates and tagged MP3, under a legacy `v1` model
- **THEN** the structural audio and metadata comparisons pass and decoded PCM is within the recorded acceptance budget
- **AND** the evidence records model/config identity, platform, runtime version, and effective provider

#### Scenario: Qualify v2-conformer Mid/Side STFT, overlap-add boundaries, and metadata

- **WHEN** both implementations process the same deterministic fixture set (including alternate sample rates, short silent/mono tracks, arbitrary lengths, and tagged MP3) using identical `v2-conformer` model and config bytes
- **THEN** the structural audio and metadata comparisons pass and decoded PCM is within the recorded acceptance budget (`<= 2e-4` float32 max abs diff on CPU)
- **AND** the evidence records model/config identity, model version, platform, runtime version, and effective provider
