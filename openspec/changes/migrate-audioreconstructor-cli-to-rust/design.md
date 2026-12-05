## Context

The checkout on `refactor/rust-rewrite` has a Cargo workspace with `crates/cli`, `crates/core`, `crates/tui`, and `crates/python-bindings`. The CLI crate is a Clap-enabled binary stub at version `1.0.0`. The real command comes from the Hatch package `packages/cli`, which reports `1.3.0` in this checkout. Root `uv` installs it as an editable workspace dependency. The current CLI and ONNX metadata suites passed locally (19 tests on macOS arm64 with Python 3.12). Cross-platform install and release behavior still need native verification.

The command acts as a launcher. `packages/onnx/audioreconstructor.spec` freezes `inference.py` with its audio dependencies. The GitHub Release manifest contains six worker asset names across four actual targets, plus `model.onnx` and `config.json`. The worker receives filesystem paths and a provider. It owns decode, resampling, ONNX execution, fallback, FLAC encoding, and metadata. The CLI owns asset selection, caching, process supervision, and terminal output. The two binaries can have the same local basename because the CLI resolves the worker by its absolute cache path.

The repository root is the planning home because the change crosses the Cargo workspace, uv workspace, and `.github/workflows/`. There is an empty nested OpenSpec configuration under `packages/cli`. Use root OpenSpec for this change. A previous proposal in git history also covered a worker rewrite. That work has no implementation dependency here.

## Goals / Non-Goals

**Goals**

- Make `crates/cli` the sole maintained command implementation after promotion, with pip as the supported end-user installation path.
- Establish parity in stages using paired command executions, then validate the packaged command using real worker artifacts on each supported target.
- Keep historical packages and release files usable for recovery.

**Non-Goals**

- Changes to inference, decoding, output encoding, ONNX libraries or provider policy, persistent workers, concurrent batch processing, or a full-screen TUI.
- New distribution channels, a new public Python module API, a replacement of `audioreconstructor_native`, or changes to apps, services, training, or export.

## Decisions

### Repository ownership and cutover

| Surface | Current checkout | Migration destination or responsibility |
| --- | --- | --- |
| Command and options | `packages/cli/src/audioreconstructor/app.py` | Existing `crates/cli` binary. Use Clap with the existing aliases and source/output validation. |
| Assets and process handling | `packages/cli/src/audioreconstructor/cli.py` | Private Rust modules in `crates/cli` for target and cache resolution, assets, and the worker. |
| Folder and terminal behavior | `batch.py` and `ui.py` under the Python launcher | Private Rust modules where logic warrants them. Use terminal detection and in-place progress only on a terminal. |
| Python distribution | `packages/cli/pyproject.toml` with Hatch | Binary wheel packaging owned by `crates/cli`. Verify the layout and install behavior before replacing the Hatch package. |
| ONNX worker and assets | `packages/onnx` and `build-matrix-deploy.yml` | Same worker build inputs and release names. Existing manifest generator stays Python and moves beside ONNX release tooling after consumers are switched. |
| Repository development | Root `pyproject.toml`, `uv.lock`, `Cargo.toml`, `Cargo.lock` | Root Cargo builds the CLI. Remove the retired editable launcher from the root Python dependency set at cleanup. Preserve ordinary locked Python setup without requiring a Rust compiler. |
| Bindings | `crates/python-bindings` | Preserve the binding distribution, import name, and API. Verify that the declared Rust CLI dependency is unused. Remove that stale edge if confirmed so the CLI version can follow the public package independently. |

Keep the launcher logic in the binary crate. The current core and TUI crates contain placeholders and the CLI does not use their behavior. Drop the CLI's unused core dependency if confirmed. This keeps the worker runtime out of the CLI's dependency graph and avoids enabling the scaffolding's optional ONNX dependency. Use the standard library for paths, filesystem traversal, terminal detection, subprocesses, and bounded diagnostic handling where it fits. Choose maintained libraries for HTTPS with trusted roots, JSON, SHA-256, and secure temporary files only where needed. Validate dependency features and release artifacts against the real target matrix.

