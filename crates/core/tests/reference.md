# Python reconstruction reference

The reference is `packages/onnx/inference.py` at repository commit
`d8aa540971efe1dca72b5b7aec28616e754d583e`.

| Asset | SHA-256 |
| --- | --- |
| `packages/onnx/exported/model.onnx` | `b08db07825ebb164a927e9ef50dc5e566d1c13c0515af039fc2350b7a523c379` |
| `packages/onnx/exported/config.json` | `e0f04977e97339ed3b344acd0df48d15377e922b83402016ec6c5ccecfff2ab6` |

The CPU session reports float32 tensors named `audio` and `audio_out`, both
shaped `[1, 2, 131072]`. The config specifies 44,100 Hz. SoundFile writes
PCM_16 FLAC by default.

Verified on macOS arm64 with Python 3.12.15, ONNX Runtime 1.20.1,
NumPy 2.5.5, SciPy 1.18.1, SoundFile 0.14.0 (libsndfile 1.2.2),
and Mutagen 1.48.1.

```sh
python -m audioreconstruction_onnx.inference \
  --model packages/onnx/exported/model.onnx \
  --config packages/onnx/exported/config.json \
  --provider cpu --self-test
```

Result was `PROGRESS 100`, a benign diagnostic about the synthetic WAV's
absent ID3 tags, a completed FLAC, and `SELF-TEST PASS`.
