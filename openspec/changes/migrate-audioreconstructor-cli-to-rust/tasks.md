## 1. Freeze the Python reference and prove packaging

- [ ] 1.1 Record the current commit, CLI package version, application entrypoint, fixture worker version, and model/config hashes. Re-run the Python CLI and ONNX metadata suites and save the commands and results with the implementation evidence.
- [ ] 1.2 Capture CLI behavior at the binary boundary. Exercise root help and version, subcommand help, invalid argument cases, setup, doctor, and both enhancement modes. Record observable exit codes, paths, and statuses without depending on Rich formatting.
- [ ] 1.3 Build a local manifest and deterministic worker fixture used by both launchers. Verify the worker records exact arguments and can emit success, progress, warning, error, large stderr, and a stalled self-test.
- [ ] 1.4 Prove a maturin binary wheel against `crates/cli` without replacing the Hatch package. Install it with pip in a clean environment, check script placement and executable permissions, and verify that the wheel carries the launcher without PyO3, a model, or a worker.
- [ ] 1.5 Inspect Linux wheel and worker libc requirements, Windows executable placement, macOS deployment targets, and Python 3.10–3.13 wheel selection. Check whether an isolated install from a built source archive resolves required workspace manifests and lockfiles. Record any distribution limitation before relying on the archive.
- [ ] 1.6 Identify and verify the last stable Python release to use for rollback. Check that the exact pinned package, manifest, and expected worker asset names are obtainable. Keep the current PyPI publication path active during the port.

## 2. Establish the Rust command and platform boundary

- [ ] 2.1 Implement the root and subcommand parser in the existing `crates/cli` binary. Test root and subcommand help aliases, version aliases and command name without network access or an asset cache.
- [ ] 2.2 Implement input, folder, output, and provider validation. Compare both-source, no-source, missing or wrong-type paths, existing output directory, missing single output, valid folder output argument, and unknown provider cases against the reference.
- [ ] 2.3 Port the target and release-name mapping. Test Linux and Windows x86-64, macOS arm64 and Intel, Rosetta translation, unsupported targets, and the executable filename on both Unix and Windows.
- [ ] 2.4 Port cache path resolution and release version handling. Test standard cache roots, Linux and Windows environment overrides and fallbacks, known versioned paths, and fixed exact-tag URLs.
- [ ] 2.5 Verify the scaffold dependencies before detaching them. Confirm CLI isolation with Cargo metadata and run `cargo test --workspace --locked` plus the existing `audioreconstructor_native` import check after dropping any unused CLI dependency edge.

## 3. Port verified asset setup

- [ ] 3.1 Implement the schema-1 manifest reader and verify it against output from `generate_manifest.py`. Test schema, version, tag, required files, malformed types, missing metadata, invalid digests, and nonpositive byte counts.
- [ ] 3.2 Implement streaming HTTPS downloads with certificate validation and the current timeout and retry behavior. Use a local fixture to prove transient recovery, three-attempt exhaustion, and immediate failure for permanent HTTP status codes. Test HTTPS and redirects with clean platform trust settings in CI.
- [ ] 3.3 Verify cached and downloaded file hashes and byte counts. Test a corrupt cached artifact, a truncated download, and a wrong digest. Confirm verification does not load an entire model file into memory.
- [ ] 3.4 Implement temporary staging, safe replacement, and Unix execute permission handling. Test interrupted setup, retry after partial work, simultaneous setup, cleanup of temporary files, and Windows replacement when a cached executable is in use.
- [ ] 3.5 Implement setup reporting and cache reuse. Prove completely offline setup with valid files, selective repair with a fixture server, and correct printed paths for the cache, worker, model, and config.
- [ ] 3.6 Port best-effort old-version cleanup. Test that cleanup runs only after success, preserves other entries and the current install, and does not traverse a symlink or remove another version during its installation.

## 4. Port worker supervision and doctor

- [ ] 4.1 Add the existing enhancement and self-test argument forms. Verify the exact cached executable, path arguments containing spaces and supported Unicode, all provider tokens, and direct process execution with the deterministic worker.
- [ ] 4.2 Implement incremental protocol consumption and diagnostic collection. Test CRLF, partial writes, malformed progress, bounded percentages, noisy stderr, clean exit, nonzero exit, and high-volume output without deadlock.
- [ ] 4.3 Implement worker teardown and the doctor timeout. Use a short test deadline to verify termination, reaping, stream closure, and a clear diagnostic. Exercise interruption and launch failure on native targets.
- [ ] 4.4 Implement doctor asset checks and the worker self-test sequence. Test offline success, bad manifest, missing or corrupt assets, Unix permissions, exit 0 without the marker, a worker failure with useful stderr, and the final health status and exit code.

## 5. Port single-file and folder enhancement

