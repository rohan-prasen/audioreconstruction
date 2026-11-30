# onnx

Exports the generator to ONNX and runs inference on it without PyTorch — built so the
audio-enhancement model can be embedded in third-party apps (e.g. an Electron music
player) without shipping a ~200MB+ PyTorch install to every end user.

**Why ONNX instead of PyTorch/safetensors:** the generator (28.2M params, pure
`Conv1d`/`ConvTranspose1d`/`BatchNorm1d`/`LeakyReLU`/`Tanh` + one residual add) has no
export blockers, and ONNX Runtime's CPU wheel is ~15-30MB versus PyTorch's ~200MB+ —
that's what makes a "download and run" UX viable for end users who don't have Python.

---

## Getting the model

The exported model (`model.onnx` + `config.json`) is committed straight into this repo
under `packages/onnx/exported/`, tracked via **git-lfs** (see `.gitattributes`) — it is **not**
hosted on HuggingFace. Cloning the repo is enough to get it:

```bash
git clone git@github.com:rohan-prasen/audioreconstruction.git
cd audioreconstruction
```

If `git-lfs` wasn't installed/initialized before cloning, `packages/onnx/exported/model.onnx`
will check out as a small text pointer instead of the real ~112.6 MB file. Fix with:

```bash
git lfs install   # once per machine
git lfs pull       # fetches the real LFS objects for an already-cloned repo
```

