# Audio Reconstruction v2 — Band-Split Complex-STFT Conformer GAN Design Spec

> **Status:** Locked via multi-round design review. Replaces the 1D waveform U-Net prototype (`best-14`, archived in MLflow as a baseline).
> **Scope:** Strictly inside `packages/model/v2/` until Gate 2 graduation and blind ear approval. Runtime integration (`openspec/`, `packages/onnx/`, `packages/gcp/`, `crates/core/`) follows in a dedicated PR after graduation.

---

## 1. Why the Previous 1D Waveform U-Net (`best-14`) Hit a Wall

1. **Wrong inductive bias:** MP3 degrades audio in the time-frequency domain (MDCT quantization, brickwall low-pass, pre-echo, joint-stereo HF collapse). A 28.6M-param 1D `ConvTranspose1d` U-Net suffers upsampling aliasing, tiny receptive field (~0.1–0.2s), and heavy FLOPs.
2. **Broken spectral cutoff heuristic:** `detect_cutoff_hz` mistook warm acoustic masters (`speakeasy` jazz at `-63 dB` HF, `goldberg` solo piano at `-66 dB` HF) for brickwall 128k MP3s, causing `+16` to `+20.5 dB` phantom HF overshoot and `-0.61 dB` SI-SDR (`-1.28 dB` in-band) regression on 320k `goldberg`.
3. **Unexportable to ONNX:** `GeneratorV2` fails legacy ONNX opset 18 export (`SymbolicValueError: STFT does not currently support complex types`), uses CoreML/DirectML-hostile `rfft`/`irfft`, and requires a second `bitrate_idx` input.
4. **Per-window peak normalization bug:** Normalizing each 3s Hann window by its own `clip.abs().max()` amplified `-45 dBFS` quiet tails to full scale `1.0` and broke overlap-add linearity across adjacent windows.
5. **Perception–Distortion contradiction & blind MRD:** Demanding full-band waveform SI-SDR > MP3 above cutoff fights physics (unrecoverable HF phase). Meanwhile, the Stage 2 MRD used `torch.log1p(mag)`, squashing `16–22 kHz` to near-zero, and `train.py` ran `generator()` twice per GAN step with `adv_warmup_epochs=15`.
6. **Narrow data & codec coverage:** MoisesDB alone (192 train tracks, 79% rock/pop/singer-songwriter, 0 classical/orchestral/choir, 1 jazz) + CBR `{128, 256, 320}` only.

---

## 2. Generator Architecture (`BandSplitConformerGenerator`)

- **Domain & ONNX Contract:**
  - Host performs stereo ↔ Mid/Side orthogonal transform (`M = (L+R)/√2`, `S = (L-R)/√2`) and standard STFT (`n_fft=2048`, `hop_length=512`, periodic Hann window, `44.1 kHz`).
  - ONNX tensor contract: float32 `[B, 4, 1025, 256]` (`[M_re, M_im, S_re, S_im]`, dynamic batch `B`, fixed `T=256` frames ≈ `2.96s` for static-shape CoreML ANE / DirectML acceleration).
  - Full-song inference uses **one continuous STFT**, sliding `256`-frame windows with **50% overlap (`128` frames)** and periodic Hann frame crossfade (`hann(i) + hann(i+128) == 1.0`), followed by **one continuous iSTFT** — zero 3s chunk seams.
  - **Bitrate-agnostic:** Zero `bitrate_idx` input, zero `detect_cutoff_hz`, zero `ConvTranspose1d`.
- **Internal Exact Bijective Power Compression (`p = 0.5`):**
  - Forward inside graph (pure elementwise `Sqrt`/`Mul`/`Add`/`Div`, $\epsilon = 10^{-6}$):
    $$r = \sqrt{z_{\text{re}}^2 + z_{\text{im}}^2 + \epsilon^2}, \quad \tilde{z} = \frac{z}{\sqrt{r + \epsilon}}$$
  - Exact inverse:
    $$u = \sqrt{\tilde{z}_{\text{re}}^2 + \tilde{z}_{\text{im}}^2 + \epsilon^2}, \quad r_{\text{inv}} = \frac{u^2 + \sqrt{u^4 + 4 u^2 \epsilon}}{2}, \quad z = \tilde{z}\sqrt{r_{\text{inv}} + \epsilon}$$
  - Guarantees smooth gradients at zero, healthy `16–22 kHz` dynamic range, and exact identity when residual $\Delta \tilde{z} = 0$.
