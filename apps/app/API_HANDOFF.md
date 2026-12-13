# Frontend Handoff — audioreconstruction GCP Backend API (`packages/gcp`)

This document gives the frontend engineering agent full context on the deployed backend API (`packages/gcp`) so you can design and build `apps/app` without guessing endpoint contracts, auth flows, quota mechanics, or error states.

- **Backend source of truth:** `packages/gcp/src/gcp/app.py`, `identity.py`, `jobs.py`, `job_audio.py`, `blob_storage.py`, `worker.py`
- **Production API:** `https://api.audioreconstruction.dev`
- **Swagger UI / OpenAPI:** `<API_BASE_URL>/docs` and `<API_BASE_URL>/openapi.json` *(enabled when `ENVIRONMENT` is not `prod`/`production`; disabled in production)*
- **Target frontend app:** `apps/app` (Vite + React 19 SPA, TypeScript, React Router, `@clerk/react`, Tailwind CSS 4, and `@workspace/ui`)
- **Target production URL / Origin:** `https://app.audioreconstruction.dev`
- **Product intent & accessibility:** See `PRODUCT.md` (WCAG 2.1 AA, screen-reader live regions for async states, `prefers-reduced-motion`, transparent cold-start/wait UX).
- **Design:** See [the app design brief](DESIGN.md) and [shared design system](../DESIGN.md).

---

## 1. High-Level Architecture

There are **two Cloud Run services** behind **one public API** plus **Azure Blob Storage** for binary audio transfer:

1. **Public CPU API (`packages/gcp/src/gcp/app.py`)** — The **only** backend URL the frontend calls. Handles guest tokens, Clerk JWT verification, quota accounting (Firestore), Azure SAS minting, job submission, status polling, cancellation, and download SAS minting.
2. **Azure Blob Storage** — Receives MP3 uploads directly from the browser (`PUT`) and serves reconstructed FLAC downloads directly (`GET`). Audio bytes **never** pass through the API container.
3. **Private GPU Worker (`packages/gcp/src/gcp/worker.py`)** — Never called by the frontend. Invoked privately by Cloud Tasks with OIDC, scales from `0` to `3` NVIDIA L4 instances (expect ~20–60s cold start when waking from zero). Both guests and signed-in users share this same worker.

```mermaid
sequenceDiagram
    actor User as Browser (apps/app)
    participant API as Public CPU API (Cloud Run)
    participant Azure as Azure Blob Storage
    participant Worker as Private GPU Worker (L4)

    Note over User,API: 1. Establish Identity (Guest or Clerk)
    alt Guest (no sign-in)
        User->>API: POST /api/v1/guest-sessions
        API-->>User: 201 { token: "guest.<id>.<sig>" }
    else Signed-in (Clerk)
        User->>User: Clerk getToken() -> RS256 JWT
    end

    User->>API: GET /api/v1/audio-quota (Bearer token)
    API-->>User: 200 { limitMs, usedMs, reservedMs, remainingMs, resetAt, effectiveRemainingMs, limitedBy, networkResetAt }

    Note over User,Azure: 2. Mint Upload SAS & Upload MP3s Directly
    User->>API: POST /api/v1/uploads { filenames: ["song.mp3"] }
    Note right of API: Runs preflight (outstanding job + account/IP quota)
    API-->>User: 201 { uploads: [{ id, uploadUrl }] }
    User->>Azure: PUT uploadUrl (x-ms-blob-type: BlockBlob, raw MP3 bytes)
    Azure-->>User: 201 Created

    Note over User,Worker: 3. Submit Reconstruction Job
    User->>API: POST /api/v1/reconstruction-jobs (Idempotency-Key, { uploadIds })
    API->>Azure: Inspect MP3 headers & exact duration
    API-->>User: 202 Accepted { id, status: "queued", files: [...] }
    API--)Worker: Enqueue via Cloud Tasks (async)

    Note over User,Worker: 4. Poll Until Terminal (or Cancel while queued)
    loop Every 3-4s while queued / running
        User->>API: GET /api/v1/reconstruction-jobs/{job_id}
        API-->>User: 200 { id, status, files: [...], expiresAt }
    end

    Note over User,Azure: 5. Download Completed FLAC(s)
    User->>API: GET /api/v1/reconstruction-jobs/{job_id}/files/{file_id}/download
    API-->>User: 200 { downloadUrl, filename, expiresAt }
    User->>Azure: GET downloadUrl
    Azure-->>User: 200 audio/flac
```

