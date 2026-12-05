# Python reconstruction reference

The reference is `packages/onnx/inference.py` at repository commit
`d8aa540971efe1dca72b5b7aec28616e754d583e`.

| Asset | SHA-256 |
| --- | --- |
| `packages/onnx/exported/model.onnx` | `b08db07825ebb164a927e9ef50dc5e566d1c13c0515af039fc2350b7a523c379` |
| `packages/onnx/exported/config.json` | `e0f04977e97339ed3b344acd0df48d15377e922b83402016ec6c5ccecfff2ab6` |

The CPU session reports float32 tensors named `audio` and `audio_out`, both
shaped `[1, 2, 131072]`. The config specifies 44,100 Hz. SoundFile writes
PCM_16 FLAC by default.

Verified on macOS arm64 with Python 3.12.15, ONNX Runtime 1.20.1,
NumPy 2.5.5, SciPy 1.18.1, SoundFile 0.14.0 (libsndfile 1.2.2),
and Mutagen 1.48.1.

```sh
python -m audioreconstruction_onnx.inference \
  --model packages/onnx/exported/model.onnx \
  --config packages/onnx/exported/config.json \
  --provider cpu --self-test
```

Result was `PROGRESS 100`, a benign diagnostic about the synthetic WAV's
absent ID3 tags, a completed FLAC, and `SELF-TEST PASS`.

## Deterministic fixtures

Run `python crates/core/tests/reference.py /path/to/scratch-directory` with
FFmpeg available to regenerate the inputs, two CPU runs, and their
`reference.json` report. The signal is a deterministic sum of channel-specific
tones. Tag and codec fixtures were generated with FFmpeg 9.1 and the versions
above. Compare a candidate with the same generated files.

Both Python runs produced identical decoded PCM for all eleven fixtures.
Every output is stereo at 44,100 Hz with PCM_16 samples.

| Input | Expected frames | Maximum PCM error (counts) | RMS PCM error (counts) |
| --- | ---: | ---: | ---: |
| `exact.wav` | 131072 | 0 | 0 |
| `tail.wav` | 131073 | 0 | 0 |
| `stereo-48k.wav` | 2206 | 1 | 0.125 |
| `wide-32k.flac` | 1700 | 1 | 0.125 |
| `odd-rate.wav` | 837 | 1 | 0.125 |
| `silent-mono.wav` | 7 | 0 | 0 |
| `tagged.mp3` | 2206 | 1 | 0.125 |
| `id3v1.mp3` | 2206 | 1 | 0.125 |
| `id3v23.mp3` | 2206 | 1 | 0.125 |
| `vorbis.ogg` | 2206 | 1 | 0.125 |
| `opus.opus` | 2206 | 1 | 0.125 |

Use exact comparisons when resampling is bypassed. For resampled fixtures,
allow one PCM count for quantization-boundary crossings from equivalent
float32 polyphase arithmetic. The RMS bound limits those crossings to at most
1.5625% of sample values. Compare frame counts and positions exactly, including
the samples at the segment boundary and the final frame.

The tagged MP3 keeps the Unicode title, track `3/10`, disc `1/2`, album, and artist value
joined with a NUL. The front cover is selected as a PNG with description
`front` and SHA-256
`f7eb6b342605e8216ba4879b8241900e954ac2855a0973a2a848bdc85086448a`.
The standard described comment frame is omitted by the reference. The ID3v1
MP3 carries title, album, artist, and date. Its comment is also omitted when
Mutagen interprets the trailer as ID3 frames.

The ID3v2.3 MP3 carries the compound genre value `Rock` plus `Nu-Breakz`
and the legacy timestamp `2000-09-18 04:59:00`.

The local reference decoder accepted Ogg Vorbis and Ogg Opus (2,401 frames
each). The raw AAC and AAC-in-M4A probes were rejected by libsndfile.

## Rust runtime compatibility

The macOS arm64 spike used the Rust ort binding's API 20 with the same
ONNX Runtime 1.20.1 shared library as the Python worker. It loaded the
current model, checked its tensor contract, and reconstructed one segment
on CPU. The runtime's [official wheel artifacts](https://pypi.org/project/onnxruntime/1.20.1/#files)
include Linux x86-64, Windows x86-64, and a macOS universal2 build. Native
execution on the other platforms remains a separate integration check.

The native audio dependency is libsndfile 1.2.x (LGPL-2.1-or-later),
linked from the host. The Rust libsndfile bindings, ID3 parser and FLAC
metadata library are MIT-licensed.

The full Rust CPU conversion passed all eleven PCM and metadata comparisons
on macOS arm64 with ORT 1.20.1 and libsndfile 1.2.2. The exact-rate fixtures
matched sample for sample. The largest observed resampled difference was one
PCM16 count, and the highest RMS error was 0.054233 counts on the 32 kHz FLAC.

| Platform | Evidence |
| --- | --- |
| macOS arm64 | Real-model CPU suite and Python parity passed. The ORT trace recorded four Core ML node events. |
| macOS x86-64 under Rosetta | Real-model CPU suite passed. The Intel Python reference and the Intel Rust runner matched on every decoded sample and metadata check for all eleven fixtures. |
| Linux x86-64 (Kiri emulation & GitHub Actions `ubuntu-24.04`) | Real-model CPU suite passed using the official Linux ORT and libsndfile shared libraries; `Auto` provider selection verified on `ubuntu-24.04` (`Provider::Cpu`, no fallback). |
| Windows x86-64 (GitHub Actions `windows-2025`) | Default `cargo test --workspace --locked`, feature-enabled real-model CPU suite (17 unit tests + `reconstructs_reference_files`, including Windows destination replacement and alias protection), and Python parity passed on Windows NT 10.0.26100.0 (`rustc 1.100.1`, Python 3.12.16, ORT 1.20.1, vcpkg `libsndfile 1.2.2`). Ten of eleven fixtures matched sample for sample; `opus.opus` had max PCM error 1 count (RMS 0.054282) and all metadata matched. With `onnxruntime-directml 1.20.1`, `Auto` attempted `DmlExecutionProvider` (reaching `dml_provider_factory.cc(491)`, `C0262002 Specified display adapter handle is invalid` on the headless `Microsoft Hyper-V Video` adapter), recorded `ProviderFallback { attempted: DirectMl }`, and fell back to `Provider::Cpu` for real-model inference (recorded as fallback-only, not DirectML acceleration). |
