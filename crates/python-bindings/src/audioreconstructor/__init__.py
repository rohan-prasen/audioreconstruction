"""Thin Python entrypoint for the native Rust Audioreconstructor CLI."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from typing import NoReturn

from audioreconstructor._core import cli_version
from audioreconstructor._core import run_cli as _run_cli

__version__: str = cli_version()
__all__ = ["__version__", "cli_version", "main", "run_cli"]


def run_cli(argv: Sequence[str] | None = None) -> int:
    """Invoke the native Rust CLI in-process and return its exit code."""
    args = list(sys.argv if argv is None else argv)
    return _run_cli(args)


def main(argv: Sequence[str] | None = None) -> NoReturn:
    """Console-script entrypoint for `audioreconstructor`."""
    raise SystemExit(run_cli(argv))
