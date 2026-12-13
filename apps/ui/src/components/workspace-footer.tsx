import { ArrowUpRight, FileText, ShieldCheck } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { PyPIIcon } from "./brand-icons";
import { DocsConstructionButton } from "./docs-construction-button";

const PYPI_URL = "https://pypi.org/project/audioreconstructor/";
const TWITTER_URL = "https://x.com/@RohanPrasen";
const PORTFOLIO_URL = "https://www.rohanprasenkedari.dev";
const PRIVACY_URL = "https://www.audioreconstruction.dev/privacy";
const TERMS_URL = "https://www.audioreconstruction.dev/terms-of-service";

const CREDIT_PREFIX = "made with ❤️ & thought by ";
const CREDIT_HANDLE = "@RohanPrasen";
const CREDIT_FULL = CREDIT_PREFIX + CREDIT_HANDLE;

function BlockCaret() {
  return (
    <span
      aria-hidden="true"
      className="typewriter-caret ml-0.5 inline-block h-[1.05em] w-[1.5px] translate-y-[0.12em] bg-[var(--audio-signal)] align-baseline"
    />
  );
}

function FooterTypewriterTagline({ active }: { active: boolean }) {
  const [text, setText] = useState("");

  useEffect(() => {
    if (!active) return;

    const targetChars = Array.from(CREDIT_FULL);
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    if (reduce) {
      const timer = window.setTimeout(() => setText(CREDIT_FULL), 0);
      return () => window.clearTimeout(timer);
    }

    let i = 0;
    let timer = 0;
    const tick = () => {
      i += 1;
      setText(targetChars.slice(0, i).join(""));
      if (i < targetChars.length) timer = window.setTimeout(tick, 42);
    };
    timer = window.setTimeout(tick, 42);
    return () => window.clearTimeout(timer);
  }, [active]);

  const prefixChars = Array.from(CREDIT_PREFIX);
  const currentChars = Array.from(text);
  const typedPrefix = currentChars
    .slice(0, Math.min(currentChars.length, prefixChars.length))
    .join("");
  const typedHandle =
    currentChars.length > prefixChars.length ? currentChars.slice(prefixChars.length).join("") : "";

  return (
    <span className="inline-grid align-baseline text-xs text-muted-foreground">
      <span
        aria-hidden="true"
        className="pointer-events-none invisible col-start-1 row-start-1 select-none"
      >
        {CREDIT_FULL}
      </span>
      <span className="col-start-1 row-start-1">
        {typedPrefix}
        {typedHandle ? (
          <a
            href={TWITTER_URL}
            target="_blank"
            rel="noreferrer"
            aria-label="@RohanPrasen on X"
            className="font-medium text-foreground underline decoration-[var(--audio-signal)]/60 underline-offset-3 transition-colors hover:text-[var(--audio-signal)] hover:decoration-[var(--audio-signal)]"
          >
            {typedHandle}
          </a>
        ) : null}
        {active && text !== CREDIT_FULL && <BlockCaret />}
      </span>
    </span>
  );
}

