## Why

The public `audioreconstructor` command is implemented in Python, while the Cargo workspace already reserves a crate for its Rust replacement. Moving the command into that crate gives the monorepo one maintained CLI implementation after cutover and preserves the existing inference and installation workflows.

## What Changes

- Port argument handling, asset setup, diagnostics, single-file and recursive enhancement, and terminal feedback from `packages/cli` to `crates/cli`.
- Keep `pip install audioreconstructor`, the installed command name, documented flags and exit codes, and explicit setup. Ship the Rust executable in platform wheels for the supported operating systems.
- Keep the existing PyInstaller ONNX worker, model, config, and worker protocol. The CLI continues to start one worker per file and pass through the requested execution provider.
- Run the Python CLI as a reference until parity and clean-install checks pass. Promote the Rust wheels only after the matching worker assets are verified from GitHub Releases. Preserve historical packages and assets for downgrade.
- **BREAKING** for packaging consumers: the distribution changes from a universal Python wheel to platform-specific wheels. Source builds require Rust if offered. Private imports from the old Python launcher are retired after cutover. The separately named `audioreconstructor_native` bindings are outside this change.

## Capabilities

### New Capabilities

- `audioreconstructor-cli` defines supported installation, versioned asset handling, diagnostics, enhancement behavior, and release compatibility.

### Modified Capabilities

None. The root OpenSpec store has no current specs for the CLI.

## Impact

- The Rust implementation lives in the existing `crates/cli` workspace member. The Python distribution path, root `uv` configuration, and repository documentation need coordinated changes when the launcher is retired.
- CLI CI, wheel builds, and release ordering are affected. The PyInstaller build still supplies the existing worker assets. The Python manifest generator remains release tooling.
- Inference code, audio processing, ONNX export, training, both HTTP services, and frontend applications are outside the migration.
