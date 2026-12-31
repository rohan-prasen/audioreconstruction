from __future__ import annotations

import os
from pathlib import Path

import torch
from safetensors.torch import load_file, save_file

from model.checkpoint_sync import stage
from model.tracking import emit


def save_v2_checkpoint(
    generator: torch.nn.Module,
    optimizer_g: torch.optim.Optimizer,
    epoch: int,
    path: Path,
    *,
    discriminator: torch.nn.Module | None = None,
    optimizer_d: torch.optim.Optimizer | None = None,
) -> None:
    """Save v2 checkpoint in the exact 4-file format expected by Colab checkpoint sync."""
    path.mkdir(parents=True, exist_ok=True)
    save_file(generator.state_dict(), path / "generator.safetensors")

    disc_state = (
        discriminator.state_dict()
        if discriminator is not None
        else {"_unused": torch.zeros(1, dtype=torch.float32)}
    )
    save_file(disc_state, path / "discriminator.safetensors")

    state: dict[str, object] = {
        "epoch": epoch,
        "optimizer_g": optimizer_g.state_dict(),
        "has_discriminator": discriminator is not None,
    }
    if optimizer_d is not None:
        state["optimizer_d"] = optimizer_d.state_dict()
    torch.save(state, path / "training_state.pt")
    generator.cfg.save(path / "config.json")

    if os.environ.get("GAN_COLAB_STREAM") == "1":
        kind = "latest" if path.name.startswith("epoch_") else path.name
        emit("checkpoint", **stage(path, kind, epoch))


def load_v2_checkpoint(
    path: Path,
    generator: torch.nn.Module,
    optimizer_g: torch.optim.Optimizer | None = None,
    *,
    discriminator: torch.nn.Module | None = None,
    optimizer_d: torch.optim.Optimizer | None = None,
    allow_partial: bool = False,
) -> int:
    gen_state = load_file(path / "generator.safetensors")
    if (
        allow_partial
        and "head.weight" in gen_state
        and "hf_head.weight" not in gen_state
    ):
        gen_state = dict(gen_state)
        gen_state["hf_head.weight"] = gen_state.pop("head.weight")
        if "head.bias" in gen_state:
            gen_state["hf_head.bias"] = gen_state.pop("head.bias")
    generator.load_state_dict(gen_state, strict=not allow_partial)
    disc_path = path / "discriminator.safetensors"
    if discriminator is not None and disc_path.exists():
        disc_state = load_file(disc_path)
        if "_unused" not in disc_state:
            discriminator.load_state_dict(disc_state)

    training_state_path = path / "training_state.pt"
    if not training_state_path.exists():
        return 0

    state = torch.load(training_state_path, map_location="cpu", weights_only=True)
    if optimizer_g is not None and "optimizer_g" in state:
        optimizer_g.load_state_dict(state["optimizer_g"])
    if optimizer_d is not None and "optimizer_d" in state:
        optimizer_d.load_state_dict(state["optimizer_d"])
    return int(state["epoch"])
