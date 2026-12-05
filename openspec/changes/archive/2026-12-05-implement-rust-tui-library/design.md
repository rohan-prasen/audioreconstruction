## Context

`crates/tui` (`audioreconstructor-tui`) is currently a placeholder library crate (`pub fn add`) in the Cargo workspace that already pins `ratatui = "0.30.2"` and `crossterm = "0.29.0"`, alongside an unused path dependency on `audioreconstructor-core`. See [proposal.md](proposal.md) for motivation and scope boundaries.

The upcoming Rust CLI (`crates/cli`) will call `crates/tui` to render every user-facing command (`setup`, `doctor`, single-file `enhance`, recursive `--folder` `enhance`, and top-level notes/errors). The project's root `pyproject.toml` tracks the `2.0.0` release line; the CLI will pass that version string into the TUI banner at runtime.

Per collaborative design direction:
- Root `DESIGN.md` ("The Warm Listening Room") governs the web app and is intentionally **not** translated to this crate.
- The TUI mirrors **Codex CLI**: output-only inline Ratatui (`Viewport::Inline` + `insert_before`), terminal-native monochrome chrome with clean semantic colors (green success, amber/yellow warnings and provider fallbacks, red errors), and a horizontal shimmer highlight gliding across calm audiophile-friendly status copy while progress advances.
- `PRODUCT.md`'s audiophile audience and anti-DAW-clutter restraint still apply: plain human language, honest machine states, no level meters, spectrum bars, or engineering dashboards.

## Goals / Non-Goals

**Goals:**
- Deliver a clean, self-contained, output-only Rust library API in `crates/tui` ready for `crates/cli` to adopt directly.
- Guarantee flicker-free inline updates, scrollback preservation for completed items, smooth shimmer animation between sparse progress updates, and leak-free terminal/cursor cleanup on finish or early drop.
- Support deterministic snapshot testing of every component, shimmer frame, color mode, narrow width, and plain-text non-TTY fallback without spawning real TTYs or timing-sensitive sleeps.

**Non-Goals:**
- Full-screen alternate-screen interactive app, file picker, or raw-mode keyboard capture (no `enable_raw_mode` or `EnterAlternateScreen`).
- Editing `crates/cli`, `crates/core`, `packages/cli`, `DESIGN.md`, or CI/release workflows.
- Importing `audioreconstructor-core` or requiring ONNX Runtime / libsndfile to build or test `crates/tui`.

## Decisions

### 1. Decouple `crates/tui` from `audioreconstructor-core`

Remove the unused `audioreconstructor-core` dependency from `crates/tui/Cargo.toml` and define lightweight, owned view-model types inside `crates/tui`:
- `ProviderLabel` (`Auto`, `Cpu`, `CoreMl`, `DirectMl`, or custom label)
- `FallbackNotice` (`attempted`, `active`, `reason`)
- `FileProgress` (`label`, `percent: u8`, `segments: Option<(usize, usize)>`, `provider: Option<ProviderLabel>`, `status_override: Option<String>`)
- `FileSummary` (`input_label`, `output_path`, `sample_rate_hz`, `channels`, `provider`, `elapsed`, `metadata_warning`)
- `CheckKind` (`Pending`, `Active { progress: Option<ByteProgress> }`, `Cached`, `Pass`, `Skip`, `Warn`, `Fail`)
- `HealthStatus` (`Healthy`, `Unhealthy`)

*Alternative considered:* Importing `Provider`, `ProviderFallback`, and `Progress` from `audioreconstructor-core`. Rejected because `crates/core` gates those types behind its `onnx` feature (pulling native `ort`/`libsndfile` linkage), whereas `crates/cli` may invoke either the PyInstaller worker subprocess or `crates/core` in-process. Owned view-model types keep `crates/tui` pure UI and eliminate the existing Cargo unused-dependency warning.

### 2. Terminal-native Codex-CLI theme and token table

Use a single centralized `Theme` struct (no scattered inline `Color::*` literals across widgets) that resolves from `ColorMode` (`Auto` / `Enabled` / `Disabled` respecting `NO_COLOR`) and `MotionMode` (`Auto` / `Enabled` / `Reduced` respecting `NO_COLOR` and non-TTY):

| Role | Color-enabled (`ColorMode::Enabled`) | Monochrome / `NO_COLOR` |
| --- | --- | --- |
| Background | `Color::Reset` (inherit terminal) | `Color::Reset` |
| Primary text / headings | `Color::Reset` + `BOLD` | `Color::Reset` + `BOLD` |
| Body text | `Color::Reset` | `Color::Reset` |
| Borders, tracks, paths, meta | `Color::DarkGray` / `DIM` | `DIM` |
| Success (`✓`, `healthy`) | `Color::Green` | `BOLD` |
| Warning / fallback (`!`) | `Color::Yellow` | `BOLD` |
| Error (`✗`, error frame) | `Color::Red` | `BOLD` |
| Progress filled bar | `Color::Cyan` (or `Color::Green` at 100%) | `BOLD` |
| Shimmer highlight band | `Color::White` + `BOLD` gliding over `DIM` base | static `DIM` (shimmer off) |

*Alternative considered:* Hard-coded 24-bit dark RGB backgrounds (like the legacy `#FFFFFF`/`#B3B3B3` palette in `packages/cli/ui.py`) or translating root `DESIGN.md`'s Warm Sand palette. Rejected per user direction and because `Color::Reset` + ANSI semantic tones adapt cleanly to both light and dark terminals.