- **47 Perceptual Frequency Bands (`0–22,050 Hz`):**
  - `0–1.03 kHz`: 8 bands × 6 bins (`~129 Hz`)
  - `1.03–4.13 kHz`: 12 bands × 12 bins (`~258 Hz`)
  - `4.13–8.27 kHz`: 8 bands × 24 bins (`~517 Hz`)
  - `8.27–14.47 kHz`: 8 bands × 36 bins (`~775 Hz`)
  - `14.47–16.54 kHz`: 3 bands × 32 bins (`~689 Hz`) — 128k transition
  - `16.54–19.29 kHz`: 4 bands × 32 bins (`~689 Hz`) — 128k–256k HF
  - `19.29–22.05 kHz`: 4 bands × `32/32/32/33` bins — 256k–320k air
- **Scale-Aware Band Encoder & Dual-Path Conformer Backbone (~10–12M params):**
  - Each band computes explicit Mid and Side log-RMS energy scalars (`log10(mean(z^2) + 1e-6)`) concatenated with normalized band features so quiet passages and collapsed Side channels stay explicitly observable.
  - `dim=192`, `depth=8`, `heads=6` (or `depth=6` compact override):
    1. **Time Depthwise Conv Module (Conformer):** `LayerNorm → Linear(D, 2D) → GLU → DWConv1d(k=7) → SiLU → Linear(D, D)` (kills MP3 pre-echo & sharpens transients).
    2. **Time Self-Attention + FFN:** Explicit Q/K/V `Linear` + `MatMul` + `Softmax` across `T=256` frames + `SiLU` FFN (full ~3s musical context, 100% CoreML/DirectML/CUDA safe).
    3. **Band Self-Attention + FFN:** Explicit Q/K/V `MatMul` + `Softmax` across all `47` frequency bands + `SiLU` FFN (upper bands attend directly to fundamentals and lower partials).
  - **Zero-Init Gated Residual Output:** Each band predicts `delta_k = head_k(h_k) * sigmoid(gate_k(h_k))` with `head_k` zero-initialized and `gate_k` bias `-2.0` → exact identity at step 0.

---

## 3. Composite Discriminator (`CompositeDiscriminator`)

1. **Multi-Band Multi-Scale Complex STFT Discriminator (`MultiBandSTFTDiscriminator`):**
   - `fft_sizes = (512, 1024, 2048)` (`hop = n_fft // 4`) on all 4 views (`L, R, M, S`) with `[real, imag, log(mag + 1e-5)]` (**no `log1p`**).
   - Splits frequency axis into 6 dedicated sub-bands (`0–4k`, `4–8k`, `8–12k`, `12–16k`, `16–19k`, `19–22.05k`), each with its own WeightNorm 2D CNN (zero BatchNorm).
2. **Multi-Period Discriminator (`MultiPeriodDiscriminator`):**
   - Periods `(2, 3, 5, 7, 11)` on stereo waveform with WeightNorm 2D convs (zero BatchNorm) for harmonic pitch and transient sharpness.
3. **Training Mechanics:**
   - **Hinge GAN loss** + **scale-normalized Feature Matching loss**.
   - **Single generator forward per step** (fixing the 2× forward waste).
   - **EMA generator weights** (`decay=0.999`).
   - **2-Stage curriculum:** Stage 1 fidelity pretrain → Stage 2 composite GAN fine-tune with `adv_warmup_epochs=0`.

---

## 4. Normalization, Losses & Data Pipeline

- **Track-Level Normalization & Gain Augmentation:**
  - At inference: normalize once by track-level peak (`audio / peak`) and restore by `* peak` — never per-window peak.
  - During training: random gain augmentation (`-24 dB` to `0 dB` + occasional quiet/decay crops) so the gate stays closed on `-45 dBFS` tails.
