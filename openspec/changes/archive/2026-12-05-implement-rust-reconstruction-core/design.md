## Context

`crates/core` is the existing `audioreconstructor-core` Cargo workspace member. Its only implementation is a placeholder `add` function. Its optional `onnx` feature points to `onnxruntime` 0.0.14, with a manifest comment about unavailable Apple Silicon binaries. The CLI, TUI, and Python bindings declare path dependencies on the core crate. Their default workspace builds need to keep working while the engine is built and tested on its own.

`packages/onnx/inference.py` is the reference for this change. A local read of the actual exported model confirmed float32 input `audio` and output `audio_out`, both `[1, 2, 131072]`. Its matching config sets 44,100 Hz, stereo, and 131,072-frame segments. The Python CPU self-test passed on macOS arm64 with ONNX Runtime 1.20.1, and the default FLAC subtype in the reference environment was PCM_16. These are reference observations, with no Rust parity result implied.

The separate [CLI migration proposal](../migrate-audioreconstructor-cli-to-rust/proposal.md) keeps that Python worker in production. Each change can proceed independently. Adding the Rust library creates a seam for later integration under its own change.

## Goals / Non-Goals

**Goals**

- Land a callable Rust file-to-file reconstruction path with a reusable model session and behavior independently qualified against the existing ONNX reference.
- Keep build and runtime dependencies within the core crate and root dependency lock, and exercise the four current CPU targets before advertising support.
- Make each implementation commit testable and independently reviewable.

**Non-Goals**

- CLI commands, cache management, folder traversal, worker stdout/stderr protocol, Python bindings, TUI, PyPI, GitHub Releases, or production routing.
- Training, model re-export, changes to the asset format, effects such as overlap-add, concurrent reconstruction, or a performance target that depends on replacing the production worker.

## Decisions

### 1. Core library boundary

Expose a loaded model that accepts local model/config paths and a provider preference, with a sequential operation that takes an input path, output path, and optional progress observer. Return an output result with the effective provider and relevant diagnostics. Validation and I/O failures carry enough context for a future CLI or binding to assign its own codes. Keep model config parsing, audio handling, session management, and file output internal. One caller owns one loaded session at a time. Reuse that instance for successive tracks and avoid a global cache or a second workspace crate.

Retain the feature boundary for inference. Native runtime setup must be explicit for a feature-enabled core build and compatible with local offline execution once provisioned. Default dependent crates continue to compile without provisioning or linking a runtime. Leave each consumer's manifest and code alone. If the placeholder API has no callers, remove it when the real core API and its first tests replace it.

### 2. Validate the model and select the runtime

Read the three required config fields and ignore unrelated export metadata. Check type, positive dimensions, checked size calculations, and compatibility with model input/output names, data types, and shape. Treat model, config, or runtime failures as distinct initialization results. The checked-in export is the required known-good format. Synthetic models belong in focused tests rather than as an alternative product format.

The initial runtime task must demonstrate the existing model on macOS arm64 and verify a viable path for Linux x86-64, Windows x86-64, and macOS x86-64. Prefer a maintained binding against a known ONNX Runtime version if the scaffold dependency cannot meet this gate. Choose dependency features and provisioning with the four targets in view. Prefer the reference's 1.20.1 CPU runtime where practical for the comparison. If the selected binding requires a different runtime, also run a like-for-like reference on it to attribute any numerical difference. Record the tested runtime versions and how to find the local library in the core README. Keep provisioning and distribution out of library calls.

Use the current provider order for auto selection. Prefer Core ML where the macOS runtime provides it, DirectML where the Windows runtime provides it, and CPU elsewhere. Accelerator selection represents the effective session configuration. Retain enough context to indicate an initialization or execution fallback. Retry only the failed segment when switching to CPU during inference. Reuse the working CPU session for the rest of the file and later calls on the same instance. Unit-test both fallback paths with deterministic failures. Verify actual accelerator execution on a host with the appropriate provider and hardware before describing it as qualified. Record fallback-only results separately.

### 3. Keep audio stages equivalent to the reference

| Stage | Python reference behavior | Rust verification |
| --- | --- | --- |
| Decode | SoundFile uses libsndfile to produce float32 samples. Format support comes from the linked library. | Prefer the same decoder backend if its native build and license fit. Check equivalent decoded frames, gapless MP3 sample counts, channel order, and failure modes. |
| Coerce channels | Duplicate mono for the current export, keep the first two channels from wider inputs. | Distinct per-channel fixtures detect swaps, unintended mixing, and lost frames. |
| Resample | `Fraction(target, source).limit_denominator(1000)`, then SciPy's default zero-padded polyphase resampling. | Compare before inference with impulses, tones, and short arrays at 44.1, 48, and 32 kHz. Include a rate whose reduced ratio exceeds the denominator bound. Check frame count and end treatment explicitly. |
| Normalize | Peak-normalize the entire prepared track using the maximum absolute sample across retained channels. | Verify channel balance, amplitude, and silent input before inference. |
| Inference | Channel-major float32 tensors, consecutive segments, right-pad the short final segment, trim the decoded result. | Use a deterministic pass-through fixture for ordering, counts, padding, and progress. Verify real model output with the same CPU inputs. |
| Write | SoundFile writes PCM_16 FLAC, then metadata is copied. | Reopen the encoded file with an independent reader. Compare decoded PCM and stream fields. FLAC byte identity is unnecessary because compression and metadata layout can differ. |

