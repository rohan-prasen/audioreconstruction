# AGENTS.md

This file provides guidance for coding agents working in this repository.

## Project Overview

GAN-based audio super-resolution: reconstructs high-fidelity FLAC from lossy MP3 (128/256/320 kbps). Uses a 1D U-Net generator (~28M params) with a multi-scale discriminator (~25M params), trained with mixed-precision on CUDA. Two FastAPI servers wrap the trained generator for inference — a local dev server (`packages/backend/`) and a production server (`packages/api/`) packaged for Google Cloud Run L4 GPU containers. A third delivery path ships the model as a native Rust ONNX CLI (`crates/{core,tui,cli}` packaged for PyPI via Maturin + PyO3 in `crates/python-bindings/`, the `audioreconstructor` PyPI package).

For product intent and the target user, see `PRODUCT.md`. `CLAUDE.md` and `GEMINI.md` link to this guide.

## Commands

```bash
# Install Python workspace dependencies
uv sync --locked

# Lint
uv run ruff check .

# Run CLI and ONNX metadata tests
uv run pytest

# Prepare training data (requires FFmpeg; transcodes FLAC→MP3 at 128/256/320k)
uv run python -m model.v1.prepare_data

# Train
uv run python -m model.v1.train              # defaults: 200 epochs, batch 4, lr 1e-4
uv run python -m model.v1.train --resume packages/model/checkpoints/v1/runs/epoch_50

# Evaluate / infer (single file or directory)
uv run python -m model.v1.evaluate --checkpoint packages/model/checkpoints/v1/best --input song.mp3 --output output/
uv run python -m model.v1.evaluate --checkpoint packages/model/checkpoints/v1/best --input data/lossy/128/ --output output/ --reference data/lossless/

# Export generator weights for HuggingFace
uv run python -m model.v1.export --checkpoint packages/model/checkpoints/v1/best

# Audio similarity evaluation (standalone CLIs, not pytest)
uv run python -m benchmarks.eval_flac "original.flac" "reconstructed.flac"
uv run python -m benchmarks.eval_mp3 "reference.flac" "compressed.mp3"

# Local API for the web app, and the independent multipart backend
uv run uvicorn api.app:app --reload
uv run uvicorn backend.main:app --reload

# Export the ONNX build inputs for the production API
uv run python -m audioreconstruction_onnx.export --output packages/api/model-assets

# Build the Cloud Run image. See packages/api/README.md to deploy.
docker build --platform linux/amd64 -t audioreconstruction-api packages/api

# Frontend monorepo (run from `apps/` using `vp` only)
cd apps && vp install           # install workspace dependencies
cd apps && vp run dev:web       # web app dev server (also dev:www, dev:docs, or `dev` for all)
cd apps && vp check             # format, lint, and type-check via Vite+
cd apps && vp run build         # build all frontends with Vite Task caching

# ONNX distribution and CLI
uv run python -m audioreconstruction_onnx.export                              # PyTorch generator → packages/onnx/exported/model.onnx
uv run python -m audioreconstruction_onnx.inference \
  --model packages/onnx/exported/model.onnx --config packages/onnx/exported/config.json \
  --input song.mp3 --output song.flac
(cd packages/onnx && uv run --no-project --isolated --python 3.12 --with-requirements requirements.txt pyinstaller audioreconstructor.spec)
uv run python crates/python-bindings/tools/generate_manifest.py --help

# Published CLI package (crates/python-bindings/ — the `audioreconstructor` PyPI package)
uv run pytest crates/python-bindings/tests
uv run ruff check crates/python-bindings

# Rust workspace
cargo test --workspace --locked
```

## Architecture

### V1 model pipeline (`packages/model/v1/`)

All modules are run as `python -m model.v1.<module>`. The pipeline flows:

1. **prepare_data.py** — FFmpeg batch transcoder. Creates `data/lossy/{128,256,320}/*.mp3` from `data/lossless/*.flac`. Files paired by stem name.
2. **dataset.py** — `AudioPairDataset` loads (lossy, lossless) pairs, randomly sampling one bitrate per item. `build_splits()` creates train/val sets (80/20).
3. **train.py** — Full GAN training loop with mixed-precision (`torch.amp`), gradient checkpointing, and Rich progress bars. Saves best checkpoint by validation spectral loss.
4. **evaluate.py** — Loads only the generator from a checkpoint (`load_generator`). Processes audio in `segment_length` chunks (131072 samples ≈ 3s). Computes PESQ and SNR when reference FLACs provided. Both `packages/backend/` and `packages/api/` rely on `load_generator` (or a bundled copy — see below).
5. **export.py** — Strips discriminator, saves generator-only weights as `model.safetensors` + `config.json`.

