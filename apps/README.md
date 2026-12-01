# Frontend workspace

`apps/` is the pnpm workspace for Audioreconstruction’s three frontends and their shared UI package. Each frontend has its own entry point and build. All four packages share one [lockfile](./pnpm-lock.yaml), and the [workspace configuration](./pnpm-workspace.yaml) includes packages one directory below this README.

| Directory | Purpose | Where to make changes |
| --- | --- | --- |
| [web/](./web/) | React and Vite app for uploading an MP3 and downloading the reconstructed FLAC | [src/App.jsx](./web/src/App.jsx) handles the upload flow and results. |
| [www/](./www/) | Project website built with Astro | Add or edit routes in [src/pages/](./www/src/pages/). |
| [docs/](./docs/) | Documentation site built with Astro and Starlight | Write guides and reference pages in [src/content/docs/](./docs/src/content/docs/). |
| [ui/](./ui/) | Shared React components, styles, and utilities | Edit [src/components/](./ui/src/components/) for reusable controls or [src/styles/globals.css](./ui/src/styles/globals.css) for shared styles. |

Each frontend declares `@workspace/ui` as a `workspace:*` dependency, so pnpm links it to the local `ui/` package. For example, a frontend can import the shared button from `@workspace/ui/components/button`. The [UI package manifest](./ui/package.json) defines the available import paths.

## Local development

From the repository root, enter the workspace and install dependencies once. Use the Node.js version in [.nvmrc](./.nvmrc) and the pnpm version pinned in [package.json](./package.json).

```sh
cd apps
pnpm install --frozen-lockfile
```

Run the following commands from `apps/`.

| Frontend | Start a development server | Build for production |
| --- | --- | --- |
| Reconstruction app | `pnpm dev:web` | `pnpm build:web` |
| Project website | `pnpm dev:www` | `pnpm build:www` |
| Documentation site | `pnpm dev:docs` | `pnpm build:docs` |

Use `pnpm build` to build all three frontends, `pnpm -r run lint` to run the available lint scripts, and `pnpm --filter @workspace/ui typecheck` to check the shared UI types.
