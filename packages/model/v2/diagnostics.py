"""Reference-relative preservation diagnostics for stereo 44.1 kHz audio."""

import math

import torch

BANDS = ((0, 4000), (4000, 8000), (8000, 16000), (16000, 19500), (19500, 22000))


def passage_scores(waves: torch.Tensor) -> dict[str, float]:
    """Positive deltas mean less error than the decoded input. Include the last partial second."""
    ref = waves[0]
    error = waves[1:] - ref
    side = error[:, 0] - error[:, 1]
    side_power = side.square().mean(1)
    result = {
        "side_error_delta_db": 10
        * math.log10((side_power[0].item() + 1e-12) / (side_power[1].item() + 1e-12))
    }
    by_level = {"quiet": [], "loud": [], "middle": []}
    worst = (math.inf, 0)
    for second, block in enumerate(waves.split(44100, -1)):
        power = block[0].square().mean().item()
        level = "quiet" if power < 1e-4 else "loud" if power >= 1e-2 else "middle"
        before, after = (block[1:] - block[0]).square().mean((1, 2)).tolist()
        gain = 10 * math.log10((before + 1e-12) / (after + 1e-12))
        by_level[level].append(gain)
        worst = min(worst, (gain, second))
    result["worst_delta_db"], result["worst_second"] = worst
    for level, values in by_level.items():
        result[level + "_windows"] = len(values)
        if values:
            result[level + "_delta_db"] = sum(values) / len(values)
            result[level + "_regressions"] = sum(v < 0 for v in values)
    return result


def clean_scores(ref: torch.Tensor, output: torch.Tensor) -> dict[str, float]:
    if ref.shape != output.shape or not torch.isfinite(output).all():
        raise ValueError("Invalid clean pass-through output")
    error = output - ref
    snr = 10 * math.log10(
        (ref.square().mean().item() + 1e-12) / (error.square().mean().item() + 1e-12)
    )
    return {"snr_db": snr, "max_abs_change": error.abs().max().item()}
