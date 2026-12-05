# audioreconstructor-python-bindings Specification

## Purpose

Packages the native Rust Audioreconstructor CLI (`crates/cli`, `crates/core`, and `crates/tui`) into the single PyPI-ready Maturin + PyO3 Python distribution `audioreconstructor` v2.0.0, providing an ultra-thin zero-dependency Python entrypoint that delegates all CLI parsing, inline TUI rendering, asset caching, and ONNX reconstruction in-process to Rust.

## Requirements

### Requirement: Package audioreconstructor v2.0.0 as a single zero-dependency Maturin distribution

The workspace SHALL build and expose `audioreconstructor` version `2.0.0` directly from `crates/python-bindings` using Maturin and PyO3 (`abi3-py39`), supporting Python `>=3.10` with zero third-party Python runtime dependencies (`dependencies = []`), and retiring the legacy pure-Python Hatchling package in `packages/cli`. Installing the package SHALL register the `audioreconstructor` console script and support `python -m audioreconstructor`.

#### Scenario: Installed Python package exposes console script and module entrypoint with zero third-party dependencies

- **WHEN** `audioreconstructor` is installed from `crates/python-bindings` into a Python `>=3.10` environment
- **THEN** package metadata reports name `audioreconstructor`, version `2.0.0`, `Requires-Python: >=3.10`, and zero third-party runtime dependencies
- **AND** invoking `audioreconstructor --version` and `python -m audioreconstructor --version` both print `audioreconstructor 2.0.0` and exit with code `0`

#### Scenario: Legacy packages/cli launcher is retired cleanly from the workspace

- **WHEN** the Python workspace is synced and resolved via `uv sync --locked`
- **THEN** `audioreconstructor` resolves uniquely to `crates/python-bindings` with no duplicate `packages/cli` distribution or `audioreconstructor-native` split package

### Requirement: Bridge Python CLI arguments in-process to Rust crates/cli without holding the GIL

The compiled PyO3 extension module (`audioreconstructor._core`) SHALL expose `run_cli(argv: list[str]) -> int` and `cli_version() -> str`. Calling `run_cli` SHALL release the Python GIL before executing Rust CLI work, parse `argv` via `crates/cli` without terminating the host Python process via `std::process::exit`, and return the resulting integer exit code (`0` for success/`--help`/`--version`, `2` for usage/parse errors, non-zero for runtime/health failures) to the Python entrypoint.

#### Scenario: Help, version, and usage errors return clean integer exit codes in-process

- **WHEN** Python calls `audioreconstructor.run_cli(["audioreconstructor", "--version"])`, `run_cli(["audioreconstructor", "--help"])`, and `run_cli(["audioreconstructor", "enhance"])`
- **THEN** `--version` and `--help` return `0` without killing the Python interpreter process
- **AND** missing-target `enhance` returns a non-zero exit code with actionable usage guidance

#### Scenario: Positional directory guidance and doctor diagnostics flow through Rust crates/cli

- **WHEN** Python invokes `audioreconstructor enhance <EXISTING_DIR>` or `audioreconstructor doctor --cache-dir <EMPTY_DIR>`
- **THEN** positional directory `enhance` exits non-zero with guidance to pass `--folder`
- **AND** `doctor` against an empty cache directory reports unhealthy diagnostics cleanly via `crates/tui` and exits with code `1` without a Rust panic or Python traceback

### Requirement: Preserve release manifest tooling and document v2.0.0 changes with measured deltas

The `audioreconstructor` package directory (`crates/python-bindings`) SHALL retain the schema-1 release manifest generator (`tools/generate_manifest.py`), provide an up-to-date `README.md` matching v2.0.0 CLI ergonomics (`setup`, `doctor`, positional/optional `--input`/`--output`, `--folder` `_enhanced` trees), and ship a `CHANGELOG.md` preserving the v1.0.1–v1.3.0 history alongside a measured `2.0.0` release note detailing architectural, dependency, ergonomic, and runtime differences from v1.3.0.

#### Scenario: Release manifest tool produces valid schema-1 manifests after migration

- **WHEN** `crates/python-bindings/tools/generate_manifest.py` runs against a directory of release assets for version `2.0.0`
- **THEN** it writes a valid schema-version-1 `manifest.json` containing tag `audioreconstructor-v2.0.0`, exact byte sizes, and SHA-256 digests matching `crates/cli`'s manifest contract

#### Scenario: Changelog documents measured v1.3.0 to v2.0.0 migration deltas

- **WHEN** a maintainer or user inspects `crates/python-bindings/CHANGELOG.md`
- **THEN** it preserves the v1.0.1–v1.3.0 entries and includes a `2.0.0` section summarizing the Rust rewrite, removal of PyInstaller/SciPy/Click/Rich/certifi, measurable dependency and architecture deltas, and breaking CLI/packaging changes

### Requirement: Verify the Maturin PyO3 bridge across Rust unit tests, Python pytest tests, and PR CI

`crates/python-bindings` SHALL keep all Rust unit tests under `crates/python-bindings/tests/unit/` (never inline in `src/`) and provide a Python `pytest` test suite under `crates/python-bindings/tests/` verifying the compiled extension, console script, module entrypoint, exit codes, and manifest tool. PR CI (`.github/workflows/ci.yml`) SHALL provision native audio dependencies (`libsndfile`) and Rust where Python workspace tests run so `uv sync --locked`, `ruff`, `pytest`, and `cargo test --workspace --locked` all verify the linked Python → PyO3 → Rust CLI end-to-end.

#### Scenario: Local and CI test suites pass against the compiled Maturin extension

- **WHEN** `cargo test --workspace --locked`, `uv run --locked ruff check .`, and `uv run --locked pytest` execute in an environment with Rust and `libsndfile`
- **THEN** Rust unit tests in `crates/python-bindings/tests/unit/`, Python bridge tests in `crates/python-bindings/tests/`, and all other workspace tests pass cleanly
