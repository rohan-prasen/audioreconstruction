## 1. Capture the reference and qualify dependencies

- [x] 1.1 Record the Python reference commit, model/config SHA-256, tensor names and dimensions, Python/native library versions, and CPU provider. Run the reference self-test with the real export and save the command and result.
- [x] 1.2 Add deterministic fixture generation within the core test scope. Cover MP3, WAV, FLAC, mono, distinct stereo channels, wider-than-stereo input, silence, 32/44.1/48 kHz and a denominator-limit case, exact segment boundaries, and a short tail. Verify fixture identities and decoded shapes with the reference.
- [x] 1.3 Capture repeat Python CPU results for the fixture set. Record exact structural expectations, decoded PCM max/RMS budgets, the ID3 tag and picture expectations, and the rationale for each tolerance before comparing the Rust candidate.
- [ ] 1.4 Run a native Rust ONNX binding spike against the exported model on macOS arm64. Demonstrate model open and one CPU run with the expected tensor type and dimensions, verify a viable runtime/ABI path for the other three targets, and verify the default Rust workspace can still build without inference enabled.
- [ ] 1.5 Qualify the proposed decoder, resampler, FLAC writer, and tag dependency choices with the smallest useful probes. Record native dependency and license constraints, exact PCM subtype, and the legacy codec fixtures that the reference actually decodes.

## 2. Add the local model and configuration boundary

- [x] 2.1 Replace the unused core scaffold with the first tested library boundary after confirming no consumers call the placeholder. Verify the core builds and the existing workspace can still compile.
- [x] 2.2 Implement the validated config reader. Test the checked-in config, additional export fields, missing fields, zero and invalid values, overflow, and input path errors.
- [ ] 2.3 Implement ONNX session loading and tensor contract validation behind the core inference feature. Test real assets, mismatched config/model pairs, incorrect tensor name, type and shape, and missing native runtime. Verify distinct configuration, asset, and runtime errors.

## 3. Implement the in-memory reconstruction loop

- [ ] 3.1 Implement ordered segment handling with a deterministic inference fixture. Test short, exact, and multi-segment tracks, channel layout, partial right padding and trimming, and reference-equivalent frame counts.
- [ ] 3.2 Check session results for wrong shape and non-finite values before consuming them. Verify typed errors with deliberately malformed test results and prove the previously processed frames are never exposed as a complete output.
- [ ] 3.3 Implement optional progress using completed and total segments. Test event count, monotonic updates, reset on a second track, and no requirement for a callback.
- [ ] 3.4 Connect the production CPU session to the segment loop. Verify real model inference with the checked-in export and test that multiple calls reuse a healthy session and that file-local failures leave it available.

## 4. Port audio input preparation

- [ ] 4.1 Decode input into the core's sample representation. Compare decoded frames and per-channel sample placement for MP3, WAV, FLAC, and qualified legacy formats. Verify missing, corrupt, empty, and unsupported data reports input failures.
- [ ] 4.2 Implement channel coercion with mono duplication and excess-channel truncation. Test a single frame and multichannel sources with independently distinguishable channels.
- [ ] 4.3 Implement reference-equivalent polyphase resampling and bounded rational rate calculation. Compare impulse, short-input, and tone fixtures to Python, including output frame counts and the final frames. Verify the matching-rate fast path preserves input samples.
- [ ] 4.4 Implement shared peak normalization after resampling. Verify amplitude, left/right balance, silence, and rejection of non-finite values against the focused test fixtures.

## 5. Write FLAC and preserve metadata

- [ ] 5.1 Encode reconstructed samples as PCM 16-bit FLAC using the supplied output path. Verify stream info, sample quantization, clipping behavior, and frame counts by reopening the output with an independent reader.
- [ ] 5.2 Stage and finalize output before publishing it, with input/destination identity protection. Test same-path, symlink, and hardlink aliases where supported, replacement of a previous result, simulated write and finalization failures, and cleanup of partial output. Exercise the actual destination replacement on Windows.
- [ ] 5.3 Port the reference ID3v2 and ID3v1 text mappings. Check ordinary tags, Unicode, track/disc formatting, multiple values and comments, ID3v1 fallback, and untagged or malformed metadata against the Python fixtures.
- [ ] 5.4 Port cover selection. Test first nonempty front cover, fallback to the first nonempty attachment, and the exact picture type, MIME type, description, and bytes.
- [ ] 5.5 Wire the reusable model's file-to-file library method through decode, inference, encode, and metadata. Test a complete conversion and verify results and diagnostics are Rust values with no launcher output.

## 6. Qualify provider selection and fallback

- [ ] 6.1 Implement auto and explicit provider selection. Test CPU-only mode, Linux default CPU, preferred macOS/Windows providers when available, and a clean fallback when a preferred provider is unavailable.
- [ ] 6.2 Implement CPU fallback on accelerator initialization and mid-track inference failure. Use deterministic failures to verify only the failed segment is retried, completed output order holds, the CPU session remains in use, and a CPU inference failure reaches the caller.
- [ ] 6.3 On compatible native hosts, exercise Core ML and DirectML with runtime evidence of actual provider execution. Record selection, provider used, and any fallback so CPU results are not reported as acceleration.

## 7. Prove parity and close the core-only change

- [ ] 7.1 Run full CPU file-to-file parity against the current Python worker using identical assets and predeclared budgets. Compare structure, PCM around boundaries and the last frames, source tag values, and cover bytes.
- [ ] 7.2 Run the feature-enabled real-model tests on Linux x86-64, Windows x86-64, macOS arm64, and macOS x86-64. Record tested versions and platform results. Run default `cargo test --workspace --locked` without adding inference provisioning to sibling crates.
- [ ] 7.3 Document how callers load assets, select providers, use a model repeatedly, and run the core test suite with local runtime/model paths. Validate examples from the documented commands and distinguish validated provider coverage from a fallback-only run.
- [ ] 7.4 Run formatting, lint, and tests, and update the repository graph after implementation. Review the diff for the core-only boundary. Verify the Python worker, standalone CLI proposal, CLI/TUI/binding code, applications, model files, and release workflows are untouched.
- [ ] 7.5 Review the history for small Conventional Commits made after each verified implementation slice. Confirm lockfile and tests travel with their owning changes and run strict OpenSpec validation before archiving the completed change.