export function WorkspaceFooter({
  privacyHref = PRIVACY_URL,
  termsHref = TERMS_URL,
}: {
  privacyHref?: string;
  termsHref?: string;
} = {}) {
  const footerRef = useRef<HTMLElement>(null);
  const [footerInView, setFooterInView] = useState(false);
  const [squircleReady, setSquircleReady] = useState(false);
  const [typewriterReady, setTypewriterReady] = useState(false);

  useEffect(() => {
    const node = footerRef.current;
    if (!node) return;

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setFooterInView(true);
          observer.disconnect();
        }
      },
      { threshold: 0.2 },
    );

    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!footerInView) return;

    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    if (reduce) {
      const immediate = window.setTimeout(() => {
        setSquircleReady(true);
        setTypewriterReady(true);
      }, 0);
      return () => window.clearTimeout(immediate);
    }

    const startTimer = window.setTimeout(() => {
      setSquircleReady(true);
      setTypewriterReady(true);
    }, 260);

    return () => window.clearTimeout(startTimer);
  }, [footerInView]);

  return (
    <footer ref={footerRef} className="shrink-0">
      <div className="mx-auto w-full max-w-[1160px]">
        <div
          data-squircle={squircleReady ? "true" : "false"}
          className="footer-bar-squircle mx-3 flex flex-col justify-between gap-4 border-x border-t border-border bg-background/48 px-5 py-4 backdrop-blur-2xl backdrop-saturate-200 sm:mx-0 sm:flex-row sm:items-center sm:gap-4 sm:px-8 sm:py-5"
        >
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <a
              href="/"
              className="text-sm font-semibold tracking-tight text-foreground transition-colors hover:text-[var(--audio-signal)]"
            >
              audioreconstruction
            </a>
            <FooterTypewriterTagline active={typewriterReady} />
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="hidden sm:block">
              <DocsConstructionButton
                variant="footer"
                wrapped={squircleReady}
                onActivate={() => toast("Docs will be available soon")}
              />
            </div>

            <a
              href={privacyHref}
              aria-label="Privacy policy"
              className="group relative inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-secondary/70 px-2.5 text-xs font-medium text-foreground/90 transition duration-200 ease-out hover:border-foreground/20 hover:bg-secondary hover:text-foreground active:scale-95 motion-reduce:transition-none pointer-coarse:after:absolute pointer-coarse:after:inset-x-0 pointer-coarse:after:-inset-y-1.5 pointer-coarse:after:content-['']"
            >
              <ShieldCheck
                className="size-3.5 text-muted-foreground transition-colors duration-200 ease-out group-hover:text-foreground motion-reduce:transition-none"
                aria-hidden="true"
              />
              <span>Privacy</span>
            </a>

            <a
              href={termsHref}
              aria-label="Terms of service"
              className="group relative inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-secondary/70 px-2.5 text-xs font-medium text-foreground/90 transition duration-200 ease-out hover:border-foreground/20 hover:bg-secondary hover:text-foreground active:scale-95 motion-reduce:transition-none pointer-coarse:after:absolute pointer-coarse:after:inset-x-0 pointer-coarse:after:-inset-y-1.5 pointer-coarse:after:content-['']"
            >
              <FileText
                className="size-3.5 text-muted-foreground transition-colors duration-200 ease-out group-hover:text-foreground motion-reduce:transition-none"
                aria-hidden="true"
              />
              <span>Terms</span>
            </a>

            <a
              href={PYPI_URL}
              target="_blank"
              rel="noreferrer"
              aria-label="audioreconstructor package on PyPI"
              className="group relative hidden sm:inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-secondary/70 px-2.5 text-xs font-medium text-foreground/90 transition duration-200 ease-out hover:border-foreground/20 hover:bg-secondary hover:text-foreground active:scale-95 motion-reduce:transition-none pointer-coarse:after:absolute pointer-coarse:after:inset-x-0 pointer-coarse:after:-inset-y-1.5 pointer-coarse:after:content-['']"
            >
              <PyPIIcon className="size-3.5 transition-transform duration-300 ease-out group-hover:-translate-y-0.5 group-hover:scale-110 group-hover:rotate-6 motion-reduce:transition-none motion-reduce:group-hover:transform-none" />
              <span>PyPI</span>
            </a>

            <a
              href={PORTFOLIO_URL}
              target="_blank"
              rel="noreferrer"
              aria-label="Visit Rohan Prasen portfolio"
              className="group relative inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-secondary/70 px-2.5 text-xs font-medium text-foreground/90 transition duration-200 ease-out hover:border-[var(--audio-signal)]/40 hover:bg-secondary hover:text-foreground active:scale-95 motion-reduce:transition-none pointer-coarse:after:absolute pointer-coarse:after:inset-x-0 pointer-coarse:after:-inset-y-1.5 pointer-coarse:after:content-['']"
            >
              <span>Portfolio</span>
              <ArrowUpRight
                className="size-3.5 text-muted-foreground transition-transform duration-200 ease-out group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-[var(--audio-signal)] motion-reduce:transition-none motion-reduce:group-hover:transform-none"
                aria-hidden="true"
              />
            </a>
          </div>
        </div>
      </div>
    </footer>
  );
}
