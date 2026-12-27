# Benchmark results

Generated 2026-12-27 by `benchmarks/run_benchmark.py`. See that file for method, sources and licences. Machine-readable data: `results.json` (same directory).

| Track | kbps | MP3 SNR | Recon SNR | MP3 SI-SDR | Recon SI-SDR | MP3 LSD (gain-matched) | Recon LSD (gain-matched) |
|---|---:|---:|---:|---:|---:|---:|---:|
| goldberg | 128 | 25.65 | 27.49 | 36.63 | 36.13 | 0.56 | 0.63 |
| goldberg | 256 | 56.21 | 37.66 | 56.21 | 45.63 | 0.12 | 0.29 |
| goldberg | 320 | 61.36 | 37.71 | 61.36 | 45.90 | 0.07 | 0.27 |
| mozart40 | 128 | 21.99 | 22.99 | 23.90 | 23.52 | 2.08 | 2.10 |
| mozart40 | 256 | 37.56 | 29.53 | 37.55 | 33.13 | 0.74 | 0.86 |
| mozart40 | 320 | 43.19 | 30.05 | 43.19 | 34.39 | 0.46 | 0.64 |
| palestrina | 128 | 25.92 | 29.11 | 42.10 | 40.48 | 1.28 | 1.35 |
| palestrina | 256 | 56.04 | 34.81 | 56.04 | 45.27 | 0.29 | 0.52 |
| palestrina | 320 | 59.49 | 34.82 | 59.49 | 45.46 | 0.17 | 0.46 |

SNR/SI-SDR in dB, higher = closer to the lossless excerpt. LSD is gain-matched (raw LSD is in results.json), in dB, lower = closer. SNR has no gain adjustment. All values after sample-accurate alignment.


## Delta vs MP3 baseline (reconstruction - MP3, mean over tracks)

| kbps | SNR delta | SI-SDR delta | LSD delta (gain-matched) |
|---:|---:|---:|---:|
| 128 | +2.01 dB | -0.83 dB | +0.05 dB |
| 256 | -15.94 dB | -8.59 dB | +0.17 dB |
| 320 | -20.48 dB | -12.76 dB | +0.22 dB |

Positive SNR/SI-SDR delta = reconstruction closer than the MP3; negative LSD delta = closer. Do-no-harm gate (mean SI-SDR delta >= 0 at 256/320k): 256k FAIL, 320k FAIL.
