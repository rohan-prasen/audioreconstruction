import { LegalDocument, PRIVACY_DOC, TERMS_DOC } from "@workspace/ui/components/legal-page";
import { MobileResourceNav } from "@workspace/ui/components/mobile-resource-nav";
import { Toaster } from "@workspace/ui/components/sonner";
import { WorkspaceFooter } from "@workspace/ui/components/workspace-footer";
import { ThemeProvider } from "@/components/theme-provider";
import { ThemeToggle } from "@/components/theme-toggle";

export function LegalPageShell({ kind }: { kind: "privacy" | "terms" }) {
  const doc = kind === "privacy" ? PRIVACY_DOC : TERMS_DOC;

  return (
    <ThemeProvider>
      <Toaster visibleToasts={2} />
      <div className="flex min-h-svh flex-col bg-background text-foreground">
        <header className="sticky top-0 z-40 shrink-0 border-b border-border bg-background/65 backdrop-blur-xl backdrop-saturate-150">
          <div className="mx-auto flex h-14 max-w-[1160px] items-center justify-between px-5 sm:px-8">
            <a
              href="/"
              aria-label="audioreconstruction home"
              className="inline-flex min-w-0 items-center gap-0.5 rounded-md transition-transform duration-200 ease-out hover:scale-[1.015] active:scale-[0.99] motion-reduce:transition-none"
            >
              <img
                src="/assets/brand/logo-design.svg"
                alt=""
                width={1739}
                height={798}
                className="h-5 w-auto shrink-0 select-none dark:invert"
                draggable={false}
              />
              <span className="font-display hidden truncate text-[22px] leading-none font-bold tracking-[-0.045em] text-foreground sm:inline">
                audioreconstruction
              </span>
            </a>
            <div className="flex items-center gap-3">
              <a
                href="https://app.audioreconstruction.dev"
                className="text-xs font-medium text-muted-foreground transition-colors hover:text-foreground"
              >
                Open app
              </a>
              <ThemeToggle variant="icon" anchor="header" />
              <MobileResourceNav />
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1160px] flex-1 px-5 pt-10 pb-16 sm:px-8 sm:pt-14">
          <LegalDocument doc={doc} backHref="/" backLabel="Back home" />
        </main>

        <WorkspaceFooter privacyHref="/privacy" termsHref="/terms-of-service" />
      </div>
    </ThemeProvider>
  );
}