- [ ] 5.1 Wire single-file enhancement through the worker. Verify success output, missing setup guidance, worker and output failures, and mapping of worker failure to CLI exit 1. Confirm that enhancement does not download assets.
- [ ] 5.2 Port recursive discovery. Compare case-insensitive extension matching, hidden components, nested `enhanced` directories, ordering, and symlink traversal with the reference fixtures.
- [ ] 5.3 Port mirrored output mapping and sequential execution. Test nested directories, spaces and Unicode, repeated runs, same-stem output collisions in legacy order, and one worker invocation per discovered input.
- [ ] 5.4 Port batch failure handling. Test empty input, mixed success and failure, preservation of successful files, the failure summary and relative paths, and overall exit 1 when any processing fails.
- [ ] 5.5 Implement terminal feedback for setup, doctor, progress, and final results. Verify an interactive run shows per-file progress and redirected runs preserve meaningful output without redraw controls or raw worker protocol records.
- [ ] 5.6 Run paired single-file and folder conversions with the same real worker, model, and config. Compare output paths, FLAC decoding, sample rate, channels, sample count, PCM, tags and artwork for tagged inputs, and provider forwarding. Record any environmental variance before qualifying parity.
- [ ] 5.7 Measure installed help/startup and representative single-file and folder wall time under comparable conditions. Record tool versions, fixture, platform, provider, worker identity, cache state, and observed results.

## 6. Build candidate wheels and rehearse compatibility

- [ ] 6.1 Configure the proven binary-wheel packaging under `crates/cli`. Verify the distribution name, Python metadata, license, executable placement, and that no Hatch wrapper, ONNX library, model, or worker is inside the wheel.
- [ ] 6.2 Synchronize candidate versions across Cargo, wheel metadata, GitHub tag, and manifest. Add a negative check that rejects any mismatch and a positive check that an installed wheel reports the manifest version.
- [ ] 6.3 Build locked candidate wheels for the four actual targets in CI. Inspect tags and link dependencies, verify pip matching under Python 3.10, 3.11, 3.12, and 3.13, and validate an isolated build from the sdist if one is included.
- [ ] 6.4 In clean native environments without Rust tooling, install the exact candidate wheel and exercise help, setup, doctor, one conversion, and folder mode. Run real worker CPU tests on all four targets and record `auto` behavior on Windows and macOS. Exercise the Intel CLI under Rosetta and verify arm64 worker selection.
- [ ] 6.5 Rehearse an in-place pip upgrade from the last stable launcher and a pinned downgrade after the candidate's setup prunes the old cache. Verify command resolution, per-version release selection, and successful setup and conversion after each transition.
- [ ] 6.6 Run full Python, Rust workspace, native bindings, and existing frontend CI checks to catch workspace or workflow regressions. Keep the Python launcher and tests available through this rehearsal.

## 7. Gate stable release and confirm public installs

- [ ] 7.1 Update the current release workflows to isolate wheel artifacts and order worker build, model/config inclusion, manifest generation, asset upload, public availability checks, and verified wheel publication. Check that a dry run performs no upload.
- [ ] 7.2 Test the gate using missing and corrupt hosted assets, an incomplete wheel set, and a bad tag. Verify the stable publication job is blocked on each failure for release and manual triggers. Confirm frontend validation remains intact.
- [ ] 7.3 Prepare release notes covering wheel platforms and verified OS floors, unchanged pip usage, the existing folder collision behavior, cache/version behavior, and the exact pinned rollback command. Cross-check the notes against the candidate evidence.
- [ ] 7.4 When publication is authorized, verify the complete exact-tag asset set from public URLs and run candidate setup, doctor, and enhancement with fresh caches on the supported runners. Confirm the publication job consumes the exact wheels that passed those checks.
- [ ] 7.5 After promotion, install from public PyPI without a local wheel override. Confirm the stable version, exact release selection, doctor, and an actual enhancement on the supported targets. Record release artifacts and rollback evidence.

## 8. Retire the Python launcher and verify the monorepo

- [ ] 8.1 Move the existing Python manifest generator and its test beside the ONNX release tooling. Update workflow and documentation callers together and prove the output has the same schema, entries, and hashes for identical assets and version.
- [ ] 8.2 Retire the Python launcher, its duplicated tests, and Hatch metadata after public smoke checks succeed. Confirm no runtime import, entrypoint, or release job still refers to the old source. Preserve historical source, wheels, and assets through their versioned releases.
- [ ] 8.3 Remove the obsolete editable CLI dependency and source mapping from the root uv workspace and regenerate the locked metadata. Verify `uv sync --locked`, Python tests, and the optional native import check. Verify Cargo still builds and tests the CLI from the root workspace.
- [ ] 8.4 Update the root README, contributor instructions, revised CLI documentation and changelog, and the ONNX packaging runbook. Verify command examples and links against the final paths, including the distinction between developer Cargo runs and pip installation.
- [ ] 8.5 Review the final diff for scope and run `graphify update .` after code changes. Verify model and ONNX worker source, apps, APIs, and unrelated Rust crates contain no migration edits, and run strict OpenSpec validation before preparing the change for archive.
