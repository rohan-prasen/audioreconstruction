import { WorkspaceBrand } from "@workspace/ui/components/audio-workspace";
import { buttonVariants } from "@workspace/ui/components/button";
import { MobileResourceNav } from "@workspace/ui/components/mobile-resource-nav";
import { WorkspaceFooter } from "@workspace/ui/components/workspace-footer";
import { MotionReveal, WorkspaceMotionRoot } from "@workspace/ui/components/workspace-motion";
import { ArrowLeft } from "lucide-react";
import { useEffect } from "react";
import { Link } from "react-router";

export default function NotFoundPage() {
  useEffect(() => {
    const title = document.title;
    document.title = "Page not found | audioreconstruction";
    return () => {
      document.title = title;
    };
  }, []);

  return (
    <WorkspaceMotionRoot>
      <div className="audio-workspace grid min-h-svh grid-rows-[auto_1fr_auto] bg-background">
        <header className="mx-auto flex w-full max-w-[1160px] items-center justify-between px-5 pt-7 sm:px-8">
          <WorkspaceBrand />
          <MobileResourceNav />
        </header>
        <main className="flex flex-col items-center justify-center px-5 py-12 text-center">
          <MotionReveal delay={0} y={6}>
            <p className="font-mono text-xs tracking-[0.14em] text-muted-foreground uppercase">
              error / 404
            </p>
          </MotionReveal>
          <MotionReveal delay={0.04} y={8}>
            <h1 className="mt-4 text-[clamp(2rem,5vw,3.25rem)] leading-[1.06] font-bold tracking-[-0.03em] text-balance">
              This page drifted off the signal.
            </h1>
          </MotionReveal>
          <MotionReveal delay={0.08} y={8}>
            <p className="mt-4 max-w-[46ch] text-base leading-relaxed text-pretty text-muted-foreground">
              There's nothing reconstructed at this URL. The rest of the site is still here.
            </p>
          </MotionReveal>
          <MotionReveal delay={0.11} y={6}>
            <Link
              to="/"
              className={buttonVariants({
                size: "lg",
                className: "mt-7 rounded-md px-5 font-semibold transition-colors",
              })}
            >
              <ArrowLeft aria-hidden="true" /> Back home
            </Link>
          </MotionReveal>
        </main>
        <WorkspaceFooter />
      </div>
    </WorkspaceMotionRoot>
  );
}