You only need to run `export.py` yourself if you're retraining the model or want to
regenerate/verify the ONNX export locally — otherwise skip straight to
[Run inference](#2-run-inference).

---

## Two scripts, two audiences

| Script | Who runs it | Needs PyTorch? |
|---|---|---|
| `export.py` | You, once per model version, in this repo's dev environment | Yes |
| `inference.py` | The end-user-facing app (or you, to test) | **No** — only `requirements.txt` |

`export.py` converts a trained PyTorch checkpoint into `model.onnx` +
`config.json`. `inference.py` is what actually ships — a standalone CLI that
takes an MP3 and produces an enhanced FLAC using only `onnxruntime` + a few small
pure-Python libraries.

---

## 1. (Re-)export a checkpoint to ONNX

From the repo root, with the dev environment installed (`onnx`/`onnxruntime` are part
of the `dev` dependency group, installed by default):

```bash
uv sync --locked
uv run python -m audioreconstruction_onnx.export --checkpoint packages/model/checkpoints/best
```

| Flag | Default | Description |
|------|---------|-------------|
| `--checkpoint` | `packages/model/checkpoints/best` | Directory containing `generator.safetensors` + `config.json` |
| `--output` | `packages/onnx/exported` | Where to write `model.onnx` + `config.json` |
| `--opset` | 18 | ONNX opset version |
| `--skip-verify` | off | Skip the PyTorch-vs-ONNX parity check |

This:
1. Loads the generator the same way `packages/model/evaluate.py` does.
2. Exports it with a **fixed input shape** `(1, 2, 131072)` — the model is only ever
   called on 131072-sample (~2.97s) chunks; chunking happens outside the model, not
   inside `forward()`, so there's no need for dynamic axes.
3. Runs one sample through both the PyTorch model and the exported ONNX model and
   compares outputs (`PASS`/`FAIL` printed, non-zero exit on failure — this is the
   parity check `--skip-verify` disables).
4. Prints the `git add`/`git commit` commands to publish the result (git-lfs uploads
   the actual binary content transparently on `git push`, per `.gitattributes` — no
   separate hosting step).

Expect a `model.onnx` of ~112.6 MB (fp32, same 28.2M params as the safetensors
checkpoint — ONNX export doesn't quantize or shrink weights on its own) and a
`PASS` with `max abs diff` at or near `0.000000`.

---

## 2. Run inference

This is the one that matters for embedding — it never imports `torch`.

**Install its own, much smaller, dependency set** (do this in whatever environment
will actually run it — a fresh venv, a bundled Python, etc., not necessarily this
repo's main `.venv`):

```bash
pip install -r packages/onnx/requirements.txt
```

**Convert a file:**

```bash
python packages/onnx/inference.py \
  --model packages/onnx/exported/model.onnx \
  --config packages/onnx/exported/config.json \
  --input song.mp3 \
  --output song_enhanced.flac
```

(Or, from this repo's own dev environment: `uv run python -m audioreconstruction_onnx.inference ...`.)

**Self-test** (no real audio file needed — generates synthetic noise, runs the full
pipeline end-to-end, and asserts the output is sane):

```bash
python packages/onnx/inference.py \
  --model packages/onnx/exported/model.onnx \
  --config packages/onnx/exported/config.json \
  --self-test
```

| Flag | Default | Description |
|------|---------|-------------|
| `--model` | *(required)* | Path to `model.onnx` |
| `--config` | *(required)* | Path to the matching `config.json` |
| `--input` | — | Source audio file (required unless `--self-test`) |
| `--output` | — | Destination `.flac` path (required unless `--self-test`) |
| `--provider` | `auto` | `auto` \| `cpu` \| `directml` \| `coreml` — see below |
| `--self-test` | off | Round-trip a synthetic sample instead of a real file |

What it does, matching `packages/model/evaluate.py`'s pipeline exactly:
1. Reads the input with `soundfile` (libsndfile decodes MP3 directly — no ffmpeg needed).
2. Coerces to the model's channel count (mono → stereo duplication, extra channels dropped).
3. Resamples to 44100 Hz with `scipy.signal.resample_poly` if needed (most MP3s are
   already 44100 Hz, so this path rarely triggers).
4. Peak-normalizes (divides by max absolute sample).
5. Splits into non-overlapping 131072-sample chunks (last chunk zero-padded), runs each
   through the ONNX session, truncates padding, concatenates — **no overlap-add/crossfade**,
   same as the reference PyTorch implementation.
6. Writes the result as FLAC via `soundfile`.
7. Copies ID3 tags (title/artist/album/genre/etc.) and cover art from the source MP3
   onto the output FLAC's Vorbis comments via `mutagen` — without this step every
   enhanced track would lose its metadata in a music player's library view.

### Execution providers (`--provider`)

`auto` (the default) picks the best zero-install option per platform:

| Platform | Provider tried first | Falls back to |
|---|---|---|
| Windows | `DmlExecutionProvider` (DirectML — any DX12 GPU, no CUDA install needed) | CPU |
| macOS | `CoreMLExecutionProvider` | CPU |
| Linux | CPU only | — |

Linux has no zero-install GPU option here (CUDA on Linux requires the user to already
have matching CUDA/cuDNN runtime libraries, which can't be bundled blind) — this is a
deliberate v1 scoping decision, not an oversight. If session creation or the first
inference call fails on a non-CPU provider, the script automatically rebuilds the
session with `CPUExecutionProvider` and continues — no crash, no manual fallback needed.

### stdout / stderr contract

This is the interface a calling application (e.g. an Electron main process spawning
this as a subprocess) should parse:

| Stream | Format | Meaning |
|---|---|---|
| stdout | `PROGRESS <0-100>` | Emitted once per chunk processed |
| stdout | `DONE <output_path>` | Success, followed by exit code `0` |
| stderr | `ERROR <CODE> <message>` | Failure, followed by a non-zero exit code |

Error codes:

| Code | Exit | Meaning |
|---|---|---|
| `MODEL_NOT_FOUND` | 3 | `--model` or `--config` path doesn't exist |
| `INPUT_READ_FAILED` | 2 | Input file missing, corrupt, or an unsupported format |
| `ORT_INIT_FAILED` | 4 | onnxruntime couldn't initialize even the CPU provider |
| `GENERIC` | 1 | Anything else |

---

## Files in this directory

| File | Purpose |
|------|---------|
| `export.py` | Dev-only: PyTorch checkpoint → `model.onnx` + `config.json`, with parity verification |
| `inference.py` | Shipped, torch-free: MP3 → enhanced FLAC using onnxruntime |
| `requirements.txt` | Pinned dependencies for `inference.py` only (not this repo's main install) |
| `audioreconstructor.spec` | PyInstaller specification for the standalone Linux/Windows/macOS executable |
| `cli/` | Independent PyPI launcher project for `pip install audioreconstructor` |
| `manifest.json` | Release-asset schema/template; generate the final version alongside the release assets |
| `exported/` | `model.onnx` + `config.json` — **committed to the repo via git-lfs**, not gitignored; this is the actual shipped model, not a build artifact to regenerate-and-discard |

### Publishing the `audioreconstructor` CLI

The PyPI package is a universal, dependency-free launcher. It does not use a Python
post-install hook; users explicitly download the native runtime and model by running
`audioreconstructor --setup` after installation.

Build the Linux and Windows PyInstaller executables on their target operating systems.
From `packages/onnx/`, the specification produces `dist/audioreconstructor` on Linux/macOS and
`dist/audioreconstructor.exe` on Windows.

The six native executables are built by the matrix workflow. Dispatch it and download
the aggregated release artifact:

```bash
gh workflow run build-matrix-deploy.yml
gh run watch
gh run download <run-id> -D release-assets
```

(End users are unaffected by the execute bit — `audioreconstructor setup` chmods the
binary after download.)

For a release, the workflow prepares a directory containing these eight files:

```text
audioreconstructor-linux-amd64
audioreconstructor-linux-x86
audioreconstructor-windows-amd64.exe
audioreconstructor-windows-x86.exe
audioreconstructor-macos-amd64
audioreconstructor-macos-intel
model.onnx
config.json
```

The executable asset names must remain platform-tagged because a GitHub Release cannot
contain two assets with the same name. Generate a matching manifest after all six
executables are present:

```bash
python packages/cli/tools/generate_manifest.py \
  --version 1.2.0 \
  --assets-dir release-assets
```

Create the GitHub Release tag `audioreconstructor-v1.2.0` and upload the eight assets
plus the generated `manifest.json`. The matrix workflow performs this upload for a
published release. Build and check the PyPI wheel separately:

```bash
uv build packages/cli
twine check packages/cli/dist/*
twine upload packages/cli/dist/*
```

Publish the GitHub Release before uploading the corresponding PyPI version so setup
can resolve every asset immediately. The source `packages/onnx/manifest.json` records the model
and config hashes; generate the release copy to add the two final executable hashes.
