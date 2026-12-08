import { useCallback, useEffect, useState } from "react";
import { SignInButton, UserButton, useAuth } from "@clerk/react";
import { Button } from "@workspace/ui/components/button";
import { Card, CardContent, CardHeader, CardTitle } from "@workspace/ui/components/card";
import { Input } from "@workspace/ui/components/input";

const base = import.meta.env.VITE_CLOUD_RUN_API_URL.replace(/\/$/, "");
const route = "/api/v1/reconstruction-jobs";
const minutes = (ms) => (ms / 60000).toLocaleString(undefined, { maximumFractionDigits: 2 });
let guestRequest;

async function api(path, { token, method, body, key } = {}) {
  const response = await fetch(base + path, {
    method,
    headers: {
      ...(token && { Authorization: `Bearer ${token}` }),
      ...(body && { "Content-Type": "application/json" }),
      ...(key && { "Idempotency-Key": key }),
    },
    body: body && JSON.stringify(body),
  });
  const payload = await response.json();
  if (!response.ok) {
    const error = new Error(payload.error?.code?.replaceAll("_", " ") || "Request failed");
    error.status = response.status;
    error.files = payload.error?.files;
    throw error;
  }
  return payload;
}

async function getGuest() {
  const key = `reconstruction-guest:${base}`;
  const existing = localStorage.getItem(key);
  if (existing) return existing;
  guestRequest ??= api("/api/v1/guest-sessions", { method: "POST" })
    .then(({ token }) => {
      localStorage.setItem(key, token);
      return token;
    })
    .finally(() => {
      guestRequest = undefined;
    });
  return guestRequest;
}

export default function CloudReconstruction() {
  const { isLoaded, isSignedIn, userId, getToken } = useAuth();
  if (!isLoaded) return <main aria-busy="true">Loading reconstruction…</main>;
  return (
    <Reconstruction
      key={userId || "guest"}
      userId={userId}
      isSignedIn={isSignedIn}
      getToken={getToken}
    />
  );
}

