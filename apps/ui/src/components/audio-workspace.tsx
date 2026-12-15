import { AudioLines, FileAudio, Upload } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Button } from "./button";
import { MobileResourceNav } from "./mobile-resource-nav";
import { WorkspaceFooter } from "./workspace-footer";
import { WORKSPACE_EASE, WorkspaceMotionRoot } from "./workspace-motion";

export function WorkspaceBrand() {
  return (
    <a
      href="/"
      aria-label="audioreconstruction home"
      className="inline-flex min-w-0 items-center gap-0.5 rounded-md"
    >
      <img
        src="/assets/brand/logo-design.svg"
        alt=""
        width={1739}
        height={798}
        className="h-5 w-auto shrink-0 select-none dark:invert"
        draggable={false}
      />
      <span className="audio-workspace-wordmark hidden truncate leading-none font-bold tracking-[-0.045em] sm:inline sm:text-[22px]">
        audioreconstruction
      </span>
    </a>
  );
}

export function WorkspaceShell({
  actions,
  bounded = false,
  children,
}: {
  actions?: ReactNode;
  bounded?: boolean;
  children: ReactNode;
}) {
  return (
    <WorkspaceMotionRoot>
      <div
        className={
          bounded
            ? "audio-workspace flex h-dvh flex-col overflow-hidden"
            : "audio-workspace flex min-h-svh flex-col"
        }
      >
        <header className="shrink-0 border-b bg-background/48 backdrop-blur-2xl backdrop-saturate-200">
          <div className="mx-auto flex min-h-14 max-w-[1160px] items-center justify-between gap-3 px-5 sm:px-8">
            <WorkspaceBrand />
            <div className="flex shrink-0 items-center gap-2">
              {actions}
              <MobileResourceNav />
            </div>
          </div>
        </header>
        <main
          className={
            bounded
              ? "audio-workspace-scroll min-h-0 flex-1 overflow-y-auto overscroll-contain"
              : "flex-1"
          }
        >
          <div
            className={
              bounded
                ? "mx-auto w-full max-w-3xl px-5 pt-8 pb-12 sm:px-8 sm:pt-12"
                : "mx-auto w-full max-w-3xl px-5 pt-10 pb-16 sm:px-8 sm:pt-16"
            }
          >
            {children}
          </div>
        </main>
        <WorkspaceFooter />
      </div>
    </WorkspaceMotionRoot>
  );
}

export function WorkspaceCountdown({ deadline }: { deadline: string }) {
  const [now, setNow] = useState(Date.now);
  const seconds = Math.max(0, Math.ceil((Date.parse(deadline) - now) / 1000));

  useEffect(() => {
    if (!seconds) return;
    const timer = window.setTimeout(() => setNow(Date.now()), 1000);
    return () => window.clearTimeout(timer);
  }, [now, seconds]);

  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor(seconds / 60) % 60;
  const remainder = seconds % 60;
  const value = hours
    ? `${hours}h ${minutes}m`
    : minutes
      ? `${minutes}m ${String(remainder).padStart(2, "0")}s`
      : `${remainder}s`;
  return (
    <time
      dateTime={deadline}
      title={new Date(deadline).toLocaleString()}
      className="font-mono tabular-nums"
    >
      {value}
    </time>
  );
}

export function WorkspaceDropzone({
  disabled,
  hint,
  onFiles,
}: {
  disabled: boolean;
  hint: string;
  onFiles: (files: File[]) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const depth = useRef(0);
  const [dragging, setDragging] = useState(false);
  const hintId = useId();
  const reduce = useReducedMotion();
  const activeDrag = dragging && !disabled;

  return (
    <div
      className="audio-dropzone grid justify-items-center rounded-xl border border-dashed px-5 py-9 text-center sm:py-11"
      data-dragging={dragging && !disabled}
      onDragEnter={(event) => {
        if (!event.dataTransfer.types.includes("Files")) return;
        event.preventDefault();
        depth.current += 1;
        setDragging(true);
      }}
      onDragOver={(event) => {
        if (!event.dataTransfer.types.includes("Files")) return;
        event.preventDefault();
        event.dataTransfer.dropEffect = disabled ? "none" : "copy";
      }}
      onDragLeave={() => {
        depth.current = Math.max(0, depth.current - 1);
        if (!depth.current) setDragging(false);
      }}
      onDrop={(event) => {
        event.preventDefault();
        depth.current = 0;
        setDragging(false);
        if (!disabled) onFiles(Array.from(event.dataTransfer.files));
      }}
    >
      <motion.span
        animate={activeDrag && !reduce ? { y: -3, scale: 1.04 } : { y: 0, scale: 1 }}
        transition={{ type: "spring", duration: 0.28, bounce: 0.15 }}
        className="mb-4 grid size-10 place-items-center rounded-lg border bg-background"
      >
        <AudioLines aria-hidden="true" className="size-5" />
      </motion.span>
      <p className="text-sm font-semibold">Drop one or more MP3s here</p>
      <p className="mt-1 text-xs leading-5 text-muted-foreground" id={hintId}>
        {hint}
      </p>
      <Button
        className="mt-4 rounded-md transition-colors"
        disabled={disabled}
        aria-describedby={hintId}
        onClick={() => input.current?.click()}
      >
        <Upload aria-hidden="true" /> Choose MP3s
      </Button>
      <input
        ref={input}
        type="file"
        accept=".mp3,audio/mpeg"
        multiple
        hidden
        disabled={disabled}
        onChange={(event) => {
          onFiles(Array.from(event.currentTarget.files ?? []));
          event.currentTarget.value = "";
        }}
      />
    </div>
  );
}

export function WorkspaceTrack({
  name,
  detail,
  state,
  action,
  progress,
  ready,
}: {
  name: string;
  detail?: string;
  state?: ReactNode;
  action?: ReactNode;
  progress?: number;
  ready?: boolean;
}) {
  const reduce = useReducedMotion();

  return (
    <motion.li
      layout={reduce ? false : "position"}
      initial={{ opacity: 0, y: reduce ? 0 : 6 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, scale: reduce ? 1 : 0.98 }}
      transition={{ duration: reduce ? 0.12 : 0.18, ease: WORKSPACE_EASE }}
      className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 px-3 py-3 sm:px-4"
    >
      <FileAudio
        aria-hidden="true"
        className={ready ? "size-4 text-[var(--audio-signal)]" : "size-4 text-muted-foreground"}
      />
      <div className="min-w-0">
        <p className="audio-track-name break-words text-sm font-medium">{name}</p>
        {detail && (
          <p className="mt-1 font-mono text-xs text-muted-foreground tabular-nums">{detail}</p>
        )}
      </div>
      {action && <div className="col-start-3 row-start-1">{action}</div>}
      {state && (
        <p className="col-start-2 col-end-4 break-words text-xs text-muted-foreground">{state}</p>
      )}
      {progress !== undefined && (
        <progress
          className="audio-progress col-start-2 col-end-4 mt-1 w-full"
          value={progress}
          max={100}
          aria-label={`Upload progress for ${name}`}
        />
      )}
    </motion.li>
  );
}
