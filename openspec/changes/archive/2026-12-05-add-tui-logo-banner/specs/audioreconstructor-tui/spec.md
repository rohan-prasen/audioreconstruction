## MODIFIED Requirements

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
