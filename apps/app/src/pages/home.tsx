import { CircleAlert, Download, X } from "lucide-react";
import { Alert, AlertDescription } from "@workspace/ui/components/alert";
import {
  WorkspaceCountdown,
  WorkspaceDropzone,
  WorkspaceTrack,
} from "@workspace/ui/components/audio-workspace";
import { Button } from "@workspace/ui/components/button";
import { Toaster } from "@workspace/ui/components/sonner";
import { useTheme } from "next-themes";
import { AuthEntry } from "@/components/auth-entry";
import { useReconstruction } from "@/hooks/use-reconstruction";
import {
  audioTime,
  explain,
  fileSize,
  isActive,
  localDate,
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
  const showUploader = !active && !state.jobLoading && !guestResultsOnly;
  const completed = job?.files.filter((track) => track.status === "completed").length ?? 0;
  const filesAvailable = !job?.expiresAt || new Date(job.expiresAt).getTime() > Date.now();
  const reset = quota?.limitedBy === "network" ? quota.networkResetAt : quota?.resetAt;

  return (
    <div className="audio-workspace-content space-y-7">
      <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-3 border-b pb-5">
        <div>
          <h1 className="audio-workspace-enter text-3xl leading-tight font-bold tracking-[-0.035em] sm:text-[2.25rem]">
            {guestResultsOnly ? "Guest results" : "Reconstruct audio"}
          </h1>
          <p className="audio-workspace-enter audio-workspace-intro mt-2 text-sm text-muted-foreground">
            Turn your MP3s into reconstructed FLACs.
          </p>
        </div>
        {!guestResultsOnly && (
          <div className="text-xs text-muted-foreground">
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
          </div>
        )}
      </div>

      {quota?.limitedBy === "network" && !guestResultsOnly && (
        <p className="text-sm leading-relaxed text-muted-foreground">
          Your network allowance is lower than your personal balance.
          {scope === "guest" ? " Sign in to use the separate signed-in allowance." : ""}
          {reset && (
            <>
              {" "}
              Resets in <WorkspaceCountdown key={reset} deadline={reset} />.
            </>
          )}
        </p>
      )}
      {quota &&
        quota.effectiveRemainingMs === 0 &&
        quota.limitedBy !== "network" &&
        !guestResultsOnly && (
          <p className="text-sm text-muted-foreground">
            No audio time is available right now.
            {reset && (
              <>
                {" "}
                Resets in <WorkspaceCountdown key={reset} deadline={reset} />.
              </>
            )}
          </p>
        )}
      {quota?.resetAt && quota.effectiveRemainingMs > 0 && !guestResultsOnly && (
        <p className="text-xs text-muted-foreground">
          Personal allowance resets in{" "}
          <WorkspaceCountdown key={quota.resetAt} deadline={quota.resetAt} />.
        </p>
      )}
      {state.quotaError && !guestResultsOnly && (
        <Alert>
          <CircleAlert />
          <AlertDescription>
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
      )}
      {state.error && (
        <Alert>
          <CircleAlert />
          <AlertDescription>
            {state.error}
            {state.errorResetAt && (
              <>
                {" "}
                Time until reset{" "}
                <WorkspaceCountdown key={state.errorResetAt} deadline={state.errorResetAt} />.
              </>
            )}
          </AlertDescription>
        </Alert>
      )}
      {state.notices.length > 0 && (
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
      )}
      {state.pollError && (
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
      )}

      <p className="sr-only" role="status">
        {uploadStage ||
          (job
            ? `${statusLabel[job.status]}. ${completed} of ${job.files.length} tracks ready.`
            : "")}
      </p>

      {state.jobLoading && !state.pollError && (
        <p role="status" className="audio-workspace-enter text-sm text-muted-foreground">
          Looking up your batch…
        </p>
      )}

      {(showUploader || (guestResultsOnly && pending && !active && !state.jobLoading)) && (
        <section aria-label="Upload MP3s" className="space-y-4">
          {showUploader && !pending && !uploadStage && (
            <WorkspaceDropzone
              disabled={busy}
              hint={`Up to ${state.countLimit} tracks · ${state.durationLimit} min and 25 MB per track`}
              onFiles={(files) => void state.select(files)}
            />
          )}
          {phase === "selecting" && (
            <p role="status" className="audio-workspace-enter text-sm text-muted-foreground">
              Checking tracks…
            </p>
          )}
          {tracks.length > 0 && (
            <ul aria-label="Selected tracks" className="divide-y rounded-xl border bg-card">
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
                    (quota && track.duration !== null && track.duration > quota.effectiveRemainingMs
                      ? "This track may exceed your remaining allowance."
                      : undefined)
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
            </ul>
          )}
          {quota && selectedMs > quota.effectiveRemainingMs && !pending && (
            <p className="text-sm text-muted-foreground">
              Some tracks may exceed your remaining allowance. The server checks which tracks can
              fit.
            </p>
          )}
          {(tracks.length > 0 || pending || uploadStage) && (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p
                key={uploadStage ?? (pending ? "pending" : "ready")}
                className="audio-workspace-enter text-sm text-muted-foreground"
              >
                {uploadStage ||
                  (pending
                    ? "Resume checking the uploaded batch."
                    : `${tracks.length} ready to submit`)}
              </p>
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
      )}

      {state.rejections.length > 0 && (
        <ul aria-label="Rejected tracks" className="divide-y rounded-xl border bg-card">
          {state.rejections.map((track) => (
            <WorkspaceTrack key={track.id} name={track.filename} state={explain(track.code)} />
          ))}
        </ul>
      )}

      {job && (
        <section aria-labelledby="batch-heading" className="space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div key={job.status} className="audio-workspace-enter">
              <h2 id="batch-heading" className="text-base font-semibold">
                {statusLabel[job.status]}
              </h2>
              <p className="mt-1 text-sm text-muted-foreground">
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
            </div>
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
          <ul aria-label="Batch tracks" className="divide-y rounded-xl border bg-card">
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
                      onClick={() => void state.download(track.id)}
                    >
                      <Download aria-hidden="true" /> <span>FLAC</span>
                    </Button>
                  )
                }
              />
            ))}
          </ul>
        </section>
      )}
      {guestResultsOnly && !pending && !job && !state.jobLoading && (
        <p className="text-sm text-muted-foreground">There are no guest results available.</p>
      )}
    </div>
  );
}

export default function HomePage() {
  const { resolvedTheme } = useTheme();
  return (
    <>
      <Toaster
        theme={resolvedTheme === "dark" ? "dark" : "light"}
        className="audio-workspace-toaster"
        visibleToasts={2}
      />
      <AuthEntry>
        {(scope, token, guestResultsOnly) => (
          <Workspace key={scope} scope={scope} token={token} guestResultsOnly={guestResultsOnly} />
        )}
      </AuthEntry>
    </>
  );
}
