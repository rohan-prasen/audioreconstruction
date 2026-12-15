import { CircleAlert, Download, X } from "lucide-react";
import { Alert, AlertDescription } from "@workspace/ui/components/alert";
import {
  WorkspaceCountdown,
  WorkspaceDropzone,
  WorkspaceTrack,
} from "@workspace/ui/components/audio-workspace";
import { Button } from "@workspace/ui/components/button";
import {
  MotionAlert,
  MotionPresenceList,
  MotionReveal,
  MotionSwap,
} from "@workspace/ui/components/workspace-motion";
import { AuthEntry } from "@/components/auth-entry";
import { useReconstruction } from "@/hooks/use-reconstruction";
import {
  audioTime,
  explain,
  fileSize,
  isActive,
  localDate,
  localTime,
  type Token,
} from "@/lib/reconstruction";

const statusLabel = {
  queued: "Batch queued",
  running: "Reconstructing tracks",
  completed: "Batch complete",
  failed: "Batch failed",
  canceled: "Batch canceled",
  expired: "Batch expired",
};

function Workspace({
  scope,
  token,
  guestResultsOnly,
}: {
  scope: string;
  token: Token;
  guestResultsOnly: boolean;
}) {
  const state = useReconstruction(scope, token);
  const { job, quota, tracks, phase, pending } = state;
  const active = isActive(job);
  const busy = phase !== null || state.canceling;
  const selectedMs = tracks.reduce((sum, track) => sum + (track.duration ?? 0), 0);
  const uploadStage =
    phase === "uploading" ? "Uploading tracks" : phase === "inspecting" ? "Inspecting audio" : null;
  const showUploader =
    !active &&
    !state.jobLoading &&
    !state.historyLoading &&
    !state.historyError &&
    !guestResultsOnly;
  const completed = job?.files.filter((track) => track.status === "completed").length ?? 0;
  const batches = [
    ...(job ? [job] : []),
    ...state.history.filter((item) => item.id !== job?.id),
  ].filter((item) => !item.expiresAt || new Date(item.expiresAt).getTime() > Date.now());
  const reset = quota?.limitedBy === "network" ? quota.networkResetAt : quota?.resetAt;

  return (
    <div className="audio-workspace-content space-y-7">
      <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-3 border-b pb-5">
        <div>
          <MotionReveal delay={0} y={8}>
            <h1 className="text-3xl leading-tight font-bold tracking-[-0.035em] sm:text-[2.25rem]">
              {guestResultsOnly ? "Guest results" : "Reconstruct audio"}
            </h1>
          </MotionReveal>
          <MotionReveal delay={0.04} y={6}>
            <p className="mt-2 text-sm text-muted-foreground">
              Turn your MP3s into reconstructed FLACs
            </p>
          </MotionReveal>
        </div>
        {!guestResultsOnly && (
          <MotionReveal
            delay={0.04}
            y={6}
            className="font-mono text-xs text-muted-foreground tabular-nums sm:text-right"
          >
            <span className="font-mono font-medium text-foreground tabular-nums">
              {quota ? audioTime(quota.effectiveRemainingMs) : "—"}
            </span>{" "}
            audio time left
            <span className="ml-2 rounded-sm border px-1.5 py-0.5">
              {scope === "guest" ? "Guest" : "Signed in"}
            </span>
            {quota && (
              <p className="mt-1.5 font-mono tabular-nums">
                {quota.limitMs / 60_000} audio minutes / 24hrs
              </p>
            )}
            {quota && (quota.usedMs > 0 || quota.reservedMs > 0) && (
              <p className="mt-1.5 font-mono tabular-nums">
                {audioTime(quota.usedMs)} used · {audioTime(quota.reservedMs)} reserved
              </p>
            )}
          </MotionReveal>
        )}
      </div>

      {quota?.limitedBy === "network" && !guestResultsOnly && (
        <p className="font-mono text-sm leading-relaxed text-muted-foreground tabular-nums">
          Your network allowance is lower than your personal balance.
          {scope === "guest" ? " Sign in to use the separate signed-in allowance." : ""}
          {reset && (
            <>
              {" "}
              Resets in <WorkspaceCountdown key={reset} deadline={reset} /> (at {localTime(reset)}).
            </>
          )}
        </p>
      )}
      {quota &&
        quota.effectiveRemainingMs === 0 &&
        quota.limitedBy !== "network" &&
        !guestResultsOnly && (
          <p className="font-mono text-sm text-muted-foreground tabular-nums">
            No audio time is available right now.
            {reset && (
              <>
                {" "}
                Resets in <WorkspaceCountdown key={reset} deadline={reset} /> (at {localTime(reset)}
                ).
              </>
            )}
          </p>
        )}
      {quota?.resetAt && quota.effectiveRemainingMs > 0 && !guestResultsOnly && (
        <p className="font-mono text-xs text-muted-foreground tabular-nums">
          Personal allowance resets in{" "}
          <WorkspaceCountdown key={quota.resetAt} deadline={quota.resetAt} /> (at{" "}
          {localTime(quota.resetAt)}).
        </p>
      )}
      <MotionAlert show={Boolean(state.quotaError && !guestResultsOnly)} alertKey="quota-error">
        <Alert>
          <CircleAlert />
          <AlertDescription className="font-mono tabular-nums">
            {state.quotaError}{" "}
            <Button
              className="rounded-md transition-colors"
              size="xs"
              variant="ghost"
              disabled={Boolean(state.quotaRetryAt)}
              onClick={() => void state.refreshQuota()}
            >
              {state.quotaRetryAt ? "Retry available shortly" : "Check allowance"}
            </Button>
          </AlertDescription>
        </Alert>
      </MotionAlert>
      <MotionAlert show={Boolean(state.error)} alertKey="workspace-error">
        <Alert>
          <CircleAlert />
          <AlertDescription className={state.errorResetAt ? "font-mono tabular-nums" : undefined}>
            {state.error}
            {state.errorResetAt && (
              <>
                {" "}
                Time until reset{" "}
                <WorkspaceCountdown
                  key={state.errorResetAt}
                  deadline={state.errorResetAt}
                /> (at{" "}
                {localTime(state.errorResetAt)}).
              </>
            )}
          </AlertDescription>
        </Alert>
      </MotionAlert>
      <MotionAlert show={state.notices.length > 0} alertKey="workspace-notices">
        <Alert>
          <CircleAlert />
          <AlertDescription>
            <ul className="space-y-1">
              {state.notices.map((notice, index) => (
                <li key={index}>{notice}</li>
              ))}
            </ul>
          </AlertDescription>
        </Alert>
      </MotionAlert>
      <MotionAlert show={Boolean(state.pollError)} alertKey="poll-error">
        <Alert>
          <CircleAlert />
          <AlertDescription>
            {state.pollError}{" "}
            {(state.jobLoading || active) && (
              <Button
                className="rounded-md transition-colors"
                size="xs"
                variant="ghost"
                onClick={state.retryPoll}
              >
                Try again
              </Button>
            )}
          </AlertDescription>
        </Alert>
      </MotionAlert>

      {state.historyError && (
        <Alert>
          <CircleAlert />
          <AlertDescription>
            {state.historyError}{" "}
            <Button size="xs" variant="ghost" onClick={() => void state.refreshHistory()}>
              Try again
            </Button>
          </AlertDescription>
        </Alert>
      )}
      <p className="sr-only" role="status">
        {uploadStage ||
          (job
            ? `${statusLabel[job.status]}. ${completed} of ${job.files.length} tracks ready.`
            : "")}
      </p>

      {(state.jobLoading || state.historyLoading) && !state.pollError && !state.historyError && (
        <MotionReveal y={4}>
          <p role="status" className="text-sm text-muted-foreground">
            Looking up your batch…
          </p>
        </MotionReveal>
      )}

      {(showUploader || (guestResultsOnly && pending && !active && !state.jobLoading)) && (
        <MotionReveal delay={0.06} y={8}>
          <section aria-label="Upload MP3s" className="space-y-4">
            {showUploader && !pending && !uploadStage && (
              <WorkspaceDropzone
                disabled={busy}
                hint={`Up to ${state.countLimit} tracks · ${state.durationLimit} min and 25 MB per track`}
                onFiles={(files) => void state.select(files)}
              />
            )}
            {phase === "selecting" && (
              <MotionReveal y={4}>
                <p role="status" className="text-sm text-muted-foreground">
                  Checking tracks…
                </p>
              </MotionReveal>
            )}
            {tracks.length > 0 && (
              <MotionPresenceList
                label="Selected tracks"
                className="divide-y rounded-xl border bg-card"
              >
                {tracks.map((track) => (
                  <WorkspaceTrack
                    key={track.id}
                    name={track.file.name}
                    detail={[
                      track.duration === null ? null : audioTime(track.duration),
                      fileSize(track.file.size),
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                    state={
                      track.rejection ??
                      track.warning ??
                      (quota &&
                      track.duration !== null &&
                      track.duration > quota.effectiveRemainingMs ? (
                        <span className="font-mono">
                          This track may exceed your remaining allowance.
                        </span>
                      ) : undefined)
                    }
                    progress={phase === "uploading" ? track.progress : undefined}
                    action={
                      !busy &&
                      !pending && (
                        <Button
                          variant="ghost"
                          size="icon-sm"
                          className="rounded-md transition-colors"
                          aria-label={`Remove ${track.file.name}`}
                          onClick={() => state.remove(track.id)}
                        >
                          <X aria-hidden="true" />
                        </Button>
                      )
                    }
                  />
                ))}
              </MotionPresenceList>
            )}
            {quota && selectedMs > quota.effectiveRemainingMs && !pending && (
              <p className="font-mono text-sm text-muted-foreground tabular-nums">
                Some tracks may exceed your remaining allowance. The server checks which tracks can
                fit.
              </p>
            )}
            {(tracks.length > 0 || pending || uploadStage) && (
              <div className="flex flex-wrap items-center justify-between gap-3">
                <MotionSwap stageKey={uploadStage ?? (pending ? "pending" : "ready")} y={4}>
                  <p className="text-sm text-muted-foreground">
                    {uploadStage ||
                      (pending
                        ? "Resume checking the uploaded batch"
                        : `${tracks.length} ready to submit`)}
                  </p>
                </MotionSwap>
                <Button
                  className="rounded-md transition-colors"
                  disabled={
                    busy ||
                    state.retrying ||
                    (!pending && (!tracks.length || !quota?.effectiveRemainingMs))
                  }
                  onClick={() => void state.submit()}
                >
                  {pending ? "Retry submission" : "Reconstruct"}
                </Button>
              </div>
            )}
          </section>
        </MotionReveal>
      )}

      {state.rejections.length > 0 && (
        <MotionPresenceList label="Rejected tracks" className="divide-y rounded-xl border bg-card">
          {state.rejections.map((track) => (
            <WorkspaceTrack key={track.id} name={track.filename} state={explain(track.code)} />
          ))}
        </MotionPresenceList>
      )}

      {batches.map((job) => {
        const active = isActive(job);
        const completed = job.files.filter((track) => track.status === "completed").length;
        const filesAvailable = !job.expiresAt || new Date(job.expiresAt).getTime() > Date.now();
        return (
          <MotionReveal key={job.id} delay={0.04} y={8}>
            <section aria-label={statusLabel[job.status]} className="space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <MotionSwap stageKey={job.status} y={4}>
                  <h2 className="text-base font-semibold">{statusLabel[job.status]}</h2>
                  <p
                    className={`mt-1 text-sm text-muted-foreground ${!active && job.expiresAt ? "font-mono tabular-nums" : ""}`}
                  >
                    {job.status === "queued" &&
                      "The worker may take up to a minute to start. You can return to this browser to check on it."}
                    {job.status === "running" &&
                      `${completed} of ${job.files.length} tracks ready to download.`}
                    {!active &&
                      job.expiresAt &&
                      (filesAvailable
                        ? `Available until ${localDate(job.expiresAt)}.`
                        : "These results have expired.")}
                  </p>
                </MotionSwap>
                {job.status === "queued" && (
                  <Button
                    className="rounded-md transition-colors"
                    variant="outline"
                    disabled={busy || state.retrying}
                    onClick={() => void state.cancel()}
                  >
                    {state.canceling ? "Canceling…" : "Cancel batch"}
                  </Button>
                )}
              </div>
              <MotionPresenceList
                label="Batch tracks"
                className="divide-y rounded-xl border bg-card"
              >
                {job.files.map((track) => (
                  <WorkspaceTrack
                    key={track.id}
                    name={track.filename}
                    detail={[
                      track.durationMs === undefined ? null : audioTime(track.durationMs),
                      track.size === undefined ? null : fileSize(track.size),
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                    state={
                      track.code
                        ? explain(track.code)
                        : track.status === "completed"
                          ? "FLAC ready"
                          : "Waiting"
                    }
                    ready={track.status === "completed"}
                    action={
                      track.status === "completed" &&
                      filesAvailable && (
                        <Button
                          className="rounded-md transition-colors"
                          size="sm"
                          variant="outline"
                          disabled={state.retrying}
                          aria-label={`Download FLAC for ${track.filename}`}
                          onClick={() => void state.download(job.id, track.id, track.filename)}
                        >
                          <Download aria-hidden="true" /> <span>FLAC</span>
                        </Button>
                      )
                    }
                  />
                ))}
              </MotionPresenceList>
            </section>
          </MotionReveal>
        );
      })}
      {!state.historyLoading && !state.historyError && batches.length === 0 && (
        <p className="text-sm text-muted-foreground">
          No batches available. Results remain available for 24 hours after a batch finishes.
        </p>
      )}
    </div>
  );
}

export default function HomePage() {
  return (
    <AuthEntry>
      {(scope, token, guestResultsOnly) => (
        <Workspace key={scope} scope={scope} token={token} guestResultsOnly={guestResultsOnly} />
      )}
    </AuthEntry>
  );
}
