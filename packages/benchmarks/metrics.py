"""Shared, dependency-light audio comparison metrics.

Design notes (why this module exists):

* Every comparison is **sample-accurately time-aligned** first
  (:func:`align_pair`).  MP3 encoding adds encoder delay and a model may
  shift its output; comparing unaligned waveforms makes SNR/SI-SDR
  meaningless -- a few samples of offset can cost many dB.
* Channels are **never flattened together**.  The previous spectrogram
  similarity reshaped ``(channels, time)`` into one long signal (left
  channel followed by right, with an STFT across the seam) and took a
  magnitude cosine similarity, which is dominated by low-frequency energy
  and reported >99% for audibly different audio.  It has been removed;
  log-spectral distance and per-band error below replace it.
* No metric here is labelled "transparent", "near-identical" or
  "high fidelity".  Numbers are reported with the MP3-input baseline next
  to them; whether a difference is audible is a listening question.

Only ``numpy`` and ``soundfile`` are required.  MP3 decoding is delegated
to libsndfile via soundfile; if your libsndfile build cannot decode MP3,
decode to WAV first (e.g. ``ffmpeg -i in.mp3 out.wav``) -- that is what
the published benchmark in ``results/`` does.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

SAMPLE_RATE = 44100
# MP3 encoder delay is ~1105 samples; model offsets are smaller. 100 ms of
# search range is generous without risking a false lock on a repeated beat.
MAX_LAG_SAMPLES = SAMPLE_RATE // 10
BANDS_HZ = ((0, 4_000), (4_000, 8_000), (8_000, 12_000), (12_000, 16_000),
            (16_000, 18_000), (18_000, 20_000), (20_000, 22_050))


def _resample_fft(x: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    """Resample (channels, time) by FFT truncation/zero-padding."""
    if sr_in == sr_out:
        return x
    n_in = x.shape[-1]
    n_out = round(n_in * sr_out / sr_in)
    spectrum = np.fft.rfft(x, axis=-1)
    out = np.zeros((x.shape[0], n_out // 2 + 1), dtype=complex)
    keep = min(spectrum.shape[-1], out.shape[-1])
    out[:, :keep] = spectrum[:, :keep]
    return np.fft.irfft(out, n=n_out, axis=-1) * (n_out / n_in)


def load_audio(path: str | Path, target_sr: int = SAMPLE_RATE) -> np.ndarray:
    """Load audio as float64 ``(channels, time)`` at ``target_sr``.

    Falls back to ffmpeg decoding if libsndfile cannot read the file
    (observed with some FLACs written by the audioreconstructor CLI,
    which ffmpeg reads fine). The fallback is announced on stderr so
    benchmark runs never silently change decoder.
    """
    try:
        data, sr = sf.read(str(path), dtype="float64", always_2d=True)
    except Exception:  # noqa: BLE001 - any libsndfile failure falls back to ffmpeg
        import subprocess
        import sys
        import tempfile

        print(
            f"[warn] libsndfile could not read {path}; decoding with ffmpeg",
            file=sys.stderr,
        )
        with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-i",
                    str(path),
                    "-c:a",
                    "pcm_f32le",
                    tmp.name,
                ],
                check=True,
            )
            data, sr = sf.read(tmp.name, dtype="float64", always_2d=True)
    x = data.T
    if sr != target_sr:
        x = _resample_fft(x, sr, target_sr)
    return x


def find_lag(ref: np.ndarray, deg: np.ndarray, max_lag: int = MAX_LAG_SAMPLES) -> int:
    """Lag of ``deg`` relative to ``ref``, in samples.

    Positive means ``deg`` is delayed (its content starts later) and must
    be shifted left by that many samples to line up with ``ref``.
    Estimated by FFT cross-correlation of the mono mixes, demeaned.
    """
    a = ref.mean(axis=0)
    b = deg.mean(axis=0)
    a = a - a.mean()
    b = b - b.mean()
    n = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    corr = np.fft.irfft(np.fft.rfft(b, n) * np.conj(np.fft.rfft(a, n)), n)
    # corr[k] = sum_t b[t] * a[t-k]; peak at k = delay of b relative to a.
    lags = np.concatenate([np.arange(0, max_lag + 1), np.arange(-max_lag, 0)])
    values = np.concatenate([corr[: max_lag + 1], corr[-max_lag:]])
    return int(lags[int(np.argmax(values))])


def align_pair(
    ref: np.ndarray, deg: np.ndarray, max_lag: int = MAX_LAG_SAMPLES
) -> tuple[np.ndarray, np.ndarray, int]:
    """Time-align ``deg`` to ``ref`` and trim both to the overlap.

    Returns ``(ref_aligned, deg_aligned, lag_samples)``.  Channel counts
    are matched by truncating to the smaller count (a mono reference
    duplicated to stereo by the caller stays stereo).
    """
    channels = min(ref.shape[0], deg.shape[0])
    ref, deg = ref[:channels], deg[:channels]
    lag = find_lag(ref, deg, max_lag)
    if lag > 0:
        deg = deg[:, lag:]
    elif lag < 0:
        ref = ref[:, -lag:]
    length = min(ref.shape[-1], deg.shape[-1])
    return ref[:, :length], deg[:, :length], lag


def snr_db(ref: np.ndarray, deg: np.ndarray) -> float:
    """Plain SNR in dB, pooled over channels. No gain adjustment."""
    signal = float((ref**2).sum())
    noise = float(((ref - deg) ** 2).sum())
    return float(10 * np.log10(signal / max(noise, 1e-20)))


def optimal_gain(ref: np.ndarray, deg: np.ndarray) -> float:
    """Least-squares gain ``g`` minimising ``||ref - g*deg||``."""
    denom = float((deg**2).sum())
    return float((ref * deg).sum() / denom) if denom > 0 else 0.0


def si_sdr_db(ref: np.ndarray, deg: np.ndarray) -> float:
    """Scale-invariant SDR in dB, pooled over channels.

    Equivalent to SNR after optimal gain adjustment (plus mean removal),
    so it answers "is the waveform shape closer?" separately from
    "is the level the same?".  Report it next to plain SNR, not instead.
    """
    ref_c = ref - ref.mean(axis=-1, keepdims=True)
    deg_c = deg - deg.mean(axis=-1, keepdims=True)
    alpha = float((deg_c * ref_c).sum() / max(float((ref_c**2).sum()), 1e-20))
    target = alpha * ref_c
    noise = deg_c - target
    return float(
        10 * np.log10(float((target**2).sum()) / max(float((noise**2).sum()), 1e-20))
    )


def _stft(x: np.ndarray, n_fft: int = 2048, hop: int = 512) -> np.ndarray:
    """Complex STFT of a 1-D signal, Hann window, centre-padded."""
    window = np.hanning(n_fft)
    padded = np.pad(x, n_fft // 2, mode="reflect")
    frames = 1 + (len(padded) - n_fft) // hop
    strides = (padded.strides[0] * hop, padded.strides[0])
    framed = np.lib.stride_tricks.as_strided(
        padded, shape=(frames, n_fft), strides=strides
    )
    return np.fft.rfft(framed * window, axis=-1).T  # (freq, time)


def lsd_db(
    ref: np.ndarray, deg: np.ndarray, n_fft: int = 2048, hop: int = 512
) -> float:
    """Log-spectral distance in dB, per channel then averaged.

    RMS difference of ``10*log10`` power spectra over frequency, averaged
    over frames.  Lower is closer; 0 is identical.  Power spectra are
    floored 80 dB below the reference channel's peak bin before taking
    logs, so silent frames and empty high-frequency bins do not dominate
    the score.  (The previous implementation omitted the factor of 10,
    used a mono mixdown, and never time-aligned, so its values are not
    comparable to these.)
    """
    per_channel = []
    for ch in range(ref.shape[0]):
        ref_pow = np.abs(_stft(ref[ch], n_fft, hop)) ** 2
        deg_pow = np.abs(_stft(deg[ch], n_fft, hop)) ** 2
        frames = min(ref_pow.shape[-1], deg_pow.shape[-1])
        floor = float(ref_pow.max()) * 1e-8  # -80 dB relative to peak bin
        diff = 10 * np.log10(np.maximum(ref_pow[:, :frames], floor)) - 10 * np.log10(
            np.maximum(deg_pow[:, :frames], floor)
        )
        per_channel.append(float(np.sqrt((diff**2).mean(axis=0)).mean()))
    return float(np.mean(per_channel))


def band_analysis(
    ref: np.ndarray, deg: np.ndarray, sr: int = SAMPLE_RATE
) -> list[dict]:
    """Per-frequency-band energy and error, pooled over channels.

    For each band: the reference's share of total energy, the degraded
    signal's band energy relative to the reference (dB; negative means
    energy is missing, e.g. MP3 lowpass), and band SNR (reference band
    energy over complex spectral error energy in that band).
    """
    ref_specs = [_stft(ref[ch]) for ch in range(ref.shape[0])]
    deg_specs = [_stft(deg[ch]) for ch in range(deg.shape[0])]
    freqs = np.fft.rfftfreq(2048, 1 / sr)
    total_ref = sum(float((np.abs(s) ** 2).sum()) for s in ref_specs)
    rows = []
    for lo, hi in BANDS_HZ:
        mask = (freqs >= lo) & (freqs < hi if hi < sr // 2 else freqs <= hi)
        ref_e = sum(float((np.abs(s[mask]) ** 2).sum()) for s in ref_specs)
        deg_e = sum(float((np.abs(s[mask]) ** 2).sum()) for s in deg_specs)
        err_e = sum(
            float((np.abs(r[mask] - d[mask]) ** 2).sum())
            for r, d in zip(ref_specs, deg_specs)
        )
        rows.append(
            {
                "band_hz": [lo, hi],
                "ref_energy_share_pct": 100.0 * ref_e / max(total_ref, 1e-20),
                "deg_vs_ref_energy_db": float(
                    10 * np.log10(max(deg_e, 1e-20) / max(ref_e, 1e-20))
                ),
                "band_snr_db": float(10 * np.log10(ref_e / max(err_e, 1e-20))),
            }
        )
    return rows


def compare(ref: np.ndarray, deg: np.ndarray, sr: int = SAMPLE_RATE) -> dict:
    """Align ``deg`` to ``ref`` and compute the full metric set."""
    ref_a, deg_a, lag = align_pair(ref, deg)
    gain = optimal_gain(ref_a, deg_a)
    # Gain-matched variants separate "wrong level" from "wrong shape".
    # They separate level errors from shape errors; raw SNR/LSD plus
    # peak/RMS below catch level bugs (2.0.1 peak-normalised output).
    deg_gm = deg_a * gain
    # Noise floor: RMS of the degraded signal in the quietest decile of
    # reference frames. Added hiss/white noise shows up here even when
    # overall metrics look fine.
    frame = 2048
    n_frames = ref_a.shape[-1] // frame
    if n_frames >= 10:
        ref_frames = ref_a[:, : n_frames * frame].reshape(ref_a.shape[0], n_frames, frame)
        deg_frames = deg_a[:, : n_frames * frame].reshape(deg_a.shape[0], n_frames, frame)
        ref_frame_rms = np.sqrt((ref_frames**2).mean(axis=(0, 2)))
        quiet = ref_frame_rms <= np.percentile(ref_frame_rms, 10)
        quiet_ref_rms = float(np.sqrt((ref_frames[:, quiet] ** 2).mean()))
        quiet_deg_rms = float(np.sqrt((deg_frames[:, quiet] ** 2).mean()))
    else:
        quiet_ref_rms = quiet_deg_rms = 0.0
    # Per-5s segment SI-SDR spread: within-track variance, so a mean
    # over few tracks is not the only evidence.
    seg = 5 * sr
    seg_scores = [
        si_sdr_db(ref_a[:, i:i + seg], deg_a[:, i:i + seg])
        for i in range(0, ref_a.shape[-1] - seg + 1, seg)
    ]
    peak = float(np.abs(deg_a).max()) if deg_a.size else 0.0
    ref_peak = float(np.abs(ref_a).max()) if ref_a.size else 0.0
    rms = float(np.sqrt((deg_a**2).mean())) if deg_a.size else 0.0
    ref_rms = float(np.sqrt((ref_a**2).mean())) if ref_a.size else 0.0
    return {
        "peak_dbfs": float(20 * np.log10(max(peak, 1e-20))),
        "ref_peak_dbfs": float(20 * np.log10(max(ref_peak, 1e-20))),
        "rms_dbfs": float(20 * np.log10(max(rms, 1e-20))),
        "ref_rms_dbfs": float(20 * np.log10(max(ref_rms, 1e-20))),
        "clipped_samples": int((np.abs(deg_a) >= 1.0).sum()),
        "quiet_rms_dbfs": float(20 * np.log10(max(quiet_deg_rms, 1e-20))),
        "ref_quiet_rms_dbfs": float(20 * np.log10(max(quiet_ref_rms, 1e-20))),
        "quiet_rms_delta_db": float(
            20 * np.log10(max(quiet_deg_rms, 1e-20) / max(quiet_ref_rms, 1e-20))
        ),
        "lag_samples": lag,
        "lag_ms": 1000.0 * lag / sr,
        "duration_s": ref_a.shape[-1] / sr,
        "channels": int(ref_a.shape[0]),
        "snr_db": snr_db(ref_a, deg_a),
        "si_sdr_db": si_sdr_db(ref_a, deg_a),
        "optimal_gain": gain,
        "lsd_db": lsd_db(ref_a, deg_a),
        "lsd_gain_matched_db": lsd_db(ref_a, deg_gm),
        "bands": band_analysis(ref_a, deg_a, sr),
        "bands_gain_matched": band_analysis(ref_a, deg_gm, sr),
        "segment_si_sdr_db": seg_scores,
        "segment_si_sdr_stdev_db": float(np.std(seg_scores)) if seg_scores else 0.0,
    }


def residual_analysis(ref: np.ndarray, mp3: np.ndarray, recon: np.ndarray,
                      sr: int = SAMPLE_RATE) -> dict:
    """How well does the reconstruction predict the true residual?

    True residual = lossless - MP3-decoded. Predicted residual =
    reconstruction - MP3-decoded. Correlation near 1 = the model adds
    the right waveform; near 0 = energy-matched invention. Also HF
    (16-20 kHz) band correlation, where MP3 loss concentrates.
    """
    ref_a, mp3_a, _ = align_pair(ref, mp3)
    _, recon_a, _ = align_pair(ref, recon)
    n = min(ref_a.shape[-1], mp3_a.shape[-1], recon_a.shape[-1])
    ref_a, mp3_a, recon_a = ref_a[:, :n], mp3_a[:, :n], recon_a[:, :n]
    true_res = (ref_a - mp3_a).ravel()
    pred_res = (recon_a - mp3_a).ravel()
    denom = float(np.sqrt((true_res**2).sum() * (pred_res**2).sum()))
    corr = float((true_res * pred_res).sum() / denom) if denom > 0 else 0.0
    # HF correlation via STFT bins 16-20 kHz, complex coherence magnitude
    freqs = np.fft.rfftfreq(2048, 1 / sr)
    mask = (freqs >= 16_000) & (freqs < 20_000)
    num = den_t = den_p = 0.0
    for ch in range(ref_a.shape[0]):
        t = (_stft(ref_a[ch]) - _stft(mp3_a[ch]))[mask]
        q = (_stft(recon_a[ch]) - _stft(mp3_a[ch]))[mask]
        num += float(np.abs((t * np.conj(q)).sum()))
        den_t += float((np.abs(t) ** 2).sum())
        den_p += float((np.abs(q) ** 2).sum())
    hf = num / float(np.sqrt(den_t * den_p)) if den_t > 0 and den_p > 0 else 0.0
    return {
        "residual_correlation": corr,
        "hf_residual_coherence": float(hf),
        "residual_energy_ratio": float(
            (pred_res**2).sum() / max(float((true_res**2).sum()), 1e-20)
        ),
    }


def compare_files(ref_path: str | Path, deg_path: str | Path) -> dict:
    return compare(load_audio(ref_path), load_audio(deg_path))


def format_report(title: str, result: dict) -> str:
    lines = [
        title,
        (
            f"  aligned lag: {result['lag_samples']} samples "
            f"({result['lag_ms']:.2f} ms), {result['duration_s']:.1f}s, "
            f"{result['channels']}ch @ {SAMPLE_RATE} Hz"
        ),
        f"  SNR (no gain adj.):  {result['snr_db']:.2f} dB   (higher = closer)",
        f"  SI-SDR (gain-free):  {result['si_sdr_db']:.2f} dB   (higher = closer)",
        (
            f"  optimal gain:        {result['optimal_gain']:.4f} "
            f"(1.0 = same level as reference)"
        ),
        f"  LSD:                 {result['lsd_db']:.2f} dB   (lower = closer)",
        f"  LSD (gain-matched):  {result['lsd_gain_matched_db']:.2f} dB",
        "  band (gain-matched)  ref share   energy vs ref   band SNR",
    ]
    for band in result["bands_gain_matched"]:
        lo, hi = band["band_hz"]
        lines.append(
            f"  {lo / 1000:4.0f}-{hi / 1000:<4.0f} kHz"
            f"  {band['ref_energy_share_pct']:8.3f}%"
            f"  {band['deg_vs_ref_energy_db']:+12.2f} dB"
            f"  {band['band_snr_db']:8.2f} dB"
        )
    lines.append(
        "  Note: compare against the MP3-input baseline (eval_mp3) before "
        "drawing conclusions;\n  a reconstruction only helps on a metric if "
        "it beats the MP3 it started from."
    )
    return "\n".join(lines)
