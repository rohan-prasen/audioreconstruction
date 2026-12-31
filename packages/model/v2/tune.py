"""Optuna hyperparameter tuning for model v2 with per-trial MLflow tracking."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

import click
import optuna

from model.tracking import gan_run
from model.v2.config import (
    CHECKPOINTS_V2_DIR,
    DataV2Config,
    ModelV2Config,
    TrainV2Config,
)
from model.v2.train import run_training


def optuna_score(metrics: dict[str, float]) -> float:
    """Maximize mean SI-SDR gain over MP3 while penalizing any LSD regression."""
    sdr_delta = float(metrics.get("val_si_sdr_delta", -100.0))
    lsd_delta = float(metrics.get("val_lsd_delta", 0.0))
    return sdr_delta - 0.1 * max(lsd_delta, 0.0)


def run_study(
    model_cfg: ModelV2Config,
    data_cfg: DataV2Config,
    output_json: Path,
    *,
    n_trials: int = 6,
    trial_epochs: int = 2,
    batch_size: int = 4,
    crops_per_track: int = 3,
    num_workers: int = 2,
    use_checkpointing: bool = False,
    log_interval: int = 25,
    track: bool = False,
    seed: int = 42,
) -> dict[str, object]:
    sampler = optuna.samplers.TPESampler(seed=seed)
    pruner = optuna.pruners.MedianPruner(n_startup_trials=2, n_warmup_steps=1)
    study = optuna.create_study(
        study_name="v2-fidelity-tuning",
        direction="maximize",
        sampler=sampler,
        pruner=pruner,
    )

    def objective(trial: optuna.Trial) -> float:
        lr = trial.suggest_float("lr_generator", 5e-5, 5e-4, log=True)
        wave_w = trial.suggest_float("waveform_l1_weight", 20.0, 200.0)
        sdr_w = trial.suggest_float("si_sdr_loss_weight", 0.2, 2.0)
        spec_w = trial.suggest_float("spectral_loss_weight", 5.0, 40.0)
        hf_w = trial.suggest_float("hf_spectral_weight", 5.0, 30.0)

        train_cfg = TrainV2Config(
            epochs=trial_epochs,
            batch_size=batch_size,
            crops_per_track=crops_per_track,
            lr_generator=lr,
            waveform_l1_weight=wave_w,
            si_sdr_loss_weight=sdr_w,
            spectral_loss_weight=spec_w,
            hf_spectral_weight=hf_w,
            use_checkpointing=use_checkpointing,
            log_interval=log_interval,
            val_interval=1,
            num_workers=num_workers,
            seed=seed + trial.number,
        )

        best_score = float("-inf")

        def on_epoch(epoch: int, metrics: dict[str, float]) -> None:
            nonlocal best_score
            score = optuna_score(metrics)
            best_score = max(best_score, score)
            trial.report(score, step=epoch)
            if trial.should_prune():
                raise optuna.TrialPruned()

        print(
            f"\n=== Optuna Trial {trial.number + 1}/{n_trials} | "
            f"lr={lr:.2e} wave={wave_w:.1f} sdr={sdr_w:.2f} "
            f"spec={spec_w:.1f} hf={hf_w:.1f} ===",
            flush=True,
        )

        with TemporaryDirectory() as tmp_ckpt:
            pruned = False
            if track:
                with gan_run("v2", f"v2-optuna-trial-{trial.number}") as tracker:
                    tracker.log_params(
                        asdict(model_cfg)
                        | asdict(train_cfg)
                        | {"optuna_trial": trial.number}
                    )
                    try:
                        run_training(
                            model_cfg,
                            train_cfg,
                            data_cfg,
                            Path(tmp_ckpt),
                            tracker=tracker,
                            save_checkpoints=False,
                            epoch_callback=on_epoch,
                        )
                    except optuna.TrialPruned:
                        pruned = True
                        tracker.log_metrics({"optuna_pruned": 1.0}, step=trial_epochs)
                    else:
                        tracker.log_metrics(
                            {"optuna_objective": best_score}, step=trial_epochs
                        )
                if pruned:
                    raise optuna.TrialPruned()
            else:
                run_training(
                    model_cfg,
                    train_cfg,
                    data_cfg,
                    Path(tmp_ckpt),
                    save_checkpoints=False,
                    epoch_callback=on_epoch,
                )

        return best_score

    study.optimize(objective, n_trials=n_trials)

    result = {
        "best_trial": study.best_trial.number,
        "best_value": float(study.best_value),
        "best_params": dict(study.best_params),
        "n_trials": len(study.trials),
    }
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(result, indent=2))
    print(
        f"\n=== Best Optuna Trial #{result['best_trial']} (score={result['best_value']:+.3f}) ===",
        flush=True,
    )
    print(json.dumps(result["best_params"], indent=2), flush=True)
    return result


@click.command()
@click.option("--track", is_flag=True, help="Log each Optuna trial to MLflow.")
@click.option("--n-trials", default=6, type=int)
@click.option("--trial-epochs", default=2, type=int)
@click.option("--batch-size", default=4, type=int)
@click.option("--crops-per-track", default=3, type=int)
@click.option("--num-workers", default=2, type=int)
@click.option("--no-checkpointing", is_flag=True)
@click.option("--log-interval", default=25, type=int)
@click.option(
    "--output-json",
    type=click.Path(path_type=Path),
    default=CHECKPOINTS_V2_DIR / "runs" / "optuna_best.json",
)
@click.option(
    "--data-lossless",
    type=click.Path(exists=True, path_type=Path),
    default=Path("data/lossless"),
)
@click.option(
    "--data-lossy",
    type=click.Path(exists=True, path_type=Path),
    default=Path("data/lossy"),
)
@click.option(
    "--metadata",
    type=click.Path(exists=True, path_type=Path),
    default=None,
)
def main(
    track: bool,
    n_trials: int,
    trial_epochs: int,
    batch_size: int,
    crops_per_track: int,
    num_workers: int,
    no_checkpointing: bool,
    log_interval: int,
    output_json: Path,
    data_lossless: Path,
    data_lossy: Path,
    metadata: Path | None,
) -> None:
    model_cfg = ModelV2Config()
    data_cfg = DataV2Config(
        lossless_dir=data_lossless,
        lossy_dir=data_lossy,
        metadata_path=metadata,
    )
    run_study(
        model_cfg,
        data_cfg,
        output_json,
        n_trials=n_trials,
        trial_epochs=trial_epochs,
        batch_size=batch_size,
        crops_per_track=crops_per_track,
        num_workers=num_workers,
        use_checkpointing=not no_checkpointing,
        log_interval=log_interval,
        track=track,
    )


if __name__ == "__main__":
    main()