Use the current track-level preprocessing in the first version. It reflects the reference's global peak calculation. Choose a straightforward buffer layout, check sizes before allocation, and reuse a single segment buffer where that keeps the inference path simple. Streaming redesign would need separate frame-count and normalization evidence.

Probe codec support using actual fixtures per target. MP3, WAV, and FLAC are the required baseline. Probe additional legacy extensions using the reference decoder and record actual encodings, including container differences such as raw AAC versus AAC in M4A. A suffix in the CLI discovery list alone does not establish decode support. Keep dependencies compatible with the repository's distribution licenses and document their native build requirements.

### 4. Safely publish audio and preserve metadata

Check whether source and destination refer to the same file using platform file identity where available, including hardlink and symlink aliases. Write and finalize a temporary FLAC in the destination directory. Apply metadata to that complete temporary output, close its handles, then use the platform's verified replacement operation. On error release the temporary file and preserve the old destination. Propagate output write or tag serialization failures while treating missing or unreadable *source* tags as best effort. This library can protect user files before any CLI chooses to adopt its interface.

Mirror the reference's tag map and value conversion. Derive fixtures for comments and multiple values from the actual reference output since the ID3 frame keys and text conversion influence what is written. Apply the ID3v1 fallback only when ID3v2 cannot be read. Choose the first nonempty front cover, or first nonempty attachment, and compare data, MIME type, description, and picture type with the Python result. Avoid broadening the initial port into general metadata transfer between arbitrary formats.

### 5. Define parity before candidate measurements

Use reproducible fixtures owned by the core tests. Keep synthetic source inputs small and use the checked-in model as an explicit integration input. Avoid a second model copy. Establish the reference with `packages/onnx/inference.py` and record fixture generator seed, format, tool versions, model/config hashes, and provider. Run repeated CPU reference conversions before the candidate comparison. Set a per-fixture budget using decoded PCM maximum absolute and RMS error in 16-bit sample counts, with any allowance justified by variation measured in the reference or by an isolated boundary comparison. Select the budgets before testing candidate output. Do not move them to accommodate unexplained drift.

Compare exact sample rate, channel order, frame count, and metadata. Check preprocessed waveforms, segment seams and the last frames separately so a whole-file error metric cannot conceal alignment or padding regressions. Test tag values and cover bytes independently of PCM. Run fast deterministic tests without ONNX assets, then explicitly run the ONNX-enabled integration suite. Store the platform and provider evidence with implementation results. This plan uses behavior and parity as completion gates without treating exploratory timing as a performance claim.

## Risks / Trade-offs

| Risk | Mitigation |
| --- | --- |
| The scaffold runtime fails to link on Apple Silicon or uses a mismatched native ABI | Test the real model in the runtime spike, pin and document the verified runtime/binding combination, and leave the default workspace build without inference. |
| Alternative resampling or decoding shifts frames or changes model input | Compare decoded and preprocessed data before inference. Gate exact frame counts and alignment, and choose the compatible backend before porting the rest of the file path. |
| An accelerator silently runs on CPU | Record provider selection and fallback, and qualify the accelerator using a real provider trace or equivalent verification where hardware is available. |
| A failure creates a partial output or damages an existing file | Stage, finalize, tag, and verify before a same-filesystem replacement. Test failed writes, destination aliases, and Windows replacement behavior. |
| Fixtures hide metadata loss or output drift | Use tagged MP3s with known artwork, distinct stereo channels, and boundary-length inputs. Record numerical budgets before measuring Rust. |

## Migration Plan

1. Capture model, audio, and platform baselines and qualify a Rust runtime binding with the real export.
2. Implement the checked model/config boundary and CPU segment execution. Verify shape, order, progress, and session reuse without any CLI integration.
3. Port audio decode, channel coercion, resampling, and normalization. Verify each stage against reference data before connecting the full file path.
4. Complete FLAC output and metadata, then exercise provider selection and fallback.
5. Qualify parity and run default workspace regression checks. Leave integration with launchers and publishing to a separate OpenSpec change.

Use small Conventional Commits as each verified slice lands. Suitable boundaries are model validation, CPU session execution, input preparation, FLAC output, and metadata/provider support in separate commits. Include the matching tests and lockfile changes with the implementation that requires them. The current shipped path still uses Python, so rollback reverts the affected core commits without changing public packages or assets.
