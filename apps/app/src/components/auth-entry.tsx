import { UserButton, useAuth, useClerk } from "@clerk/react";
import { Button } from "@workspace/ui/components/button";
import { triggerThemeReveal } from "@workspace/ui/lib/theme-transition";
import { WorkspaceShell } from "@workspace/ui/components/audio-workspace";
import { DitherBackground } from "@workspace/ui/components/gooseui-dither-background";
import { MotionReveal, MotionSwap } from "@workspace/ui/components/workspace-motion";
import { DoorOpen, KeyRound, Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import {
  getGuestToken,
  GUEST_TOKEN,
  readStorage,
  writeStorage,
  type Token,
} from "@/lib/reconstruction";

const GUEST_MODE = "audioreconstruction-guest";
const KNOWN_ACCOUNT = "audioreconstruction:known-account";

export function AuthEntry({
  children,
}: {
  children: (scope: string, token: Token, guestResultsOnly: boolean) => ReactNode;
}) {
  const { isLoaded, isSignedIn, getToken, userId } = useAuth();
  const { openSignIn } = useClerk();
  const { resolvedTheme, setTheme } = useTheme();
  const [knownAccount, setKnownAccount] = useState(() =>
    Boolean(readStorage<boolean>(KNOWN_ACCOUNT)),
  );
  const [guest, setGuest] = useState(
    () => !readStorage<boolean>(KNOWN_ACCOUNT) && Boolean(readStorage<boolean>(GUEST_MODE)),
  );
  const [guestResults, setGuestResults] = useState(false);
  const clerkToken = useCallback(
    (refresh?: boolean) => getToken({ skipCache: refresh }),
    [getToken],
  );
  const isDark = resolvedTheme === "dark";
  const account = isSignedIn && userId ? `clerk:${userId}` : null;

  useEffect(() => {
    if (!account) return;
    writeStorage(KNOWN_ACCOUNT, true);
    writeStorage(GUEST_MODE, null);
    setKnownAccount(true);
    setGuest(false);
  }, [account]);

  const viewingGuest = Boolean(account && guestResults);
  const scope = viewingGuest ? "guest" : (account ?? (!knownAccount && guest ? "guest" : null));
  const signIn = () =>
    openSignIn({
      withSignUp: true,
      appearance: { elements: { rootBox: "audio-auth-text audio-workspace-enter" } },
    });

  const actions = (
    <>
      {account &&
      (viewingGuest ||
        readStorage(GUEST_TOKEN) ||
        readStorage("audioreconstruction:guest:job") ||
        readStorage("audioreconstruction:guest:pending")) ? (
        <Button
          className="rounded-md transition-colors"
          size="sm"
          variant="ghost"
          onClick={() => setGuestResults(!viewingGuest)}
        >
          {viewingGuest ? "My workspace" : "Guest results"}
        </Button>
      ) : null}
      {!account && guest && isLoaded && (
        <Button className="rounded-md transition-colors" size="sm" variant="ghost" onClick={signIn}>
          Sign in
        </Button>
      )}
      <Button
        size="icon-sm"
        variant="ghost"
        className="rounded-md transition-colors"
        aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
        onClick={(event) => {
          const { left, top, width, height } = event.currentTarget.getBoundingClientRect();
          triggerThemeReveal(() => setTheme(isDark ? "light" : "dark"), {
            x: left + width / 2,
            y: top + height / 2,
          });
        }}
      >
        {isDark ? <Sun aria-hidden="true" /> : <Moon aria-hidden="true" />}
      </Button>
      {account && <UserButton />}
    </>
  );

  return (
    <WorkspaceShell actions={actions} bounded={Boolean(isLoaded && scope)}>
      <MotionSwap stageKey={!isLoaded ? "loading" : (scope ?? "entry")}>
        {!isLoaded ? (
          <p role="status" className="text-sm text-muted-foreground">
            Loading your session…
          </p>
        ) : scope ? (
          children(scope, scope === "guest" ? getGuestToken : clerkToken, viewingGuest)
        ) : (
          <section
            className="audio-auth-text relative mx-auto mt-5 max-w-sm sm:mt-14"
            aria-labelledby="entry-heading"
          >
            <DitherBackground className="fixed inset-0 -z-10" pixelSize={3} />
            <MotionReveal delay={0.04} y={8}>
              <div className="overflow-hidden rounded-3xl border border-border bg-card/90 shadow-lg backdrop-blur-xl">
                <div className="px-5 pt-6 pb-5 sm:px-6">
                  <h1
                    id="entry-heading"
                    className="text-3xl font-bold tracking-[-0.035em] sm:text-[2.25rem]"
                  >
                    Reconstruct your audio
                  </h1>
                  <p className="mt-3 text-sm leading-relaxed text-muted-foreground">
                    Bring one MP3 or a batch and download the reconstructed tracks as FLAC
                  </p>
                </div>
                <div className="divide-y divide-border border-t border-border">
                  <Button
                    variant="ghost"
                    className="h-auto w-full items-start justify-between gap-3 rounded-none px-5 py-4 text-left whitespace-normal transition-colors sm:px-6"
                    onClick={signIn}
                  >
                    <span className="flex items-start gap-3">
                      <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-[var(--audio-signal)]/15 text-[var(--audio-signal)] shadow-sm ring-1 ring-[var(--audio-signal)]/20 transition-colors duration-200 ease-out group-hover/button:bg-[var(--audio-signal)]/25">
                        <KeyRound aria-hidden="true" className="size-4" />
                      </span>
                      <span className="flex flex-col">
                        <span className="font-semibold">Sign in</span>
                        <span className="mt-0.5 text-xs font-normal text-muted-foreground">
                          Full reconstruction history and workspace
                        </span>
                      </span>
                    </span>
                    <span className="shrink-0 pt-1.5 font-mono text-xs text-muted-foreground tabular-nums">
                      100 min / 24hrs
                    </span>
                  </Button>
                  <Button
                    variant="ghost"
                    disabled={knownAccount}
                    className="h-auto w-full items-start justify-between gap-3 rounded-none px-5 py-4 text-left whitespace-normal transition-colors sm:px-6"
                    onClick={() => {
                      if (knownAccount) return;
                      writeStorage(GUEST_MODE, true);
                      setGuest(true);
                    }}
                  >
                    <span className="flex items-start gap-3">
                      <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-muted text-muted-foreground shadow-sm ring-1 ring-foreground/10 transition-colors duration-200 ease-out group-hover/button:bg-foreground/10">
                        <DoorOpen aria-hidden="true" className="size-4" />
                      </span>
                      <span className="flex flex-col">
                        <span className="font-semibold">Continue as guest</span>
                        <span className="mt-0.5 text-xs font-normal text-muted-foreground">
                          {knownAccount
                            ? "Disabled after signing in on this browser"
                            : "No account needed"}
                        </span>
                      </span>
                    </span>
                    <span className="shrink-0 pt-1.5 font-mono text-xs text-muted-foreground tabular-nums">
                      10 min / 24hrs
                    </span>
                  </Button>
                </div>
                <div className="px-5 py-4 sm:px-6">
                  <p className="text-xs leading-relaxed text-muted-foreground">
                    {knownAccount
                      ? "Guest access is disabled after signing in on this browser."
                      : "Both options use the same reconstruction model."}
                  </p>
                </div>
              </div>
            </MotionReveal>
          </section>
        )}
      </MotionSwap>
    </WorkspaceShell>
  );
}
