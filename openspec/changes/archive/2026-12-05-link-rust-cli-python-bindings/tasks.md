## 1. PyO3 Bridge & Maturin Package Configuration

- [x] 1.1 Update `crates/python-bindings/Cargo.toml` (version `2.0.0`, `clap` dependency for `try_parse_from` error handling, keeping `audioreconstructor`, `audioreconstructor-core`, `audioreconstructor-tui`, and `pyo3` `0.30.1` with `abi3-py39`) and implement `crates/python-bindings/src/lib.rs` with pure-Rust `run_cli_from_args` plus `#[pymodule] mod _core` exposing `run_cli(py, argv) -> i32` (releasing the GIL via `py.detach`) and `cli_version() -> &'static str`, removing `hello_from_bin`; verify with Rust unit tests in `crates/python-bindings/tests/unit/lib.rs` linked via `#[path = "../tests/unit/lib.rs"]` (zero inline tests in `src/lib.rs`) and `cargo test -p audioreconstructor-native --locked`
- [x] 1.2 Update `crates/python-bindings/pyproject.toml` to define the single PyPI distribution `name = "audioreconstructor"`, `version = "2.0.0"`, `requires-python = ">=3.10"`, `license = "MIT"`, PyPI classifiers/URLs, `dependencies = []`, `[project.scripts] audioreconstructor = "audioreconstructor:main"`, `[tool.maturin]` targeting `audioreconstructor._core` and `python-packages = ["audioreconstructor"]`, and complete `[tool.uv] cache-keys` covering `../cli/src/**/*.rs`, `../core/src/**/*.rs`, `../tui/src/**/*.rs`, and `src/**/*.rs`; verify `uv lock` resolves cleanly once `packages/cli` is migrated

## 2. Thin Python Entrypoint & Package Assets

- [x] 2.1 Replace `crates/python-bindings/src/audioreconstructor_native/` with `crates/python-bindings/src/audioreconstructor/{__init__.py,__main__.py,_core.pyi,py.typed}` exposing `__version__`, `run_cli(argv=None) -> int`, and `main(argv=None) -> NoReturn`; verify `uv run --no-sync python -c 'import audioreconstructor; assert audioreconstructor.__version__ == "2.0.0"'` and `audioreconstructor --version` succeed
- [x] 2.2 Move `packages/cli/tools/generate_manifest.py` to `crates/python-bindings/tools/generate_manifest.py` and verify `uv run python crates/python-bindings/tools/generate_manifest.py --help` exits `0`
- [x] 2.3 Measure concrete v1.3.0 vs. v2.0.0 deltas (Python deps, legacy Python LOC/bytes retired, binary/crate layout, CLI ergonomics) before deleting `packages/cli/`, then write `crates/python-bindings/README.md` and `crates/python-bindings/CHANGELOG.md` (preserving v1.0.1–v1.3.0 entries and prepending the measured `2.0.0` release note); verify both files accurately describe v2.0.0 installation, commands, cache paths, and breaking changes

## 3. Retire Legacy `packages/cli` & Align Workspace Config

- [x] 3.1 Remove the retired `packages/cli/` directory, update root `pyproject.toml` (remove obsolete `native` dependency group so `audioreconstructor` resolves uniquely to `crates/python-bindings`), update `.gitignore` (`audioreconstructor/_core*.{so,pyd}`), update `README.md` and `AGENTS.md` references, and refresh `uv.lock` + `Cargo.lock`; verify `uv sync --locked` resolves a single `audioreconstructor==2.0.0` workspace package with zero third-party runtime dependencies

## 4. Python Bridge Test Suite & PR CI

- [x] 4.1 Add `crates/python-bindings/tests/test_cli_bridge.py` verifying package metadata (`version == "2.0.0"`, zero runtime dependencies), `run_cli` in-process exit codes (`--version`, `--help`, missing `enhance` target), subprocess `audioreconstructor` and `python -m audioreconstructor` invocations, positional directory `--folder` guidance error, `doctor --cache-dir <empty>` unhealthy exit code `1`, and `tools/generate_manifest.py` schema-1 output; verify `uv run --locked pytest` passes cleanly
- [x] 4.2 Update `.github/workflows/ci.yml` so `python-checks` provisions `libsndfile1-dev pkg-config` (and Rust if needed) before `uv sync --locked` + `ruff` + `pytest`, and `rust-checks` builds and smoke-tests `audioreconstructor` (`__version__ == "2.0.0"`, `audioreconstructor --version`) instead of `audioreconstructor_native.hello`; verify YAML syntax and workflow consistency

## 5. Full Workspace Verification

- [x] 5.1 Run `cargo test --workspace --locked`, `cargo clippy --workspace --all-targets --locked -- -D warnings`, `uv run --locked ruff check .`, `uv run --locked pytest`, and confirm `crates/core` + `crates/tui` remain untouched (`git diff --stat crates/core crates/tui` is empty)
