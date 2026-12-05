## 1. Banner spacing

- [x] 1.1 Reproduce `setup` in an interactive terminal or pseudo-terminal and identify where the bottom border disappears; capture output showing the banner and following checklist.
- [x] 1.2 Apply the smallest spacing-only fix and add a regression check that verifies the complete banner remains visible after subsequent output.
- [x] 1.3 Verify wide and compact banners, motion-enabled and static paths, and existing plain output with appropriate TUI tests and interactive output checks.

## 2. Version and documentation

- [x] 2.1 Bump current package and CLI versions to 2.0.1, update necessary lockfiles and version-specific tests, and verify their values agree.
- [x] 2.2 Update the root README to match the current repository and CLI; verify revised claims against source and configuration.
- [x] 2.3 Run relevant Rust and Python checks, and confirm the 2.0.1 release-asset dependency is understood before reporting results.

## 3. Delivery

- [x] 3.1 Inspect the worktree and branch, create appropriately scoped commits, and push changes only to `refactor/rust-rewrite`; verify the target and push result.
