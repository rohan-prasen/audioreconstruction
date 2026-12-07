import asyncio

import numpy as np
import pytest
from api.batcher import InferenceBatcher
from api.model.config import ModelConfig


class RecordingSession:
    def __init__(self):
        self.batch_sizes = []
        self.fail_next = False

    def run(self, outputs, inputs):
        audio = inputs["audio"]
        self.batch_sizes.append(audio.shape[0])
        if self.fail_next:
            self.fail_next = False
            raise RuntimeError("Inference failed")
        return [audio + 1]


def test_batcher_runs_actual_sizes_and_recovers_from_errors():
    async def run():
        session = RecordingSession()
        batcher = InferenceBatcher(session, max_wait_s=0.02)
        await batcher.warmup(ModelConfig(44100, 4, 2))
        await batcher.start()
        try:
            for size in (1, 3, 8):
                segments = [np.full((2, 4), i, dtype=np.float32) for i in range(size)]
                results = await asyncio.gather(
                    *(batcher.submit(seg) for seg in segments)
                )
                np.testing.assert_array_equal(results, np.stack(segments) + 1)

            session.fail_next = True
            failures = await asyncio.gather(
                *(batcher.submit(segments[0]) for _ in range(3)),
                return_exceptions=True,
            )
            assert [str(exc) for exc in failures] == ["Inference failed"] * 3
            np.testing.assert_array_equal(
                await batcher.submit(segments[0]), segments[0] + 1
            )
            assert session.batch_sizes == [1, 1, 3, 8, 3, 1]
        finally:
            await batcher.stop()

    asyncio.run(run())


def test_shutdown_drains_partial_batch():
    async def run():
        session = RecordingSession()
        batcher = InferenceBatcher(session, max_wait_s=5)
        segment = np.zeros((2, 4), dtype=np.float32)
        await batcher.start()
        pending = asyncio.create_task(batcher.submit(segment))
        await asyncio.sleep(0)
        await asyncio.wait_for(batcher.stop(), timeout=1)
        np.testing.assert_array_equal(await pending, segment + 1)
        assert session.batch_sizes == [1]

        with pytest.raises(RuntimeError, match="not running"):
            await batcher.submit(segment)

    asyncio.run(run())