Key design: the generator uses a **residual connection** — output = generator(input) + input — so it learns to predict the *difference* between lossy and lossless, not the full waveform.

### Config system (`packages/model/v1/config.py`)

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

- **`packages/backend/main.py`** — simple local dev server. Imports `packages/model/` directly (`from model.v1.evaluate import load_generator`), processes one request at a time with no batching or rate limiting, permissive CORS (`*`). Checkpoint path from `CHECKPOINT_DIR` env var (see `packages/backend/.env.example`), default `packages/model/checkpoints/v1/best/`.
- **`packages/api/`** — production ONNX Runtime server for Cloud Run. It loads the dynamic-batch ONNX model and its audio config from the image. Adds:
  - `batcher.py` — `InferenceBatcher` dynamically batches concurrent segment requests (up to `MAX_BATCH_SIZE=8`, `MAX_WAIT_S=0.25`) on a dedicated single-thread executor so GPU inference isn't serialized per-request.
  - `audio_io.py` — soundfile-based audio load/write + ID3→Vorbis metadata copying (FLAC tags carried over from the source MP3).
  - `Dockerfile` — packages CUDA, cuDNN, the API, and its exported model. The deployment guide configures a single Cloud Run L4 instance that scales to zero. `modal_app.py` uses the same export for Modal deployments.
  - Rate limiting via `slowapi` (`10/minute` on GET routes, `20/minute` on `/upload-url`, `40/minute` on `/model-serve`), CORS configured with `ALLOWED_ORIGINS` (defaults to `https://audioreconstruction.vercel.app`), IST-formatted structured logging.
  - `blob_storage.py` — Azure Blob Storage: mints SAS URLs and moves blobs. Imports nothing from FastAPI and raises `BlobStorageError`; `app.py` translates that to HTTP.

#### Pre-signed uploads (`packages/api/` only)

Audio never passes through the GPU container. Three steps:

1. `POST /upload-url` → `{uploadUrl, blobName}`. A **service SAS** scoped to one blob, `create`+`write` only, 15 min.
2. The browser `PUT`s the MP3 straight to Azure (requires the `x-ms-blob-type: BlockBlob` header).
3. `POST /model-serve` with `{blobName, filename}` → `{downloadUrl, filename, size}`. A read-only SAS, 1 hour, carrying `content_disposition` so it saves as `<stem>_reconstructed.flac`.

`blobName` is server-generated (`uuid4().hex + ".mp3"`) and re-validated against `_BLOB_NAME_RE` on arrival — it is used as a temp-file path, so an unvalidated value would be a traversal bug. Size is checked via `blob_size()` before any GPU work; the input blob is deleted in `finally`. Output blobs are left to an Azure lifecycle rule.

Config comes from `AZURE_STORAGE_ACCOUNT`, `AZURE_STORAGE_KEY`, `AZURE_UPLOAD_CONTAINER`, `AZURE_OUTPUT_CONTAINER` (and `AZURE_BLOB_ENDPOINT` to point at Azurite locally), supplied by Secret Manager on Cloud Run. **The storage account needs a CORS rule** allowing `PUT`/`GET` from the frontend origin, or the browser's direct upload is blocked.

When changing inference behavior that should apply in production, edit `packages/api/` — `packages/backend/` is dev-only and not deployed.

### ONNX distribution & CLI (`packages/onnx/`)

A **separate, self-contained delivery path** from the FastAPI servers: it runs the model with *no PyTorch* (onnxruntime only) so it can ship as a small pip package + native binary. The ONNX runtime and Python CLI are separate members of the root uv workspace. The PyInstaller build uses `packages/onnx/requirements.txt`.