---

## 2. Authentication, Tiers & Quotas

Every protected endpoint expects `Authorization: Bearer <token>`.

### Identity Modes

| Aspect | Guest Mode (Skip Sign-In) | Signed-In Mode (Clerk) |
| --- | --- | --- |
| How token is obtained | `POST /api/v1/guest-sessions` → store in `localStorage` | Clerk session JWT (`getToken()`) |
| Token format & required claims | `guest.<urlsafe_id>.<hmac_hex>` | Clerk RS256 JWT (`iss` = `CLERK_ISSUER`, `azp` in `ALLOWED_ORIGINS`, plus custom claims `email` and `email_verified: true`) |
| Max files per batch | **5 MP3s** | **7 MP3s** |
| Max duration per MP3 | **5 minutes** (`300,000 ms`) | **7 minutes** (`420,000 ms`) |
| Max size per MP3 | **25 MB** (`26,214,400 bytes`) | **25 MB** (`26,214,400 bytes`) |
| Personal allowance | **10 audio minutes / 24hrs** (`600,000 ms`) | **100 audio minutes / 24hrs** (`6,000,000 ms`), keyed to canonical verified email (persists across Clerk account deletion/recreation) |
| Shared IP 24h allowance | **30 audio minutes** (`1,800,000 ms`) across guests on the same IP (`guest-` bucket) | **300 audio minutes** (`18,000,000 ms`, configurable via `ACCOUNT_NETWORK_QUOTA_MS`) across signed-in users on the same IP (`clerk-` bucket, isolated from guest bucket) |
| Concurrent active jobs | **1** (`queued` or `running`) | **1** (`queued` or `running`, keyed to canonical verified email) |

### Key Quota Rules the UI Must Reflect

1. **Window starts on first processing:** `resetAt` is `null` until the GPU worker actually begins reconstructing the first file in a 24h window. Once started, `resetAt = startTime + 24h`.
2. **Reservation vs Usage:**
   - When a job is accepted (`202`), accepted audio duration immediately moves into `reservedMs`, reducing `remainingMs`.
   - As each individual file completes, its duration moves from `reservedMs` → `usedMs`.
   - If a file fails, expires, or the job is canceled while `queued`, its unused `reservedMs` is **released immediately**.
3. **Upfront network-aware quota (`effectiveRemainingMs`):** `GET /api/v1/audio-quota` checks **both** the caller's personal allowance and their scoped IP bucket (`guest-` 30 min or `clerk-` 300 min). It returns `effectiveRemainingMs` (`min(account, network)`), `limitedBy` (`"account" | "network" | null`), and `networkResetAt` when the IP cap is tighter than personal remaining quota. Use `effectiveRemainingMs` to warn users *before* they upload files. For guests limited by network, suggest signing in (signed-in users have a separate 300-min IP bucket and 100-min personal quota).
4. **Pre-flight fail-fast on uploads & submits:** Both `POST /api/v1/uploads` and `POST /api/v1/reconstruction-jobs` run a pre-flight check *before* minting Azure SAS URLs or downloading blobs from Azure. If the caller already has an active job (`409 outstanding_job`) or `0 ms` left in their personal/IP quota (`429 audio_quota_exceeded` / `network_quota_exceeded` with `error.resetAt`), the API fails immediately.
5. **Partial batch acceptance:** If a user uploads 3 songs and only 2 fit their quota (or 1 is corrupt / too long), the API **accepts the 2 valid files** into the job and marks the 3rd file `status: "rejected"` with a `code` in the same `202` response. Only when **zero** files are eligible does the API return `429` or `422` `no_eligible_files` (with `error.files` detailing why each file was rejected, plus `error.resetAt` on `429` when a window is active).
6. **Strict owner isolation vs. persistent email quota:**
   - **Resource ownership** (`uploads`, `jobs`, `status`, `cancel`, `download`) is keyed to `guest-<hash>` or `clerk-<sha256(sub)>`. A guest job cannot be read with a Clerk token, and a recreated Clerk account (`new sub`) cannot read jobs from a deleted Clerk account (`404 job_not_found`).
   - **Quota, rate limits, and the 1-active-job lock** for Clerk accounts are keyed to an HMAC-SHA256 hash of the canonical verified email (`googlemail.com → gmail.com`, `+alias` stripped on major providers, `.` stripped on Gmail). Deleting and recreating a Clerk account with the same email preserves remaining quota and any in-flight `outstanding_job` lock.

