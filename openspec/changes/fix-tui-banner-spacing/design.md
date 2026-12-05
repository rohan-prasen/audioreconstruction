## Context

The wide banner renders six logo rows inside an eight-row rounded frame. The reported `setup` transcript retains all logo rows but loses the lower border before checklist output. Interactive animation and static output commit the banner through different inline terminal paths. See the proposal and TUI delta spec for scope and expected behavior.

## Goals / Non-Goals

**Goals:** Identify the spacing issue in the actual interactive output and preserve the full frame across both banner paths. Keep release metadata and documentation consistent.

**Non-Goals:** Change logo artwork, colors, animation behavior, CLI functionality, or add features.

## Decisions

- Reproduce the banner followed by checklist output in an interactive pseudo-terminal, including animated and static modes. A buffer-only render test cannot establish that the committed frame survives subsequent output.
- Adjust only the minimum relevant margin, padding, or reserved spacing after identifying where the border disappears. Avoid assuming that changing the rendered frame height alone fixes terminal scrollback.
- Update 2.0.1 version-bearing metadata, lockfiles and version-specific assertions together; preserve historical examples where they are not current version references. Correct root README statements against the repository's current implementation.

## Risks / Trade-offs

- Terminal sizes and motion settings affect inline rendering → test wide and compact layouts and static and animated output where feasible.
- Versioned asset lookup uses the release tag and cache directory → 2.0.1 setup requires matching release assets; document the dependency without publishing a release.
- Other work may already exist on the requested branch → inspect the worktree and branch before committing; push only to `refactor/rust-rewrite`.
