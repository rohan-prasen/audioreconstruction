# audioreconstructor-tui Specification

## Purpose

Provides an output-only inline terminal user interface library for the Audioreconstructor CLI, delivering a Codex-CLI-inspired presentation with live progress bars, shimmer feedback, structured diagnostics, and readable fallback output without coupling to inference runtimes.

## Requirements

### Requirement: Render inline without entering alternate screen or raw mode

The library SHALL render live terminal sessions inline within the active terminal viewport and commit finished items into normal terminal scrollback rather than switching to an alternate screen. It SHALL NOT enable raw terminal input mode, preserving shell signal handling, terminal scrolling, and copy/paste behavior. When a live session finishes, fails, or is dropped early, the library SHALL clear its transient live viewport and restore cursor visibility cleanly.

#### Scenario: Live enhancement commits completed files into scrollback

- **WHEN** a caller completes a file during an interactive inline enhancement session
- **THEN** the completed file's outcome line is committed into terminal scrollback above the live progress area
- **AND** the live area updates in place for the next file without clearing prior terminal history

#### Scenario: Early drop cleans up the transient viewport

- **WHEN** an active live session handle is dropped before an explicit completion call
- **THEN** the transient inline viewport is cleared and the terminal cursor is restored

### Requirement: Apply a Codex-CLI-inspired terminal-native visual system

The library SHALL use terminal-native monochrome chrome with no hard-coded background fill so output remains legible on both light and dark terminals. It SHALL reserve semantic colors for status cues: green for success and healthy states, red for errors and failed items, and yellow or amber for warnings and provider fallbacks. It SHALL avoid DAW-style visual clutter such as level meters, spectrum graphs, or waveform scrubbers.

#### Scenario: Semantic colors reflect outcome states

- **WHEN** the library renders succeeded, warned, and failed items on a color-capable interactive terminal
- **THEN** success indicators render in green, warnings and provider fallbacks render in yellow or amber, and error indicators and error panels render in red
- **AND** primary text and structural chrome inherit the terminal's default background

#### Scenario: Respect NO_COLOR and monochrome environments

- **WHEN** the `NO_COLOR` environment variable is set or color output is explicitly disabled
- **THEN** the library strips ANSI color styling while preserving alignment, hierarchy, and status symbols

### Requirement: Display shimmer and engaging audiophile status copy during active work

While an enhancement task is actively running on an interactive terminal with motion enabled, the library SHALL animate a spinner and a horizontal shimmer highlight sweeping across a calm, audiophile-friendly status phrase alongside the progress bar. It SHALL keep the animation moving smoothly between caller progress updates without requiring the caller to drive a manual timer loop, and it SHALL disable shimmer motion cleanly when reduced motion is requested, color is disabled, or output is non-interactive.

#### Scenario: Shimmer advances smoothly across frames while waiting for progress

- **WHEN** consecutive animation frames render during an active enhancement segment at unchanged percentage
- **THEN** the spinner and horizontal shimmer highlight advance across the active status phrase
- **AND** the progress percentage and active track name remain stable until updated

#### Scenario: Reduced motion disables animated shimmer

- **WHEN** reduced motion is enabled or output is rendered to a non-interactive stream
- **THEN** the library omits animated shimmer sweeps and renders static, readable status text

### Requirement: Present a versioned header banner and standalone messages

The library SHALL provide a versioned header banner displaying the Audioreconstructor emblem derived from `public/dark-logo.svg`, the application name (`audioreconstructor`), a caller-supplied version string (such as `2.0.0`), and a plain-language subtitle describing lossy-to-lossless audio restoration inside a Codex-CLI-style rounded frame. On interactive terminals wide enough for the full layout, the banner SHALL render a compact side-by-side rounded card pairing a pre-baked 26×6 Unicode Braille representation of the emblem on the left with the title, normalized version tag, and subtitle on the right, using terminal-native `Color::Reset` backgrounds. When interactive motion is enabled, rendering the banner SHALL play a brief one-shot horizontal shimmer sweep moving left-to-right across both the emblem and the `audioreconstructor` title inside the inline viewport before clearing the transient animation and committing the settled banner into normal scrollback. When `NO_COLOR` or `REDUCED_MOTION` is active, the banner SHALL render statically with zero animation delay. On narrow interactive terminals that cannot fit the side-by-side emblem cleanly, the banner SHALL degrade gracefully to a compact rounded dot header (`● audioreconstructor v<version>`) without panicking or breaking alignment. On non-TTY streams, the banner SHALL continue emitting clean single-line plain text without Unicode emblem art or ANSI escape codes. The library SHALL also provide standalone note and error panel renderers that surface actionable error messages clearly in red without requiring an active live session.

#### Scenario: Render the versioned banner

- **WHEN** a caller renders the banner with version `"2.0.0"` on an interactive terminal at standard width (such as 80 columns)
- **THEN** the rendered output displays the 26×6 Unicode Braille emblem derived from `public/dark-logo.svg` alongside `audioreconstructor`, `v2.0.0`, and the plain-language subtitle inside a compact rounded frame
- **AND** all banner cells preserve the terminal's default background (`Color::Reset`)