- **Composite Loss (`V2CompositeLoss`):**
  1. Compressed complex STFT L1 loss (Mid/Side `n_fft=2048`).
  2. Multi-Resolution `log(mag + 1e-5)` + linear magnitude STFT loss (`fft_sizes=(512, 1024, 2048, 4096)`) on L/R and Mid/Side.
  3. Symmetric HF band energy consistency (`16–20 kHz` & `19.5–22 kHz` RMS dB L1 — penalizes overshoot equally to undershoot).
  4. In-band (`0–cutoff`) waveform L1 + bounded SI-SDR loss (never fights unrecoverable phase above cutoff).
  5. Clean-FLAC identity loss (10× residual penalty on the ~10% clean pass-through training items).
- **Dataset & On-the-Fly Degradations:**
  - **MoisesDB (240 tracks, `CC BY-NC-SA 4.0` non-commercial research notice)** + **~15–20 hr verified CC0/PD/CC-BY multi-genre lossless pack** in `/Users/rohanprasenkedari/Projects/audioreconstruction/data/extra_lossless/` (classical piano/orchestra/choir, jazz/acoustic, electronic/percussion; strictly zero overlap with the 6 Wikimedia OOD tracks; artist/composer-level 80/20 split).
  - **Training:** On-the-fly 3s-crop `libmp3lame` encoding (verified `0`-sample lag) across CBR `{96, 128, 160, 192, 256, 320}`, VBR `{-V0, -V2, -V4, -V6}`, stereo/joint-stereo variation, random gain `-24..0 dB`, and `10%` clean FLAC pass-through. Staged once on Google Drive for Colab VMs.
  - **Validation & OOD:** Fixed SHA-256-verified deterministic MP3s (`128k`, `VBR -V2`, `256k`, `320k`) + clean FLAC pass-through.

---

## 5. Graduation Gates & Colab Execution Plan

Every gate must pass **independently** on held-out MoisesDB (48 tracks) **and** Wikimedia OOD (6 tracks) across `128k`, `VBR -V2`, `256k`, and `320k`:

| Metric | Required Bar |
|---|---|
| **In-band (`0–cutoff`) SNR / SI-SDR** | `128k > +0.15 dB`, `V2 / 256k ≥ 0.0 dB`, `320k ≥ −0.05 dB`, `clean FLAC > 50 dB` SNR |
| **Clamped-floor LSD (`-80 dB` floor)** | Close `≥ 50%` of MP3→FLAC gap across bitrates |
| **Symmetric HF energy (`16–20` & `19.5–22 kHz`)** | Close `≥ 50%` of `\|dB error\|` on HF-rich tracks (`orig HF > -55 dB`) AND `≤ +2.0 dB` max overshoot on warm/dark tracks (`goldberg`, `speakeasy`) |
| **Mel-SSIM / SpecSim** | Strictly beat MP3 across bitrates (`SpecSim > 99%`) |
| **Blind A/B ear check** | Pass blind randomized 15s 24-bit FLAC listening kit (hashed filenames + separate `answer_key.json`) |

### 3-Gate Colab Budget (~50–100 CU total)

- **Gate 0 (~2–3 CU):** Local unit + ONNX export/ORT parity tests + 1-epoch Colab smoke test (verify throughput, VRAM, zero NaNs, MLflow HTTP `127.0.0.1:5051` logging).
- **Gate 1 (~25–35 CU):** Stage 1 fidelity pretrain (~40–60k steps, cosine LR + EMA) → full-song MoisesDB + Wikimedia OOD evaluation. Stop for user review.
- **Gate 2 (~25–40 CU):** Stage 2 composite GAN fine-tune (MB-MS-STFTD + MPD, Hinge + FM + EMA, `adv_warmup_epochs=0`) → full-song comparison vs Stage 1 & `best-14` + blind randomized A/B listening kit → user approval before tagging `v2` in MLflow Model Registry.
