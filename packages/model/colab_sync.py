"""Run one tracked GAN job on an existing Colab session."""

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

import click

from model.checkpoint_sync import receive
from model.tracking import PREFIX, gan_run


def sync(lines, session):
    run_stack = None
    tracker = None
    transfers = None
    completed_runs = 0
    try:
        for line in lines:
            if not line.startswith(PREFIX):
                print(line, end="", flush=True)
                continue
            data = json.loads(line.removeprefix(PREFIX))
            event = data["event"]
            if event == "start" and tracker is None:
                run_stack = ExitStack()
                tracker = run_stack.enter_context(
                    gan_run(data["version"], data["name"])
                )
                transfers = run_stack.enter_context(ThreadPoolExecutor(max_workers=1))
                tracker.set_tag("colab_session", session)
                click.echo(f"MLflow run {tracker.active_run().info.run_id}")
            elif tracker is None or run_stack is None or transfers is None:
                raise RuntimeError("Unexpected Colab tracking event")
            elif event == "params":
                tracker.log_params(data["params"])
            elif event == "metrics":
                tracker.log_metrics(data["metrics"], step=data["step"])
            elif event == "checkpoint":
                uri = urlsplit(tracker.get_artifact_uri())
                if uri.scheme != "file" or uri.netloc:
                    raise ValueError(
                        "Checkpoint sync requires a local MLflow artifact store"
                    )
                dest = Path(url2pathname(uri.path)) / "checkpoints"
                # Drain transfers and surface failures before MLflow closes the run.
                run_stack.callback(
                    transfers.submit(receive, data, session, dest).result
                )
            elif event == "error":
                raise RuntimeError(data["traceback"])
            elif event == "end":
                run_stack.close()
                run_stack = None
                tracker = None
                transfers = None
                completed_runs += 1
            else:
                raise RuntimeError(f"Unknown Colab tracking event: {event}")
        if tracker is not None or completed_runs == 0:
            raise RuntimeError("Colab tracking stream incomplete")
    except BaseException:
        if run_stack is not None:
            run_stack.__exit__(*sys.exc_info())
        raise


def execute(session, args):
    # A fresh interpreter keeps training imports and environment out of the notebook kernel.
    code = f"""
import os, subprocess, sys
with subprocess.Popen([sys.executable, "-u", "-m", *{list(args)!r}, "--track"],
        env=dict(os.environ, GAN_COLAB_STREAM="1"), stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True) as job:
    for line in job.stdout:
        print(line, end="", flush=True)
    if job.wait():
        raise SystemExit(job.returncode)
"""
    command = ["colab", "exec", "-s", session, "--timeout", "0"]
    with subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as proc:
        proc.stdin.write(code)
        proc.stdin.close()
        yield from proc.stdout
        if proc.wait():
            raise click.ClickException(f"Colab exited with status {proc.returncode}")


@click.command(context_settings={"ignore_unknown_options": True})
@click.argument("session")
@click.argument("module")
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
def main(session, module, args):
    """Run MODULE with --track on SESSION and stream its GAN run into local MLflow."""
    sync(execute(session, [module, *args]), session)


if __name__ == "__main__":
    main()