---

## 3. Complete Endpoint Reference

All responses except `/health-check` set `Cache-Control: private, no-store`.

### 3.1 `GET /health-check`
- **Auth:** None · **Rate limit:** None
- **Response `200`:** `{ "status": "ok" }`

### 3.2 `POST /api/v1/guest-sessions`
Creates a signed guest bearer token for users who skip sign-in.
- **Auth:** None · **Rate limit:** `10 / hour / IP`
- **Request:** Empty body
- **Response `201`:**
  ```json
  { "token": "guest.<32-byte-urlsafe>.<64-hex-hmac>" }
  ```
- **Errors:** `429 rate_limited`, `503 client_identity_unavailable`
- **Frontend note:** Reuse the stored guest token across page reloads; only mint a new one if none is saved or an API call returns `401 invalid_identity`.

### 3.3 `GET /api/v1/audio-quota`
Returns the caller's current 24-hour allowance balance, including whether their scoped IP safety cap is currently tighter than their personal balance.
- **Auth:** Bearer (Guest or Clerk) · **Rate limit:** `60 / minute`
- **Response `200`:**
  ```json
  {
    "limitMs": 600000,
    "usedMs": 240000,
    "reservedMs": 0,
    "remainingMs": 360000,
    "resetAt": "2026-12-09T15:30:00Z",
    "effectiveRemainingMs": 360000,
    "limitedBy": null,
    "networkResetAt": null
  }
  ```
  - `resetAt` is `null` if no personal window is active or the previous window already elapsed.
  - `effectiveRemainingMs` is `min(remainingMs, networkRemainingMs)` — use this as the usable budget in the UI.
  - `limitedBy` is `"account"` (when `remainingMs === 0`), `"network"` (when the scoped IP cap is lower than `remainingMs`), or `null`.
  - `networkResetAt` is populated (ISO-8601 UTC string) when `limitedBy === "network"` and the network window is active; otherwise `null`.
  - Personal and network balances come from the same Firestore snapshot. They may change after the response; admission checks them again.
- **Errors:** `401 invalid_identity`, `403 email_unverified`, `429 rate_limited`, `503 identity_unavailable`, `503 client_identity_unavailable`, `503 transaction_contended`, `503 service_unavailable`. A `503` is retryable; no partial quota is returned.