### 3. Pure state-machine rendering + owned background ticker for TTY sessions

Split the renderer into two clean layers:
1. **Pure deterministic core (`state` + `widgets` + `shimmer`):**
   - Takes immutable state + `frame_index: u64` + `Theme` + `Rect` and renders directly into a `ratatui::Frame` (`Buffer`).
   - Drives all layout, Unicode-safe truncation (`unicode-width`), shimmer sweep calculation, and widget rendering.
   - Tested directly with `ratatui::backend::TestBackend` at multiple widths (`36`, `60`, `80`, `120`) and frame indices with zero sleeps.
2. **Session driver (`session` + `terminal`):**
   - `Tui` holds resolved `RenderConfig` (interactive TTY vs plain-text writer, `ColorMode`, `MotionMode`, terminal width).
   - For one-shot renders (`banner`, `note`, `error`), renders a compact inline block (on TTY) or clean plain lines (on non-TTY) immediately with no background thread.
   - For live sessions (`start_enhance(total_files)` / `start_checklist()`):
     - **Interactive TTY path:** Spawns a single lightweight `std::thread` that exclusively owns the `Terminal<CrosstermBackend<Stdout>>` configured with `Viewport::Inline(height)`. The caller handle sends typed events over `std::sync::mpsc::Sender<UiEvent>`. The render thread uses `recv_timeout(Duration::from_millis(75))` (~13 FPS) to advance the spinner and horizontal shimmer highlight smoothly even during multi-second gaps between `PROGRESS` updates. Completed file/check rows commit cleanly to scrollback via `terminal.insert_before(...)`, and the live viewport redraws in place below them.
     - **Explicit `finish(...)` and RAII `Drop`:** Sending `Finish` (or dropping the handle) signals the render thread to exit its loop, clear the transient inline region, commit any final result/summary block to scrollback, show the cursor (`crossterm::cursor::Show`), flush stdout, and join the thread cleanly.
     - **Non-TTY / piped path:** Spawns no thread. Emits concise, newline-delimited plain text directly to the configured `io::Write` sink (emitting each completed file, warning, fallback, error, and summary once — never spamming intermediate percentage redraws).

*Alternative considered:* Requiring `crates/cli` to call `tick()` on a timer loop. Rejected because `crates/cli` runs blocking inference or subprocess reads, so an internal `recv_timeout` ticker inside `crates/tui` guarantees smooth shimmer animation with a dead-simple caller API and zero duplicated timer plumbing in `crates/cli`.

### 4. Shimmer algorithm and audiophile status copy

Render the active status line as a sequence of character-level `Span`s where a 4–6 column bright highlight window sweeps left-to-right across a dimmed base phrase based on `frame_index`, followed by a brief resting pause before the next sweep (matching Codex CLI's calm, non-frantic rhythm).

Curated rotating audiophile status phrases (cycled gently every ~4 seconds while enhancing, overridable by the caller):
- `"Restoring lost harmonics…"`
- `"Rebuilding high-frequency detail…"`
- `"Shaping stereo depth…"`
- `"Refining transient clarity…"`
- `"Writing lossless FLAC…"` (when finalizing)

No fabricated metrics, no bitrate bragging, and no DAW terminology.

### 5. Module structure inside `crates/tui/src/`

```text
crates/tui/src/
├── lib.rs        # Public API re-exports, Tui entrypoint, RenderConfig
├── theme.rs      # Theme tokens, ColorMode/MotionMode, NO_COLOR & TTY detection
├── shimmer.rs    # Horizontal shimmer sweep Span builder, spinner frames, rotating phrases
├── model.rs      # Public view-model types (ProviderLabel, FileProgress, FileSummary, CheckRow, etc.)
├── render.rs     # Pure Ratatui widget rendering (banner, checklist, enhance, summary, error, truncation)
├── plain.rs      # Non-TTY / piped plain-text renderer (no ANSI escapes, clean line transcript)
└── session.rs    # LiveEnhance & LiveChecklist handles, Viewport::Inline + insert_before + ticker thread + Drop guard
```

Check whether `unicode-width` is already transitively in `Cargo.lock` (used by `ratatui`) and add it directly to `crates/tui/Cargo.toml` only if needed for safe Grapheme/char-width truncation — keeping dependency additions minimal.

## Risks / Trade-offs

- **Inline viewport height changes mid-run (e.g. a fallback subline appears)** → Size the inline viewport cleanly for the active view (or allocate a fixed compact slot of 3–4 lines for live enhancement) so rows never shift or corrupt lines above `insert_before`.
- **Terminal left with hidden cursor if caller panics or exits early** → Wrap live terminal ownership in an RAII guard whose `Drop` clears the inline viewport, calls `cursor::Show`, and flushes stdout; never enable raw mode or alternate screen, so even a `SIGKILL` leaves the shell usable.
- **Unicode filenames (e.g., CJK, accented characters like `"Über test"`) truncated mid-codepoint or overflowing column width** → Truncate exclusively by Unicode display width on char boundaries with an ellipsis (`…`), verified with narrow-viewport unit tests (36 cols and 20 cols).
- **Light-background terminals making bright-white shimmer invisible** → Use `Modifier::BOLD` + `Color::Reset` (full terminal foreground) as the shimmer peak over `Modifier::DIM` base text, so the sweep reads crisply on both light and dark terminals!
