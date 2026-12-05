# rust-reconstruction-core Specification

## Purpose

Provides in-process reconstruction of local audio files with the existing Audioreconstruction ONNX model. The Rust library can be qualified against the Python ONNX worker independently of any CLI, bindings, or release integration.

## Requirements

### Requirement: Load and validate local model assets

The library SHALL accept explicit paths to an existing ONNX model and its JSON config and SHALL operate locally once its runtime is available. It SHALL read `sample_rate`, `segment_length`, and `in_channels` from the config, permit unrelated export fields, and reject missing, zero, or invalid values and incompatible model tensor contracts before processing a file. It SHALL support the current export's float32 `audio` input and `audio_out` output with shape `[1, 2, 131072]` and use its configured 44,100 Hz sample rate. Callers SHALL receive a distinguishable error for an invalid config, missing asset, or incompatible model.

#### Scenario: Load a current exported asset pair

- **WHEN** the caller passes the checked-in ONNX model and its matching config
- **THEN** the library loads the pair without modifying or fetching either asset
- **AND** derives the audio sample rate, channel count, and segment size from the config

#### Scenario: Reject a mismatched pair early

- **WHEN** the config specifies dimensions incompatible with the model or the model uses a different tensor name or type
- **THEN** initialization returns a model compatibility error before a reconstruction destination is opened

### Requirement: Decode and prepare audio like the reference

The library SHALL decode the current reference MP3, WAV, and FLAC fixtures and preserve support for other audio encodings decoded by the reference on qualified targets. It SHALL coerce the input to the configured channel count by repeating mono channels or selecting the first channels when there are excess channels. It SHALL resample each retained channel to the configured rate with the reference frame count and normalize the whole track using the maximum absolute sample across channels after resampling, preserving silence without dividing by zero. Empty, unreadable, unsupported, or non-finite input SHALL fail with an input error.

#### Scenario: Prepare a stereo track at another sample rate

- **WHEN** a stereo file at 48 kHz contains different levels in the left and right channels
- **THEN** output preparation preserves channel order, matches the reference's resampled frame count, and preserves relative channel levels after shared peak normalization

#### Scenario: Prepare short silent mono audio

- **WHEN** a supported mono file contains at least one frame and is silent
- **THEN** preparation produces two silent channels for the existing model with no invalid sample values

### Requirement: Reconstruct each frame with the existing model

The library SHALL run contiguous, non-overlapping segments in order, pad only the final short segment with zeros, and truncate output to the actual frames of each segment. It SHALL preserve channel order and report an inference error for a failed run or invalid tensor output. If progress is requested, it SHALL report completed and total segments per track, with monotonic progress from the first completed segment. A last-segment progress update SHALL be distinct from successful completion of the FLAC write.

#### Scenario: Process a track one frame longer than a segment

- **WHEN** the prepared waveform contains one full segment and one additional frame
- **THEN** the library processes two segments, reports two completions if requested, and writes exactly the original prepared frame count in the original order

#### Scenario: Process a track with an exact segment boundary

- **WHEN** the waveform has an exact multiple of the configured segment length
- **THEN** no extra inference segment is run and the output contains exactly the prepared frames

### Requirement: Reuse sessions and support provider fallback

The library SHALL support a reusable loaded model for successive tracks and CPU inference on Linux x86-64, Windows x86-64, macOS arm64, and macOS x86-64. Automatic selection SHALL prefer an available Core ML provider on macOS, an available DirectML provider on Windows, and CPU elsewhere. Explicit CPU selection SHALL skip accelerator initialization. When a preferred accelerator is unavailable or fails during session creation or inference, the library SHALL retry with CPU and expose the effective provider or fallback to the caller. A CPU inference failure SHALL terminate the affected reconstruction with a typed error.

#### Scenario: Recover on the second segment of an accelerated run

- **WHEN** the selected accelerator succeeds on the first segment but fails on the second
- **THEN** the library retries the second segment on CPU, keeps the successful first segment, and uses the CPU session for remaining segments

#### Scenario: Use the same loaded model for successive tracks

- **WHEN** a caller reconstructs two valid files with the same healthy loaded model
- **THEN** the session is reused and progress restarts for the second file

### Requirement: Publish a complete FLAC safely

The library SHALL write a valid PCM 16-bit FLAC at the caller-supplied destination using the model's sample rate, channel count, and reconstructed frame count. The destination SHALL become visible as a successful result only after audio and metadata processing have finished. A failed operation SHALL preserve the source and any previously valid destination. The library SHALL reject attempts to use the source file as the destination, including aliases that resolve to the same file.

#### Scenario: Replace an existing destination with a complete result

- **WHEN** reconstruction succeeds for an input distinct from the existing destination
- **THEN** the finished FLAC replaces the old destination and reopens with the expected sample rate, channels, and frame count

#### Scenario: Fail while preparing the output

- **WHEN** writing, finalizing, or publishing the FLAC fails
- **THEN** the caller receives an output error and the library preserves the source and any previous destination

### Requirement: Preserve supported tags and cover artwork

The library SHALL carry the reference worker's supported ID3v2-to-Vorbis fields to the FLAC and use the existing title, artist, album, date, and comment fallback for ID3v1 when ID3v2 cannot be read. It SHALL select the first populated front cover when present, otherwise the first populated attached picture, and retain the selected bytes, picture type, MIME type, and description. Missing or unreadable source metadata SHALL allow audio reconstruction to finish, with a diagnostic available to the caller.

#### Scenario: Choose a front cover from multiple attachments

- **WHEN** an MP3 contains an earlier non-cover picture and a later populated front cover
- **THEN** the FLAC contains the selected front cover with equivalent attributes and bytes

#### Scenario: Read an ID3v1-only file and an untagged file

- **WHEN** successive inputs have only an ID3v1 trailer and no usable tags respectively
- **THEN** the first output carries the available fallback fields and the second still contains valid reconstructed audio

### Requirement: Expose a library interface independent of the launcher

The library SHALL return structured results or errors for model/config, runtime initialization, input, inference, and output failures. It SHALL provide optional progress and diagnostic information through Rust values and shall leave terminal presentation and command exit codes to callers. The workspace default build that does not opt into inference SHALL continue to build without provisioning an ONNX runtime. No caller or publishing workflow is required to adopt the new library to complete this change.

#### Scenario: Embed the library without a terminal

- **WHEN** a Rust caller invokes the library with no progress callback
- **THEN** reconstruction returns a typed result and the library emits no launcher protocol or terminal UI

### Requirement: Qualify waveform and metadata parity

The library SHALL be compared with the Python ONNX reference using fixed audio fixtures and identical model/config bytes. CPU qualification SHALL check the output rate, channel order, exact reference frame count, finite decoded samples, segment boundaries and final frames, and metadata and artwork. Numerical waveform comparisons SHALL use a documented per-fixture acceptance budget established from the reference before candidate evaluation. Native provider assertions SHALL distinguish an accelerator that actually ran from an automatic CPU fallback.

#### Scenario: Qualify alternate sample rates, segment boundaries, and metadata

- **WHEN** both implementations process the same deterministic fixture set, including alternate sample rates and tagged MP3
- **THEN** the structural audio and metadata comparisons pass and decoded PCM is within the recorded acceptance budget
- **AND** the evidence records model/config identity, platform, runtime version, and effective provider