function Reconstruction({ userId, isSignedIn, getToken }) {
  const storageKey = `reconstruction-job:${base}:${userId || "guest"}`;
  const maxFiles = isSignedIn ? 7 : 5;
  const [history, setHistory] = useState(() => {
    const entries = JSON.parse(localStorage.getItem(storageKey + ":history") || "[]");
    return entries.filter((entry) => Date.now() - entry.acceptedAt < 26 * 3600 * 1000);
  });
  const [files, setFiles] = useState([]);
  const [job, setJob] = useState(null);
  const [quota, setQuota] = useState(null);
  const [notice, setNotice] = useState("");
  const [rejected, setRejected] = useState([]);
  const [busy, setBusy] = useState(false);
  const tokenForRequest = useCallback(async () => {
    const token = await (isSignedIn ? getToken() : getGuest());
    if (!token) throw new Error("Sign in again to continue.");
    return token;
  }, [getToken, isSignedIn]);

  const refresh = useCallback(
    async (id) => {
      const token = await tokenForRequest();
      const [balance, current] = await Promise.all([
        api("/api/v1/audio-quota", { token }),
        id ? api(`${route}/${id}`, { token }) : null,
      ]);
      setQuota(balance);
      if (current) setJob(current);
    },
    [tokenForRequest],
  );

  useEffect(() => {
    const jobId = localStorage.getItem(storageKey);
    refresh(jobId).catch((error) => {
      if (error.status === 404 && jobId) {
        localStorage.removeItem(storageKey);
        refresh(null).catch((retry) => setNotice(retry.message));
      } else setNotice(error.message);
    });
  }, [refresh, storageKey]);

  const active = job?.status === "queued" || job?.status === "running";
  useEffect(() => {
    if (!active) return;
    let stopped = false;
    let timer;
    const poll = async () => {
      try {
        await refresh(job.id);
      } catch (error) {
        if (!stopped) setNotice(error.message);
      } finally {
        if (!stopped) timer = setTimeout(poll, 5000);
      }
    };
    timer = setTimeout(poll, 5000);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [active, job?.id, refresh]);

  async function submit(event) {
    event.preventDefault();
    const pendingKey = storageKey + ":pending";
    setBusy(true);
    setNotice("");
    setRejected([]);
    try {
      const token = await tokenForRequest();
      let pending = JSON.parse(localStorage.getItem(pendingKey) || "null");
      if (!pending) {
        const { uploads } = await api("/api/v1/uploads", {
          token,
          method: "POST",
          body: { filenames: files.map((file) => file.name) },
        });
        for (const [index, file] of files.entries()) {
          const response = await fetch(uploads[index].uploadUrl, {
            method: "PUT",
            headers: { "x-ms-blob-type": "BlockBlob", "Content-Type": "audio/mpeg" },
            body: file,
          });
          if (!response.ok) throw new Error(`Upload failed for ${file.name}.`);
        }
        pending = { ids: uploads.map(({ id }) => id), key: crypto.randomUUID() };
        localStorage.setItem(pendingKey, JSON.stringify(pending));
      }
      const accepted = await api(route, {
        token: await tokenForRequest(),
        method: "POST",
        body: { uploadIds: pending.ids },
        key: pending.key,
      });
      const records = [
        { id: accepted.id, acceptedAt: Date.now(), name: accepted.files[0]?.filename },
        ...history.filter(({ id }) => id !== accepted.id),
      ];
      localStorage.setItem(storageKey + ":history", JSON.stringify(records));
      setHistory(records);
      localStorage.setItem(storageKey, accepted.id);
      localStorage.removeItem(pendingKey);
      setJob(accepted);
      setFiles([]);
      event.target.reset();
      await refresh(accepted.id);
    } catch (error) {
      if ([404, 409, 422].includes(error.status)) localStorage.removeItem(pendingKey);
      setRejected(error.files || []);
      setNotice(error.message);
    } finally {
      setBusy(false);
    }
  }

  async function fileAction(path, method, useResult) {
    setNotice("");
    try {
      const result = await api(path, { method, token: await tokenForRequest() });
      await useResult(result);
    } catch (error) {
      setNotice(error.message);
    }
  }

  return (
    <main className="mx-auto max-w-2xl px-4 py-10">
      <Card>
        <CardHeader>
          <CardTitle>Audio Reconstruction</CardTitle>
          <div>
            {isSignedIn ? (
              <UserButton />
            ) : (
              <SignInButton mode="modal">
                <Button>Sign in</Button>
              </SignInButton>
            )}
          </div>
        </CardHeader>
        <CardContent className="space-y-5">
          {quota && (
            <p aria-live="polite">
              {minutes(quota.remainingMs)} of {minutes(quota.limitMs)} audio minutes left.
              {quota.reservedMs > 0 && ` ${minutes(quota.reservedMs)} reserved.`}
              {quota.resetAt && ` Resets ${new Date(quota.resetAt).toLocaleString()}.`}
            </p>
          )}
          <form onSubmit={submit} className="space-y-3">
            <label htmlFor="cloud-mp3s">
              Choose up to {maxFiles} MP3 files, {maxFiles} minutes per file
            </label>
            <Input
              id="cloud-mp3s"
              type="file"
              accept=".mp3,audio/mpeg"
              multiple
              disabled={active || busy}
              onChange={(event) => {
                const chosen = Array.from(event.target.files || []);
                if (
                  chosen.length > maxFiles ||
                  chosen.some((file) => !/\.mp3$/i.test(file.name) || file.size > 25 * 1024 * 1024)
                ) {
                  setNotice(`Choose up to ${maxFiles} MP3s, each no larger than 25 MiB.`);
                  event.target.value = "";
                  setFiles([]);
                } else {
                  localStorage.removeItem(storageKey + ":pending");
                  setNotice("");
                  setFiles(chosen);
                }
              }}
            />
            <Button
              disabled={
                busy || active || (!files.length && !localStorage.getItem(storageKey + ":pending"))
              }
            >
              {busy ? "Submitting…" : "Reconstruct"}
            </Button>
          </form>
          {notice && <p role="alert">{notice}</p>}
          {rejected.length > 0 && (
            <ul>
              {rejected.map((file) => (
                <li key={file.id}>
                  {file.filename} · {file.code?.replaceAll("_", " ")}
                </li>
              ))}
            </ul>
          )}
          {history.length > 1 && (
            <div>
              <label htmlFor="recent-cloud-jobs">Recent jobs</label>{" "}
              <select
                id="recent-cloud-jobs"
                disabled={active || busy}
                value={job?.id || ""}
                onChange={(event) => {
                  const id = event.target.value;
                  if (!id) return;
                  setNotice("");
                  refresh(id).catch((error) => {
                    if (error.status === 404) {
                      const remaining = history.filter((item) => item.id !== id);
                      setHistory(remaining);
                      localStorage.setItem(storageKey + ":history", JSON.stringify(remaining));
                    }
                    setNotice(error.message);
                  });
                }}
              >
                <option value="">Select a job</option>
                {history.map(({ id, name, acceptedAt }) => (
                  <option key={id} value={id}>
                    {name} · {new Date(acceptedAt).toLocaleString()}
                  </option>
                ))}
              </select>
            </div>
          )}
          {job && (
            <section className="space-y-2" aria-label="Reconstruction status">
              <p role="status">Job status · {job.status}</p>
              {job.status === "queued" && (
                <Button
                  type="button"
                  variant="outline"
                  onClick={() =>
                    fileAction(`${route}/${job.id}/cancel`, "POST", () => refresh(job.id))
                  }
                >
                  Cancel queued work
                </Button>
              )}
              <ul className="space-y-2">
                {job.files.map((file) => (
                  <li key={file.id}>
                    {file.filename} · {(file.code || file.status).replaceAll("_", " ")}
                    {file.status === "completed" && (
                      <Button
                        type="button"
                        variant="link"
                        onClick={() =>
                          fileAction(
                            `${route}/${job.id}/files/${file.id}/download`,
                            "GET",
                            ({ downloadUrl }) => {
                              window.location.assign(downloadUrl);
                            },
                          )
                        }
                      >
                        Download FLAC
                      </Button>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          )}
        </CardContent>
      </Card>
    </main>
  );
}
