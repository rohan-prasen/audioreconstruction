from __future__ import annotations

from pathlib import Path

import click
import numpy as np
import onnxruntime as ort
import torch
from model.v1.config import CHECKPOINTS_DIR
from model.v1.evaluate import load_generator
from rich.console import Console

console = Console()

VERIFY_BATCH_SIZES = (1, 3, 8)


@click.command()
@click.option(
    "--checkpoint",
    type=click.Path(exists=True, path_type=Path),
    default=CHECKPOINTS_DIR / "best",
)
@click.option(
    "--output",
    "output_dir",
    type=click.Path(path_type=Path),
    default=Path(__file__).resolve().parent / "exported",
)
@click.option("--opset", default=18, type=int)
@click.option("--skip-verify", is_flag=True)
def main(checkpoint: Path, output_dir: Path, opset: int, skip_verify: bool) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    device = torch.device("cpu")

    gen = load_generator(checkpoint, device)
    cfg = gen.cfg
    sample_shape = (cfg.in_channels, cfg.segment_length)
    dummy = torch.randn(1, *sample_shape)

    onnx_path = output_dir / "model.onnx"
    torch.onnx.export(
        gen,
        dummy,
        str(onnx_path),
        input_names=["audio"],
        output_names=["audio_out"],
        dynamic_axes={"audio": {0: "batch"}, "audio_out": {0: "batch"}},
        opset_version=opset,
        dynamo=False,  # legacy TorchScript exporter — avoids the onnxscript dependency the dynamo path requires
    )
    cfg.save(output_dir / "config.json")

    size_mb = onnx_path.stat().st_size / 1e6
    console.print(f"[green]Exported {onnx_path} ({size_mb:.1f} MB)[/green]")
    console.print(f"[green]Exported {output_dir / 'config.json'}[/green]")

    if skip_verify:
        return

    options = ort.SessionOptions()
    options.intra_op_num_threads = torch.get_num_threads()
    session = ort.InferenceSession(
        str(onnx_path), sess_options=options, providers=["CPUExecutionProvider"]
    )
    for batch_size in VERIFY_BATCH_SIZES:
        sample = torch.randn(batch_size, *sample_shape)
        with torch.inference_mode():
            expected = gen(sample).numpy()
        actual = session.run(["audio_out"], {"audio": sample.numpy()})[0]
        if actual.shape != expected.shape:
            raise click.ClickException(
                f"Batch {batch_size}: expected shape {expected.shape}, got {actual.shape}"
            )
        max_diff = float(np.abs(expected - actual).max())
        if not max_diff < 1e-3:
            raise click.ClickException(
                f"Batch {batch_size}: max abs diff vs PyTorch {max_diff:.6g} "
                "exceeds tolerance (< 1e-3)"
            )
        console.print(
            f"[green]PASS[/green] batch {batch_size}: "
            f"max abs diff vs PyTorch {max_diff:.6g}"
        )


if __name__ == "__main__":
    main()
