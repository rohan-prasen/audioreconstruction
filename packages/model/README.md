# Model

GAN-based audio super-resolution. Takes any MP3 (unknown bitrate) and reconstructs a high-fidelity stereo FLAC.

**Architecture:** 1D U-Net generator (28.2M params) + multi-scale discriminator (25.1M params)
**Training:** Mixed-precision, gradient checkpointing | **Peak VRAM:** ~3 GB on RTX 4070

---

## Versioned checkpoints

Run `git lfs pull` after cloning if Git LFS did not download the weights.
Each version keeps its promoted generator and matching `config.json` in
`packages/model/checkpoints/vN/best/`. Future versions follow the same
layout, for example `v3/best/`. Git ignores training output under `runs/`.

| Model | Promoted checkpoint | Local training output |
| --- | --- | --- |
| V1 waveform U-Net | `v1/best/` | `v1/runs/` |
| V2 Stage 2.6 Conformer | `v2/best/` | `v2/runs/conformer/` |

V2's `generator.safetensors` contains the promoted EMA weights from
`soup70-e2-b1`. See [blend provenance](checkpoints/v2/best/soup_provenance.json).
Use a full training snapshot to resume optimizer state. The earlier v2
waveform trainer uses `v2/runs/waveform/`. Colab backups use
`v2/runs/<run-id>/`.

Use a distinct `--checkpoint-dir` under `runs/` to keep multiple experiments.
Training can replace its own best result. Promote weights and their config
together only after evaluation. The V1 backend and ONNX exporter continue
to read `v1/best/`.

## Prerequisites

