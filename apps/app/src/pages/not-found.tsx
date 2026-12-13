import { WorkspaceBrand } from "@workspace/ui/components/audio-workspace";
import { buttonVariants } from "@workspace/ui/components/button";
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
    <div className="audio-workspace grid min-h-svh grid-rows-[auto_1fr] bg-background">
      <header className="mx-auto flex w-full max-w-[1160px] items-center px-5 pt-7 sm:px-8">
        <WorkspaceBrand />
      </header>
      <main className="flex flex-col items-center justify-center px-5 py-12 text-center">
        <p className="font-mono text-xs tracking-[0.14em] text-muted-foreground uppercase">
          error / 404
        </p>
        <h1 className="mt-4 text-[clamp(2rem,5vw,3.25rem)] leading-[1.06] font-bold tracking-[-0.03em] text-balance">
          This page drifted off the signal.
        </h1>
        <p className="mt-4 max-w-[46ch] text-base leading-relaxed text-pretty text-muted-foreground">
          There's nothing reconstructed at this URL. The rest of the site is still here.
        </p>
        <Link
          to="/"
          className={buttonVariants({
            size: "lg",
            className: "mt-7 rounded-md px-5 font-semibold transition-colors",
          })}
        >
          <ArrowLeft aria-hidden="true" /> Back home
        </Link>
      </main>
    </div>
  );
}
