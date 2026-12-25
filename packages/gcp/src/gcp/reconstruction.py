"""Reconstruction module: local MP3 in, local FLAC out.

Owns segmenting, dynamic batching, trimming padding, FLAC encoding and
metadata copy. Knows nothing about HTTP or blob storage.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import numpy as np
import soundfile as sf
from onnxruntime import InferenceSession

from .audio_io import copy_metadata, load_audio_sf, write_flac
from .batcher import MAX_BATCH_SIZE, InferenceBatcher
from .model.config import ModelConfig

MAX_DURATION_S = 360


class AudioRejected(ValueError):
    """The audio cannot be reconstructed (too long or empty)."""


class Reconstructor:
    def __init__(self, session: InferenceSession, cfg: ModelConfig) -> None:
        self._cfg = cfg
        self._batcher = InferenceBatcher(session)

    @property
    def running(self) -> bool:
        return self._batcher.running

    async def start(self) -> None:
        await self._batcher.warmup(self._cfg)
        await self._batcher.start()

    async def stop(self) -> None:
        await self._batcher.stop()

    async def reconstruct(
        self,
        mp3_path: Path,
        flac_path: Path,
        *,
        timeout: float,
        max_duration_s: int = MAX_DURATION_S,
    ) -> None:
        """Write a reconstructed FLAC with the MP3's tags.

        Raises AudioRejected for unusable audio and TimeoutError when
        inference exceeds `timeout` seconds.
        """
        segments, input_peak = await asyncio.to_thread(
            self._segment, mp3_path, max_duration_s
        )
        results = await asyncio.wait_for(
            self._infer(segments),
            timeout=timeout,
        )
        combined = np.concatenate(
            [
                result[:, :actual_len]
                for result, (_, actual_len) in zip(results, segments, strict=True)
            ],
            axis=-1,
        )
        del segments, results
        # Undo the peak normalisation the model needed; no limiter, the
        # FLAC writer's PCM16 clipping remains the final guard.
        if input_peak > 0:
            combined = combined * input_peak
        await asyncio.to_thread(self._encode, combined, mp3_path, flac_path)

    async def _infer(self, segments):
        results = []
        for start in range(0, len(segments), MAX_BATCH_SIZE):
            batch = segments[start : start + MAX_BATCH_SIZE]
            results.extend(
                await asyncio.gather(*(self._batcher.submit(seg) for seg, _ in batch))
            )
        return results

    def _segment(
        self, path: Path, max_duration_s: int
    ) -> tuple[list[tuple[np.ndarray, int]], float]:
        """Segment peak-normalised audio; also return the original peak
        so the caller can restore the input level."""
        cfg = self._cfg
        info = sf.info(str(path))
        if info.frames / info.samplerate > max_duration_s:
            raise AudioRejected(f"Audio exceeds {max_duration_s} second limit.")
        if info.frames == 0:
            raise AudioRejected("Audio contains no samples.")

        waveform = load_audio_sf(
            path, target_sr=cfg.sample_rate, channels=cfg.in_channels
        )
        peak = float(np.abs(waveform).max())
        if peak > 0:
            waveform /= peak

        seg_len = cfg.segment_length
        segments = []
        for start in range(0, waveform.shape[-1], seg_len):
            chunk = waveform[:, start : start + seg_len]
            actual_len = chunk.shape[-1]
            if actual_len < seg_len:
                chunk = np.pad(chunk, ((0, 0), (0, seg_len - actual_len)))
            segments.append((chunk, actual_len))
        return segments, peak

    def _encode(self, audio: np.ndarray, src_mp3: Path, flac_path: Path) -> None:
        write_flac(audio, flac_path, self._cfg.sample_rate)
        copy_metadata(src_mp3, flac_path)
