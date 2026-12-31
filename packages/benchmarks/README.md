# Benchmarks — audio similarity evaluation

Scripts for comparing audio against a lossless reference, with
**sample-accurate time alignment before every metric** (MP3 encoder
delay and model offsets otherwise destroy SNR). Shared code lives in
[`metrics.py`](metrics.py); it needs only `numpy` + `soundfile`.

The rule these scripts enforce: **a reconstruction only counts as an
improvement on a metric if it beats the MP3 it started from.** Always
run the MP3 baseline next to the reconstruction. There are no
"near-identical / transparent / high fidelity" verdicts — those labels
were removed because the old spectrogram-similarity metric behind them
flattened stereo channels together and reported >99% for audibly
different audio.

## Reproduce the v2 benchmark

Use the workspace environment with PyTorch, ONNX Runtime and FFmpeg.
Point the runner at the promoted `soup70-e2-b1` export. It checks the
ONNX SHA-256 before inference. The v1 CLI is unnecessary for this run.

```bash
uv run python -m benchmarks.run_benchmark --v2-onnx /path/to/v2/model.onnx
```

The runner takes seconds 60–90 of each of the six Wikimedia sources,
encodes each at three constant bitrates and feeds the same float32 stereo
decode to the scorer and v2. It restores the track peak after mid/side
spectrogram inference and scores unclipped float WAV output. It always
regenerates v2 predictions. [Per-track scores](results/v2/results.md)
and [raw results](results/v2/results.json) include every bitrate.
Use `--out` to save a separate run.

[Full-song measurements](results/v2/full-songs.json) come from two earlier
CUDA evaluations of the same checkpoint. Each dataset records its MLflow
run, original results file hash and protocol. MoisesDB IDs are anonymous
and stable across rates. For each bitrate, subtract each track’s MP3 score
from its reconstruction score, then average the differences. A waveform
win requires strictly positive SI-SDR change. Full-song LSD uses unclamped
log magnitudes (2048-point Hann, 512-sample hop) and is especially sensitive
to energy near silence. Compare it only within that protocol. The Wikimedia
songs overlap the excerpt set and the validation tracks informed model
selection. Neither constitutes an independent listening test.

## Reproduce the v1 CLI benchmark

```bash
uv run python -m benchmarks.run_benchmark --workdir /tmp/audio-bench
```

Downloads six rights-cleared lossless tracks (SHA-256 verified),
cuts fixed 30 s excerpts, encodes MP3 at 128/256/320 kbps with
ffmpeg/libmp3lame, reconstructs with the published `audioreconstructor`
CLI, and writes `results/results.json` + `results/results.md`.
Method, sources and licences are documented in
[`run_benchmark.py`](run_benchmark.py).

## Compare a file pair

```bash
# Reconstruction vs original
uv run python -m benchmarks.eval_flac original.flac reconstructed.flac
# The MP3 baseline it must beat (decode first if your libsndfile
# cannot read MP3: ffmpeg -i input.mp3 input.wav)
uv run python -m benchmarks.eval_mp3 original.flac input.mp3
```

Both print aligned lag, SNR (no gain adjustment), SI-SDR (gain-free),
log-spectral distance, and per-band energy error / band SNR
(0–12, 12–16, 16–20, 20–22.05 kHz). The high bands are where MP3
lowpass removes content and where the model estimates it back, so they
are the most informative part of the report.

## Lower-level metrics

| Module | Metric | Notes |
|---|---|---|
| `snr.py` | SNR (dB) | No gain adjustment. Higher = closer. |
| `si_sdr.py` | SI-SDR (dB) | Gain-free. Report next to SNR, not instead. |
| `lsd.py` | Log-spectral distance (dB) | Per channel. Lower = closer. Values from the old implementation (mono, unaligned, missing ×10) are not comparable. |
| `mel_ssim.py` | Mel-spectrogram SSIM | Custom metric, kept for continuity. Not used in the README benchmark. |
| `pesq.py` | PESQ | **Speech metric** (16 kHz mono max, range −0.5…4.5). Not meaningful as a music headline and not used in the README benchmark; kept for speech experiments. Optional dependency. |
