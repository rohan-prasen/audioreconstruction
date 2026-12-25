# Changelog

## 2.0.2

- Fix MP3 decoding on Linux: the wheel now bundles libsndfile 1.2.2 built
  from source instead of AlmaLinux 8's 1.0.28, which predates MP3 support
  and made every MP3 input fail to open. The publish smoke test now runs a
  real MP3 through `setup`, `doctor` and `enhance` on every OS, `doctor`
  reports MP3 decode support explicitly, and file-open errors now include
  libsndfile's own explanation.
- Fix output level: reconstruction now restores the input's original peak
  after peak-normalising for the model, so quiet tracks no longer come
  out much louder than the source.

## 2.0.1

- Fix TUI banner spacing so the full frame remains visible.

## 2.0.0

**Complete native Rust rewrite packaged via Maturin + PyO3.** The `audioreconstructor`
PyPI package is now built directly from the Rust workspace (`crates/core`, `crates/tui`,
`crates/cli`, and `crates/python-bindings`) as a single `abi3-py39` native Python
extension with a minimal Python CLI entrypoint (`audioreconstructor` and
`python -m audioreconstructor`).

### Measured Changes (v1.3.0 → v2.0.0)

| Dimension | v1.3.0 (Python + PyInstaller) | v2.0.0 (Rust + Maturin/PyO3) |
| --- | --- | --- |
| Third-party Python dependencies | `3` (`click`, `rich`, `certifi`) | **`0`** (`dependencies = []`) |
| Python CLI package source | 6 files, 917 lines (~30.4 KB) | **2 files, 30 lines (~0.9 KB)** |
| Inference runtime architecture | PyInstaller Python + SciPy subprocess spawned per file | **In-process native Rust ONNX engine (`crates/core`)** |
| Folder batch model loading | Reloaded Python/ONNX subprocess on every file | **Single ONNX session loaded once and reused across batch** |
| SciPy / Fortran binary dependency | Required (caused macOS 26/27 `_spropack` dyld crashes) | **Eliminated** (native Rust Kaiser-windowed sinc resampler) |
| Terminal UI engine | Python Rich + Click progress panels | **Inline Ratatui Codex-style TUI (`crates/tui`) with Braille logo banner & shimmer** |

### Head-to-Head Benchmark (macOS Apple Silicon, 10 s 128 kbps Stereo MP3)

