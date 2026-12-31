# Benchmark results — v2 soup70-e2-b1

Generated 2026-12-31 by `benchmarks/run_benchmark.py`. See that file for method, sources and licences. Machine-readable data: `results.json` (same directory).

| Track | kbps | MP3 SNR | Recon SNR | MP3 SI-SDR | Recon SI-SDR | MP3 LSD (gain-matched) | Recon LSD (gain-matched) |
|---|---:|---:|---:|---:|---:|---:|---:|
| goldberg | 128 | 25.42 | 25.45 | 33.99 | 33.99 | 0.63 | 0.63 |
| goldberg | 256 | 51.63 | 51.61 | 51.64 | 51.61 | 0.19 | 0.19 |
| goldberg | 320 | 54.04 | 54.01 | 54.04 | 54.02 | 0.14 | 0.14 |
| mozart40 | 128 | 22.22 | 22.26 | 24.27 | 24.28 | 2.06 | 2.05 |
| mozart40 | 256 | 36.17 | 36.15 | 36.16 | 36.15 | 0.78 | 0.78 |
| mozart40 | 320 | 38.37 | 38.36 | 38.37 | 38.36 | 0.62 | 0.62 |
| palestrina | 128 | 24.52 | 24.54 | 29.46 | 29.47 | 2.31 | 2.28 |
| palestrina | 256 | 41.66 | 41.65 | 41.66 | 41.65 | 0.78 | 0.78 |
| palestrina | 320 | 44.15 | 44.15 | 44.15 | 44.15 | 0.63 | 0.64 |
| speakeasy | 128 | 23.12 | 23.14 | 25.89 | 25.90 | 2.90 | 2.89 |
| speakeasy | 256 | 39.99 | 39.99 | 39.99 | 39.99 | 0.90 | 0.90 |
| speakeasy | 320 | 45.53 | 45.49 | 45.53 | 45.49 | 0.49 | 0.50 |
| drozerix | 128 | 19.90 | 19.90 | 20.33 | 20.33 | 12.28 | 12.22 |
| drozerix | 256 | 27.73 | 27.69 | 27.22 | 27.19 | 8.23 | 7.20 |
| drozerix | 320 | 29.84 | 29.83 | 29.33 | 29.33 | 7.01 | 6.16 |
| forge | 128 | 20.29 | 20.39 | 21.32 | 21.36 | 5.21 | 5.07 |
| forge | 256 | 29.98 | 29.97 | 29.98 | 29.97 | 3.22 | 3.19 |
| forge | 320 | 32.50 | 32.49 | 32.50 | 32.49 | 2.71 | 2.73 |

SNR/SI-SDR in dB, higher = closer to the lossless excerpt. LSD is gain-matched (raw LSD is in results.json), in dB, lower = closer. SNR has no gain adjustment. All values after sample-accurate alignment.


## Delta vs MP3 baseline (reconstruction - MP3, mean over tracks)

| kbps | SNR delta | SI-SDR delta | LSD delta (gain-matched) |
|---:|---:|---:|---:|
| 128 | +0.04 dB | +0.01 dB | -0.04 dB |
| 256 | -0.02 dB | -0.01 dB | -0.18 dB |
| 320 | -0.02 dB | -0.01 dB | -0.14 dB |

Positive SNR/SI-SDR delta = reconstruction closer than the MP3; negative LSD delta = closer. Do-no-harm gate (mean SI-SDR delta >= 0 at 256/320k): 256k FAIL, 320k FAIL.
