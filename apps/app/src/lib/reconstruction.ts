export const API_URL = (
  import.meta.env.VITE_API_URL || "https://api.audioreconstruction.dev"
).replace(/\/+$/, "");
export const JOBS = "/reconstruction-jobs";
export const GUEST_TOKEN = "audioreconstruction:guest-token";

export type Quota = {
  limitMs: number;
  usedMs: number;
  reservedMs: number;
  remainingMs: number;
  effectiveRemainingMs: number;
  limitedBy: "account" | "network" | null;
  resetAt: string | null;
  networkResetAt: string | null;
};

export type Track = {
  id: string;
  filename: string;
  durationMs?: number;
  status: "queued" | "completed" | "rejected" | "failed";
  size?: number;
  code?: string;
};

export type Job = {
  id: string;
  status: "queued" | "running" | "completed" | "failed" | "canceled" | "expired";
  expiresAt: string | null;
  queuedAt?: string | null;
  files: Track[];
};

export type Submission = { key: string; uploadIds: string[]; trackIds?: string[] };
export type Token = (refresh?: boolean) => Promise<string | null>;
type ErrorDetails = { code?: string; resetAt?: string; retryAfter?: number; files?: Track[] };

export class ServiceError extends Error {
  constructor(
    public status: number,
    public details: ErrorDetails,
    public retrySeconds: number,
  ) {
    super(details.code || "service_unavailable");
  }
}

export function readStorage<T>(key: string): T | null {
  try {
    return JSON.parse(localStorage.getItem(key) ?? "null") as T | null;
  } catch {
    return null;
  }
}

export function writeStorage(key: string, value: unknown) {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // The workspace can still operate when the browser blocks persistence.
  }
}

export async function api<T>(
  path: string,
  init: RequestInit = {},
  token?: string | null,
): Promise<T> {
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body) headers.set("Content-Type", "application/json");
  const deadline = AbortSignal.timeout(60_000);
  const signal = init.signal ? AbortSignal.any([init.signal, deadline]) : deadline;
  const response = await fetch(`${API_URL}/api/v1${path}`, { ...init, headers, signal });
  if (response.ok) return response.json() as Promise<T>;
  const payload = await response.json().catch(() => null);
  const details: ErrorDetails = payload?.error ?? {};
  const retry = Number(response.headers.get("Retry-After")) || details.retryAfter || 0;
  throw new ServiceError(response.status, details, retry);
}

let guestRequest: Promise<string> | undefined;
let guestToken: string | null = null;

export async function getGuestToken(): Promise<string> {
  const token = guestToken ?? readStorage<string>(GUEST_TOKEN);
  if (token) return token;
  async function create() {
    const saved = readStorage<string>(GUEST_TOKEN);
    if (saved) return saved;
    const result = await api<{ token: string }>("/guest-sessions", { method: "POST" });
    guestToken = result.token;
    writeStorage(GUEST_TOKEN, result.token);
    return result.token;
  }
  async function mint(): Promise<string> {
    return navigator.locks ? await navigator.locks.request(GUEST_TOKEN, create) : create();
  }
  guestRequest ??= mint().finally(() => {
    guestRequest = undefined;
  });
  return guestRequest;
}

export function clearGuestToken(previous: string | null) {
  if (guestToken === previous) guestToken = null;
  if (readStorage<string>(GUEST_TOKEN) === previous) writeStorage(GUEST_TOKEN, null);
}

export function isActive(job: Job | null) {
  return job?.status === "queued" || job?.status === "running";
}

export function uploadTrack(url: string, file: File, onProgress: (progress: number) => void) {
  return new Promise<void>((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("PUT", url);
    request.timeout = 5 * 60_000;
    request.setRequestHeader("Content-Type", "audio/mpeg");
    request.setRequestHeader("x-ms-blob-type", "BlockBlob");
    request.upload.onprogress = (event) => {
      if (event.lengthComputable)
        onProgress(Math.min(100, Math.round((event.loaded / event.total) * 100)));
    };
    const fail = () =>
      reject(
        new Error(`Upload failed for ${file.name}. Try again to request a fresh upload slot.`),
      );
    request.onload = () => (request.status === 201 ? resolve() : fail());
    request.onerror = fail;
    request.ontimeout = fail;
    request.onabort = fail;
    request.send(file);
  });
}

export async function audioDuration(file: File): Promise<number | null> {
  const url = URL.createObjectURL(file);
  const audio = new Audio();
  audio.preload = "metadata";
  try {
    return await new Promise((resolve) => {
      const timeout = window.setTimeout(() => resolve(null), 4000);
      audio.onloadedmetadata = () => {
        window.clearTimeout(timeout);
        resolve(Number.isFinite(audio.duration) ? Math.round(audio.duration * 1000) : null);
      };
      audio.onerror = () => {
        window.clearTimeout(timeout);
        resolve(null);
      };
      audio.src = url;
    });
  } finally {
    audio.onloadedmetadata = null;
    audio.onerror = null;
    audio.removeAttribute("src");
    audio.load();
    URL.revokeObjectURL(url);
  }
}

export function audioTime(ms: number) {
  const seconds = Math.floor(ms / 1000);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

export function fileSize(bytes: number) {
  return `${(bytes / (1024 * 1024)).toLocaleString(undefined, { maximumFractionDigits: 1 })} MB`;
}

export function localDate(value: string) {
  return new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function localTime(value: string) {
  return new Date(value).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

const explanations: Record<string, string> = {
  invalid_identity: "Your session expired. Sign in again or retry as a guest.",
  email_unverified: "Verify your email in your account to reconstruct tracks.",
  job_not_found: "This batch has expired or is no longer available in this session.",
  file_not_found: "This file is no longer available in the batch.",
  file_not_ready: "This track is not ready to download yet.",
  idempotency_conflict:
    "This submission no longer matches the uploaded files. Try submitting again.",
  invalid_request: "The service could not accept this request. Check the selected files.",
  too_many_files: "This batch exceeds your track limit. Remove a track and try again.",
  outstanding_job:
    "This identity already has a batch in progress. Return to the browser where you started it.",
  audio_quota_exceeded: "This exceeds your remaining audio allowance.",
  network_quota_exceeded: "This exceeds the remaining audio allowance for your network.",
  no_eligible_files: "None of these tracks could be queued.",
  rate_limited: "Too many requests. Try again shortly.",
  admission_paused: "Reconstruction is temporarily paused.",
  queue_full: "The reconstruction queue is full.",
  upload_not_found: "The upload slot is no longer available. Upload the tracks again.",
  upload_unavailable: "The upload expired or was already used. Upload the tracks again.",
  file_too_large: "This track exceeds 25 MB.",
  audio_too_long: "This track exceeds the per-track duration limit.",
  mp3_required: "Select a valid MP3.",
  invalid_mp3: "This MP3 could not be read.",
  upload_missing: "The upload did not reach storage.",
  upload_changed: "The upload changed before processing.",
  canceled: "Canceled before processing.",
  expired: "Processing expired.",
  reconstruction_failed: "Reconstruction failed for this track.",
};

export function explain(code?: string) {
  return (
    (code && explanations[code]) ||
    "The service could not complete this request. Try again shortly."
  );
}

export function errorMessage(error: unknown) {
  if (!(error instanceof ServiceError)) return "The connection was interrupted. Try again.";
  const text = explain(error.details.code);
  if (error.details.resetAt) return `${text} Resets ${localDate(error.details.resetAt)}.`;
  if (error.retrySeconds && error.details.code !== "admission_paused")
    return `${text} Retry in ${error.retrySeconds}s.`;
  return text;
}
