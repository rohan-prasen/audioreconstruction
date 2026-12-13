import { UserButton, useAuth, useClerk } from "@clerk/react";
import { Button } from "@workspace/ui/components/button";
import { triggerThemeReveal } from "@workspace/ui/lib/theme-transition";
import { WorkspaceShell } from "@workspace/ui/components/audio-workspace";
import { Music2, Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { getGuestToken, readStorage, writeStorage, type Token } from "@/lib/reconstruction";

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
      {!isLoaded ? (
        <p role="status" className="text-sm text-muted-foreground">
          Loading your session…
        </p>
      ) : scope ? (
        children(scope, scope === "guest" ? getGuestToken : clerkToken, viewingGuest)
      ) : (
        <section
          className="audio-auth-text mx-auto mt-5 max-w-sm sm:mt-14"
          aria-labelledby="entry-heading"
        >
          <div className="audio-workspace-enter mb-5 grid size-10 place-items-center rounded-lg border bg-card">
            <Music2 aria-hidden="true" className="size-5" />
          </div>
          <h1
            id="entry-heading"
            className="audio-workspace-enter audio-workspace-intro text-3xl font-bold tracking-tight sm:text-[2.25rem]"
          >
            Reconstruct your audio
          </h1>
          <p className="audio-workspace-enter audio-workspace-intro mt-3 text-sm leading-relaxed text-muted-foreground">
            Bring one MP3 or a batch and download the reconstructed tracks as FLAC.
          </p>
          <div className="audio-workspace-enter audio-auth-actions mt-7 grid gap-2.5">
            <Button
              size="lg"
              className="min-h-11 w-full justify-between rounded-md py-2 text-left whitespace-normal transition-colors"
              onClick={signIn}
            >
              Sign in{" "}
              <span className="font-mono text-xs tabular-nums">100 audio minutes / 24hrs</span>
            </Button>
            <Button
              size="lg"
              variant="outline"
              disabled={knownAccount}
              className="min-h-11 w-full justify-between rounded-md py-2 text-left whitespace-normal transition-colors"
              onClick={() => {
                if (knownAccount) return;
                writeStorage(GUEST_MODE, true);
                setGuest(true);
              }}
            >
              Continue as guest{" "}
              <span className="font-mono text-xs tabular-nums">10 audio minutes / 24hrs</span>
            </Button>
          </div>
          <p className="mt-4 text-xs leading-relaxed text-muted-foreground">
            {knownAccount
              ? "Guest access is disabled after signing in on this browser."
              : "Both options use the same reconstruction model."}
          </p>
        </section>
      )}
    </WorkspaceShell>
  );
}
