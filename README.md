# audioreconstruction

[![Publish audioreconstructor to PyPi](https://github.com/rohan-prasen/audioreconstruction/actions/workflows/publish-pypi.yml/badge.svg)](https://github.com/rohan-prasen/audioreconstruction/actions/workflows/publish-pypi.yml)
[![PyPI Version](https://img.shields.io/pypi/v/audioreconstructor?logo=python&logoColor=white&label=PyPI&color=3776AB)](https://pypi.org/project/audioreconstructor/)
[![GitHub stars](https://img.shields.io/github/stars/rohan-prasen/audioreconstruction?logo=github&color=yellow)](https://github.com/rohan-prasen/audioreconstruction/stargazers)
[![Hugging Face](https://img.shields.io/badge/Hugging%20Face-model-FFD21E?logo=huggingface&logoColor=black)](https://huggingface.co/rohanprasen-kedari/audioreconstruction)
![License](https://img.shields.io/badge/license-MIT-green)
![Python](https://img.shields.io/badge/python-3.10--3.13-3776AB?logo=python&logoColor=white)

**Give your old MP3s a second listen.**

Pick a track you haven’t played in years. `audioreconstruction` uses a trained model to estimate detail lost during MP3 compression and saves the result as FLAC, ready to compare with the copy you know.

Try it for free in your browser or run it locally from the command line.

**[Try in your browser](https://app.audioreconstruction.dev)** · **[Run locally with the CLI](#quick-start-cli)**

**Input:** MP3 (128 / 256 / 320 kbps) &nbsp;|&nbsp; **Output:** FLAC &nbsp;|&nbsp; **Audio:** stereo, 44.1 kHz

> FLAC is just the container. A bigger file is not recovered quality — the
> model *estimates* detail MP3 discarded; it cannot get the original back.
> The benchmark below shows exactly where that estimate helps and where it
> doesn't.

## Hear it first

12-second excerpts from the original **v1** benchmark: 128 kbps MP3 in,
reconstruction out, gain-matched to the original level for a fair listen.

| Track | MP3 input (128 kbps) | Reconstructed FLAC |
| ----- | -------------------- | ------------------ |
| Mozart — Symphony No. 40, I. Molto allegro (Musopen Symphony, public domain) | [MP3](media/samples/clips/mozart40_128_before.mp3) | [FLAC](media/samples/clips/mozart40_128_after.flac) |
| Bach — Goldberg Variations, Aria (Kimiko Ishizaka, CC0) | [MP3](media/samples/clips/goldberg_128_before.mp3) | [FLAC](media/samples/clips/goldberg_128_after.flac) |

Then try your own file: **[in the browser](https://audioreconstruction.vercel.app)**
or `pip install audioreconstructor` ([Quick Start](#quick-start-cli)).

## Reconstruction quality — the honest numbers

### v2 · Stage 2.6

**At 128 kbps, v2 moved every full song closer to the original waveform.**
The improvement was small. Across 48 MoisesDB validation songs, the mean
gain was **0.123 dB**. Across six Wikimedia recordings, it was **0.015 dB**.
At higher bitrates the results were mixed.

[Model and weights](https://huggingface.co/rohanprasen-kedari/audioreconstruction/tree/main/v2) ·
[Full-song scores](packages/benchmarks/results/v2/full-songs.json) ·
[Reproduce the excerpt benchmark](packages/benchmarks/README.md#reproduce-the-v2-benchmark)

**Full songs** · Each cell shows the mean change in SI-SDR against the
decoded MP3, followed by the number of songs that improved. Both versions
of each song were scored against the same lossless recording.

| Source MP3 | MoisesDB · 48 songs | Wikimedia · 6 songs |
| ---------- | ------------------: | ------------------: |
| 128 kbps   | **+0.1234 dB** (48/48) | **+0.0151 dB** (6/6) |
| 256 kbps   | −0.000069 dB (32/48) | −0.0121 dB (0/6) |
| 320 kbps   | +0.0050 dB (36/48) | −0.0175 dB (0/6) |

**Public excerpts** · We ran the released ONNX model on seconds 60–90
of those same six Wikimedia recordings. Each pair shares one MP3 decode.
Higher SI-SDR means a closer waveform. Lower gain-matched log-spectral
distance (LSD) means a closer spectrum.

| Source MP3 | MP3 SI-SDR | v2 SI-SDR | MP3 LSD | v2 LSD |
| ---------- | ---------: | --------: | ------: | -----: |
| 128 kbps   | 25.877 dB | **25.887 dB** | 4.23 dB | **4.19 dB** |
| 256 kbps   | 37.774 dB | 37.761 dB | 2.35 dB | **2.17 dB** |
| 320 kbps   | 40.654 dB | 40.640 dB | 1.93 dB | **1.80 dB** |

Mean spectral distance fell at all three rates. At 256 and 320 kbps,
most of that gain came from [one chiptune track](packages/benchmarks/results/v2/results.md).
Mean SI-SDR fell slightly at both rates, so v2 missed our no-regression
target there.

> These tracks informed model selection. The scores measure fidelity,
> and a blind listening test would be needed to establish preference.
> The clips above and the published CLI results below use v1. The two
> runs have different MP3 baselines, so compare each model with its own input.

<details>
<summary><strong>v1 · Published CLI benchmark and listening samples</strong></summary>

The original CLI reconstruction scored below its input on mean SI-SDR
at all three bitrates. At 128 kbps it restored high-frequency energy
where MP3 filtering removed it, without recovering the exact waveform.

Mean over six 30-second excerpts (classical piano/orchestra/choir, jazz, chiptune/electronic, modern orchestral) (per-track values in
[`packages/benchmarks/results/results.md`](packages/benchmarks/results/results.md),
raw data in `results.json` next to it). SI-SDR is gain-free waveform
closeness (higher = closer); LSD is log-spectral distance after gain
matching (lower = closer). Every number is scored against the lossless
excerpt after sample-accurate time alignment, with the MP3 baseline beside
the reconstruction — the comparison the old version of this section omitted.

| Source MP3 | MP3 SI-SDR | Recon SI-SDR | MP3 LSD | Recon LSD |
| ---------- | ---------: | -----------: | ------: | --------: |
| 128 kbps   |   28.53 dB |     27.98 dB | 4.02 dB |   3.75 dB |
| 256 kbps   |   41.85 dB |     36.17 dB | 2.10 dB |   2.02 dB |
| 320 kbps   |   46.50 dB |     37.42 dB | 1.58 dB |   1.61 dB |

Plain SNR (no gain adjustment, `audioreconstructor` 2.0.2 fed the MP3
files directly): mean MP3 SNR 22.93 / 41.93 / 46.58 dB at 128/256/320
kbps vs reconstruction 24.49 / 30.79 / 31.34 dB — +1.56 dB mean delta
at 128 kbps, −11.14 / −15.24 dB at 256/320 kbps. Residual analysis
(`results.json`): at 128 kbps the predicted residual correlates 0.61
with the true lossless-minus-MP3 residual; at 256/320 kbps correlation
is ~0.00 — the model adds uncorrelated detail to near-transparent
inputs. Level is preserved, no clipped samples, quiet-passage noise
floor within −0.33…+0.42 dB of the reference.

**Where the estimate does something measurable — 16–20 kHz energy at
128 kbps** (gain-matched, dB relative to the lossless excerpt; 0 = same
energy as the original):

| Track | MP3 input | Reconstructed |
| ----- | --------: | ------------: |
| Goldberg Variations (piano) | −6.48 dB | −0.47 dB |
| Mozart Symphony No. 40 (orchestra) | −18.10 dB | −7.16 dB |
| Palestrina, Missa Papae Marcelli (choir) | −6.49 dB | −5.84 dB |

But 16–20 kHz residual coherence is only 0.05 at 128 kbps: the added
high frequencies have roughly the right amount of energy, not the right
waveform (and on the jazz track the model overshoots HF energy badly —
per-track band data in `results.json`). Estimated, not recovered —
exactly what the first line of this README says.

<details>
<summary>Methodology (reproduce it yourself)</summary>

- **Sources (rights-cleared, SHA-256 verified):**
  [Goldberg Variations Aria, Kimiko Ishizaka, CC0](https://commons.wikimedia.org/wiki/File:Goldberg_Variations_BWV_988_01_Aria.flac),
  [Mozart Symphony No. 40 I, Musopen Symphony, public domain](https://commons.wikimedia.org/wiki/File:Mozart_-_Symphony_No._40_in_G_minor,_K550_-_I._Molto_allegro_(Musopen_Symphony).flac),
  [Palestrina Missa Papae Marcelli Kyrie, CC0](https://commons.wikimedia.org/wiki/File:Missa_Papae_Marcelli_-_I._Kyrie.flac),
  [Speakeasy jazz, CC BY-SA 4.0](https://commons.wikimedia.org/wiki/File:Speakeasy.flac),
  [Drozerix chiptune, CC0](https://commons.wikimedia.org/wiki/File:Drozerix_-_4_RNDD!.flac),
  [Scott Buckley — Song Of The Forge, CC BY 4.0](https://commons.wikimedia.org/wiki/File:Scott_Buckley_-_Song_Of_The_Forge.oga).
  Fixed 30 s excerpt from 1:00 in each, resampled to 44.1 kHz stereo
  (the mono Palestrina recording is duplicated to both channels).
- **Encode:** ffmpeg/libmp3lame CBR 128/256/320 kbps, 44.1 kHz stereo.
  **Reconstruct:** the published `audioreconstructor` 2.0.2 CLI fed the
  MP3 files directly, exactly as a user runs it; the MP3 baseline is
  scored from an ffmpeg decode of the same files.
- **Scoring:** FFT cross-correlation alignment (±100 ms) before every
  metric; SNR, SI-SDR, LSD and per-band energy/error from
  [`packages/benchmarks/metrics.py`](packages/benchmarks/metrics.py).
  No PESQ headline: PESQ is a 16 kHz mono *speech* metric and discards
  the frequencies this project estimates. No "spectrogram similarity %":
  the old metric flattened stereo channels together and reported >99%
  for audibly different audio, so it was removed.
- **Reproduce:**
  `uv run python -m benchmarks.run_benchmark --workdir /tmp/audio-bench`
  regenerates the table and `results.json` (reconstructions are cached
  in the workdir; add `--mlflow` (needs `pip install mlflow`) to log the run locally).
  `uv run python -m benchmarks.make_listening_test --excerpts
  /tmp/audio-bench/excerpts --out /tmp/listening-test` builds a blind
  ABX kit from the same excerpts.

</details>

**Limitations, plainly:** six excerpts, one per track, still no
pop/rock vocals; whether any source was in the training set is unknown
(treat as not held out); no controlled listening test yet (kit above),
so "sounds better" is unproven either way; and at 256 kbps and above
these results say keep your MP3.

</details>

---

## Contents

- [Reconstruction quality](#reconstruction-quality--the-honest-numbers) — metrics + before/after audio
- [Pick your path](#pick-your-path) — three ways to use the project
- [Quick Start (CLI)](#quick-start-cli) — reconstruct a file in 3 commands
- [How It Works](#how-it-works) — the GAN model, in brief
- [Repository Map](#repository-map) — what lives where
- [Getting Started (Developers)](#getting-started-developers) — clone, install, run locally
- [Training Your Own Model](#training-your-own-model) — data → train → evaluate → export
- [Evaluation & Audio Metrics](#evaluation--audio-metrics)
- [Deployment](#deployment) — Cloud Run L4 + Azure Blob Storage
- [Development Commands](#development-commands)
- [Key Constraints](#key-constraints)
- [Project Docs](#project-docs) — deeper reading
- [Contributing / Security / License](#contributing)

---

## Pick your path

There are **three independent ways** to use this project. Choose by how much you want to run yourself:

> **Try it now, no install** → open the hosted web app at **[audioreconstruction.vercel.app](https://audioreconstruction.vercel.app)**, drop in an MP3, download the FLAC (Path 2 below).

| Path | For whom | What you run | Needs a GPU? |
| ---- | -------- | ------------ | ------------ |
| **1. CLI (pip)** | Anyone who wants to run it locally | `pip install audioreconstructor` → runs a downloaded ONNX model locally | No |
| **2. Hosted web app** | Non-technical users | Open the site, drop an MP3, download the FLAC | No (runs on our GPU) |
| **3. Self-host / develop** | Contributors & tinkerers | Clone the repo, run the FastAPI server + React frontend, or train the model | Training: yes. Inference: optional |

- **Path 1** ships a standalone [`audioreconstructor`](https://pypi.org/project/audioreconstructor/) PyPI package — no PyTorch, no repo clone, no GPU. See [Quick Start](#quick-start-cli).
- **Path 2** is the React frontend deployed to Vercel (`https://audioreconstruction.vercel.app`), backed by the production API.
- **Path 3** is the full repository. See [Getting Started](#getting-started-developers).

## Quick Start (CLI)

The fastest way to reconstruct audio — no training, no GPU, no repo clone. The
[`audioreconstructor`](https://pypi.org/project/audioreconstructor/) package runs the
downloaded ONNX model locally on CPU or a supported accelerator:

```bash
pip install audioreconstructor
audioreconstructor setup                                       # downloads + verifies model
audioreconstructor enhance --input song.mp3 --output song.flac # single file
audioreconstructor enhance --folder ./songs                    # whole folder (recursive)
audioreconstructor doctor                                      # diagnose environment / cache
```

![CLI demo showing an MP3 reconstructed as FLAC](/media/recordings/cli-demo-v2.gif)

*Reconstructing an MP3 as FLAC from the terminal.*

On first run, `setup` downloads the platform ONNX Runtime shared library, `model.onnx`,
and `config.json` from the matching GitHub Release, verifies each against a SHA-256
manifest, and caches them per-version. Supports 64-bit Linux and Windows, plus macOS
Apple Silicon and Intel.
See [`crates/python-bindings/README.md`](crates/python-bindings/README.md) for usage,
execution providers, and cache locations.

## How It Works

A GAN (Generative Adversarial Network) learns to reverse compression artifacts:

1. **Generator** — a 1D U-Net (~28M params) that predicts high-resolution spectral content from the compressed waveform. It uses a **residual connection** (`output = generator(input) + input`), so it learns the *difference* between lossy and lossless rather than regenerating the whole signal.
2. **Discriminator** — a multi-scale network (~25M params) that enforces perceptual realism by distinguishing real from reconstructed audio.
3. **Training objective** — a weighted sum of three losses:

   | Loss | Weight | What it does |
   | ---- | -----: | ------------ |
   | LSGAN adversarial | 1.0 | Pushes output toward the "real audio" manifold |
   | Multi-scale spectral (STFT @ 512 / 1024 / 2048) | 100.0 | L1 on magnitude + log-magnitude; the main fidelity signal |
   | Feature matching | 10.0 | L1 on the discriminator's intermediate features; stabilizes training |

Inference processes audio in `segment_length` chunks (131072 samples ≈ 3 s). Training uses mixed precision (`torch.amp`) and gradient checkpointing on CUDA.

### Use cases

- Music remastering from low-bitrate sources
- Streaming audio quality enhancement
- Archival recovery of degraded recordings

## Repository Map

```
audioreconstruction/
├── apps/                  # Web app, website, docs and shared UI (pnpm workspace)
├── packages/
│   ├── api/               # Production FastAPI app, Azure uploads and CUDA image
│   ├── backend/           # Local multipart inference server
│   ├── benchmarks/        # Aligned SNR, SI-SDR, LSD, per-band evaluation + reproducible benchmark
│   ├── model/             # PyTorch model, data prep, training and checkpoint export
│   └── onnx/              # ONNX export, torch-free inference and PyInstaller spec
├── crates/                # Rust CLI, core, TUI and PyO3 bindings
├── docs/                  # Contributing, security and agent routing
├── design/                # UI briefs and mockups
├── openspec/              # Change proposals
├── media/                 # Demo GIFs, sample audio and screenshots
├── AGENTS.md              # Agent guide, linked from CLAUDE.md and GEMINI.md
├── PRODUCT.md             # Product intent and target user
└── uv.lock, apps/pnpm-lock.yaml, Cargo.lock
```

### Inference servers

- **`packages/backend/`** is a simple dev server: imports `packages/model/` directly, one request at a time, permissive CORS. Checkpoint path from `CHECKPOINT_DIR` (default `packages/model/checkpoints/v1/best/`). **Not deployed.**
- **`packages/api/`** is the Modal production server. It runs the PyTorch generator and supports dynamically batched inference and pre-signed uploads.
- **`packages/gcp/`** preserves the Cloud Run server, using ONNX Runtime with dynamically batched inference and the same Azure upload flow.

### Pre-signed uploads (production only)

Audio never passes through the GPU container. The browser uploads straight to Azure Blob Storage:

1. `POST /upload-url` → `{uploadUrl, blobName}` — a write-only SAS scoped to one blob, 15 min.
2. Browser `PUT`s the MP3 directly to Azure (header `x-ms-blob-type: BlockBlob`).
3. `POST /model-serve` with `{blobName, filename}` → `{downloadUrl, filename, size}` — a read-only SAS, 1 hour, that saves as `<stem>_reconstructed.flac`.

`blobName` is server-generated and re-validated on arrival (it's used as a temp-file path). The input blob is deleted after processing.

## Getting Started (Developers)

### Prerequisites

- **Python 3.12** (pinned in `.python-version`; the published CLI supports Python 3.10–3.13)
- **Node.js 24** (required by `apps/web`)
- [uv](https://docs.astral.sh/uv/) — Python package manager
- **pnpm** (version specified in `apps/package.json`)
- **Rust and libsndfile** — required to build the native CLI workspace package
- **Git LFS** — required for checkpoint and ONNX weights
- [FFmpeg](https://ffmpeg.org/) — required only for training-data preparation

### Setup

```bash
git clone git@github.com:rohan-prasen/audioreconstruction.git
cd audioreconstruction
git lfs pull

# Python dependencies
uv sync --locked

# Frontend dependencies
pnpm --dir apps install --frozen-lockfile
```

> **Model weights** · Run `git lfs pull` to fetch both [versioned checkpoints](packages/model/README.md#versioned-checkpoints).
> The V1 backend uses `packages/model/checkpoints/v1/best/`. The promoted
> V2 Conformer lives in `packages/model/checkpoints/v2/best/`.
> Hugging Face also hosts [V1](https://huggingface.co/rohanprasen-kedari/audioreconstruction/tree/main/checkpoints/best)
> and [V2](https://huggingface.co/rohanprasen-kedari/audioreconstruction/tree/main/v2).

### Run locally

The Modal API loads the PyTorch checkpoint. To run the Cloud Run implementation locally, [export the ONNX model](packages/gcp/README.md#prepare-the-model-and-run-locally) and follow the [CPU API and worker setup](packages/gcp/README.md#prepare-the-model-and-run-locally).

```bash
# Terminal 1 — API used by the web app
uv run uvicorn api.app:app --reload       # http://localhost:8000

# Terminal 2 — frontend (proxies /api/* to the backend in dev)
pnpm --dir apps dev:web           # http://localhost:5173
```

Set the Azure variables below before testing uploads. To use the multipart API independently, run
`uv run uvicorn backend.main:app --reload`.

See [`apps/web/CLAUDE.md`](apps/web/CLAUDE.md) for the frontend state model, retry/back-off logic, and styling.

## Training Your Own Model

The `packages/model/v1/` pipeline runs as `python -m model.v1.<module>`. CUDA is required for training.

```bash
# 1. Place source FLACs in data/lossless/, then transcode to MP3 (needs FFmpeg)
uv run python -m model.v1.prepare_data            # → data/lossy/{128,256,320}/*.mp3

# 2. Train (defaults: 200 epochs, batch 4, lr 1e-4; saves best by val spectral loss)
uv run python -m model.v1.train
uv run python -m model.v1.train --resume packages/model/checkpoints/v1/runs/epoch_50

# 3. Export generator-only weights (strips discriminator) for distribution
uv run python -m model.v1.export --checkpoint packages/model/checkpoints/v1/best
```

**Data layout:**

```
data/
├── lossless/          # source FLAC files (you provide these)
└── lossy/
    ├── 128/           # auto-generated MP3
    ├── 256/
    └── 320/
```

Files are paired by stem name. Each checkpoint directory holds `generator.safetensors`,
`discriminator.safetensors`, `training_state.pt` (epoch + optimizer state), and `config.json`.
Weights use **safetensors exclusively** (never `.pt` for model weights).

## Evaluation & Audio Metrics

```bash
# Reconstruct and (optionally) score against reference FLACs — single file or directory
uv run python -m model.v1.evaluate --checkpoint packages/model/checkpoints/v1/best --input song.mp3 --output output/
uv run python -m model.v1.evaluate --checkpoint packages/model/checkpoints/v1/best \
  --input data/lossy/128/ --output output/ --reference data/lossless/
```

`evaluate` computes **PESQ** (a speech metric — supplementary only) and **SNR** when references are supplied. The `packages/benchmarks/`
directory holds standalone similarity CLIs (not a pytest suite) for comparing file pairs:

```bash
uv run python -m benchmarks.eval_flac "original.flac" "reconstructed.flac"
uv run python -m benchmarks.eval_mp3  "reference.flac" "compressed.mp3"
```

Lower-level metric modules live alongside them: `snr.py`, `pesq.py`, `lsd.py`,
`mel_ssim.py`, `si_sdr.py`. See [`packages/benchmarks/README.md`](packages/benchmarks/README.md).

## Deployment

### Cloud Run deployment

The [Cloud Run deployment guide](packages/gcp/README.md) covers the GPU image, Cloud Run L4 service,
Azure SAS configuration, and billing budget. Vercel uses `apps/web` as the project root and
`VITE_BACKEND_URL` for the API origin.

### ONNX CLI release flow

Generate the SHA-256 `manifest.json` (`crates/python-bindings/tools/generate_manifest.py`) →
upload platform ONNX Runtime libraries + `model.onnx` + `config.json` + `manifest.json` to
a GitHub Release tagged `audioreconstructor-v<version>` → build and publish the Maturin
wheels from `crates/python-bindings/pyproject.toml` matching that version.
**The package version and release tag must stay in lockstep.** See
[`crates/python-bindings/README.md`](crates/python-bindings/README.md).

## Development Commands

```bash
# Root Python project (includes Maturin PyO3 audioreconstructor package)
uv sync --locked                    # installs workspace & builds PyO3 extension
uv run ruff check .                 # lint
uv run pytest                       # CLI bridge and ONNX metadata tests

# Published CLI package (crates/python-bindings/)
uv run pytest crates/python-bindings/tests
uv run ruff check crates/python-bindings

# Frontend
pnpm --dir apps --filter ./web lint   # ESLint
pnpm --dir apps build:web             # production build

# Rust workspace
cargo test --workspace --locked
```

## Tech Stack

| Layer      | Technology                                      |
| ---------- | ----------------------------------------------- |
| Model      | PyTorch, torchaudio, safetensors                |
| Backend    | FastAPI, uvicorn, SlowAPI                        |
| Deployment | Google Cloud Run (NVIDIA L4), Azure Blob      |
| Frontend   | React 19, Vite 8, Tailwind CSS 4, Framer Motion |
| CLI        | Rust (ONNX Runtime, Ratatui), Maturin + PyO3    |
| Metrics    | SNR, SI-SDR, LSD, per-band error (aligned)       |
| Tooling    | uv (Python), pnpm (JS), Cargo (Rust), Ruff      |

## Key Constraints

- Python 3.12 pinned (`.python-version`); root project requires `>=3.12`, the CLI package supports 3.10–3.13
- CUDA required for training (mixed precision assumes CUDA); inference falls back to CPU but is slow
- FFmpeg required for data preparation
- Audio is always stereo (`in_channels=2`), 44.1 kHz
- Model weights use safetensors exclusively (not `.pt`)
- Upload limit on both inference servers: **25 MB / 6 minutes**

## Project Docs

| Doc | What's in it |
| --- | ------------ |
| [`CLAUDE.md`](CLAUDE.md) / [`AGENTS.md`](AGENTS.md) | Full architecture guide for agents (mirrors of each other) |
| [`PRODUCT.md`](PRODUCT.md) | Product purpose and target user |
| [`apps/web/CLAUDE.md`](apps/web/CLAUDE.md) | Frontend state model, retry logic, styling |
| [`crates/python-bindings/README.md`](crates/python-bindings/README.md) | CLI usage, execution providers, cache locations |
| [`packages/benchmarks/README.md`](packages/benchmarks/README.md) | Audio-similarity evaluation scripts |
| [`openspec/changes/`](openspec/changes/) | Planned / in-flight change proposals |

## Contributing

See [CONTRIBUTING.md](docs/CONTRIBUTING.md) for guidelines and [CODE_OF_CONDUCT.md](docs/CODE_OF_CONDUCT.md).

## Security

To report a vulnerability, see [SECURITY.md](docs/SECURITY.md).

## Training Datasets & Citations

Model v2 training uses **MoisesDB** (offered free of charge for **non-commercial research use only** under `CC BY-NC-SA 4.0`). No dataset audio is redistributed in this repository, and any v2 model weights trained on MoisesDB are restricted to non-commercial research use.

```bibtex
@misc{pereira2023moisesdb,
  title={Moisesdb: A dataset for source separation beyond 4-stems},
  author={Igor Pereira and Felipe Ara{\'u}jo and Filip Korzeniowski and Richard Vogl},
  year={2023},
  eprint={2307.15913},
  archivePrefix={arXiv},
  primaryClass={cs.SD}
}
```

## License

[MIT](LICENSE) — Rohan Prasen Kedari

---

Found this useful? A ⭐ on the repo helps other people find it — and nudges me to keep improving the model.
