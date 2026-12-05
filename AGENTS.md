# AGENTS.md

This file provides guidance for coding agents working in this repository.

## Project Overview

GAN-based audio super-resolution: reconstructs high-fidelity FLAC from lossy MP3 (128/256/320 kbps). Uses a 1D U-Net generator (~28M params) with a multi-scale discriminator (~25M params), trained with mixed-precision on CUDA. Two FastAPI servers wrap the trained generator for inference — a local dev server (`packages/backend/`) and a production server (`packages/api/`) deployed to Modal.com GPU containers. A third delivery path ships the model as a torch-free ONNX CLI (`packages/cli/`, the `audioreconstructor` PyPI package).

For product intent and the target user, see `PRODUCT.md`; for the design system (color tokens, typography), see `DESIGN.md`. `CLAUDE.md` and `GEMINI.md` link to this guide.

## Commands

```bash
# Install Python workspace dependencies
uv sync --locked

# Lint
uv run ruff check .

# Run CLI and ONNX metadata tests
uv run pytest

# Prepare training data (requires FFmpeg; transcodes FLAC→MP3 at 128/256/320k)
uv run python -m model.prepare_data

# Train
uv run python -m model.train              # defaults: 200 epochs, batch 4, lr 1e-4
uv run python -m model.train --resume packages/model/checkpoints/epoch_50

# Evaluate / infer (single file or directory)
uv run python -m model.evaluate --checkpoint packages/model/checkpoints/best --input song.mp3 --output output/
uv run python -m model.evaluate --checkpoint packages/model/checkpoints/best --input data/lossy/128/ --output output/ --reference data/lossless/

# Export generator weights for HuggingFace
uv run python -m model.export --checkpoint packages/model/checkpoints/best

# Audio similarity evaluation (standalone CLIs, not pytest)
uv run python -m benchmarks.eval_flac "original.flac" "reconstructed.flac"
uv run python -m benchmarks.eval_mp3 "reference.flac" "compressed.mp3"

# Local API for the web app, and the independent multipart backend
uv run uvicorn api.app:app --reload
uv run uvicorn backend.main:app --reload

# Deploy production server to Modal.com (requires `modal` CLI auth)
uv run modal deploy packages/api/modal_app.py

# Frontend
pnpm install && pnpm dev     # dev server
pnpm lint                   # lint
pnpm build              # production build

# ONNX distribution and CLI
uv run python -m audioreconstruction_onnx.export                              # PyTorch generator → packages/onnx/exported/model.onnx
uv run python -m audioreconstruction_onnx.inference \
  --model packages/onnx/exported/model.onnx --config packages/onnx/exported/config.json \
  --input song.mp3 --output song.flac
(cd packages/onnx && uv run --no-project --isolated --python 3.12 --with-requirements requirements.txt pyinstaller audioreconstructor.spec)
uv run python packages/cli/tools/generate_manifest.py --help

# Published CLI package (packages/cli/ — the `audioreconstructor` PyPI package)
uv run pytest packages/cli/tests              # tests (unittest-based; also `python -m unittest`)
uv run ruff check packages/cli        # lint

# Rust workspace and Python bindings
cargo test --workspace --locked
uv sync --locked --group native
```

## Architecture

### Model pipeline (`packages/model/`)

All modules are run as `python -m model.<module>`. The pipeline flows:

1. **prepare_data.py** — FFmpeg batch transcoder. Creates `data/lossy/{128,256,320}/*.mp3` from `data/lossless/*.flac`. Files paired by stem name.
2. **dataset.py** — `AudioPairDataset` loads (lossy, lossless) pairs, randomly sampling one bitrate per item. `build_splits()` creates train/val sets (80/20).
3. **train.py** — Full GAN training loop with mixed-precision (`torch.amp`), gradient checkpointing, and Rich progress bars. Saves best checkpoint by validation spectral loss.
4. **evaluate.py** — Loads only the generator from a checkpoint (`load_generator`). Processes audio in `segment_length` chunks (131072 samples ≈ 3s). Computes PESQ and SNR when reference FLACs provided. Both `packages/backend/` and `packages/api/` rely on `load_generator` (or a bundled copy — see below).
5. **export.py** — Strips discriminator, saves generator-only weights as `model.safetensors` + `config.json`.

Key design: the generator uses a **residual connection** — output = generator(input) + input — so it learns to predict the *difference* between lossy and lossless, not the full waveform.

### Config system (`packages/model/config.py`)

Three dataclasses: `ModelConfig` (architecture), `TrainConfig` (hyperparameters), `DataConfig` (paths). `ModelConfig` serializes to/from JSON for checkpoint portability.

### Checkpoint format

Each checkpoint directory contains:
- `generator.safetensors` / `discriminator.safetensors` — model weights
- `training_state.pt` — epoch counter + optimizer states
- `config.json` — model architecture config (saved at end of training)

### Loss components

