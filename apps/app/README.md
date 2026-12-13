# audioreconstruction web app

The Vite + React workspace lets listeners reconstruct MP3s and download the resulting FLACs. Guests get **10 audio minutes / 24hrs** and signed-in listeners get **100 audio minutes / 24hrs**, subject to the corresponding shared network allowance.

## Run locally

From `apps/`:

```sh
vp install
vp run dev:app
vp run build:app
```

Set `VITE_CLERK_PUBLISHABLE_KEY` in `apps/app/.env.local`. The app defaults to the production API at `https://api.audioreconstruction.dev`. Set `VITE_API_URL` to point local frontend development at a backend that permits the browser's dev origin. The production API currently rejects requests from the default localhost origin.

Read the [API handoff](API_HANDOFF.md) for the job and auth contracts and the [app design brief](DESIGN.md) for UI guidance. Reusable UI lives in `apps/ui`.