#### Scenario: Animate a unified one-shot intro shimmer sweep on motion-capable TTYs

- **WHEN** consecutive intro shimmer frames render for the banner with motion enabled
- **THEN** a horizontal shimmer highlight sweeps left-to-right across both the Braille emblem columns and the `audioreconstructor` title characters before settling to the final static banner state
- **AND** the live intro animation runs inline without entering alternate screen or raw mode and commits the settled banner cleanly into terminal scrollback

#### Scenario: Reduced motion, NO_COLOR, and non-TTY streams skip intro animation

- **WHEN** `REDUCED_MOTION` or `NO_COLOR` is active or stdout is attached to a non-TTY pipe
- **THEN** the banner renders immediately with no shimmer animation delay
- **AND** non-TTY streams emit concise single-line plain text containing `audioreconstructor` and `v2.0.0` with no Braille art or ANSI escape sequences

#### Scenario: Narrow terminal degrades gracefully to the compact dot banner

- **WHEN** the banner renders inside a narrow interactive viewport (such as 48 or 60 columns)
- **THEN** rendering succeeds without panicking and falls back to the compact rounded dot header displaying `●`, `audioreconstructor`, `v2.0.0`, and the subtitle

#### Scenario: Render a standalone error panel

- **WHEN** a caller reports a fatal CLI error through the error renderer
- **THEN** the output displays the error message inside a clearly titled error block styled in red on color-capable terminals

### Requirement: Render setup and doctor status checklists with live download progress

The library SHALL provide a structured status checklist view for `setup` and `doctor` workflows supporting pending, active/downloading (with optional byte progress and percentage), cached, passed, skipped, warning, and failed rows, followed by a final overall health line (`healthy` in green or `unhealthy` in red). Completed rows SHALL remain visible in scrollback once finished.

#### Scenario: Download progress transitions to a verified cached row

- **WHEN** a `setup` checklist updates an asset from downloading with partial byte counts to a verified pass state
- **THEN** the live row displays the download progress bar and byte totals while transferring
- **AND** commits a green verified row once the transfer completes

#### Scenario: Doctor reports unhealthy status on a failed check

- **WHEN** a `doctor` checklist records a failed check and finishes as unhealthy
- **THEN** the failed check displays its diagnostic detail in red and the final health line reports `unhealthy` in red

### Requirement: Render single-file and batch enhancement workflows with honest machine states

The library SHALL support both single-file enhancement and multi-file folder batch enhancement. For each active file, it SHALL display the track label, bounded progress percentage (`0%`–`100%`), progress bar, optional segment count, and active execution provider label. When an execution provider falls back to CPU or source metadata cannot be copied, the library SHALL surface that diagnostic calmly in amber/yellow without masking completion. On completion, single-file mode SHALL commit a concise saved-file result (output path and available metadata such as sample rate, channels, provider, and elapsed time), and batch mode SHALL commit a summary block reporting succeeded count, failed count, and each failed file's reason.

#### Scenario: Single-file enhancement surfaces provider fallback and metadata warning

- **WHEN** a single-file run falls back from DirectML to CPU, emits a metadata warning, and saves the reconstructed FLAC
- **THEN** the UI surfaces the fallback notice and metadata warning in amber/yellow
- **AND** commits the final saved output path cleanly after the live bar clears

#### Scenario: Batch enhancement tracks overall progress and summarizes failures

- **WHEN** a folder batch processes multiple files where some succeed and at least one fails
- **THEN** completed and failed files scroll into history above a compact footer showing overall progress and tallies
- **AND** finishing the batch commits a summary panel listing succeeded count, failed count, and every failed file's error

### Requirement: Degrade cleanly on non-TTY streams and narrow terminals

The library SHALL automatically detect non-interactive output streams (such as pipes or redirected files) and emit concise, line-oriented plain text without cursor movement sequences or repeated progress redraw spam. On narrow interactive terminals, it SHALL truncate long filenames and paths safely at character boundaries without panicking or breaking layout integrity.

#### Scenario: Piped stdout receives clean plain-text output

- **WHEN** the library runs with stdout attached to a pipe rather than a terminal
- **THEN** it emits plain, newline-delimited status and result lines with no ANSI escape codes or live redraw frames

#### Scenario: Narrow terminal truncates Unicode filenames without panicking

- **WHEN** an interactive frame renders a long Unicode filename (such as `"Über test — extended mix.mp3"`) in a narrow viewport (such as 36 columns)
- **THEN** rendering succeeds without panicking, respects Unicode display widths, and keeps the status symbol and percentage legible

### Requirement: Expose a self-contained, deterministically testable library boundary

The library SHALL live strictly within `crates/tui`, own its own public view-model types without depending on `audioreconstructor-core` or any ONNX runtime, and remain testable headlessly via deterministic frame rendering against an in-memory terminal backend.

#### Scenario: Default workspace builds and tests without native inference libraries

- **WHEN** a caller builds or tests the workspace with default features
- **THEN** `audioreconstructor-tui` compiles and passes all rendering, state, shimmer, truncation, and fallback tests without requiring ONNX Runtime or libsndfile
