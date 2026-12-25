# Benchmark results

Generated 2026-12-25 by `benchmarks/run_benchmark.py`. See that file for method, sources and licences. Machine-readable data: `results.json` (same directory).

| Track | kbps | MP3 SNR | Recon SNR | MP3 SI-SDR | Recon SI-SDR | MP3 LSD (gain-matched) | Recon LSD (gain-matched) |
|---|---:|---:|---:|---:|---:|---:|---:|
| goldberg | 128 | 25.65 | -10.40 | 36.63 | 36.13 | 0.56 | 0.63 |
| goldberg | 256 | 56.21 | -10.46 | 56.21 | 45.65 | 0.12 | 0.29 |
| goldberg | 320 | 61.36 | -10.45 | 61.36 | 45.92 | 0.07 | 0.27 |
| mozart40 | 128 | 21.99 | 7.29 | 23.90 | 23.52 | 2.08 | 2.10 |
| mozart40 | 256 | 37.56 | 7.04 | 37.55 | 33.13 | 0.74 | 0.86 |
| mozart40 | 320 | 43.19 | 7.08 | 43.19 | 34.39 | 0.46 | 0.64 |
| palestrina | 128 | 25.92 | 2.19 | 42.10 | 40.48 | 1.28 | 1.35 |
| palestrina | 256 | 56.04 | 2.15 | 56.04 | 45.27 | 0.29 | 0.52 |
| palestrina | 320 | 59.49 | 2.15 | 59.49 | 45.46 | 0.17 | 0.46 |

SNR/SI-SDR in dB, higher = closer to the lossless excerpt. LSD is gain-matched (raw LSD is in results.json), in dB, lower = closer. SNR has no gain adjustment. All values after sample-accurate alignment.
