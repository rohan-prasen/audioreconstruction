## Context

The Cargo workspace now provides three tested Rust crates: `crates/core` (ONNX reconstruction, libsndfile decoding/encoding, exact metadata preservation), `crates/tui` (Codex-CLI-inspired inline TUI with Braille emblem banner and shimmer), and `crates/cli` (`clap` CLI exposing `setup`, `doctor`, `enhance`, `version`, and `CLI_VERSION = "2.0.0"`). Meanwhile, `packages/cli/` still hosts the v1.3.0 pure-Python Hatchling package (`audioreconstructor`, depending on `click`, `rich`, `certifi` and spawning PyInstaller subprocesses), and `crates/python-bindings/` (`audioreconstructor-native` v1.0.0, Maturin + PyO3 `0.30.1` with `abi3-py39`) only exports a `hello_from_bin()` stub.

See `proposal.md` for motivation and scope.

## Goals / Non-Goals

**Goals:**
- Consolidate the Python CLI distribution into a single Maturin + PyO3 package `audioreconstructor` v2.0.0 in `crates/python-bindings/`, retiring `packages/cli/`.
- Expose a minimal, GIL-detached PyO3 bridge (`run_cli(argv) -> int`, `cli_version() -> str`) calling `crates/cli` in-process without terminating the host Python interpreter.
- Ship an ultra-thin zero-dependency Python package (`audioreconstructor`) with `audioreconstructor` console script and `python -m audioreconstructor` support.
- Preserve `generate_manifest.py`, carry forward `CHANGELOG.md` history, author a measured v2.0.0 release note comparing v1.3.0 vs. v2.0.0, and update `README.md` / `AGENTS.md` / `.gitignore` / root `pyproject.toml` / `uv.lock`.
- Update PR CI (`.github/workflows/ci.yml`) so Python and Rust checks both verify the linked Maturin package cleanly.
- Maintain strict `src/` + `tests/` separation (`crates/python-bindings/tests/unit/lib.rs` for Rust unit tests, `crates/python-bindings/tests/test_cli_bridge.py` for pytest).

**Non-Goals:**
- Overhauling the multi-OS PyPI release workflows (`.github/workflows/build-matrix-deploy.yml`, `.github/workflows/publish-pypi.yml`) or `auditwheel`/`delocate`/`delvewheel` wheel repair pipelines — explicitly deferred to a dedicated follow-up release change.
- Exposing a Python data-science / tensor API for `crates/core` (this change exposes only the CLI bridge).
- Modifying `crates/core` or `crates/tui` behavior.

## Decisions

