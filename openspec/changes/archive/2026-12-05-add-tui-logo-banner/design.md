## Context

`crates/tui` currently renders a 4-line rounded text banner (`● audioreconstructor  v2.0.0`) via a synchronous one-shot commit in `Tui::banner(&self, version: &str) -> io::Result<()>`. Both `crates/cli` (`setup`, `doctor`, `enhance`) and existing tests invoke `Tui::banner(version)` without any awareness of banner layout or animation internals.

The source brand mark in `public/dark-logo.svg` is a 1.27 MB Canva-exported SVG containing C2PA metadata and an embedded raster silhouette (`779×358` cropped aspect ratio `2.18:1`) depicting fragmented pixel squares on the left transforming into three interwoven smooth soundwave ribbons tapering on the right. See `proposal.md` for motivation and scope.

## Goals / Non-Goals

**Goals:**
- Embed a faithful, crisp, zero-dependency 26×6 Unicode Braille representation of `public/dark-logo.svg` directly inside `crates/tui`.
- Render a Codex-CLI-inspired side-by-side rounded banner card (~8 lines tall) that adapts cleanly to light and dark terminals (`Color::Reset` background) and collapses gracefully to the compact 4-line dot banner on narrow viewports (`< 62` columns).
- Animate a unified left-to-right one-shot intro shimmer sweep (~500–650ms) across both the Braille emblem and the `audioreconstructor` title inside `Viewport::Inline` when motion is enabled, then commit the crisp settled banner into normal scrollback.
- Preserve full backward compatibility for `Tui::banner`, plain-text non-TTY output, `crates/cli`, and `crates/core`.
- Keep all tests under `crates/tui/tests/unit/` per the project's `src/` + `tests/` separation rule.

**Non-Goals:**
- Parsing, bundling, or rasterizing `public/dark-logo.svg` at runtime or build time via external image/SVG crates.
- Changing `crates/cli`, `crates/core`, `DESIGN.md`, or non-TTY plain-text banner formatting.
- Persisting a continuously animating logo inside the live `setup`/`doctor`/`enhance` viewport after the banner commits.
- Translating web `DESIGN.md` colors onto the terminal UI (remains locked to `crates/tui`'s terminal-native monochrome + semantic palette).

## Decisions

### 1. Pre-baked static 26×6 Unicode Braille module (`crates/tui/src/logo.rs`)
- **Decision:** Extract the exact `779×358` emblem mask from `public/dark-logo.svg`, downsample onto a `52×24` subpixel grid (`26` columns × `6` rows of `2×4` Unicode Braille cells `U+2800..U+28FF`), and store the resulting 6 rows as `&'static [&'static str; 6]` constants (`LOGO_ROWS`, `LOGO_WIDTH = 26`, `LOGO_HEIGHT = 6`) in `crates/tui/src/logo.rs`, accompanied by a concise regeneration note citing `public/dark-logo.svg`.
- **Rationale:** Each terminal character cell has an approximate `1:2` width-to-height ratio, so Braille's `2×4` dot grid produces nearly square subpixels (`52×24` -> `2.17:1`, matching the cropped emblem's `2.18:1` natural aspect ratio). This preserves both the floating left-hand pixel fragments and the intersecting curve gaps that half-block glyphs (`▀▄█`) blur together, while adding <2 KB and zero dependencies.
- **Alternatives considered:**
  - *Runtime SVG/PNG decoding:* Rejected — bundles 1.27 MB of asset data and heavy image/SVG dependencies into a lightweight TUI crate.
  - *Unicode half-blocks (`▀▄█`):* Rejected — lower spatial resolution (`1×2` vs `2×4` subpixels) turns the interwoven soundwave gaps into blocky clumps.
  - *Larger 36×8 stacked hero banner:* Rejected — consumes ~12 scrollback rows on every command invocation and feels heavier than Codex CLI's compact startup card.

### 2. Responsive Codex-style card geometry with narrow fallback (`crates/tui/src/render.rs`)
- **Decision:** Keep existing `BANNER_HEIGHT: u16 = 4` for the compact dot fallback, and introduce:
  - `BANNER_LOGO_HEIGHT: u16 = 8` (2 rounded border lines + 6 Braille logo rows)
  - `BANNER_LOGO_MIN_WIDTH: u16 = 62`
  - `banner_height(width: u16) -> u16` returning `BANNER_LOGO_HEIGHT` when `width >= BANNER_LOGO_MIN_WIDTH`, else `BANNER_HEIGHT`
  - `render_banner_frame(area: Rect, buf: &mut Buffer, version: &str, shimmer_frame: Option<u64>, theme: &Theme)`
  - Keep `render_banner(area, buf, version, theme)` delegating to `render_banner_frame(area, buf, version, None, theme)` for backward compatibility.
- **Wide layout (`area.width >= BANNER_LOGO_MIN_WIDTH && area.height >= BANNER_LOGO_HEIGHT`):**
  - Rounded outer `Block` (`BorderType::Rounded`, `Padding::horizontal(1)`, `theme.border`) capped cleanly around `66`–`68` columns (or `area.width` when narrower) so it stays visually tight like Codex CLI rather than stretching full screen on ultrawide monitors.
  - Left column (`26` cols × `6` rows): `LOGO_ROWS`.
  - `3`-column breathing gap.
  - Right column vertically aligned with the optical center of the emblem (rows 2 and 3 of the 6 inner rows):
    - Row 2: `audioreconstructor` + `  ` + `v<version>` (`theme.muted`)
    - Row 3: `Lossy MP3 → lossless FLAC` (`theme.muted`)
