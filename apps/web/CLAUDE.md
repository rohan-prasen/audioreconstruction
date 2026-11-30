# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

Run these commands from the repository root.

```bash
pnpm install --frozen-lockfile           # install dependencies
pnpm dev               # dev server at http://localhost:5173
pnpm build         # production build to dist/
pnpm lint              # ESLint (js/jsx only, no TypeScript)
pnpm --filter audioreconstruction-web preview           # preview production build
```

## Backend proxy

`vite.config.js` proxies all `/api/*` requests to the backend, stripping the `/api` prefix before forwarding. The backend URL defaults to `http://127.0.0.1:8000` and can be overridden with `VITE_BACKEND_URL` in `apps/web/.env`.

In development, `App.jsx` sends API requests through the Vite proxy. Production uses the Modal URL set in `VITE_BACKEND_URL`.

## Architecture

The entire frontend is a single React component tree in `src/App.jsx` (~695 lines). There is no routing, no state management library, and no component directory — everything lives in one file.

### State model

`App` owns all state:
- `files` — array of `File` objects in the reconstruction queue
- `jobMap` — `{ [fileKey]: { status, result?, error? } }` tracking each file's backend job state (`"processing" | "waiting" | "done" | "error"`)
- `serverStatus` — `"unknown" | "online" | "degraded" | "offline"` from health-check polling
- `themeChoice` — `"light" | "dark" | "system"` persisted in `localStorage`

`fileKey(file)` produces a stable string key from `name-size-lastModified`.

### Backend integration

`reconstructAll()` iterates the pending queue sequentially (one file at a time). Each file goes through three steps in `processOneFile()`:

1. `POST /upload-url` — gets a short-lived Azure SAS URL (status `uploading`)
2. `PUT` the file straight to Azure Blob Storage, header `x-ms-blob-type: BlockBlob` — this never touches the GPU container
3. `POST /model-serve` with `{blobName, filename}` (status `processing`)

Only step 3 retries — exponential back-off with jitter, up to 5 attempts on 429/503/504. The file is already uploaded by then, so a retry re-sends only the blob name.

The response is JSON carrying `downloadUrl`, a read-only SAS that the download link points at directly. It is a real URL, not an object URL, so `releaseResultUrl()` guards `URL.revokeObjectURL` with a `blob:` prefix check.

Health checks poll `GET /health-check` every 30 seconds; the Start button is disabled when `serverStatus === "offline"`.

### Styling

All styles are in `src/index.css` — no Tailwind utilities are used directly in JSX (Tailwind is imported but the design uses hand-written CSS classes). The design system uses CSS custom properties (`--bg`, `--fg`, `--accent`, etc.) with a `[data-theme="dark"]` override block. Theme is applied by setting `document.documentElement.dataset.theme`.

The animated background uses four `.blob` divs with CSS keyframe animations and `mix-blend-mode`; the `prefers-reduced-motion` media query disables all animations.

### Design reference

`design.html` in the frontend root is the static HTML mockup the React app was built from. Consult it when making visual changes.
