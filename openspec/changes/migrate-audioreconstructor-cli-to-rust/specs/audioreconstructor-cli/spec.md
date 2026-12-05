## Purpose

Defines the installation, setup, diagnostics, and audio enhancement contract of the `audioreconstructor` command. Users can upgrade to the Rust CLI while continuing to use the existing ONNX worker and audio models.

## ADDED Requirements

### Requirement: Install the CLI with pip

The `audioreconstructor` distribution SHALL provide a Rust executable under the existing `audioreconstructor` command name. Its supported platform wheels SHALL install with pip without a Rust compiler, and SHALL leave worker and model download to the explicit `setup` command. The first Rust release SHALL cover Linux x86-64, Windows x86-64, macOS arm64, and macOS x86-64 on the supported OS versions. It SHALL cover Python 3.10 through 3.13 at minimum, with `Requires-Python` retaining the current lower bound. Historical Python distributions SHALL remain installable by exact version.

#### Scenario: Install a supported wheel in a clean environment

- **WHEN** a user runs `pip install audioreconstructor` on a supported platform using the public Rust release
- **THEN** `audioreconstructor --help` and `audioreconstructor --version` run immediately with an empty cache
- **AND** the install does not fetch the worker, model, or config

#### Scenario: Upgrade an existing pip installation

- **WHEN** a user upgrades a Python CLI installation in the same environment to the Rust release
- **THEN** the same command resolves to the Rust executable, reports the new version, and can complete setup from its matching GitHub Release

### Requirement: Preserve the command-line interface

The CLI SHALL preserve `setup`, `doctor`, and `enhance`, root `-h` and `--help`, root `-V` and `--version`, and subcommand `-h` and `--help`. Enhancement SHALL accept exactly one of `--input FILE` and `--folder DIRECTORY`. Single-file mode SHALL require `--output FILE`. Folder mode SHALL continue to derive its output paths when an otherwise valid `--output` is supplied. The accepted provider choices SHALL be `auto`, `cpu`, `directml`, and `coreml`, defaulting to `auto`. Normal successful commands SHALL exit with status 0, usage errors with 2, and operational failures with 1. Help and usage validation SHALL be independent of asset setup.

#### Scenario: Reject invalid enhancement arguments

- **WHEN** both sources are supplied, neither source is supplied, `--input` lacks `--output`, a source has the wrong path type or is missing, or the provider is unknown
- **THEN** the command exits with status 2, explains the invalid argument, and starts no worker

#### Scenario: Retain folder output mapping with an explicit output

- **WHEN** a user supplies `enhance --folder songs --output ignored.flac` and the output argument is otherwise valid
- **THEN** the CLI writes the results below `songs/enhanced` according to its folder rules

### Requirement: Select the matching worker release and cache

The CLI SHALL derive the release tag `audioreconstructor-v<version>` from its own release version. It SHALL select the Windows and Linux amd64 worker names on x86-64, `audioreconstructor-macos-amd64` on Apple Silicon, including an x86-64 CLI running under Rosetta, and `audioreconstructor-macos-intel` on Intel. Linux and Windows `x86` release labels SHALL remain legacy aliases for x86-64 workers. Cache directories SHALL retain the existing versioned paths under `$XDG_CACHE_HOME/audioreconstructor` or `~/.cache/audioreconstructor` on Linux, `%LOCALAPPDATA%/audioreconstructor/Cache` with the existing home-directory fallback on Windows, and `~/Library/Caches/audioreconstructor` on macOS.

#### Scenario: Use an Intel build under Rosetta

- **WHEN** the x86-64 CLI runs under Rosetta on Apple Silicon and the user runs `setup`
- **THEN** it installs the worker named `audioreconstructor-macos-amd64` in the current macOS cache directory

#### Scenario: Handle an unsupported platform

- **WHEN** asset setup or diagnosis is attempted from a build running on an unsupported OS or architecture
- **THEN** the command exits with status 1 and explains the unsupported target

### Requirement: Download, verify, and repair release assets

`setup` SHALL obtain the schema-1 `manifest.json` and the matching worker, `model.onnx`, and `config.json` from the exact versioned release over certificate-validated HTTPS. It SHALL validate the schema, version, release tag, and required file entries, and verify artifact byte counts and SHA-256 hashes before making downloaded files available. Setup SHALL reuse valid cached files, repair missing or corrupt files, make Unix workers executable, and report the cache, worker, model, and config paths. Setup SHALL retry transient download failures up to three total attempts and fail promptly on permanent HTTP client errors. Old version directories SHALL be eligible for best-effort cleanup after successful setup of the current version.

#### Scenario: An intact cache is available offline

- **WHEN** the current version's manifest and all required assets are valid and network access is unavailable
- **THEN** `setup` completes using the cache and reports the local asset paths

#### Scenario: A download fails during setup

- **WHEN** a worker or model download is interrupted or fails verification
- **THEN** setup exits with status 1, leaves previously verified files intact, and leaves any incomplete download unavailable to enhancement
- **AND** a later setup can retry the missing asset