### 1. Single Maturin PyPI distribution `audioreconstructor` in `crates/python-bindings/`
- **Decision:** Keep the Cargo crate name as `audioreconstructor-native` in `crates/python-bindings/Cargo.toml` (avoiding a Cargo workspace name collision with `crates/cli`'s Cargo crate `audioreconstructor`), while setting the Python distribution name in `crates/python-bindings/pyproject.toml` to `name = "audioreconstructor"`, `version = "2.0.0"`, `requires-python = ">=3.10"`, `dependencies = []`, `[project.scripts] audioreconstructor = "audioreconstructor:main"`, and `[tool.maturin] module-name = "audioreconstructor._core"`, `python-packages = ["audioreconstructor"]`, `python-source = "src"`. Retire `packages/cli/` completely after migrating `tools/generate_manifest.py`, `README.md`, and `CHANGELOG.md`.
- **Rationale:** Matches proven Rust-backed Python CLI distributions (`ruff`, `uv`): one PyPI package (`pypi.org/project/audioreconstructor`), one version (`2.0.0`), zero transitive Python dependencies, and a single `abi3-py39` wheel per OS/architecture covering Python 3.10–3.13+. Keeping the Cargo crate name distinct (`audioreconstructor-native`) avoids renaming `crates/cli` or breaking existing `cargo test -p audioreconstructor` commands.
- **Alternatives considered:**
  - *Two-package split (`packages/cli` depending on `audioreconstructor-native`):* Rejected — forces publishing two coordinated PyPI packages on every release for zero user benefit.
  - *Maturin `bindings = "bin"` without PyO3:* Rejected — the user explicitly chose PyO3 bindings in `crates/python-bindings`, and PyO3 enables clean in-process `pytest` testing, `python -m audioreconstructor`, and typed Python module metadata.

### 2. Minimal GIL-detached `run_cli(argv) -> int` PyO3 bridge
- **Decision:** In `crates/python-bindings/src/lib.rs`, separate a pure-Rust helper `run_cli_from_args<I, T>(args: I) -> i32` from the `#[pymodule] mod _core` wrappers:
  - `run_cli_from_args` calls `Cli::try_parse_from(args)`:
    - `Ok(cli)` → builds `Tui::stdout(RenderConfig::default())`, `CoreEngine`, `DownloadConfig::default()`, and returns `audioreconstructor::run_cli(cli, &tui, &engine, &download_cfg)`.
    - `Err(err)` → prints Clap's formatted help/version/error output via `let _ = err.print();` and returns `err.exit_code()` (`0` for `--help`/`--version`, `2` for invalid arguments).
  - `#[pyfunction] fn run_cli(py: Python<'_>, argv: Vec<String>) -> i32` calls `py.detach(|| run_cli_from_args(argv))` (PyO3 0.30's GIL-release API) so ONNX Runtime threads, inline TUI shimmer ticker threads, and signal handling run without holding the Python GIL.
  - `#[pyfunction] fn cli_version() -> &'static str` returns `audioreconstructor::CLI_VERSION`.
- **Thin Python layer (`crates/python-bindings/src/audioreconstructor/`):**
  - `__init__.py`: exposes `__version__ = cli_version()`, `run_cli(argv: Sequence[str] | None = None) -> int` (defaulting to `sys.argv`), and `main(argv: Sequence[str] | None = None) -> NoReturn` calling `raise SystemExit(run_cli(argv))`.
  - `__main__.py`: calls `main()` so `python -m audioreconstructor` behaves identically to the `audioreconstructor` script.
  - `_core.pyi` + `py.typed`: full static type annotations.
- **Rationale:** Rust `crates/cli` stays the sole source of truth for flags, validation, help text, version strings, and TUI presentation. Using `try_parse_from` instead of `Cli::parse()` prevents `std::process::exit` inside the extension module, making in-process Python calls and `pytest` assertions completely safe.
- **Alternatives considered:**
  - *Keeping Click in Python and binding separate `setup`/`doctor`/`enhance` functions:* Rejected — duplicates CLI options and help text across Python and Rust and retains `click` as a dependency.

### 3. Workspace, `uv` cache keys, and PR CI alignment
- **Decision:**
  - Update `crates/python-bindings/pyproject.toml` `[tool.uv] cache-keys` to include `../cli/src/**/*.rs`, `../core/src/**/*.rs`, `../tui/src/**/*.rs`, `src/**/*.rs`, `Cargo.toml`, `../*/Cargo.toml`, `../../Cargo.toml`, and `../../Cargo.lock` so `uv` rebuilds the Maturin extension whenever any Rust crate changes.
  - Update root `pyproject.toml`: remove `[dependency-groups] native` (since `audioreconstructor` in `[project] dependencies` now resolves directly to `crates/python-bindings` via `[tool.uv.workspace] members = ["crates/python-bindings", "packages/*"]` and `[tool.uv.sources] audioreconstructor = { workspace = true }`) and refresh `uv.lock`.
  - Update `.gitignore` paths from `audioreconstructor_native/_core*` to `audioreconstructor/_core*`.
  - Update `.github/workflows/ci.yml`:
    - Provision `libsndfile1-dev pkg-config` (and Rust toolchain if not preinstalled) in `python-checks` before `uv sync --locked` so building the workspace's `audioreconstructor` Maturin package succeeds during Python lint & `pytest` runs.
    - Update `rust-checks` to build/import `audioreconstructor` (asserting `audioreconstructor.__version__ == "2.0.0"` and `audioreconstructor --version` CLI smoke test) instead of the retired `audioreconstructor_native.hello` stub.
- **Rationale:** Root `pyproject.toml` already lists `"audioreconstructor"` as a workspace dependency, so once `crates/python-bindings` owns `audioreconstructor`, `uv sync --locked` compiles it automatically in both dev and CI. Updating `cache-keys` avoids stale extension binaries after editing `crates/cli`.

### 4. Evidence-backed v2.0.0 Changelog & Release Notes
- **Decision:** Carry forward `packages/cli/CHANGELOG.md` (v1.0.1 through v1.3.0) into `crates/python-bindings/CHANGELOG.md` and prepend a structured `## 2.0.0` section grounded in concrete measurements taken from the repo before/after cutover:
  - Python runtime dependencies: `3` (`click`, `rich`, `certifi`) → `0` (`dependencies = []`).
  - Legacy Python CLI source eliminated (`packages/cli/src/audioreconstructor/{app,cli,batch,ui}.py`, ~30 KB) replaced by ~20 lines of thin Python entrypoint delegating to compiled Rust (`crates/core`, `crates/tui`, `crates/cli`).
  - Execution architecture: PyInstaller + Python + SciPy subprocess spawned per file → in-process Rust ONNX engine with single loaded model reused across folder batches and zero SciPy Fortran dependency (permanently eliminating the macOS 26/27 `_spropack` failure class documented in v1.3.0).
  - CLI & UX upgrades: optional `--input`/`--output` (`audioreconstructor enhance song.mp3` → `song_reconstructed.flac` next to input), `--folder` mirrored `<dir>_enhanced` trees with `_reconstructed.flac` filenames, Codex-CLI-style inline TUI with `public/dark-logo.svg` Braille banner and intro/progress shimmer, bit-accurate metadata preservation via `crates/core`.
  - Explicit **Breaking Changes** callout for v1.x users upgrading to v2.0.0 (folder output path `<folder>/enhanced/` → `<folder>_enhanced/` with `_reconstructed.flac` filenames; platform-specific wheels replacing universal pure-Python wheel; removal of private `audioreconstructor.{app,cli,batch,ui}` internals).

## Risks / Trade-offs

- **[Local & CI `uv sync` now compiles Rust + links `libsndfile`]** → Mitigated by documenting `libsndfile` requirements clearly, provisioning `libsndfile1-dev pkg-config` in `ci.yml`, and keeping `cache-keys` tight so `uv` only recompiles when Rust sources change.
- **[Temporary mismatch with deferred release workflows]** → `.github/workflows/build-matrix-deploy.yml` and `.github/workflows/publish-pypi.yml` still reference `packages/cli` until the follow-up release-packaging change lands. Mitigated by clearly documenting this in `design.md` and `README.md`, and keeping PR CI (`ci.yml`) 100% green immediately.
- **[macOS local `libsndfile` dylib lookup during `uv sync` / `pytest`]** → On macOS without Homebrew `libsndfile`, building `crates/python-bindings` needs `RUSTFLAGS` / `PKG_CONFIG_PATH` or `.venv` `libsndfile` symlink (already established in this workspace). Verified during implementation and documented in `crates/python-bindings/README.md`.
- **[Cargo `crates/python-bindings` unit tests under `extension-module`]** → When `pyo3`'s `extension-module` feature is enabled in `Cargo.toml`, `cargo test -p audioreconstructor-native` fails to link Python symbols on macOS/Linux if test binaries reference `pyo3` C-API symbols directly. Mitigated by keeping `run_cli_from_args` pure Rust (no PyO3 types!) OR putting `extension-module` behind a default feature/cfg check — verify `cargo test --workspace --locked` links cleanly on macOS and Linux!

## Migration Plan

1. Implement the PyO3 `_core` bridge, thin Python `audioreconstructor` package, `tools/generate_manifest.py`, `README.md`, and measured `CHANGELOG.md` inside `crates/python-bindings/`.
2. Update root `pyproject.toml`, `.gitignore`, `README.md`, `AGENTS.md`, and `.github/workflows/ci.yml`.
3. Remove `packages/cli/` and regenerate `uv.lock` via `uv lock` + `uv sync`.
4. Verify with `cargo test --workspace --locked`, `cargo clippy --workspace --all-targets --locked -- -D warnings`, `uv run --locked ruff check .`, and `uv run --locked pytest`.
5. Follow up in a separate OpenSpec change to replace `.github/workflows/build-matrix-deploy.yml` and `.github/workflows/publish-pypi.yml` with the 4-OS Maturin wheel matrix + `libsndfile` bundling + PyPI trusted publishing before cutting the `audioreconstructor-v2.0.0` GitHub Release.