### Distribution and version identity

Start with a maturin binary-wheel packaging spike against the existing crate. Verify pip installs the executable into the environment's scripts directory, even on Windows, without importing a Python extension. During parity, build candidate wheels separately from the Hatch distribution and use separate virtual environments. Keep only one workspace distribution named `audioreconstructor` during and after cutover. The intended final owner of packaging metadata is `crates/cli/pyproject.toml`, with Cargo version driving the executable and wheel metadata. A release check compares the locked Cargo version, wheel version, tag, and manifest version. Select a public version above the verified last stable release. The scaffold's `1.0.0` is unrelated to release versioning.

| Wheel target | Worker asset selected at runtime |
| --- | --- |
| Linux x86-64 | `audioreconstructor-linux-amd64` |
| Windows x86-64 | `audioreconstructor-windows-amd64.exe` |
| macOS arm64 | `audioreconstructor-macos-amd64` |
| macOS x86-64 | `audioreconstructor-macos-intel` on Intel, `audioreconstructor-macos-amd64` under Rosetta |

Document OS floors from actual wheel tags and packaged worker smoke tests. A portable Linux wheel tag alone cannot establish the worker's glibc floor. Test the shipped wheel, Python support floor, and worker together. Keep Linux and Windows `x86` aliases in the release manifest for existing consumers. Preserve the source distribution path if an isolated build from the actual archive works with the workspace manifests and lockfile. If it fails, surface the exact limitation before the release packaging decision. All supported end-user targets are served by wheels. The published wheels carry the launcher only.

### Cache and downloads

Resolve the platform, version, and paths once per command using the existing names and environment variables. Keep a single reader for schema-1 manifests and use the generator's output as a shared fixture. Resolve URLs from a fixed repository, release tag, and known asset name. HTTP follows the normal GitHub asset redirect over validated TLS. Preserve the current three attempts, linear 1 s and 2 s backoff, and 30 s network timeout behavior for transient failures. Distinguish permanent HTTP failures and verification failures. Preserve the existing recovery for environments where the Python interpreter had no configured certificate store. Compare usable CA coverage on the shipping targets.

Stream large assets to unique temporary files on the same filesystem as the cache. Validate size and digest before publication. Replace only with verified files, restore Unix execute permissions, and clean this attempt's temporary files on failure. On Windows, test replacement and retries where a file is in use. Avoid deleting a healthy file to force replacement. Every new visible asset must be complete and match the current manifest, so incomplete setup can safely retry. Verify against the cached manifest before treating an existing file as reusable. `doctor` checks hashes every time. Preserve the fast enhancement path's presence and execute-permission checks so normal inference avoids rereading the full model. Keep old version cleanup best effort and confined to version-like entries beneath the established cache root. Avoid following symlinks during cleanup and avoid pruning the current install or a concurrent setup. No migration of old model bytes across release versions is required.

### Worker execution and output

Use an absolute cached executable path and platform-native argument strings. Launch directly through the process API. For enhancement, send `--model`, `--config`, `--input`, `--output`, and `--provider`. For diagnostics, send `--model`, `--config`, `--provider auto`, and `--self-test`. Keep the original worker exit codes as diagnostic context and return the established top-level CLI statuses. Drain both streams concurrently or merge them before reading to avoid pipe deadlocks. Accept chunked output, CRLF, unexpected lines, and paths with spaces. Parse `PROGRESS` as a bounded percentage, reserve `DONE` as protocol text, and retain `ERROR` and useful diagnostic context. The existing enhancement success signal is the worker's successful exit. Doctor also requires the explicit success marker. Handle spawn failure, interruption, and doctor timeout by releasing process and terminal resources. Preserve useful diagnostics ahead of any trailing PyInstaller bootloader message.