### 3.4 `POST /api/v1/uploads`
Runs a pre-flight check (budget, outstanding job, personal & IP quota) and mints one-time Azure Blob SAS upload URLs for a batch of MP3 filenames.
- **Auth:** Bearer · **Rate limit:** `10 / minute`
- **Request:**
  ```json
  { "filenames": ["01 - Track One.mp3", "02 - Track Two.mp3"] }
  ```
  - Rules: `1..5` items for guest, `1..7` for Clerk. Each filename must be `1..255` chars, basename only (no `/` or `\`), end with `.mp3`, length > 4, no ASCII control characters (`< 0x20`).
- **Response `201`:**
  ```json
  {
    "uploads": [
      {
        "id": "0123456789abcdef0123456789abcdef",
        "uploadUrl": "https://<account>.blob.core.windows.net/uploads/<id>.mp3?<sas>"
      }
    ]
  }
  ```
- **Errors:** `401 invalid_identity`, `403 email_unverified`, `409 outstanding_job`, `422 invalid_request`, `422 too_many_files`, `429 audio_quota_exceeded`, `429 network_quota_exceeded`, `429 rate_limited`, `503 admission_paused`, `503 client_identity_unavailable`

#### Step 3.4b — Direct Upload to Azure Blob Storage (Not our API)
For each item in `uploads`, upload the raw MP3 bytes directly from the browser:
```http
PUT <uploadUrl>
x-ms-blob-type: BlockBlob
Content-Type: audio/mpeg

<raw MP3 file bytes, max 25 MB>
```
- **`x-ms-blob-type: BlockBlob` is mandatory** or Azure rejects the `PUT`.
- SAS permission is **create-only** (`sp=c`, no overwrite) and expires in **15 minutes**. Upload records are cleaned up after **1 hour** if not attached to a job.
- If a `PUT` fails after partial/duplicate creation, do not retry `PUT` to the same `uploadUrl` — mint a fresh upload slot via `POST /api/v1/uploads`.
- Use `XMLHttpRequest` (or fetch streaming if supported) if you want real-time per-file upload progress bars.

### 3.5 `POST /api/v1/reconstruction-jobs`
Runs pre-flight checks, inspects the uploaded MP3s in Azure, reserves personal + scoped IP quota atomically (for both guests and signed-in accounts), and queues the job for the GPU worker.
- **Auth:** Bearer · **Rate limit:** `6 / minute`
- **Required Header:** `Idempotency-Key: <1..128 chars>` (generate a fresh `crypto.randomUUID()` per submission click; keep the same key when retrying a timed-out/503 submission for the *same* `uploadIds` — idempotent retries match before pre-flight/rate checks and safely return the existing `202` job).
- **Request:**
  ```json
  {
    "uploadIds": [
      "0123456789abcdef0123456789abcdef",
      "fedcba9876543210fedcba9876543210"
    ]
  }
  ```
  - Rules: `1..5` unique 32-hex IDs for guest, `1..7` for Clerk.
- **Response `202 Accepted`:**
  - Header: `Location: /api/v1/reconstruction-jobs/<64-hex-job-id>`
  - Body (`PublicJob`):
    ```json
    {
      "id": "<64-hex-chars>",
      "status": "queued",
      "expiresAt": null,
      "files": [
        {
          "id": "0123456789abcdef0123456789abcdef",
          "filename": "01 - Track One.mp3",
          "durationMs": 214320,
          "status": "queued"
        },
        {
          "id": "fedcba9876543210fedcba9876543210",
          "filename": "02 - Track Two.mp3",
          "durationMs": 325000,
          "status": "rejected",
          "code": "audio_too_long"
        }
      ]
    }
    ```
- **Latency note:** This endpoint downloads and validates each MP3 from Azure before responding, so it can take a few seconds for large batches. Show an "Inspecting & submitting..." state and prevent double-clicks.
- **Key Errors:**
  - `401 invalid_identity`
  - `403 email_unverified` — Clerk JWT lacks a verified email (`email_verified: true`)
  - `404 upload_not_found` — unknown or unowned upload ID
  - `409 idempotency_conflict` — same `Idempotency-Key` reused with a different `uploadIds` list
  - `409 outstanding_job` — caller already has an active `queued` or `running` job
  - `409 upload_unavailable` — upload already used by another job or expired (>1h)
  - `422 too_many_files` / `422 invalid_request`
  - `422 no_eligible_files` — all files failed MP3/size/duration inspection (`error.files` has per-file `code`)
  - `429 audio_quota_exceeded` / `429 network_quota_exceeded` — pre-flight fast-fail before Azure download when remaining personal or IP quota is `0` (includes `error.resetAt` when active)
  - `429 no_eligible_files` — no files fit remaining personal or scoped-IP quota (`error.files` has per-file `code`, plus `error.resetAt` when active)
  - `429 rate_limited` (includes `error.retryAfter` and matching `Retry-After` header)
  - `503 admission_paused` | `503 queue_full` | `503 transaction_contended` | `503 storage_unavailable` | `503 client_identity_unavailable`

### 3.6 `GET /api/v1/reconstruction-jobs/{job_id}`
Polls job progress and per-file outcomes.
- **Auth:** Bearer (owner only) · **Rate limit:** `60 / minute`
- **Path param:** `job_id` (64 lowercase hex chars)
- **Response `200`:** `PublicJob`
  ```json
  {
    "id": "<64-hex-chars>",
    "status": "running",
    "expiresAt": null,
    "files": [
      {
        "id": "0123456789abcdef0123456789abcdef",
        "filename": "01 - Track One.mp3",
        "durationMs": 214320,
        "status": "completed",
        "size": 34829104
      },
      {
        "id": "11111111111111111111111111111111",
        "filename": "02 - Track Two.mp3",
        "durationMs": 190000,
        "status": "queued"
      }
    ]
  }
  ```
- **Job `status` values:**
  - Active (keep polling): `"queued"`, `"running"`
  - Terminal (stop polling): `"completed"`, `"failed"`, `"canceled"`, `"expired"`
  - *Important:* If **at least one** file succeeds, job `status` is `"completed"` even if other files were `"rejected"` or `"failed"`. Always inspect each file's `status` individually.
- **File `status` values:** `"queued"` | `"completed"` (includes `size` in bytes) | `"rejected"` (includes `code`) | `"failed"` (includes `code`).
- **Progressive downloads:** Files settle one by one while the job is `"running"`. As soon as a file has `status === "completed"`, you can show its Download button immediately!
- **Retention:** Once terminal, `expiresAt` is set to `now + 24 hours`. After `expiresAt`, this endpoint returns `404 job_not_found`.

### 3.7 `POST /api/v1/reconstruction-jobs/{job_id}/cancel`
Cancels a queued job and immediately releases its reserved quota.
- **Auth:** Bearer (owner only) · **Rate limit:** `10 / minute`
- **Response `200`:** Updated `PublicJob` with `status: "canceled"` (idempotent if already `"canceled"`).
- **Errors:**
  - `404 job_not_found`
  - `409 job_already_started` — worker already claimed the job (`running`) or job already finished. Disable the Cancel button once `job.status !== "queued"`, and handle `409` gracefully by refreshing job status.

### 3.8 `GET /api/v1/reconstruction-jobs/{job_id}/files/{file_id}/download`
Mints a fresh read-only Azure Blob SAS URL for a completed FLAC file.
- **Auth:** Bearer (owner only) · **Rate limit:** `30 / minute`
- **Response `200`:**
  ```json
  {
    "downloadUrl": "https://<account>.blob.core.windows.net/outputs/...flac?<sas>",
    "filename": "01 - Track One_reconstructed.flac",
    "expiresAt": "2026-12-08T15:45:00Z"
  }
  ```
- **Errors:** `404 job_not_found`, `404 file_not_found`, `409 file_not_ready`
- **Notes:**
  - Download URL expires in `min(job.expiresAt, now + 15 minutes)`. Always call this endpoint on-demand when the user clicks Download (or refresh if expired).
  - Azure sets `Content-Type: audio/flac` and `Content-Disposition: attachment; filename*=UTF-8''...`, so direct navigation or `<a href={downloadUrl}>` triggers a clean browser download.
  - Because Azure CORS allows `GET` from the frontend origin, you can also `fetch(downloadUrl)` as a Blob if you build an in-browser A/B playback comparison against the user's local MP3 `File` object!

---

## 4. Error Envelope & Code Catalog

Every API error uses this exact JSON shape:
```json
{
  "error": {
    "code": "string",
    "message": "string",       // present on 403 `email_unverified`
    "resetAt": "ISO-8601 UTC", // present on 429 quota errors when a 24h window is active
    "retryAfter": 42,          // present on 429 `rate_limited` (seconds)
    "files": []                // present on 422/429 `no_eligible_files`
  }
}
```
Response headers on errors:
- `401`: `WWW-Authenticate: Bearer` *(not sent on `403`)*
- `429` / `503`: `Retry-After: <seconds>` (exact remaining window seconds on `rate_limited`, otherwise `30`; exposed via CORS `expose_headers`)

### HTTP Error Codes

| HTTP | `error.code` | Cause & Recommended UI Handling |
| --- | --- | --- |
| `401` | `invalid_identity` | Expired/corrupt token or Clerk `azp` mismatch. If guest, clear stored token and mint a new one; if Clerk, prompt re-auth / refresh token. |
| `403` | `email_unverified` | Valid Clerk JWT, but `email_verified` is not `true` (or `email` claim missing). **Do not sign the user out** — show a banner prompting them to verify their email address. |
| `404` | `upload_not_found` | Upload slot missing or belongs to another identity. Re-upload files. |
| `404` | `job_not_found` | Job missing, wrong identity, or >24h expired. Clear stored `activeJobId` and show expired notice. |
| `404` | `file_not_found` | File ID not part of this job. |
| `409` | `idempotency_conflict` | Reused `Idempotency-Key` with different `uploadIds`. Generate a fresh UUID per distinct submission. |
| `409` | `outstanding_job` | Caller already has a `queued` or `running` job (returned on both `/uploads` and `/reconstruction-jobs`). Direct them to their active job tracker. |
| `409` | `upload_unavailable` | Upload already consumed or expired (>1h). Mint new uploads and re-PUT. |
| `409` | `job_already_started` | Cancel clicked right as worker started. Refresh job status and update UI to `running`. |
| `409` | `file_not_ready` | Download requested before file reached `completed`. |
| `422` | `invalid_request` | Schema/header validation failed (non-`.mp3`, duplicate IDs, missing `Idempotency-Key`). Prevent via client validation. |
| `422` | `too_many_files` | Batch exceeds 5 (guest) or 7 (Clerk). Enforce in dropzone. |
| `422` | `no_eligible_files` | All files failed inspection. Render `error.files` reasons inline per file. |
| `429` | `audio_quota_exceeded` | Pre-flight rejection on `/uploads` or `/reconstruction-jobs` when remaining personal allowance is `0`. Show countdown from `error.resetAt` (and sign-in CTA for guests). |
| `429` | `network_quota_exceeded` | Pre-flight rejection on `/uploads` or `/reconstruction-jobs` when remaining scoped IP allowance is `0`. Show countdown from `error.resetAt` (for guests, suggest signing in for a separate 300-min IP bucket). |
| `429` | `no_eligible_files` | No files fit remaining personal or scoped-IP quota. Render `error.files` reasons + `error.resetAt` countdown (and sign-in CTA for guests). |
| `429` | `rate_limited` | Hit endpoint rate limit. Respect `Retry-After` header / `error.retryAfter` and back off. |
| `503` | `admission_paused` | Service temporarily paused / staging closed / budget exhausted. Show clear maintenance banner (don't loop retries). |
| `503` | `queue_full` | Global queue full (32 jobs / 960 audio mins). Ask user to retry after `Retry-After`. |
| `503` | `identity_unavailable` / `client_identity_unavailable` / `transaction_contended` / `storage_unavailable` / `service_unavailable` | Transient backend/dependency issue. Offer retry after `Retry-After` (safe with same `Idempotency-Key` on job submit). |

### Per-File `code` Values (`status: "rejected"` or `"failed"`)

| `code` | Phase | Meaning for User |
| --- | --- | --- |
| `file_too_large` | Submit / Worker | File exceeds 25 MB limit. |
| `mp3_required` | Submit | File is not a valid MPEG Layer III (`.mp3`) stream (e.g., renamed WAV/M4A). |
| `invalid_mp3` | Submit / Worker | Corrupt, unreadable, or 0-frame MP3 file. |
| `audio_too_long` | Submit | Exceeds 5 min (guest) or 7 min (signed-in) limit. |
| `audio_quota_exceeded` | Submit | File duration exceeds caller's remaining 24h allowance. |
| `network_quota_exceeded` | Submit | Scoped IP 24h allowance exceeded (30 min for guests → prompt sign-in; 300 min for signed-in accounts → show reset time). |
| `upload_missing` | Submit / Worker | Blob never arrived in Azure (PUT failed or wasn't executed). |
| `upload_changed` | Worker | Blob ETag changed after inspection. |
| `canceled` | Cancel | Job was canceled before this file was processed. |
| `expired` | Queue / Worker | Timed out waiting in queue (30 min) or exceeded worker recovery attempts. |
| `reconstruction_failed` | Worker | Unexpected worker error; quota for this file was released. |

---

## 5. Critical Implementation Gotchas for `apps/app`

1. **Recover jobs by identity.**
   `GET /api/v1/reconstruction-jobs` lists the caller's active and unexpired jobs. Follow the opaque `nextCursor` using the `cursor` query parameter until it is null; an individual page may be empty because expired records are filtered out. Pages share a Firestore snapshot, and invalid or expired cursors return `400 invalid_cursor`; start a new listing to see later changes. Account jobs are available across devices. Guest jobs require the original guest token. The response contains job metadata, never Azure object names or download URLs. Fetch a fresh download URL through the existing per-file endpoint.
2. **Cold-start patience UX (`PRODUCT.md`).**
   When a job enters `"queued"`, the L4 GPU worker may take 20–60s to boot and load the ONNX model. Communicate stages clearly: *Uploading to storage → Inspecting audio → Queued (waking GPU worker, cancelable) → Reconstructing on GPU (file X of Y) → Ready to download (available for 24h)*.
3. **Client-side pre-validation saves bandwidth & frustration.**
   Before calling `POST /api/v1/uploads`:
   - Enforce `.mp3` extension, size ≤ 25 MB, and count ≤ 5 (guest) or ≤ 7 (signed-in).
   - Read approximate duration client-side via `Audio` / `URL.createObjectURL` to warn immediately if a file exceeds 5m/7m or `quota.effectiveRemainingMs`. (Treat server `durationMs` as authoritative.)
4. **Polling cadence & visibility.**
   Poll `GET /api/v1/reconstruction-jobs/{job_id}` every **3–4 seconds** while `queued` or `running` (rate limit is 60/min). Pause or slow polling when `document.hidden === true`, honor `Retry-After` on `429`/`503`, and re-fetch `GET /api/v1/audio-quota` immediately after submission and when the job reaches a terminal state.
5. **CORS, Clerk `azp`, & Custom Session Token Claims.**
   - API CORS allows `GET`, `POST` and headers `Authorization`, `Content-Type`, `Idempotency-Key`.
   - Clerk tokens must have an `azp` claim matching the API's `ALLOWED_ORIGINS`. Use the actual browser origin, including the dev server’s port (typically `http://localhost:5173`). The production API currently allows `https://app.audioreconstruction.dev`. Confirm the final frontend origin with the backend and Clerk before deploying. Origin values exclude subpaths such as `/app`.
   - Clerk Dashboard → **Sessions → Customize session token** must include `"email": "{{user.primary_email_address}}"` and `"email_verified": "{{user.email_verified}}"`. Handle `403 email_unverified` as a verification prompt — never as a `401` sign-out trigger.
6. **Vite app setup and deployment (`AGENTS.md` + `apps/app/AGENTS.md`).**
   - `src/main.tsx` mounts `ClerkProvider` inside React Router's `BrowserRouter`. The routes `/sign-in/*` and `/sign-up/*` accommodate Clerk's nested verification flows. Obtain the current session JWT with `getToken()` from `useAuth()` in `@clerk/react` and send it to the public API as a bearer token.
   - Put all reusable UI primitives and shared styles in `apps/ui/src/` (`@workspace/ui`) first; keep `apps/app/` focused on routes/page composition.
   - From `apps/`, use `vp install`, `vp run dev:app`, and `vp run --filter ./app build`. The app build outputs `apps/app/dist/`.
   - Set local public values in `apps/app/.env.local` and set production values in the hosting build environment. Vite exposes `VITE_*` values to the browser via `import.meta.env`. Keep secret keys in server-side configuration. [Vite environment variables](https://vite.dev/guide/env-and-mode.html)
     - `VITE_CLERK_PUBLISHABLE_KEY` is required by the current app (`pk_test_...` for dev/staging, `pk_live_...` for production).
     - `VITE_CLERK_SIGN_IN_URL`, `VITE_CLERK_SIGN_UP_URL`, `VITE_CLERK_SIGN_IN_FALLBACK_REDIRECT_URL`, and `VITE_CLERK_SIGN_UP_FALLBACK_REDIRECT_URL` are optional overrides. Their current defaults are `/sign-in`, `/sign-up`, `/`, and `/`, respectively.
     - `VITE_API_URL` overrides the public API base URL (for example, `http://localhost:8000` locally). The app defaults to `https://api.audioreconstruction.dev`.
   - The checked-in app currently routes from `/`. For a deployment mounted at `/app`, align Vite's asset `base`, React Router's `basename`, and Clerk's public auth and fallback URLs with that mount. Configure the host to serve the SPA entry for direct visits to app routes, including nested Clerk routes. Verify deep links against the deployed mount. [Vite public base path](https://vite.dev/guide/build#public-base-path) · [React Router `BrowserRouter`](https://reactrouter.com/api/declarative-routers/BrowserRouter)

---

## 6. Suggested Frontend Screens & Component Map

| UI Area | Driven By | Key Responsibilities |
| --- | --- | --- |
| **Top Bar / Identity Switcher** | Clerk SDK + `POST /api/v1/guest-sessions` | Shows Guest badge ("Continue as Guest") vs signed-in Clerk profile; Sign-in action explaining **10 audio minutes / 24hrs** as a guest and **100 audio minutes / 24hrs** when signed in. |
| **Quota Meter** | `GET /api/v1/audio-quota` | Visual bar showing `usedMs`, `reservedMs` (striped/in-flight), `effectiveRemainingMs` out of `limitMs`, countdown to `resetAt` when active, and a network-limit notice + `networkResetAt` when `limitedBy === "network"`. |
| **Batch Dropzone & Queue Preview** | Local validation → `POST /api/v1/uploads` → Azure `PUT` | Drag-and-drop MP3s (up to 5/7), client-side duration/size check against `effectiveRemainingMs`, per-file upload progress bar, "Reconstruct" button generating `Idempotency-Key`. |
| **Active Job Tracker** | `POST /api/v1/reconstruction-jobs` + `GET .../jobs/{id}` + `POST .../cancel` | Live status pill (`queued` / `running` / terminal), Cancel button (only when `queued`), screen-reader `aria-live="polite"` announcements, per-file status cards. |
| **Results & A/B Player** | `GET .../files/{file_id}/download` | Per-file FLAC download button (enabled progressively as each file completes), output file size, 24h expiry notice, optional local MP3 vs FLAC A/B audio toggle, inline rejection/failure reasons. |
| **Global Banners** | `403 email_unverified` / `503 admission_paused` / `queue_full` / `409 outstanding_job` | Clear non-technical status messages with email verification prompt (no sign-out loop), retry countdown, or jump-to-active-job action. |