#### Scenario: The manifest describes another release

- **WHEN** the exact release returns a manifest with a mismatched version or release tag, an unsupported schema, or invalid required asset metadata
- **THEN** setup fails with an actionable error and does not install asset bytes on the authority of that manifest

### Requirement: Diagnose the local installation

`doctor` SHALL operate without downloads. It SHALL report version, platform, cache, manifest status, each required asset's integrity, and Unix execute permission where applicable. After the checks succeed, it SHALL run the existing worker self-test with provider `auto` and a bounded wait of up to 600 seconds. A healthy result SHALL require a zero worker exit and its `SELF-TEST PASS` marker. A failed check, launch failure, timeout, or failed self-test SHALL yield an unhealthy diagnosis and CLI exit 1.

#### Scenario: Diagnose a valid setup while offline

- **WHEN** all cached assets verify and the worker reports a successful self-test
- **THEN** doctor reports `Status: HEALTHY` and exits 0 without network access

#### Scenario: Diagnose a damaged cache or broken worker

- **WHEN** a required asset is missing or corrupt, or a verified worker cannot complete the self-test
- **THEN** doctor reports `Status: UNHEALTHY` and exits 1
- **AND** it skips execution for an invalid cache and surfaces the useful worker error for a failed self-test

### Requirement: Enhance one file through the existing worker

`enhance --input FILE --output FILE` SHALL invoke the matching cached ONNX worker with the model, config, input, output, and provider as separate arguments. It SHALL preserve the worker's decoding, provider fallback, FLAC output, and metadata behavior. Enhancement SHALL work offline after setup, keep the output path format controlled by the user, and give actionable setup guidance if the required files or execute permission are missing. Worker `PROGRESS` events SHALL drive interactive progress, and the command SHALL report a saved path when the worker exits successfully or a readable error and status 1 when it fails.

#### Scenario: Enhance with the installed worker and a path containing spaces

- **WHEN** setup is complete and the user requests single-file enhancement with a valid input, output path containing spaces, and `--provider cpu`
- **THEN** the worker receives the complete paths and provider, writes FLAC at the requested path, and the CLI reports the saved path and exits 0

#### Scenario: Explain a failed worker invocation

- **WHEN** the worker exits unsuccessfully with an `ERROR` event or another diagnostic
- **THEN** the CLI reports the cause or the worker exit status, shows no saved result, and exits 1

### Requirement: Enhance a folder recursively

`enhance --folder DIRECTORY` SHALL discover `.mp3`, `.wav`, `.flac`, `.m4a`, `.ogg`, `.aac`, and `.opus` case-insensitively, skipping hidden path components and directories named `enhanced`. Extensions indicate discovery eligibility. Decoding depends on the unchanged worker. The CLI SHALL precompute a deterministic file list, preserve relative paths under `<folder>/enhanced`, replace each discovered file's final extension with `.flac`, and process files sequentially using one worker invocation per input. It SHALL continue past per-file worker failures, summarize counts and relative failure paths, and exit 1 if any file failed or none were found.

#### Scenario: Enhance nested inputs and rerun the same folder

- **WHEN** the folder contains nested audio, an uppercase extension, hidden content, and previously enhanced output
- **THEN** only eligible inputs are processed, output subdirectories are mirrored, and generated files are excluded from future discovery

#### Scenario: One track fails and the next succeeds

- **WHEN** an eligible file cannot be decoded and a later file can be enhanced
- **THEN** the later file is processed, the summary reports both results and the failed relative path, and the CLI exits 1

### Requirement: Provide readable terminal feedback

The CLI SHALL provide per-file progress in an interactive terminal, clear setup and doctor status, the saved path for a single result, and a folder summary. Redirected output SHALL retain useful final results and diagnostics without live cursor controls or raw worker protocol lines. Help and version output SHALL identify the installed command without invoking the worker.

#### Scenario: Capture output from an automated folder run

- **WHEN** a user redirects a folder run's output and the worker emits progress and diagnostic lines
- **THEN** the logs contain the folder outcome and any actionable failure detail without live terminal redraws or raw protocol records

### Requirement: Gate publication on worker and wheel compatibility

A Rust CLI release SHALL use the same version in the CLI, pip distribution metadata, GitHub Release tag, and release manifest. The existing schema and worker, model, and config asset names SHALL remain compatible with published clients. Publication of stable wheels SHALL require a complete matching wheel set, verification of the corresponding publicly downloadable GitHub Release assets, and successful clean-wheel install, setup, doctor, and enhancement checks on the supported targets before promotion.

#### Scenario: A matching worker or manifest has not reached GitHub Releases

- **WHEN** the wheel candidates have built but a required worker, model, config, or manifest is missing or invalid at the exact release
- **THEN** the release does not publish the Rust wheels to the stable PyPI channel

#### Scenario: Downgrade after a launcher regression

- **WHEN** a user pins a previous published Python CLI version and runs setup
- **THEN** the old command can load and verify the worker and model from that version's own release even if its local cache was cleaned
