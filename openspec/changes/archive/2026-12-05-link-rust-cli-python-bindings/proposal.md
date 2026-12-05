## Why

The Rust CLI (`crates/cli`), ONNX reconstruction engine (`crates/core`), and Codex-style inline TUI (`crates/tui`) are now complete, yet the published Python package (`audioreconstructor`, currently v1.3.0 in `packages/cli/`) still runs the legacy Click/Rich/PyInstaller subprocess launcher and `crates/python-bindings/` only exposes a `hello_from_bin()` stub. Replacing `packages/cli/` with a single Maturin + PyO3 `audioreconstructor` v2.0.0 package in `crates/python-bindings/` delivers the full native Rust CLI through Python (`pip install audioreconstructor`) with zero Python runtime dependencies and one single source of truth for flags, UI, caching, and ONNX inference.

## What Changes

- **BREAKING:** Convert `crates/python-bindings/` into the single Maturin + PyO3 Python distribution `audioreconstructor` (`v2.0.0`, `requires-python = ">=3.10"`, `abi3-py39`, `dependencies = []`), replacing the legacy Hatchling package in `packages/cli/` (`v1.3.0`, which depended on `click`, `rich`, and `certifi`) and retiring `packages/cli/`.
- Implement the PyO3 `_core` extension (`audioreconstructor._core`) in `crates/python-bindings/src/lib.rs` exposing `run_cli(argv: list[str]) -> int` (releasing the GIL via PyO3 0.30's `py.detach(...)` and parsing `argv` via `clap::Parser::try_parse_from` without calling `std::process::exit`) and `cli_version() -> str`, removing the template `hello_from_bin` stub.
- Ship an ultra-thin Python entrypoint package (`crates/python-bindings/src/audioreconstructor/{__init__.py,__main__.py,_core.pyi,py.typed}`) declaring `[project.scripts] audioreconstructor = "audioreconstructor:main"` so both `audioreconstructor ...` and `python -m audioreconstructor ...` delegate directly to Rust `crates/cli`.
- Preserve `generate_manifest.py` by moving it from `packages/cli/tools/generate_manifest.py` to `crates/python-bindings/tools/generate_manifest.py`, and carry over `README.md` and `CHANGELOG.md` into `crates/python-bindings/` with a thorough, evidence-backed **v2.0.0** changelog and release note measuring what changed from v1.3.0.
- Update root workspace configuration (`pyproject.toml`, `uv.lock`, `.gitignore`, `README.md`, `AGENTS.md`) and PR CI (`.github/workflows/ci.yml`) so `uv sync --locked` and `pytest` build the Maturin PyO3 extension and verify the full Python → PyO3 → Rust CLI bridge, alongside Rust unit tests under `crates/python-bindings/tests/unit/`.
- Keep multi-OS wheel release matrix and PyPI publishing workflow overhauls (`.github/workflows/build-matrix-deploy.yml`, `.github/workflows/publish-pypi.yml`) cleanly scoped to a dedicated follow-up release change.

## Capabilities

### New Capabilities

- `audioreconstructor-python-bindings`: Packages the Rust `audioreconstructor` CLI (`crates/cli` + `crates/core` + `crates/tui`) into the single PyPI-ready Maturin + PyO3 Python distribution `audioreconstructor` v2.0.0 with a thin Python CLI entrypoint, GIL-detached in-process Rust execution, zero Python runtime dependencies, manifest tooling, v2.0.0 release notes, and automated Python/Rust/CI verification.

### Modified Capabilities

<!-- None: crates/cli, crates/core, and crates/tui behavior contracts remain unchanged. -->

## Impact

- **Affected crates & packages:** `crates/python-bindings/` (becomes `audioreconstructor` v2.0.0), `packages/cli/` (retired after migrating `tools/generate_manifest.py`, `README.md`, `CHANGELOG.md`, and replacing tests), root `pyproject.toml` + `uv.lock`, `.gitignore`, `README.md`, `AGENTS.md`, `.github/workflows/ci.yml`.
- **Unchanged crates:** `crates/core` and `crates/tui` require zero edits; `crates/cli` needs at most zero or minimal public helper exports if already exposed (`Cli`, `run_cli`, `CoreEngine`, `DownloadConfig`, `CLI_VERSION` are all already `pub`).
- **Deferred follow-up:** `.github/workflows/build-matrix-deploy.yml` and `.github/workflows/publish-pypi.yml` (4-OS Maturin wheel matrix + `libsndfile` wheel repair + PyPI trusted publishing) are intentionally deferred to a separate release-packaging change.