Collect the folder input list before opening workers or creating outputs. Preserve stable ordering, filtering, path mapping, and existing overwrite behavior, including two sibling inputs whose extensions map to the same FLAC output. Verify exact ordering against Python for that case and record it in the release documentation. Use the same worker invocation as single-file mode, recording failures by relative path and continuing through the list. Preserve worker behavior for single-file writes, including errors from output paths. Keep terminal feedback a normal command-line presentation with a readable non-interactive rendering. Colors and the exact Rich layout are presentation details.

### Release workflow and proof

`build-matrix-deploy.yml` and `publish-pypi.yml` currently react to the same published-release event independently. A healthy wheel can therefore reach PyPI before its runtime release is usable. Put stable publication after a single ordered chain, using job dependencies or a called workflow with an explicit prerequisite. Build wheels for the four actual targets and build the existing worker assets. Generate and retain a manifest for the exact release version. Keep unrelated frontend validation in its existing pipeline. Keep wheel artifacts in a distinct namespace from worker assets so an artifact wildcard cannot accidentally upload wheels as worker files or alter the manifest.

Rehearse candidate installs from CI artifacts using the final packaging shape. Before stable publication, fetch the matching manifest and artifacts from the public release URLs in fresh cache directories. Test the exact candidate wheels that would publish, then publish those verified files via the existing trusted publishing environment. Gate manual dispatch the same way as release events. Refuse publication if the tag, wheel metadata, ABI or platform coverage, worker assets, or verification evidence disagree. Keep the first production release and legacy cleanup as separate checkpoints so a wheel regression can be triaged while the Python reference is still accessible.

## Risks / Trade-offs

| Risk | Mitigation |
| --- | --- |
| A platform wheel installs but the worker fails on that OS or libc | Test the real wheel and worker on native targets. Verify supported OS floors with the packaged dependencies and record them in release notes. |
| Published assets and executable versions disagree | Use the version embedded in the CLI, validate candidate metadata against the exact tag and manifest, and smoke test against hosted assets before uploading to PyPI. |
| Cache repairs leave partial files or delete downgrade data | Commit verified files atomically, keep cleanup scoped to prior versions after a verified setup, and rehearse a pinned downgrade that downloads its own assets if needed. |
| Child output wedges the CLI or a progress redraw hides a failure | Exercise high-volume split streams, non-interactive logs, full diagnostics, and timeout plus teardown with deterministic worker fixtures on native targets. |
| Folder order or naming differs across filesystems | Compare legacy and Rust fixtures with mixed case, nested paths, duplicate output stems, and repeated runs. Keep the existing mapping for this migration. |
| Performance gains are overstated | Measure installed help/startup and representative single-file and folder wall time with matching worker bytes and equivalent cache state. The worker still starts once per input. |

## Migration Plan

1. Record the Python CLI baseline and release contracts. Verify the Rust wheel build mechanics before changing compatibility-sensitive code.
2. Port argument parsing and platform/cache resolution behind the existing Rust crate entrypoint. Keep the Python CLI installed through its current path.
3. Port setup and asset integrity, then the worker interface and doctor. Check each capability with fake assets or a deterministic subprocess before exercising packaged ONNX.
4. Port single-file and folder orchestration. Compare both launchers using the same worker, model, config, and audio fixtures. Run both commands from isolated environments.
5. Build and validate candidate artifacts. Rehearse clean install, upgrade, and downgrade on the supported platforms. Verify release ordering before promoting a stable version.
6. Publish the verified release when ready. Confirm fresh public pip installs can finish setup and enhancement. Retire the Python launcher only after the public release check.

Before promotion, keep using the last stable Python release if any gate fails. After promotion, recover with a known-good pinned Python version and that version's `setup`. Previous GitHub assets and PyPI versions remain available, even if the new setup removed the older local cache. If maintainers withdraw a bad candidate from normal resolution, use the package index's yank process and publish any fix with a new version. Keep published versions and their original assets intact. Record the exact verified rollback version before promoting.