| Loss | Weight | Module |
|------|--------|--------|
| LSGAN adversarial | 1.0 | `losses.py` |
| Multi-scale spectral (STFT at 512/1024/2048) | 100.0 | `losses.py` — L1 on magnitude + log-magnitude |
| Feature matching | 10.0 | `losses.py` — L1 on discriminator intermediate features |

### Two inference servers — `packages/backend/` vs `packages/api/`

`packages/backend/` exposes three routes (`GET /`, `GET /health-check`, `POST /model-serve` as multipart upload). `packages/api/` exposes four, and its `/model-serve` takes a blob name rather than a file — see **Pre-signed uploads** below. They differ in maturity and deployment target:

- **`packages/backend/main.py`** — simple local dev server. Imports `packages/model/` directly (`from model.evaluate import load_generator`), processes one request at a time with no batching or rate limiting, permissive CORS (`*`). Checkpoint path from `CHECKPOINT_DIR` env var (see `packages/backend/.env.example`), default `packages/model/checkpoints/best/`.
- **`packages/api/`** — production server deployed to Modal.com. Has its own **self-contained copy** of the inference-only model code (`packages/api/model/{config,evaluate,generator}.py` — no training/dataset/loss modules) because `modal_app.py` packages `packages/api/` as an isolated container image via `add_local_dir`. Adds:
  - `batcher.py` — `InferenceBatcher` dynamically batches concurrent segment requests (up to `MAX_BATCH_SIZE=8`, `MAX_WAIT_S=0.25`) on a dedicated single-thread executor so GPU inference isn't serialized per-request.
  - `audio_io.py` — soundfile-based audio load/write + ID3→Vorbis metadata copying (FLAC tags carried over from the source MP3).
  - `modal_app.py` — defines the Modal `App`/image (T4 GPU, `min_containers=0`, `max_containers=2`, `scaledown_window=60`) and wraps `app.py`'s FastAPI instance via `@modal.asgi_app()`.
  - Rate limiting via `slowapi` (`10/minute` on GET routes, `20/minute` on `/upload-url`, `40/minute` on `/model-serve`), strict CORS locked to `https://audioreconstruction.vercel.app`, IST-formatted structured logging.
  - `blob_storage.py` — Azure Blob Storage: mints SAS URLs and moves blobs. Imports nothing from FastAPI and raises `BlobStorageError`; `app.py` translates that to HTTP.

#### Pre-signed uploads (`packages/api/` only)

Audio never passes through the GPU container. Three steps:

1. `POST /upload-url` → `{uploadUrl, blobName}`. A **service SAS** scoped to one blob, `create`+`write` only, 15 min.
2. The browser `PUT`s the MP3 straight to Azure (requires the `x-ms-blob-type: BlockBlob` header).
3. `POST /model-serve` with `{blobName, filename}` → `{downloadUrl, filename, size}`. A read-only SAS, 1 hour, carrying `content_disposition` so it saves as `<stem>_reconstructed.flac`.

`blobName` is server-generated (`uuid4().hex + ".mp3"`) and re-validated against `_BLOB_NAME_RE` on arrival — it is used as a temp-file path, so an unvalidated value would be a traversal bug. Size is checked via `blob_size()` before any GPU work; the input blob is deleted in `finally`. Output blobs are left to an Azure lifecycle rule.

Config comes from `AZURE_STORAGE_ACCOUNT`, `AZURE_STORAGE_KEY`, `AZURE_UPLOAD_CONTAINER`, `AZURE_OUTPUT_CONTAINER` (and `AZURE_BLOB_ENDPOINT` to point at Azurite locally), supplied on Modal via the `azure-blob` secret. **The storage account needs a CORS rule** allowing `PUT`/`GET` from the frontend origin, or the browser's direct upload is blocked.

When changing inference behavior that should apply in production, edit `packages/api/` — `packages/backend/` is dev-only and not deployed.

### ONNX distribution & CLI (`packages/onnx/`)

A **separate, self-contained delivery path** from the FastAPI servers: it runs the model with *no PyTorch* (onnxruntime only) so it can ship as a small pip package + native binary. The ONNX runtime and Python CLI are separate members of the root uv workspace. The PyInstaller build uses `packages/onnx/requirements.txt`.

- **`packages/onnx/export.py`** — converts the trained PyTorch generator to `packages/onnx/exported/model.onnx` + `config.json`.
- **`packages/onnx/inference.py`** — torch-free ONNX inference program (onnxruntime + soundfile + scipy + mutagen for ID3→Vorbis metadata copy). It's a **subprocess** with a line-oriented stdout/stderr contract: `PROGRESS <0-100>`, `DONE <path>` (exit 0), `ERROR <CODE> <msg>` (exit non-zero). One process per file.
- **`packages/onnx/audioreconstructor.spec`** — PyInstaller spec that bundles `inference.py` + onnxruntime/soundfile/scipy into a standalone `audioreconstructor` native executable (per-OS).
- **`packages/cli/`** — the published PyPI package `audioreconstructor` (Click + Rich TUI). It does **not** bundle the model or native runtime. Instead:
  - `app.py` — Click group with three subcommands: `setup`, `doctor`, `enhance` (`--input`/`--output` for one file, `--folder` for a recursive batch).
  - `cli.py` — downloads the native executable, `model.onnx`, and `config.json` from the **GitHub Release tagged `audioreconstructor-v<version>`** matching the installed package version, verifying SHA-256 against `manifest.json` (retries + backoff on transient errors), caches them per-version, then spawns the native binary and parses the PROGRESS/DONE/ERROR contract.
  - `batch.py` — folder discovery + output mapping: mirrors the input tree under `<folder>/enhanced/`, skipping the output dir and hidden files.
  - `ui.py` — Spotify-styled Rich TUI (banners, progress, result/summary panels).
  - `tools/generate_manifest.py` — produces the `manifest.json` (SHA-256 + byte size per asset) uploaded to each release.