- **Narrow fallback (`area.width < BANNER_LOGO_MIN_WIDTH || area.height < BANNER_LOGO_HEIGHT`):**
  - Renders the existing 4-line compact rounded dot card (`● audioreconstructor  v<version>` + plain-language subtitle) with Unicode-safe truncation.

### 3. Unified column-space shimmer sweep (`crates/tui/src/shimmer.rs`)
- **Decision:** Add a pure, deterministic helper in `crates/tui/src/shimmer.rs` (e.g., `banner_shimmer_style(col: usize, row: usize, frame: u64, total_cols: usize, theme: &Theme) -> Style` and `banner_shimmer_frame_count(total_cols: usize) -> u64`) used across **both** the Braille emblem (`col = 0..LOGO_WIDTH`) and the `audioreconstructor` title (`col = LOGO_WIDTH + GAP .. LOGO_WIDTH + GAP + TITLE_LEN`) in one continuous horizontal coordinate space.
- **Wave mechanics:**
  - Each frame advances the wave center `x_center` left-to-right by `3` columns (with a subtle diagonal slant of `row` columns so the highlight flows naturally along the curves), running ~18–20 frames across `~55` effective columns.
  - Cells within distance `<= 2` of the wave crest use `theme.shimmer_peak` (bold primary); distance `3..=5` uses `theme.shimmer_mid` (default foreground); remaining cells use `theme.shimmer_base` (muted).
  - Space characters (`' '`) keep default reset styling so empty cells never emit stray attributes.
  - When `shimmer_frame` is `None` (settled state) or `!theme.motion_enabled`, the emblem renders in crisp `theme.body` and the title renders in bold `theme.primary` with zero shimmer calculation.
- **Alternatives considered:**
  - *Separate independent shimmers for logo and title:* Rejected — breaks the visual continuity of the wave flowing out of the soundwave tips into the brand name.
  - *Truecolor RGB gradients:* Rejected — violates the terminal-native monochrome + `Color::Reset` constraint and degrades poorly on 16-color/light terminals.

### 4. One-shot inline intro animation inside `Tui::banner` (`crates/tui/src/session.rs`)
- **Decision:** Keep `Tui::banner(&self, version: &str) -> io::Result<()>` completely unchanged in signature. Inside the `OutputTarget::InteractiveStdout` arm:
  - Query `width = current_terminal_width()` and `height = banner_height(width)`.
  - When `self.theme.motion_enabled`:
    - Open an `InlineTerminalGuard::new(CrosstermBackend::new(io::stdout()), height)` (reusing the existing RAII viewport/cursor cleanup guard — no alternate screen, no raw mode).
    - Loop through `frame in 0..frame_count`, drawing `render_banner_frame(area, buf, version, Some(frame), &theme)` and sleeping a short frame pacing interval (~30ms, bounded so total intro duration stays ~500–620ms regardless of `RenderConfig::tick_interval`).
    - Clear the transient inline viewport (`terminal.clear()`) and commit the settled banner via `terminal.insert_before(height, |buf| render_banner_frame(*buf.area(), buf, version, None, &theme))`.
  - When `!self.theme.motion_enabled` (`NO_COLOR`, `REDUCED_MOTION`, `TERM=dumb`):
    - Skip the loop entirely (0 ms delay) and commit directly with `commit_inline_block(height, ...)`.
  - Non-TTY (`PlainStdout`, `PlainCustom`): unchanged `plain::write_banner(...)`.
- **Headless testability:** Factor the banner intro playback loop over generic `B: Backend` (e.g., `play_banner_intro<B: Backend>(terminal, version, theme, frame_delay)`) so unit tests in `crates/tui/tests/unit/session.rs` can drive it deterministically against `TestBackend` with `Duration::ZERO` and assert frame progression, clear, and final settled buffer without sleeping or needing a real TTY.

## Risks / Trade-offs

- **[Brief startup latency (~550ms) on interactive TTYs]** → Strictly bounded under ~650ms, runs only once at command start, and is immediately bypassed (0ms) when `REDUCED_MOTION=1`, `NO_COLOR=1`, `TERM=dumb`, or piped/non-TTY (so scripts, CI, and benchmarks incur zero overhead).
- **[Terminal font missing Unicode Braille glyphs]** → Virtually all modern monospace terminal fonts on macOS, Linux, and Windows Terminal include full U+2800–U+28FF Braille coverage; non-TTY logs remain pure ASCII/plain text and narrow viewports use the simple `●` fallback.
- **[Terminal resize mid-banner]** → Since the intro plays for only ~0.55s and `render_banner_frame` checks `area.width`/`area.height` defensively on every frame, any resize simply falls back cleanly without panicking.
- **[Test layout compliance]** → All new unit tests (`logo`, `shimmer`, `render`, `session`) MUST live under `crates/tui/tests/unit/` via `#[cfg(test)] #[path = "../tests/unit/<module>.rs"] mod tests;` rather than inline in `src/`.
