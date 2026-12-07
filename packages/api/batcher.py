from __future__ import annotations

import asyncio
import concurrent.futures
import logging
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from onnxruntime import InferenceSession

from .model.config import ModelConfig

logger = logging.getLogger("audioreconstruction")

MAX_BATCH_SIZE = 8
MAX_WAIT_S = 0.25


@dataclass
class SegmentRequest:
    segment: NDArray[np.float32]
    future: asyncio.Future[NDArray[np.float32]]


class InferenceBatcher:
    def __init__(
        self,
        session: InferenceSession,
        *,
        max_batch: int = MAX_BATCH_SIZE,
        max_wait_s: float = MAX_WAIT_S,
    ) -> None:
        self._session = session
        self._max_batch = max_batch
        self._max_wait_s = max_wait_s
        self._queue: asyncio.Queue[SegmentRequest | None] = asyncio.Queue()
        self._task: asyncio.Task | None = None
        self._closing = False
        self._inference_thread = concurrent.futures.ThreadPoolExecutor(max_workers=1)

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done() and not self._closing

    async def warmup(self, cfg: ModelConfig) -> None:
        dummy = np.zeros((1, cfg.in_channels, cfg.segment_length), dtype=np.float32)
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(self._inference_thread, self._forward, dummy)

    async def start(self) -> None:
        self._task = asyncio.create_task(self._worker_loop())

    async def stop(self) -> None:
        if not self._closing:
            self._closing = True
            if self._task is not None:
                self._queue.put_nowait(None)

        try:
            if self._task is not None:
                await self._task
        finally:
            self._inference_thread.shutdown(wait=False)

    async def submit(self, segment: NDArray[np.float32]) -> NDArray[np.float32]:
        if not self.running:
            raise RuntimeError("Inference batcher is not running.")
        future = asyncio.get_running_loop().create_future()
        self._queue.put_nowait(SegmentRequest(segment=segment, future=future))
        return await future

    async def _worker_loop(self) -> None:
        loop = asyncio.get_running_loop()
        while (first := await self._queue.get()) is not None:
            batch = [first]
            deadline = loop.time() + self._max_wait_s
            stopping = False

            while len(batch) < self._max_batch:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    break
                try:
                    item = await asyncio.wait_for(self._queue.get(), timeout=remaining)
                except TimeoutError:
                    break
                if item is None:
                    stopping = True
                    break
                batch.append(item)

            await self._process_batch(batch)
            if stopping:
                break

    async def _process_batch(self, batch: list[SegmentRequest]) -> None:
        batch = [req for req in batch if not req.future.cancelled()]
        if not batch:
            return
        logger.info("Processing batch of %d segment(s)", len(batch))
        try:
            loop = asyncio.get_running_loop()
            inputs = np.stack([req.segment for req in batch])
            outputs = await loop.run_in_executor(
                self._inference_thread, self._forward, inputs
            )
            for req, output in zip(batch, outputs, strict=True):
                if not req.future.done():
                    req.future.set_result(output)
        except Exception as exc:  # noqa: BLE001 - propagate errors to waiters and keep serving
            logger.error("Batch inference failed: %s", exc)
            for req in batch:
                if not req.future.done():
                    req.future.set_exception(exc)

    def _forward(self, inputs: NDArray[np.float32]) -> NDArray[np.float32]:
        (outputs,) = self._session.run(["audio_out"], {"audio": inputs})
        if outputs.shape != inputs.shape:
            raise ValueError(
                f"Expected output shape {inputs.shape}, got {outputs.shape}"
            )
        return outputs