- **`packages/onnx/export.py`** — converts the trained PyTorch generator to `packages/onnx/exported/model.onnx` + `config.json`.
- **`packages/onnx/inference.py`** — torch-free ONNX inference program (onnxruntime + soundfile + scipy + mutagen for ID3→Vorbis metadata copy). It's a **subprocess** with a line-oriented stdout/stderr contract: `PROGRESS <0-100>`, `DONE <path>` (exit 0), `ERROR <CODE> <msg>` (exit non-zero). One process per file.
- **`packages/onnx/audioreconstructor.spec`** — PyInstaller spec that bundles `inference.py` + onnxruntime/soundfile/scipy into a standalone `audioreconstructor` native executable (per-OS).
- **`crates/core/`**, **`crates/tui/`**, **`crates/cli/`** — native Rust reconstruction engine (`libsndfile`, Kaiser-windowed sinc resampler, ONNX Runtime, exact metadata preservation), Codex-CLI-style inline Ratatui TUI (with Braille logo banner and shimmer), and Clap CLI (`setup`, `doctor`, `enhance`, `version`).
- **`crates/python-bindings/`** — the published PyPI package `audioreconstructor` (Maturin + PyO3 `abi3-py39`, zero Python runtime dependencies). Exposes a thin Python entrypoint (`audioreconstructor` script and `python -m audioreconstructor`) delegating in-process via GIL-detached `run_cli(argv)` directly to `crates/cli`.
  - `tools/generate_manifest.py` — produces the schema-1 `manifest.json` (SHA-256 + byte size per asset) uploaded to each release.

**Release flow:** run `crates/python-bindings/tools/generate_manifest.py` → upload platform ONNX Runtime libraries + `model.onnx` + `config.json` + `manifest.json` to a GitHub Release tagged `audioreconstructor-v<version>` → build and publish Maturin wheels matching `crates/python-bindings/pyproject.toml`. The package version and release tag **must** stay in lockstep — `setup` derives the release tag from the installed version.

### Frontend monorepo (`apps/`)

Vite+ (`vp`) + pnpm workspace orchestrated from `apps/` via `apps/vite.config.ts` and `apps/package.json` (`web/` React 19 + Vite+ app, `app/` Next.js rewrite, `www/` Next.js marketing site, `docs/` Astro + Starlight docs, and `ui/` shared `@workspace/ui` React component library). Run all frontend commands from `apps/` using `vp` only (never raw `pnpm`, `npm`, or `npx`).

`apps/web/` is a single-file app in `src/App.jsx` that uploads MP3s directly to Azure Blob Storage via a pre-signed SAS URL, then polls `POST /model-serve` and links to the reconstructed FLAC. See `apps/web/CLAUDE.md` for the detailed state model, retry/back-off logic, and styling approach; it proxies `/api/*` to the API in dev via `vite.config.js`.

#### Frontend / UI guidelines