**Release flow:** build native exe with PyInstaller → `generate_manifest.py` → upload exe + `model.onnx` + `config.json` + `manifest.json` to a GitHub Release tagged `audioreconstructor-v<version>` → bump `packages/cli/pyproject.toml` version to match. The package version and release tag **must** stay in lockstep — `setup` derives the release tag from the installed version.

### Frontend (`apps/web/`)

React 19 + Vite 8 + Tailwind CSS 4 — a single-file app in `src/App.jsx` that uploads MP3s directly to Azure Blob Storage via a pre-signed SAS URL, then polls `POST /model-serve` and links to the reconstructed FLAC. See `apps/web/CLAUDE.md` for the detailed state model, retry/back-off logic, and styling approach; it proxies `/api/*` to the API in dev via `vite.config.js`.

### Audio similarity evaluation (`packages/benchmarks/`)

Standalone CLI scripts (not a pytest suite) for comparing signal similarity between file pairs — `eval_flac.py`, `eval_mp3.py`, plus lower-level metric modules (`snr.py`, `pesq.py`, `lsd.py`, `mel_ssim.py`, `si_sdr.py`). Run via `python -m benchmarks.<script>`.

### Change proposals (`openspec/`)

This repo tracks planned/in-flight changes as OpenSpec proposals under `openspec/changes/` (e.g. `add-concurrency-dynamic-batching`, `add-frontend-input-limits`), driven by the `opsx-*` skills/commands in `.claude/`, `.codex/`, `.opencode/`. Check here for context on why a partially-implemented feature looks the way it does.

### Data layout

```
data/
├── lossless/          # source FLAC files (user-provided)
└── lossy/
    ├── 128/           # auto-generated MP3
    ├── 256/
    └── 320/
```

## Key Constraints

- Python 3.12 (pinned in `.python-version`), managed by `uv`; root workspace requires `>=3.12`, the published `audioreconstructor` CLI supports 3.10–3.13
- CUDA required for training (mixed-precision assumes CUDA)
- Evaluation/inference falls back to CPU but is slow
- FFmpeg must be installed for data preparation
- Audio is always stereo (`in_channels=2`), 44.1kHz
- Model weights use safetensors format exclusively (not `.pt`)
- Upload limit on both inference servers: 25 MB / 6 minutes duration
- Every module, crate, or package MUST have separate `src/` and `tests/` folders: keep all tests under `tests/` (in Rust crates, place unit tests in `tests/unit/<module>.rs` linked via `#[cfg(test)] #[path = "../tests/unit/<module>.rs"] mod tests;`) and never leave inline test blocks inside `src/` files.

## Agent skills

### Issue tracker

Dual: features & live work in **Linear** (project `audioreconstruction`, team Tinkerers, via `mcp__linear-server__*`); public/community issues & external PRs in **GitHub** (`rohan-prasen/audioreconstruction`, via `gh`). See `docs/agents/issue-tracker.md` for routing.

### Triage labels

Five canonical roles (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`) — GitHub labels; on Linear they map to statuses (Backlog/Todo/Canceled) plus `ready-for-agent`/`ready-for-human`/`needs-info` labels. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout (`CONTEXT.md` + `docs/adr/` at the repo root). See `docs/agents/domain.md`.

### gstack

Use the `/browse` skill from gstack for all web browsing. Never use
`mcp__claude-in-chrome__*` tools.

Available gstack skills: `/office-hours`, `/plan-ceo-review`, `/plan-eng-review`,
`/plan-design-review`, `/design-consultation`, `/design-shotgun`, `/design-html`,
`/review`, `/ship`, `/land-and-deploy`, `/canary`, `/benchmark`, `/browse`,
`/connect-chrome`, `/qa`, `/qa-only`, `/design-review`, `/scrape`,
`/setup-browser-cookies`, `/setup-deploy`, `/setup-gbrain`, `/retro`,
`/investigate`, `/document-release`, `/document-generate`, `/codex`, `/cso`,
`/autoplan`, `/plan-devex-review`, `/devex-review`, `/careful`, `/freeze`,
`/guard`, `/unfreeze`, `/gstack-upgrade`, `/learn`.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- For codebase questions, first run `graphify query "<question>"` when graphify-out/graph.json exists. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