Measured on the same machine, model (`model.onnx`), and ONNX Runtime (`1.20.1`) against
the raw Python ONNX inference engine (`audioreconstruction_onnx.inference`, excluding
v1.3.0's additional PyInstaller self-extraction overhead):

| Workload | Python ONNX (`v1.x` engine) | Rust `v2.0.0` (PyO3) | Result |
| --- | --- | --- | --- |
| CLI startup (`--version` / import) | `381 ms` · `110 MB` RSS | **`20 ms` · `19 MB` RSS** | **19.1× faster**, **5.8× less RAM** |
| Single track (`--provider cpu`) | `2.75 s` · `714 MB` RSS | **`2.37 s` · `671 MB` RSS** | **1.16× faster**, **−43 MB RSS** |
| Single track (`--provider auto` / CoreML) | `2.39 s` · `1,478 MB` RSS | **`1.98 s` · `1,389 MB` RSS** | **1.21× faster**, **−89 MB RSS** |
| 3-track folder batch (`--provider cpu`) | `8.25 s` (3 procs) · `716 MB` RSS | **`7.03 s` (1 session) · `671 MB` RSS** | **1.17× faster**, **−45 MB RSS** |
| 3-track folder batch (`--provider auto` / CoreML) | `7.08 s` (3 procs) · `1,489 MB` RSS | **`5.34 s` (1 session) · `1,407 MB` RSS** | **1.33× faster (−25% wall time)**, **−82 MB RSS** |
| Waveform & metadata fidelity | `441,000` samples | **`441,000` samples, `max_diff = 0.00000` (`173.3 dB` SNR), ID3→Vorbis preserved** | **Bit-exact parity** |

### Highlights

- **Streamlined `enhance` ergonomics.** Both `--input` and `--output` are now optional:
  `audioreconstructor enhance song.mp3` writes `song_reconstructed.flac` right next to
  the source file. Passing a directory positionally prints direct guidance to use
  `--folder`.
- **In-process Rust reconstruction & exact metadata preservation.** Audio decoding,
  resampling, ONNX inference, and ID3/MP4/Vorbis → FLAC metadata copying run in-process
  in `crates/core` with GIL release (`py.detach`) and automatic accelerator fallback
  (`CoreML`/`DirectML` → `CPU`).
- **Codex-CLI-style inline TUI.** Renders the Audioreconstructor emblem from
  `public/dark-logo.svg` as a 26×6 Unicode Braille rounded banner with a brief one-shot
  intro shimmer sweep, live segment progress bars, rotating audiophile copy, honest
  amber fallback/metadata notices, and automatic degradation for narrow terminals,
  `NO_COLOR`, `REDUCED_MOTION`, and non-TTY pipes.
- **Native versioned caching & diagnostics.** `setup` and `doctor` run natively in
  Rust with streaming SHA-256 verification, atomic cache writes, transient retry/backoff,
  and an in-process synthetic stereo self-test.

### Breaking Changes

- **Folder output naming & tree layout:** `enhance --folder <DIR>` now writes to sibling
  `<DIR>_enhanced/` with `_enhanced` appended to nested subfolders and
  `_reconstructed.flac` appended to filenames (previously `<DIR>/enhanced/` with
  `<stem>.flac`).
- **Platform-specific wheels:** `audioreconstructor` now distributes compiled platform
  wheels (`abi3-py39`, Python `>=3.10`) instead of a universal pure-Python wheel.
- **Removed legacy Python internals:** The private `audioreconstructor.{app,cli,batch,ui}`
  modules and Click/Rich/PyInstaller subprocess launcher have been removed. Use the CLI
  script (`audioreconstructor`), `python -m audioreconstructor`, or
  `audioreconstructor.run_cli(argv)`.
- **Release assets:** `setup` downloads the lightweight platform ONNX Runtime shared
  library (`libonnxruntime-*` / `onnxruntime-*`) alongside `model.onnx` and `config.json`
  instead of a standalone PyInstaller executable.

## 1.3.0

**Fixed macOS 26/27 native runtime crash.** On macOS 26/27 (Tahoe / "Golden Gate"), the
runtime self-test failed to load bundled SciPy Fortran extensions
(`dlopen ... _spropack ...: section '__DATA/__thread_bss' has a zero-fill section type, but
offset field is not zero`). The cause is macOS 26/27's stricter dyld validation rejecting
SciPy ≤1.15.x binaries; older macOS tolerated them, which is why some machines were
unaffected. The native binary is now built on **Python 3.12 with SciPy ≥1.16**, whose
extensions load cleanly on current macOS. (The 1.2.2 `scipy.signal` narrowing alone could not
fix this, because Python 3.10 caps SciPy at the broken 1.15.x.)

## 1.2.2

**Fixed macOS runtime self-tests.** The native bundle now includes only the
`scipy.signal` modules used for resampling instead of unrelated SciPy sparse
extensions. This avoids a malformed `_spropack` Mach-O library that macOS
rejects on Apple Silicon.

## 1.2.1

**Reliable HTTPS downloads.** `setup` now verifies release downloads against the bundled
certifi CA store instead of the interpreter's system trust store. This fixes
`CERTIFICATE_VERIFY_FAILED: unable to get local issuer certificate` on macOS and other
environments that lack a configured CA store — the platform-independent trust set pip uses.

**Clearer self-test failures.** When `doctor`'s runtime self-test fails, it now surfaces the
native binary's real error output instead of PyInstaller's generic "Failed to execute
script" banner, so the actual cause is visible.

**Fixes.** The reported package version is now derived from installed metadata (it can no
longer drift from the release version), and unused launcher code was removed.

## 1.2.0

**macOS support.** The CLI now runs on macOS, on both Apple Silicon (arm64) and Intel
(x86_64). `setup` downloads the matching native binary
(`audioreconstructor-macos-amd64` / `audioreconstructor-macos-intel`) and caches it
under `~/Library/Caches/audioreconstructor/<version>`. When Python runs under Rosetta 2
on an Apple Silicon machine, the CLI detects the translation and still installs the
native arm64 binary.

**Core ML provider.** `enhance --provider coreml` is now accepted; on macOS the default
`auto` provider tries Core ML first and falls back to CPU.

Note: releases 1.1.0 and earlier ship no macOS assets — macOS requires version 1.2.0 or
later.

## 1.1.0

**New UI.** The CLI has been restyled around a clean, Spotify-inspired design system —
a single green accent (`#1DB954`) over a calm white/grey palette, with red reserved for
errors. The header, per-file progress bars, and result/summary panels now read as one
consistent, low-noise interface.

**Added retry logic.** Asset downloads during `audioreconstructor setup` now retry
automatically on transient network failures (connection resets, timeouts, and 5xx
responses) with linear backoff. Permanent errors such as a missing asset (4xx) still fail
fast without wasted retries, so a flaky connection no longer means starting setup over.

## 1.0.1

- Rebuilt the CLI with Click subcommands (`setup`, `doctor`, `enhance`) and a Rich TUI.
- Added `enhance --folder` for recursive batch reconstruction into a mirrored
  `<folder>/enhanced/` tree.
- Fixed the native runtime's progress protocol leaking raw `PROGRESS`/`DONE` lines to the
  terminal; it now drives a live progress bar.
