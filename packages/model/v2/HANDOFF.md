# Model v2 — Context Handoff

## Full-song baseline update — 2026-12-29

Work on `chore/v2` within `packages/model/v2/`, including `tests/`. The approved external outputs are the existing MLflow store, its backup and the listening directory. For every new heavy job, provision a VM through Colab CLI. The user approved finishing the already-running local MoisesDB evaluation as a one-time exception. Use local resources for small tests and tracking.

Both full-song evaluations of `best-14` finished. Each is a child of `499c059b66d34dc8978bf62bd48f43db`. Compare future models with these runs on the same inputs. The redesign is proceeding separately. Keep this checkpoint unchanged and wait for the listening review before any Stage 2 decision. No v2 registry promotion.

| Corpus and MLflow run | kbps | SI-SDR Δ dB | Wins | LSD gap closed | HF gap closed | SpecSim | Numeric pass |
|---|---:|---:|---:|---:|---:|---:|---|
| [MoisesDB](http://127.0.0.1:5051/#/experiments/1/runs/3aca461a703f4c53914999cc9f00fe0c) | 128 | +0.18152 | 48/48 | 71.7% | 58.5% | 99.6777% | Yes |
| MoisesDB | 256 | +0.00920 | 36/48 | 71.3% | 83.1% | 99.9525% | Yes |
| MoisesDB | 320 | −0.00298 | 20/48 | 67.9% | 42.9% | 99.9730% | No |
| [Wikimedia](http://127.0.0.1:5051/#/experiments/1/runs/b815e816e124458db5d9504e645ea742) | 128 | −0.01857 | 3/6 | 61.3% | 52.3% | 99.8775% | No |
| Wikimedia | 256 | −0.06697 | 2/6 | 61.2% | 68.2% | 99.9785% | No |
| Wikimedia | 320 | −0.14093 | 1/6 | 56.0% | 22.6% | 99.9866% | No |

Each song counts equally. HF closure uses absolute dB errors to penalize overshoot. The table shows 16–20 kHz at 128 and 19.5–22 kHz at 256/320. At 128 the additional 19.5–22 kHz gate passed on both corpora. Full-song metrics use peak-restored floating-point audio before FLAC encoding. The older center-crop measurements below use a different protocol.

The product path is MP3 to 24-bit FLAC via `python -m model.v2.evaluate --checkpoint PATH --input song.mp3 --output song.flac`. WAV is an intermediate for encoding the Wikimedia test MP3s only. The 81 local 15-second RMS-matched FLACs are under `~/Projects/audioreconstruction/data/listening_v2/<run-id>/<stem>/<kbps>/`. The three held-out selections are rock, pop and rap because the validation split has no electronic track. Drozerix covers electronic music in the independent corpus.

The pre-evaluation backup `~/Projects/audioreconstruction/data/mlflow-backup-20261229-DQKrsL/` contains the original 18 runs. SQLite artifact URIs are absolute. Preserve the current worktree and its MLflow store, including both new evaluation runs.

## Independent regression checks

Run the full-song benchmark on a Colab CLI VM with the approved data and a reachable MLflow tracking URI containing the original GAN experiment and artifacts. Loopback on Colab points at the VM. Keep the local service private. Use the same FFmpeg build and encodes as the baseline. Run once per corpus.

```bash
python -m model.v2.benchmark --checkpoint "$CHECKPOINT" --data "$DATA" \
  --corpus wikimedia --parent-run-id "$TRAINING_RUN_ID" \
  --conformer-dir "$TRUSTED_REDESIGN_V2_DIR"
```

Use `--corpus moisesdb` for the second run. Omit `--conformer-dir` for the old generator or when the Conformer package is present in this checkout. For Stage 2, add `--against "$STAGE_1_EVALUATION_RUN_ID"` for the matching corpus. Repeat for more checkpoints. This compares the three historical CBR profiles. The redesign's separate VBR and clamped-LSD qualification protocol is not interchangeable.

- Each run compares against the decoded MP3 and pinned best-14 evaluation. The comparison refuses mismatched inputs, tracks, profiles or metric protocols. Original runs lack the newer diagnostics, so only shared metrics are compared against them.
- In `regressions/`, a negative value means deterioration. Frequency bands use complex STFT error power, stereo uses left-minus-right error power, and time windows use one-second waveform MSE. Quiet is below −40 dBFS RMS and loud starts at −20 dBFS RMS using the reference. The worst second starts at zero. HF overshoot above +2 dB and clean pass-through SNR at or below 50 dB are warnings. All numeric graduation gates stay unchanged.
- The original 162 saved rows were reviewed in MLflow runs `9befaccdfb434dd59b5f8b82ec2e1280` (MoisesDB) and `8af6782a8d0b4519ab8172cefab8f5ac` (Wikimedia). These contain historical metrics only. Use `listening_v2/blind-best-14/clips/` for the blind review. New kits go under `listening_v2/<run-id>/clips/`. Keep the separate answer key private until listening is complete.

## Historical handoff before full-song evaluation

The following notes describe the earlier session. The update above supersedes the previous scope, next steps and compute instructions.

---

## 1. Goal & Graduation Bar (Required Before Tagging `v2` in MLflow)

Our GAN must **strictly beat the input MP3 across all three bitrates (`128`, `256`, and `320` kbps)** and **close at least halfway (≥50%) toward the original lossless FLAC**:

| Criterion | Required Bar (across 128 / 256 / 320 kbps) | Current Status (`best-14`) |
|---|---|---|
| **Waveform fidelity (`SI-SDR`)** | Strictly beat MP3 (`delta > 0 dB`) on **all 3 bitrates** *(stretch target for `0–16 kHz`: ≥50% error power reduction = `+3.01 dB`; note `>16 kHz` phase cannot be bit-exact recovered)* | **128k:** `+0.166 dB` (96% wins, `0–16 kHz` = `+1.43 dB`) **PASS**<br>**256k:** `+0.007 dB` (73% wins) **PASS**<br>**320k:** `−0.006 dB` (44% wins) **0.006 dB short** |
| **Spectral distance (`LSD`)** | Beat MP3 (`delta < 0 dB`) AND close **≥50%** of MP3→FLAC gap | **128k:** `−21.76 dB` (**72.4%**) **PASS**<br>**256k:** `−16.83 dB` (**71.6%**) **PASS**<br>**320k:** `−13.33 dB` (**68.3%**) **PASS** |
| **Lost HF band energy** | Close **≥50%** of the dB gap toward `0 dB` FLAC above each bitrate's cutoff (`16–20` / `19.5–22` kHz) | **128k (16–20 kHz):** `−9.96 → −5.16 dB` (**48.2%**, ~2% shy)<br>**128k (19.5–22 kHz):** `−15.86 → −4.39 dB` (**72.3%**) **PASS**<br>**256k (19.5–22 kHz):** `−15.41 → −8.54 dB` (**44.6%**, ~5% shy)<br>**320k (19.5–22 kHz):** `−5.82 → −4.21 dB` (**27.7%**) |
| **Spectrogram similarity** | **> 99%** vs original FLAC AND beat MP3 (never distort the real spectrum) | **128k:** `99.696%` (96% wins) **PASS**<br>**256k:** `99.954%` (94% wins) **PASS**<br>**320k:** `99.974%` (88% wins) **PASS** |
| **Clarity & OOD generalization** | Audible improvement on headphones (15s A/B clips) + verified on 6 out-of-distribution Wikimedia benchmark tracks (classical, jazz, electronic, orchestral) | **Not yet run** (next immediate step) |

---

## 2. Hard Rules & User Preferences

1. **Branch discipline:** Work **exclusively on `chore/v2`**. Never create/switch/merge/push branches unless explicitly asked.
2. **No silent fixes or retrains:** If anything goes wrong with training/model quality, **report the exact findings and proposed changes first** and let the user decide — do not silently modify code or launch a new batch.
3. **Legal / dataset compliance (100% by the book):**
   - Training dataset is **MoisesDB only** (user removed prior copyrighted dataset and skipped MUSDB18-HQ due to slow Zenodo downloads).
   - MoisesDB is **non-commercial research use only (`CC BY-NC-SA 4.0`)**. Never commit or redistribute audio. Citations are already added to `packages/model/README.md` and root `README.md`.
   - Any v2 weights trained on MoisesDB must carry a non-commercial research notice.
4. **MLflow minimalism:** Experiment tracking, metrics, artifacts, and error logging for our GAN only — **no GenAI tracing**. Always set `MLFLOW_DISABLE_AGENT_HINT=1` in scripts.
5. **Model Registry:** Keep `v2` **untagged** until it passes the graduation bar and the user approves.
6. **Personal project folder for audio files:** User keeps datasets and listening audio in `/Users/rohanprasenkedari/Projects/audioreconstruction/data/`, **not** inside this Orca worktree.

---

## 3. Repository & Environment State

### Commits on `chore/v2` (`origin/chore/v2..HEAD`, all 18/18 model tests passing)

| SHA | Summary |
|---|---|
| `05c03fb` | Initialize `v2/`, add `mlflow` & `google-colab-cli` to model dev group, archive 813 MB v1 baseline in MLflow |
| `dca5838` | Opt-in `--track` local MLflow GAN tracking (`packages/model/tracking.py`) |
| `6f0b70d` | Live Colab → local MLflow streaming (`packages/model/colab_sync.py`) |
| `52236da` | Chunked SHA-256-verified Colab checkpoint sync (`packages/model/checkpoint_sync.py`, keeps `best`/`latest`/`final`) |
| `26fbd86` | Isolated `model.v2` (`config`, `generator`, `losses`, `metrics`, `dataset`, `checkpoint`, `train`) + MoisesDB citations in both READMEs |
| `3f8ad06` | Fix artist-level split to hit exact 80/20 ratio (192 train / 48 val, 0 artist overlap) |
| `1f24bd9` | Seek-based windowed `sf.read` (~50× faster data load) + SI-SDR loss + `CosineAnnealingLR` |
| `4cfaf9f` | Add `optuna` dev dep, `model.v2.tune`, multi-run `colab_sync`, `--no-checkpointing`, flushed batch heartbeats |
| `f5f1111` | Add lightweight WeightNorm 2D STFT `MultiResolutionDiscriminator` (`packages/model/v2/discriminator.py`) + `--init-generator` for Stage 2 |
| `dea528a` | Baseline-relative SI-SDR loss (4× asymmetric regression penalty) + relative residual L1 + per-bitrate gate + worst-bitrate `best` selection |
| `19874b1` | **Band-Split Dual-Head `GeneratorV2`** (`detect_cutoff_hz` + complementary raised-cosine crossover + `inband_head` / `hf_head` + `val_spec_sim` tracking) |

### Local Dataset (Outside Worktree — Gitignored)

- **Root:** `/Users/rohanprasenkedari/Projects/audioreconstruction/data/`
- **Lossless:** `data/lossless/` — **240** 16-bit / 44.1 kHz stereo `.flac` files (4.5 GB, 14.42 hrs, 47 artists, 12 genres; summed from MoisesDB stems with 0.5 LSB exact 16-bit precision, verified 0 decode/clipping/fake-FLAC issues).
- **Lossy:** `data/lossy/{128,256,320}/` — **720** `libmp3lame` MP3s (4.6 GB; verified 0-sample lag alignment with `torchaudio`/`soundfile`).
- **Metadata:** `data/moisesdb_metadata.json` — auto-detected by `DataV2Config` for artist-level 80/20 split:
  - **Train:** 192 tracks (29 artists)
  - **Val:** 48 tracks (18 artists) → 144 deterministic `(track, bitrate)` pairs, **0 artist overlap**
  - **Val MP3 Baselines vs FLAC:** `128k: 19.83 dB / 30.06 dB LSD / 99.670% SpecSim`, `256k: 29.08 dB / 23.49 dB LSD / 99.953%`, `320k: 31.68 dB / 19.52 dB LSD / 99.973%`.

### Local MLflow Store & Key Runs

> **IMPORTANT:** `packages/model/.mlflow/` is **gitignored and local to this worktree** (`/Users/rohanprasenkedari/orca/workspaces/audioreconstruction/model-v2-init/packages/model/.mlflow/`). Preserve it before deleting the worktree!

Start dashboard (if not running):
```bash
uv run --locked --package audioreconstruction-model mlflow ui \
  --backend-store-uri "sqlite:///$PWD/packages/model/.mlflow/runs.db" \
  --host 127.0.0.1 --port 5051
```

- **MLflow Model Registry:** `audio-reconstruction-gan` **Version 1** (`@v1-baseline`, tags `model_version=v1`, `status=baseline`, source `runs:/806a29b754a847edb9512536be15cee3/checkpoints`).
- **Key MLflow Runs (`experiment=audio-reconstruction-gan`):**
  - `806a29b754a847edb9512536be15cee3` — `v1-baseline` (813 MB archived v1 checkpoints + 200-epoch logs; beat MP3 on only 2/60 synthetic clips).
  - `4944ddb7829f4a5087b2416c0a7dd4c7` — **Optuna Trial #2 winner** (`lr=5.24e-5`, `wave=194.6`, `sdr=1.70`, `spec=12.4`, `hf=9.5`).
  - `c55c7ed9f4d448058be4266cbab60469` — **Stage 1 Single-Head 30-epoch run** (`best-12`: 128k `+0.150 dB` 96% wins, 256k `−0.060 dB` 4% wins, 320k `−0.111 dB` 0% wins).
  - `499c059b66d34dc8978bf62bd48f43db` — **Stage 1 Band-Split Dual-Head 15-epoch run (CURRENT BEST)**; verified local checkpoint:
    `packages/model/.mlflow/artifacts/499c059b66d34dc8978bf62bd48f43db/artifacts/checkpoints/best-14`
    *(Note: run status shows `FAILED` only because one superseded intermediate chunk failed download cleanup after all 15 epochs finished; `best-14`, `latest-15`, and `final-15` all passed SHA-256 verification cleanly.)*

### Colab CLI State & Operational Lessons Learned

- **Current state:** Authenticated, **0 active sessions**, **184.78 compute units** remaining.
- **GPU availability:** L4 and A100 repeatedly hit Colab HTTP 503 retry loops during this session; **Tesla T4** (`15.6 GB VRAM`, `1.32 CU/hr`) allocates in ~4s. Still probe L4 → A100 (25s timeout each) → T4 fallback before new runs.
- **Throughput on T4:** Always use seek-based `sf.read` (already in `dataset.py`), `--no-checkpointing` (4.8 GB VRAM at batch 4), `--crops-per-track 4` (~8.5–9 min/epoch at `2.79 s/batch`), and `--log-interval 40` (flushed heartbeats prevent Colab's ~13 min idle websocket drop).
- **Uploading data to a fresh Colab VM:** Upload pre-transcoded local MP3s + FLACs in parallel with 6 workers (~18 min for all 960 files) instead of transcoding on Colab's 2 slow vCPUs (~60 min). Split >100 MB checkpoints into 16 MB chunks before `colab upload`.
- **Pre-commit quirk:** Whenever `uv.lock` changes, the `uv-export` hook rewrites unrelated comments in root `requirements.txt` — restore `requirements.txt` and commit with `SKIP=uv-export git commit ...` (never use `--no-verify`).
- **PR #193 benchmark audit (merged on `main`, not yet on `chore/v2`):** Audited earlier — has two HIGH issues to keep in mind if touching `packages/benchmarks/`: ABX listening kit leaks answers via file extensions, and cached reconstructions aren't invalidated across CLI versions.

---

## 4. Current Best Model (`best-14`) — Full Diagnostic & Remaining Gaps

### What `best-14` Achieved (48 Unseen MoisesDB Tracks / 18 Unseen Artists)

- **128 kbps:** SI-SDR `19.83 → 20.00 dB` (**`+0.166 dB`**, 46/48 = 96% wins), `0–16 kHz` SNR **`+1.426 dB`** (~28% audible noise removed), LSD `30.06 → 8.30 dB` (**72.4% closed**, 48/48 wins), SpecSim **`99.696%`** (46/48 beat MP3), `16–20 kHz` energy `−9.96 → −5.16 dB` and shape correlation **`0.627 → 0.759`** (proving real harmonic reconstruction, not noise).
- **256 kbps:** SI-SDR `29.08 → 29.09 dB` (**`+0.007 dB`**, 35/48 = 73% wins — up from 4% in single-head!), `0–16 kHz` SNR **`+0.005 dB`** (leakage eliminated), LSD `23.49 → 6.66 dB` (**71.6% closed**, 48/48 wins), SpecSim **`99.954%`** (45/48 beat MP3), `19.5–22 kHz` energy `−15.41 → −8.54 dB`.
- **320 kbps:** SI-SDR `31.68 → 31.67 dB` (**`−0.006 dB`**, 21/48 = 44% wins — 94% of single-head's dip gone), `0–16 kHz` SNR `−0.022 dB`, LSD `19.52 → 6.19 dB` (**68.3% closed**, 48/48 wins), SpecSim **`99.974%`** (42/48 beat MP3), `19.5–22 kHz` energy `−5.82 → −4.21 dB`.
- **Auto cutoff detector accuracy (zero metadata):** Median `16.2 kHz` (128k), `18.9 kHz` (256k), `19.5 kHz` (320k).

### Pinpointed Remaining Gaps

1. **Quiet / ultra-transparent 320k passages (`−0.006 dB` overall):** On dense 320k tracks (`24–33 dB` MP3 SI-SDR), `best-14` already beats MP3 (`+0.026 to +0.048 dB`). All 5 worst 320k losses (`−0.05 to −0.11 dB`) happen on sparse/quiet passages (`42–46 dB` MP3 SI-SDR) where any tiny `inband_head` residual costs ~0.08 dB.
2. **Unknown-bitrate fallback (`bitrate_idx=None`):** Drops performance (`128k: +0.166 → +0.042 dB`, `256k: +0.007 → −0.005 dB`, `320k: −0.006 → −0.077 dB`). Fix: read bitrate via `mutagen` in `evaluate.py` AND infer nearest bitrate token from `detect_cutoff_hz` when `bitrate_idx is None`.
3. **HF air still shy of ≥50% dB gap closure on 16–20 kHz (128k: 48%) & 19.5–22 kHz (256k: 45%, 320k: 28%):** Because `best-14` is still **fidelity-only** (Stage 2 MRD GAN has not trained yet!).
4. **No OOD benchmark or human ear test yet:** MoisesDB is studio-band music; classical piano, choir, orchestra, jazz, and chiptune (PR #193's 6 Wikimedia tracks) have not been tested yet.

---

## 5. Exact Agreed Next Steps (Ready to Execute)

The user already approved Steps 1–3 via `/grill-me` (only paused to write this handoff first):

1. **Implement & test `packages/model/v2/evaluate.py`** (on `chore/v2`, with unit tests in `packages/model/tests/test_v2.py`):
   - Full-song **overlap-add Hann crossfading** (zero 3s boundary clicks),
   - **Exact input-peak loudness restore** (zero volume shift),
   - **Auto MP3 bitrate detection via `mutagen`** (with `--bitrate` override + cutoff-based fallback when unknown) + ID3→Vorbis metadata preservation.
2. **Local OOD Benchmark & A/B Listening Kit on `best-14` (0 Colab CU):**
   - Score `best-14` across all **6 SHA-256-verified Wikimedia OOD tracks** (`goldberg`, `mozart40`, `palestrina`, `speakeasy`, `drozerix`, `forge`, cached in `/tmp/audio-bench`) at 128/256/320k on SI-SDR, LSD, SpecSim %, `0–16 kHz` SNR, and HF band energy.
   - Export **15-second level-matched `.flac` A/B listening clips** (Original, MP3, `best-14`) for 3 held-out MoisesDB tracks (rock/cymbals, pop/vocals, electronic) + OOD tracks into `/Users/rohanprasenkedari/Projects/audioreconstruction/data/listening_v2/`.
3. **Review with the user, then decide Stage 2:**
   - Launch **Stage 2 gentle WeightNorm MRD GAN fine-tune** from `best-14` (`packages/model/v2/discriminator.py` is already built & tested; `10–15 epochs`, `lr=2e-5 → 2e-6`, `adv=0.1`, `feat=2.0`, optionally adding 2–4 hrs of CC0 classical/jazz if OOD exposes a classical gap and fixing `bitrate_idx=None` cutoff-mapping + quiet-passage gating for 320k).
   - Compare Stage 1 (`best-14`) vs Stage 2 side-by-side on held-out val + 6-track OOD + A/B listening clips.
   - Once the user confirms the winner meets the graduation bar, **register and tag it as `v2` in the local MLflow Model Registry** (`audio-reconstruction-gan`).