- Python >= 3.10
- NVIDIA GPU with CUDA (tested on RTX 4070, 12 GB)
- [FFmpeg](https://ffmpeg.org/) (for data preparation)
- [uv](https://docs.astral.sh/uv/) (Python package manager)

```bash
# Install all dependencies from the project root
uv sync --locked
```

---

## Quick Start

### 1. Prepare your data

Place your lossless FLAC files in root `data/lossless/`, then generate the lossy training pairs:

```bash
uv run python -m model.v1.prepare_data
```

This transcodes every FLAC to MP3 at 128, 256, and 320 kbps into root `data/lossy/{128,256,320}/`. Existing files are skipped on re-runs.

**Custom paths:**

```bash
uv run python -m model.v1.prepare_data --input /path/to/flacs --output /path/to/lossy
```

### Local GAN tracking

From the repository root, install the model dev group and start the local dashboard.

```bash
uv sync --locked --package audioreconstruction-model
uv run --locked --package audioreconstruction-model mlflow ui --backend-store-uri "sqlite:///$PWD/packages/model/.mlflow/runs.db" --port 5051
```

Open http://127.0.0.1:5051 and select `audio-reconstruction-gan`. To track a training run in another terminal, use

```bash
uv run --locked --package audioreconstruction-model python -m model.v1.train --track --checkpoint-dir packages/model/checkpoints/v1/runs/experiment
```

The separate checkpoint directory protects the original v1 weights. Runs record configuration, epoch losses, validation loss and failure tracebacks. On resume, `resumed_lr_*` records the rates restored from the optimizers. Without `--track`, training does not import MLflow.

Use `model.tracking.gan_run("v2", "train")` as a context manager for future v2 runs. Both versions share the local SQLite database and artifacts under `packages/model/.mlflow/`. This directory is ignored by Git and specific to this checkout. Copy it before deleting the worktree.

### Live tracking from Colab

Use an existing Colab session with this version of the model package installed, the training dependencies available and the paired data on the VM. From the local repository root, replace `trainer` with the session name and pass paths on the VM.

```bash
uv run --locked --package audioreconstruction-model python -m model.colab_sync trainer model.v1.train \
  --epochs 10 --data-lossless /content/data/lossless --data-lossy /content/data/lossy \
  --checkpoint-dir /content/checkpoints/experiment
```

The launcher adds `--track` and streams one `gan_run` over the authenticated Colab CLI connection. Parameters, epoch metrics and training errors appear in the local experiment with a `colab_session` tag. The VM needs no MLflow installation. Audio stays on the VM.

The launcher automatically downloads snapshots from `model.v1.utils.save_checkpoint` in the background. In the MLflow run, open **Artifacts → checkpoints**. Each run keeps at most one verified directory of each kind, named `best-<epoch>`, `latest-<epoch>` (periodic) and `final-<epoch>`. Each contains both networks, optimizer states, epoch and model config. Pass the printed local directory to `model.v1.train --resume` to resume locally.

The launcher verifies SHA-256 checksums before replacing the previous snapshot of the same kind. Wait for the local command to exit successfully before stopping the VM with `colab stop -s trainer`. A failed transfer marks the run failed when the launcher closes. The original remote checkpoint remains available.

Keep the launcher connected. A disconnect can leave training running remotely. Missed events are not replayed. Check `colab status -s trainer` before restarting. Pending transfers use extra space under `/content` until verified and cleaned up. If space runs low, staging stops with an error after saving the remote checkpoint. Recover any unsynced checkpoints before releasing the VM.

### 2. Train

```bash
uv run python -m model.v1.train
```

| Flag | Default | Description |
|------|---------|-------------|
| `--epochs` | 200 | Total training epochs |
| `--batch-size` | 4 | Batch size (safe up to ~16 on 12 GB) |
| `--lr` | 1e-4 | Learning rate for both G and D |
| `--resume` | — | Path to a checkpoint dir to resume from |
| `--checkpoint-dir` | `packages/model/checkpoints/v1/runs` | Where to save checkpoints |
| `--data-lossless` | `data/lossless` | Lossless FLAC directory |
| `--data-lossy` | `data/lossy` | Lossy MP3 directory |

Training automatically:
- Mixes all three bitrates so the model generalizes to unknown compression
- Splits files 80/20 into train/val sets
- Saves the best checkpoint (lowest val spectral loss) to `checkpoints/v1/runs/best/`
- Saves periodic checkpoints every 10 epochs
- Logs per-epoch metrics: G loss, D loss, spectral loss, feature matching loss, adversarial loss

**Resume from a checkpoint:**

```bash
uv run python -m model.v1.train --resume packages/model/checkpoints/v1/runs/epoch_50
```

### 3. Evaluate / Infer

Reconstruct a single MP3 to FLAC:

```bash
uv run python -m model.v1.evaluate \
  --checkpoint packages/model/checkpoints/v1/best \
  --input song.mp3 \
  --output output/
```

Reconstruct an entire directory:

```bash
uv run python -m model.v1.evaluate \
  --checkpoint packages/model/checkpoints/v1/best \
  --input /path/to/mp3s/ \
  --output /path/to/output/
```

Evaluate against reference FLACs (computes PESQ and SNR):

```bash
uv run python -m model.v1.evaluate \
  --checkpoint packages/model/checkpoints/v1/best \
  --input data/lossy/128/ \
  --output output/ \
  --reference data/lossless/
```

### 4. Export for HuggingFace

```bash
uv run python -m model.v1.export --checkpoint packages/model/checkpoints/v1/best
```

Produces `exported/model.safetensors` and `exported/config.json` — only the generator weights (discriminator is not needed at inference).

**Push to HuggingFace Hub:**

```bash
huggingface-cli upload your-username/audio-super-resolution exported/
```

---

## File Reference

| File | Purpose |
|------|---------|
| `v1/config.py` | `ModelConfig`, `TrainConfig`, `DataConfig` dataclasses |
| `v1/generator.py` | 1D U-Net with skip connections and gradient checkpointing |
| `v1/discriminator.py` | Multi-scale discriminator (3 scales) |
| `v1/losses.py` | LSGAN + multi-scale spectral + feature matching losses |
| `v1/dataset.py` | Stereo audio pair dataset with random bitrate sampling |
| `v1/train.py` | Training loop with mixed precision and rich progress |
| `v1/evaluate.py` | Inference (MP3 to FLAC) and metrics (PESQ, SNR) |
| `v1/export.py` | Export generator weights as safetensors for HuggingFace |
| `v1/prepare_data.py` | FFmpeg batch transcoder (FLAC to MP3 at 128/256/320) |
| `v1/utils.py` | Audio I/O, normalization, checkpoint save/load |

## Training Loss Components

| Loss | Weight | Purpose |
|------|--------|---------|
| Adversarial (LSGAN) | 1.0 | Perceptual realism |
| Multi-scale spectral | 100.0 | Frequency accuracy (STFT at 512, 1024, 2048) |
| Feature matching | 10.0 | Stability via discriminator feature alignment |

## Data Layout

```
data/
├── lossless/          # Your original FLAC files
└── lossy/
    ├── 128/           # Generated: 128 kbps MP3
    ├── 256/           # Generated: 256 kbps MP3
    └── 320/           # Generated: 320 kbps MP3
```

Files are paired by filename: `data/lossless/track.flac` matches `data/lossy/128/track.mp3`.

---

## Model v2 (`packages/model/v2/`)

`model.v2` is an isolated successor to v1 built to address the fidelity regressions identified in issue #191:

- **Shared-gain pair normalization:** scales both MP3 and FLAC by the same lossy peak so the target residual is preserved.
- **Bitrate conditioning (FiLM):** conditions bottleneck and decoder blocks on the source bitrate (`128`/`256`/`320` kbps, with dropout to an `unknown` token for unlabelled inference).
- **GroupNorm + zero-initialized linear residual head:** eliminates BatchNorm train/eval drift and starts at exact MP3-identity (`SI-SDR delta = 0 dB`).
- **Fidelity-first training by default:** waveform L1 + multi-resolution STFT (`512/1024/2048/4096`) + dedicated `>= 12 kHz` high-frequency STFT loss, with optional `--adversarial` GAN training enabled after `--adv-warmup-epochs`.
- **Artist-level splits & per-bitrate metrics:** prevents artist leakage when `moisesdb_metadata.json` is present and tracks per-bitrate `val_si_sdr_delta_*` and `val_lsd_delta_*` against the MP3 baseline in MLflow.

```bash
# Local or Colab tracked training (fidelity-first default)
uv run --locked --package audioreconstruction-model python -m model.v2.train \
  --track --data-lossless /path/to/data/lossless --data-lossy /path/to/data/lossy

# Optional adversarial comparison after warmup
uv run --locked --package audioreconstruction-model python -m model.v2.train \
  --track --adversarial --adv-warmup-epochs 15 \
  --data-lossless /path/to/data/lossless --data-lossy /path/to/data/lossy
```

### Training Dataset & Citation

Model v2 is trained on **MoisesDB** (non-commercial research use only, `CC BY-NC-SA 4.0`). Raw dataset audio is never redistributed in this repository; v2 weights trained on MoisesDB are restricted to non-commercial research use.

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
