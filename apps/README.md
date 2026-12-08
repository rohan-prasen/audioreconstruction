# Frontend workspace

`apps/` is the Vite+ (`vp`) and pnpm workspace for Audioreconstruction’s frontends and their shared UI package. Each frontend has its own entry point and build. All packages share one [lockfile](./pnpm-lock.yaml), the [workspace configuration](./pnpm-workspace.yaml), and the unified Vite+ toolchain configuration in [vite.config.ts](./vite.config.ts).

| Directory                 | Purpose                                                                         | Where to make changes                                                                                                                          |
| ------------------------- | ------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| [web/](./web/)            | Existing React and Vite app for audio reconstruction                            | [src/App.jsx](./web/src/App.jsx) handles the current upload flow and results.                                                                   |
| [app/](./app/)            | Next.js scaffold for migrating the reconstruction app                           | Build the replacement app here; keep `web/` available during migration.                                                                        |
| [www/](./www/)            | Next.js project website                                                         | Add or edit routes in [app/](./www/app/).                                                                                                      |
| [docs/](./docs/)          | Documentation site built with Astro and Starlight                               | Write guides and reference pages in [src/content/docs/](./docs/src/content/docs/).                                                             |
| [ui/](./ui/)              | Shared React components, styles, and utilities                                  | Edit [src/components/](./ui/src/components/) for reusable controls or [src/styles/globals.css](./ui/src/styles/globals.css) for shared styles. |

Each frontend declares `@workspace/ui` as a `workspace:*` dependency, so pnpm links it to the local `ui/` package. For example, a frontend can import the shared button from `@workspace/ui/components/button`. The [UI package manifest](./ui/package.json) defines the available import paths.

## Local development

From the repository root, enter `apps/` and install dependencies with `vp`. Vite+ manages the Node.js version in [.nvmrc](./.nvmrc) and the pnpm version pinned in [package.json](./package.json).

```sh
cd apps
vp install --frozen-lockfile
```

Run all workspace commands from `apps/` using `vp`:

| Frontend                  | Start a development server | Build for production       |
| ------------------------- | -------------------------- | -------------------------- |
| Existing reconstruction  | `vp run dev:web`           | `vp run build:web`         |
| Next.js reconstruction   | `vp run dev:app`           | `vp run build:app`         |
| Project website          | `vp run dev:www`           | `vp run build:www`         |
| Documentation site       | `vp run dev:docs`          | `vp run build:docs`        |

Use `vp run dev` to run the workspace dev servers in parallel, `vp run build` to build the frontends with Vite Task caching, `vp check` to format, lint, and type-check the workspace, `vp run typecheck` to check package types, and `vp run validate` to run checks, typecheck, and builds together.
