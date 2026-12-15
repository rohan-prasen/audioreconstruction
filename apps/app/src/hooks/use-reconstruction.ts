import { toast } from "sonner";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  api,
  audioDuration,
  clearGuestToken,
  errorMessage,
  explain,
  isActive,
  JOBS,
  readStorage,
  ServiceError,
  uploadTrack,
  writeStorage,
  type Job,
  type Quota,
  type Submission,
  type Token,
  type Track,
} from "@/lib/reconstruction";

export type SelectedTrack = {
  file: File;
  id: string;
  duration: number | null;
  progress?: number;
  warning?: string;
  rejection?: string;
};

export function useReconstruction(scope: string, token: Token) {
  const guest = scope === "guest";
  const jobKey = `audioreconstruction:${scope}:job`;
  const pendingKey = `audioreconstruction:${scope}:pending`;
  const [jobId, setJobId] = useState(() => readStorage<string>(jobKey));
  const [job, setJob] = useState<Job | null>(null);
  const [history, setHistory] = useState<Job[]>([]);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [historyError, setHistoryError] = useState("");
  const historyRequest = useRef<AbortController | null>(null);
  const historyRetryAt = useRef(0);
  const currentJob = useRef<Job | null>(null);
  currentJob.current = job;
  const [pending, setPending] = useState(() => readStorage<Submission>(pendingKey));
  const [quota, setQuota] = useState<Quota | null>(null);
  const [tracks, setTracks] = useState<SelectedTrack[]>([]);
  const [notices, setNotices] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [errorResetAt, setErrorResetAt] = useState<string>();
  const [rejections, setRejections] = useState<Track[]>([]);
  const [quotaRetryAt, setQuotaRetryAt] = useState(0);
  const quotaRetryDeadline = useRef(0);
  const quotaRequestId = useRef(0);
  const [quotaError, setQuotaError] = useState("");
  const [pollError, setPollError] = useState("");
  const [phase, setPhase] = useState<"selecting" | "uploading" | "inspecting" | null>(null);
  const [canceling, setCanceling] = useState(false);
  const [retryAt, setRetryAt] = useState(0);
  const [retryClock, setRetryClock] = useState(0);
  const [pollVersion, setPollVersion] = useState(0);
  const busy = useRef(false);
  const pollRetryAt = useRef(0);
  const canceledJob = useRef<string | null>(null);
  const countLimit = guest ? 5 : 7;
  const durationLimit = guest ? 5 : 7;

  const request = useCallback(
    async <T>(path: string, init?: RequestInit) => {
      const bearer = await token();
      if (!bearer) throw new ServiceError(401, { code: "invalid_identity" }, 0);
      try {
        return await api<T>(path, init, bearer);
      } catch (failure) {
        if (
          !(failure instanceof ServiceError) ||
          failure.details.code !== "invalid_identity" ||
          init?.signal?.aborted
        )
          throw failure;
        if (guest) {
          clearGuestToken(bearer);
          // Guest jobs and uploads belong to the original token. Refresh only for quota or new uploads.
          if (path !== "/audio-quota" && path !== "/uploads") throw failure;
        }
        const renewed = await token(true);
        if (!renewed) throw failure;
        return api<T>(path, init, renewed);
      }
    },
    [guest, token],
  );

  const forgetJob = useCallback(
    (id: string) => {
      if (readStorage(jobKey) === id) writeStorage(jobKey, null);
      setJobId((current) => (current === id ? null : current));
      setJob((current) => (current?.id === id ? null : current));
    },
    [jobKey],
  );

  const refreshHistory = useCallback(async () => {
    if (historyRequest.current || Date.now() < historyRetryAt.current) return;
    const controller = new AbortController();
    historyRequest.current = controller;
    try {
      const all: Job[] = [];
      let cursor: string | null = null;
      do {
        const page: { jobs: Job[]; nextCursor: string | null } = await request(
          cursor ? `${JOBS}?cursor=${encodeURIComponent(cursor)}` : JOBS,
          { signal: controller.signal },
        );
        all.push(...page.jobs);
        cursor = page.nextCursor;
      } while (cursor);
      all.sort((a, b) => (b.queuedAt ?? "").localeCompare(a.queuedAt ?? ""));
      if (controller.signal.aborted) return;
      setHistory(all);
      const active = all.find(isActive);
      if (active && (!isActive(currentJob.current) || currentJob.current?.id === active.id)) {
        writeStorage(jobKey, active.id);
        setJob((current) => (current && current.id !== active.id ? null : current));
        setJobId(active.id);
      }
      setHistoryError("");
    } catch (failure) {
      if (controller.signal.aborted) return;
      if (failure instanceof ServiceError && failure.retrySeconds) {
        historyRetryAt.current = Date.now() + failure.retrySeconds * 1000;
      }
      setHistoryError(errorMessage(failure));
    } finally {
      if (historyRequest.current === controller) historyRequest.current = null;
      if (!controller.signal.aborted) setHistoryLoading(false);
    }
  }, [jobKey, request]);

  useEffect(() => {
    void refreshHistory();
    const refreshVisible = () => {
      if (!document.hidden) void refreshHistory();
    };
    const timer = window.setInterval(refreshVisible, 30_000);
    window.addEventListener("focus", refreshVisible);
    document.addEventListener("visibilitychange", refreshVisible);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", refreshVisible);
      document.removeEventListener("visibilitychange", refreshVisible);
      historyRequest.current?.abort();
      historyRequest.current = null;
    };
  }, [refreshHistory]);

  useEffect(() => {
    const next = history.reduce((nearest, item) => {
      const expiry = item.expiresAt ? new Date(item.expiresAt).getTime() : Infinity;
      return Math.min(nearest, expiry);
    }, Infinity);
    if (!Number.isFinite(next)) return;
    const timer = window.setTimeout(
      () => void refreshHistory(),
      Math.max(0, next - Date.now() + 1000),
    );
    return () => window.clearTimeout(timer);
  }, [history, refreshHistory]);

  const refreshQuota = useCallback(
    async (signal?: AbortSignal) => {
      if (signal?.aborted || Date.now() < quotaRetryDeadline.current) return;
      const requestId = ++quotaRequestId.current;
      try {
        const result = await request<Quota>("/audio-quota", { signal });
        if (signal?.aborted || requestId !== quotaRequestId.current) return;
        setQuota(result);
        setQuotaError("");
      } catch (failure) {
        if (signal?.aborted || requestId !== quotaRequestId.current) return;
        if (failure instanceof ServiceError && failure.retrySeconds) {
          quotaRetryDeadline.current = Date.now() + failure.retrySeconds * 1000;
          setQuotaRetryAt(quotaRetryDeadline.current);
        }
        setQuotaError(errorMessage(failure));
      }
    },
    [request],
  );

  useEffect(() => {
    if (!quotaRetryAt) return;
    const timer = window.setTimeout(
      () => setQuotaRetryAt(0),
      Math.max(0, quotaRetryAt - Date.now()),
    );
    return () => window.clearTimeout(timer);
  }, [quotaRetryAt]);

  useEffect(() => {
    const controller = new AbortController();
    const refresh = () => void refreshQuota(controller.signal);
    refresh();
    window.addEventListener("focus", refresh);
    return () => {
      controller.abort();
      window.removeEventListener("focus", refresh);
    };
  }, [refreshQuota]);

  const resetAt = quota?.limitedBy === "network" ? quota.networkResetAt : quota?.resetAt;
  useEffect(() => {
    if (!resetAt) return;
    const delay = new Date(resetAt).getTime() - Date.now();
    if (delay <= 0) return;
    const timer = window.setTimeout(() => void refreshQuota(), delay + 1000);
    return () => window.clearTimeout(timer);
  }, [refreshQuota, resetAt]);

  useEffect(() => {
    if (!retryAt) return;
    const timer = window.setTimeout(
      () => setRetryClock(Date.now()),
      Math.max(0, retryAt - Date.now()),
    );
    return () => window.clearTimeout(timer);
  }, [retryAt]);

  useEffect(() => {
    if (!jobId) return;
    const controller = new AbortController();
    let timer: number | undefined;
    let nextAt = 0;
    let inFlight = false;
    let stopped = false;
    let quotaState = "";

    function schedule(delay: number) {
      nextAt = Date.now() + delay;
      timer = window.setTimeout(run, delay);
    }

    async function run() {
      if (controller.signal.aborted || inFlight || stopped) return;
      if (document.hidden) {
        schedule(3500);
        return;
      }
      inFlight = true;
      try {
        const result = await request<Job>(`${JOBS}/${jobId}`, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setPollError("");
        if (canceledJob.current === result.id && isActive(result)) return;
        setJob((current) => (current && current.id !== result.id ? current : result));
        setHistory((current) => current.map((item) => (item.id === result.id ? result : item)));
        const nextQuotaState = `${result.status}:${result.files.map((file) => file.status).join(",")}`;
        if (nextQuotaState !== quotaState) {
          quotaState = nextQuotaState;
          void refreshQuota(controller.signal);
        }
        if (isActive(result)) schedule(3500);
        else {
          stopped = true;
          if (result.expiresAt) {
            const expires = new Date(result.expiresAt).getTime() - Date.now();
            timer = window.setTimeout(
              () => {
                stopped = false;
                void run();
              },
              Math.max(0, expires + 1000),
            );
          }
        }
      } catch (failure) {
        if (controller.signal.aborted) return;
        setPollError(errorMessage(failure));
        const delay = failure instanceof ServiceError ? failure.retrySeconds * 1000 : 0;
        pollRetryAt.current = Date.now() + delay;
        if (
          failure instanceof ServiceError &&
          (failure.message === "job_not_found" || (guest && failure.message === "invalid_identity"))
        ) {
          if (jobId) forgetJob(jobId);
        } else if (
          failure instanceof ServiceError &&
          (failure.status === 401 ||
            failure.status === 403 ||
            failure.message === "admission_paused")
        ) {
          stopped = true;
        } else {
          schedule(Math.max(3500, delay));
        }
      } finally {
        inFlight = false;
      }
    }

    function visible() {
      if (!document.hidden && !stopped && Date.now() >= nextAt) {
        window.clearTimeout(timer);
        void run();
      }
    }

    void run();
    document.addEventListener("visibilitychange", visible);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", visible);
    };
  }, [forgetJob, guest, jobId, pollVersion, refreshQuota, request]);

  async function select(files: FileList | File[]) {
    if (busy.current || pending || isActive(job)) return;
    busy.current = true;
    setPhase("selecting");
    setError("");
    setErrorResetAt(undefined);
    setRejections([]);
    const messages: string[] = [];
    const valid: File[] = [];
    for (const file of Array.from(files)) {
      const characters = Array.from(file.name);
      if (
        file.name.length <= 4 ||
        !file.name.toLowerCase().endsWith(".mp3") ||
        characters.length > 255 ||
        characters.some((char) => char === "/" || char === "\\" || char.charCodeAt(0) < 32)
      ) {
        messages.push(`${file.name}: Select an MP3 with a valid filename.`);
      } else if (file.size === 0 || file.size > 25 * 1024 * 1024) {
        messages.push(`${file.name}: Select a nonempty MP3 up to 25 MB.`);
      } else if (tracks.length + valid.length >= countLimit) {
        messages.push(`You can add up to ${countLimit} tracks per batch.`);
        break;
      } else if (
        ![...tracks.map((track) => track.file), ...valid].some(
          (other) =>
            other.name === file.name &&
            other.size === file.size &&
            other.lastModified === file.lastModified,
        )
      ) {
        valid.push(file);
      }
    }

    try {
      const additions = await Promise.all(
        valid.map(async (file) => {
          const duration = await audioDuration(file);
          return {
            file,
            duration,
            id: crypto.randomUUID(),
            warning:
              duration !== null && duration > durationLimit * 60_000
                ? `This track appears longer than ${durationLimit} minutes. The server checks the exact duration.`
                : undefined,
          };
        }),
      );
      setTracks((current) => [...current, ...additions]);
      setNotices(messages);
    } finally {
      setPhase(null);
      busy.current = false;
    }
  }

  function backoff(failure: unknown) {
    if (failure instanceof ServiceError && failure.retrySeconds > 0) {
      const now = Date.now();
      setRetryClock(now);
      setRetryAt(now + failure.retrySeconds * 1000);
    }
  }

  async function submit() {
    if (busy.current || Date.now() < retryAt || isActive(job) || (!pending && !tracks.length))
      return;
    busy.current = true;
    setError("");
    setErrorResetAt(undefined);
    setRejections([]);
    setNotices([]);
    setTracks((current) => current.map((track) => ({ ...track, rejection: undefined })));
    try {
      if (navigator.locks) {
        await navigator.locks.request(pendingKey, { ifAvailable: true }, async (lock) => {
          if (lock) await submitBatch();
          else setError("A batch is being submitted in another tab.");
        });
      } else {
        await submitBatch();
      }
    } finally {
      setPhase(null);
      busy.current = false;
    }
  }

  async function submitBatch() {
    const storedJobId = readStorage<string>(jobKey);
    if (storedJobId && storedJobId !== jobId) {
      setJobId(storedJobId);
      setJob(null);
      return;
    }
    let submission = readStorage<Submission>(pendingKey) ?? pending;
    try {
      if (!submission) {
        setPhase("uploading");
        setTracks((current) => current.map((track) => ({ ...track, progress: 0 })));
        const files = tracks;
        if (!files.length) return;
        const { uploads } = await request<{ uploads: { id: string; uploadUrl: string }[] }>(
          "/uploads",
          {
            method: "POST",
            body: JSON.stringify({ filenames: files.map(({ file }) => file.name) }),
          },
        );
        const outcomes = await Promise.allSettled(
          uploads.map((slot, index) => {
            const track = files[index];
            return uploadTrack(slot.uploadUrl, track.file, (progress) => {
              setTracks((current) =>
                current.map((item) => (item.id === track.id ? { ...item, progress } : item)),
              );
            });
          }),
        );
        const failed = outcomes.flatMap((result) =>
          result.status === "rejected" ? [String(result.reason.message)] : [],
        );
        if (failed.length) {
          toast.error("one or more uploads failed");
          setNotices(failed);
          return;
        }
        submission = {
          key: crypto.randomUUID(),
          uploadIds: uploads.map(({ id }) => id),
          trackIds: files.map(({ id }) => id),
        };
        writeStorage(pendingKey, submission);
        setPending(submission);
      }
      setPhase("inspecting");
      const result = await request<Job>(JOBS, {
        method: "POST",
        headers: { "Idempotency-Key": submission.key },
        body: JSON.stringify({ uploadIds: submission.uploadIds }),
      });
      writeStorage(jobKey, result.id);
      setJobId(result.id);
      setJob(result);
      setHistory((current) => [result, ...current.filter((item) => item.id !== result.id)]);
      writeStorage(pendingKey, null);
      setPending(null);
      setTracks([]);
      setRetryAt(0);
      toast.success("batch submitted");
      void refreshQuota();
    } catch (failure) {
      backoff(failure);
      setError(errorMessage(failure));
      if (failure instanceof ServiceError) {
        setErrorResetAt(failure.details.resetAt);
        if (failure.details.files?.length) {
          const rejected = failure.details.files;
          const failedTrack = new Map(
            rejected.map((file) => {
              const index = submission?.uploadIds.indexOf(file.id) ?? -1;
              return [file, submission?.trackIds?.[index]];
            }),
          );
          const localIds = new Set(tracks.map((track) => track.id));
          setRejections(rejected.filter((file) => !localIds.has(failedTrack.get(file) ?? "")));
          setTracks((current) =>
            current.map((track) => {
              const file = rejected.find((item) => failedTrack.get(item) === track.id);
              return file ? { ...track, rejection: explain(file.code) } : track;
            }),
          );
        }
        if (failure.status === 429 && failure.message !== "rate_limited") void refreshQuota();
        if (failure.message === "outstanding_job") {
          void refreshHistory();
          const current = readStorage<string>(jobKey);
          if (current && current !== jobId) {
            setError("");
            setJob(null);
            setJobId(current);
          }
        }
        if (
          (failure.status >= 404 && failure.status < 500 && failure.message !== "rate_limited") ||
          (guest && failure.message === "invalid_identity")
        ) {
          if (readStorage<Submission>(pendingKey)?.key === submission?.key)
            writeStorage(pendingKey, null);
          setPending(null);
        }
      }
    }
  }

  async function cancel() {
    if (job?.status !== "queued" || busy.current || Date.now() < retryAt) return;
    busy.current = true;
    setCanceling(true);
    setError("");
    try {
      const result = await request<Job>(`${JOBS}/${job.id}/cancel`, { method: "POST" });
      canceledJob.current = result.id;
      setJob(result);
      setHistory((current) => current.map((item) => (item.id === result.id ? result : item)));
      toast.success("batch canceled");
      void refreshQuota();
    } catch (failure) {
      if (failure instanceof ServiceError && failure.message === "job_not_found") forgetJob(job.id);
      if (!(failure instanceof ServiceError && failure.message === "job_already_started")) {
        setError(errorMessage(failure));
        backoff(failure);
      }
    } finally {
      setPollVersion((version) => version + 1);
      setCanceling(false);
      busy.current = false;
    }
  }

  async function download(jobId: string, id: string, filename: string) {
    if (Date.now() < retryAt) return;
    let savingToFile = false;
    try {
      const picker = (
        window as Window & {
          showSaveFilePicker?: (options: {
            suggestedName: string;
            types: { description: string; accept: Record<string, string[]> }[];
          }) => Promise<FileSystemFileHandle>;
        }
      ).showSaveFilePicker;
      const handle = picker
        ? await picker.call(window, {
            suggestedName: `${filename.replace(/\.mp3$/i, "")}_reconstructed.flac`,
            types: [{ description: "FLAC audio", accept: { "audio/flac": [".flac"] } }],
          })
        : null;
      savingToFile = Boolean(handle);
      const result = await request<{ downloadUrl: string; filename: string }>(
        `${JOBS}/${jobId}/files/${id}/download`,
      );
      if (handle) {
        const response = await fetch(result.downloadUrl);
        if (!response.ok || !response.body) throw new Error("Could not download the FLAC file");
        const writable = await handle.createWritable();
        await response.body.pipeTo(writable);
        toast.success("FLAC saved", { id: `download-${id}` });
        return;
      }
      const link = document.createElement("a");
      link.href = result.downloadUrl;
      link.download = result.filename;
      link.click();
      toast.success("download started", { id: `download-${id}` });
    } catch (failure) {
      if (failure instanceof DOMException && failure.name === "AbortError") return;
      if (failure instanceof ServiceError) {
        if (failure.message === "job_not_found") {
          forgetJob(jobId);
          void refreshHistory();
        }
        if (failure.message === "file_not_found" || failure.message === "file_not_ready") {
          setPollVersion((version) => version + 1);
        }
      }
      toast.error(
        savingToFile && !(failure instanceof ServiceError)
          ? "Could not save the FLAC. Check your connection and try again."
          : errorMessage(failure),
        { id: `download-${id}` },
      );
      backoff(failure);
    }
  }

  return {
    job,
    history,
    historyLoading,
    historyError,
    refreshHistory,
    quota,
    tracks,
    notices,
    error,
    errorResetAt,
    rejections,
    quotaError,
    quotaRetryAt,
    pollError,
    phase,
    pending,
    canceling,
    jobLoading: Boolean(jobId && job?.id !== jobId),
    retrying: retryAt > retryClock,
    countLimit,
    durationLimit,
    refreshQuota,
    select,
    submit,
    cancel,
    download,
    retryPoll: () => {
      if (Date.now() >= pollRetryAt.current) setPollVersion((version) => version + 1);
    },
    remove: (id: string) => setTracks((current) => current.filter((track) => track.id !== id)),
  };
}
