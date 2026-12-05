## Why

The interactive `audioreconstructor setup` banner can lose its bottom border when the logo is committed to terminal scrollback. The header should remain complete when subsequent checklist output appears.

## What Changes

- Correct the banner's margin and padding so its logo and complete rounded frame remain visible.
- Bump the requested release version from 2.0.0 to 2.0.1 and keep version-dependent references consistent.
- Update the root README to reflect the current repository and CLI.
- Restrict the TUI change to spacing; preserve existing behavior and presentation otherwise.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `audioreconstructor-tui`: Preserve the complete banner frame in interactive output and scrollback.

## Impact

The TUI banner rendering and interactive terminal spacing, associated tests, version metadata and root README are affected. Version 2.0.1 selects a new versioned asset cache and corresponding release tag; assets must exist for setup to download them. Push changes only to `refactor/rust-rewrite`.