- `apps/ui` (`@workspace/ui`) is the design system for `apps/www/`, the `apps/app/` rewrite, and `apps/docs/`.
- **Any new UI or style component must be added to `apps/ui/src/` first and then consumed via `import`.** Never declare or create components or shared styles separately inside an app package (including `shadcn add` output under an app's `components/ui/`). App packages hold only route/page composition.
- Shu (vermilion) only ever means "the search found this". Selection is ink.
- Nothing animates on its own. Motion answers input and is interruptible.
- Without a GPU, motion becomes short fades.
- `apps/www/` is Astro + React + shadcn (UI SDK); `apps/app/` is Vite + React + shadcn (UI SDK); `apps/docs/` is Astro + Starlight. Product intent lives in `PRODUCT.md`.

#### Frontend UI work Agent boundaries

- Work from the monorepo root and keep each task scoped to its assigned app or package.
- Treat `web/` as absent. It is a standalone legacy package; do not read, inspect, modify, or otherwise touch it.
- Keep product app work in `app/`, public site work in `www/`, shared UI work in `ui/`, and documentation work in `docs/`.
- `docs/` should follow the product’s design system and visual direction, but remains an independent documentation package. Don’t make docs work depend on changes to `ui/`.
- Coordinate cross-package changes at the monorepo root.

#### www work scope (`apps/www/` sessions)

- When a task targets the public site, write only inside `apps/www/` and `apps/ui/`. Everything else in the repository is read-only reference — do not edit, create, or delete files outside those two packages.
- Shared components or styles still go to `apps/ui/src/` first (see Frontend / UI guidelines) and are consumed from `apps/www/` via `import`.
- Every PR must have a corresponding Linear issue (project `audioreconstruction`, team Tinkerers). If none exists, create one before opening the PR. Write the issue as a real work item — a clear problem statement, scope, and acceptance criteria — not a placeholder like "issue for PR".
- Link the Linear issue in the PR description (issue identifier and URL, e.g. `Fixes TIN-123`) so Linear and GitHub stay cross-referenced.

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

## Git Workflow

- Never commit directly to `main` in this repository. Create a temporary branch before the first commit for each task and make all task commits there.
- Use only one temporary branch through the whole conversation. Never create more than one branch in a single conversation or thread; keep making commits on that same branch and, when the time comes, rename and push it.
- Do not add unnecessary files (build output, caches, generated dirs) or secrets to source control. Add them to `.gitignore` before pushing.
- Keep commits small and logically scoped. Use Conventional Commits for every commit (`<type>[optional scope]: <description>`) and follow the allowed commit types in the global engineering workflow.
- Keep the branch local until the task is complete and the user asks you to push the code and open a pull request. Then rename the temporary branch to a meaningful name that follows the branch naming conventions, push that branch, and open the pull request from it.
- Use the `mattpocock-skills:pr` skill to write the pull request description. Use a clear Conventional Commit title in the form `<type>[optional scope]: <description>` that summarizes the full change.

## Agent skills

### Issue tracker

Dual: features & live work in **Linear** (project `audioreconstruction`, team Tinkerers, via `mcp__linear-server__*`); public/community issues & external PRs in **GitHub** (`rohan-prasen/audioreconstruction`, via `gh`). See `docs/agents/issue-tracker.md` for routing.

### Triage labels

Five canonical roles (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`) — GitHub labels; on Linear they map to statuses (Backlog/Todo/Canceled) plus `ready-for-agent`/`ready-for-human`/`needs-info` labels. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout (`CONTEXT.md` + `docs/adr/` at the repo root). See `docs/agents/domain.md`.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- For codebase questions, first run `graphify query "<question>"` when graphify-out/graph.json exists. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).

<!--VITE PLUS START-->

# Using Vite+, the Unified Toolchain for the Web (`apps/`)

The `apps/` workspace is using Vite+, a unified toolchain built on top of Vite, Rolldown, Vitest, tsdown, Oxlint, Oxfmt, and Vite Task. Vite+ wraps runtime management, package management, and frontend tooling in a single global CLI called `vp`. Always use `vp` only (never raw `pnpm`, `npm`, or `npx`) from `apps/` for all frontend workspace commands. Vite+ is distinct from Vite, and it invokes Vite through `vp dev` and `vp build`. Run `vp help` to print a list of commands and `vp <command> --help` for information about a specific command.

Docs are local at `apps/node_modules/vite-plus/docs` or online at https://viteplus.dev/guide/.

## Built-in Commands vs Scripts

`vp <name>` runs a built-in command. `vp run <name>` runs a `package.json` script or a `vite.config.ts` task. Scripts cannot overwrite built-ins, so `vp dev` and `vp run dev` may do different things. Check `apps/package.json` and `apps/vite.config.ts` first, and run `vp run <name>` when the project defines a script or task with that name.

## Running Scripts

Run TypeScript and JavaScript files with `vpx <file>`, for example `vpx ./scripts/seed.ts --dry-run`. It handles enums, decorators, JSX, and tsconfig `paths`, so do not add `tsx` or `ts-node` to run scripts. `vpx --watch <file>` reruns the file when a file it uses changes, in place of `tsx watch`. `vp node <file>` runs plain Node.js.

## Tool Versions

Run `vp toolchain` (in `apps/`) to show versions and relationships in the active Vite+ release. Add a tool name to select part of the graph. For example, run `vp toolchain vite`. Use `--global` to ignore the local `vite-plus` package. Use `vp why <package>` to show the package-manager dependency graph.

## Review Checklist

- [ ] Run `vp install` in `apps/` after pulling remote changes and before getting started.
- [ ] Run `vp check` and `vp run typecheck` in `apps/` to format, lint, and type-check changes.
- [ ] Check if there are `vite.config.ts` tasks or `package.json` scripts necessary for validation, run via `vp run <script>` (e.g., `vp run build`, `vp run validate`).
- [ ] If setup, runtime, or package-manager behavior looks wrong, run `vp env doctor` in `apps/` and include its output when asking for help.

<!--VITE PLUS END-->
