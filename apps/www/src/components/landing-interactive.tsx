"use client";

import * as React from "react";
import {
  ArrowDown,
  ArrowUpRight,
  FileText,
  Moon,
  Pause,
  Play,
  ShieldCheck,
  Star,
  Sun,
} from "lucide-react";
import { useTheme } from "next-themes";
import { toast } from "sonner";

import Aurora from "@workspace/ui/components/Aurora";
import { CardNav } from "@workspace/ui/components/card-nav";
import ElectricLogo from "@workspace/ui/components/ElectricLogo";
import GradientASCII from "@workspace/ui/components/GradientASCII";
import { GitHubIcon, PyPIIcon } from "@workspace/ui/components/brand-icons";
import { CodeBlock, type CodeFile } from "@workspace/ui/components/code-block";
import { CompareSlider } from "@workspace/ui/components/compare-slider";
import { CopyButton } from "@workspace/ui/components/copy-button";
import { useReducedMotion } from "@workspace/ui/hooks/use-reduced-motion";
import { Button as CossButton } from "@workspace/ui/components/coss-button";
import { DocsConstructionButton } from "@workspace/ui/components/docs-construction-button";
import { triggerThemeReveal } from "@workspace/ui/lib/theme-transition";
import { cn } from "@workspace/ui/lib/utils";

import {
  APP_URL,
  CLI_FULL_SCRIPT,
  CLI_STEPS,
  GITHUB_URL,
  PORTFOLIO_URL,
  PYPI_URL,
  TWITTER_URL,
} from "@/lib/site";

const emptySubscribe = () => () => {};

const AnimationContext = React.createContext({
  paused: false,
  toggle: () => {},
});

export function AnimationProvider({ children }: { children: React.ReactNode }) {
  const [paused, setPaused] = React.useState(false);
  return (
    <AnimationContext.Provider value={{ paused, toggle: () => setPaused((value) => !value) }}>
      {children}
    </AnimationContext.Provider>
  );
}

export function useAnimationPaused() {
  return React.useContext(AnimationContext).paused;
}

export function AnimationToggle() {
  const { paused, toggle } = React.useContext(AnimationContext);
  const handleToggle = () => {
    toggle();
    toast(paused ? "Animations resumed" : "Animations paused");
  };
  return (
    <button
      type="button"
      onClick={handleToggle}
      className="inline-flex min-h-10 items-center gap-2 rounded-md px-2 text-sm text-muted-foreground hover:text-foreground"
    >
      {paused ? (
        <Play className="size-4" aria-hidden="true" />
      ) : (
        <Pause className="size-4" aria-hidden="true" />
      )}
      {paused ? "Resume animations" : "Pause animations"}
    </button>
  );
}

/**
 * Fires once when the element first scrolls into view, then disconnects —
 * same IntersectionObserver shape already used by InteractiveAuroraFooter.
 */
function useRevealOnView<T extends HTMLElement>() {
  const ref = React.useRef<T>(null);
  const [revealed, setRevealed] = React.useState(false);

  React.useEffect(() => {
    const node = ref.current;
    if (!node) return;

    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    if (reduce) {
      setRevealed(true);
      return;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setRevealed(true);
          observer.disconnect();
        }
      },
      { threshold: 0.2 },
    );

    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  return { ref, revealed };
}

export function Reveal({
  children,
  delay = "0ms",
  rise = "14px",
  className,
}: {
  children: React.ReactNode;
  delay?: string;
  rise?: string;
  className?: string;
}) {
  const { ref, revealed } = useRevealOnView<HTMLDivElement>();
  return (
    <div
      ref={ref}
      data-revealed={revealed ? "true" : "false"}
      className={cn("reveal-up", className)}
      style={{ "--delay": delay, "--rise": rise } as React.CSSProperties}
    >
      {children}
    </div>
  );
}

const NAV_SECTION_IDS = ["story", "evidence", "try"] as const;
type NavSectionId = (typeof NAV_SECTION_IDS)[number];

/** Scrollspy: tracks which section is crossing the viewport's reading line. */
function useActiveNavSection(): NavSectionId | null {
  const [active, setActive] = React.useState<NavSectionId | null>(null);

  React.useEffect(() => {
    const sections = NAV_SECTION_IDS.map((id) => document.getElementById(id)).filter(
      (el): el is HTMLElement => el !== null,
    );
    if (sections.length === 0) return;

    // entries only contains targets whose state just changed, so keep every
    // target's last known ratio here instead of trusting a single callback's entries.
    const ratios = new Map<string, number>();

    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          ratios.set(entry.target.id, entry.isIntersecting ? entry.intersectionRatio : 0);
        }

        let bestId: string | null = null;
        let bestRatio = 0;
        for (const [id, ratio] of ratios) {
          if (ratio > bestRatio) {
            bestRatio = ratio;
            bestId = id;
          }
        }
        setActive(bestId as NavSectionId | null);
      },
      { rootMargin: "-45% 0px -50% 0px", threshold: [0, 0.01] },
    );

    sections.forEach((section) => observer.observe(section));
    return () => observer.disconnect();
  }, []);

  return active;
}

function useIsMounted() {
  return React.useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );
}

export function GitHubStarButton({ tooltipSide = "bottom" }: { tooltipSide?: "bottom" | "top" }) {
  return (
    <a
      href={GITHUB_URL}
      target="_blank"
      rel="noreferrer"
      aria-label="Star audioreconstruction on GitHub"
      className="group relative inline-flex size-8 items-center justify-center rounded-md border border-border bg-secondary/65 text-muted-foreground transition duration-200 ease-out hover:border-foreground/20 hover:bg-secondary hover:text-foreground active:scale-95 motion-reduce:transition-none pointer-coarse:after:absolute pointer-coarse:after:-inset-1 pointer-coarse:after:content-['']"
    >
      <GitHubIcon className="size-4 transition-transform duration-300 ease-out group-hover:scale-110 group-hover:-rotate-6 motion-reduce:transition-none motion-reduce:group-hover:transform-none" />
      <span
        aria-hidden="true"
        className="star-glint pointer-events-none absolute -top-1.5 -right-1.5 flex size-4 items-center justify-center rounded-full bg-background text-signal shadow-xs ring-1 ring-border transition-transform duration-300 ease-out group-hover:scale-125 group-hover:rotate-[24deg] motion-reduce:transition-none motion-reduce:group-hover:transform-none"
      >
        <Star className="size-2.5 fill-current" />
      </span>
      <span
        aria-hidden="true"
        className={cn(
          "pointer-events-none absolute left-1/2 z-50 -translate-x-1/2 rounded-md border border-border bg-popover px-2.5 py-1 text-xs font-medium whitespace-nowrap text-popover-foreground opacity-0 shadow-md transition duration-200 ease-out group-hover:opacity-100 group-focus-visible:opacity-100 motion-reduce:transition-none",
          tooltipSide === "bottom"
            ? "top-full mt-2 translate-y-1 group-hover:translate-y-0 group-focus-visible:translate-y-0"
            : "bottom-full mb-2 -translate-y-1 group-hover:translate-y-0 group-focus-visible:translate-y-0",
        )}
      >
        Star on GitHub
      </span>
    </a>
  );
}

/**
 * Floating Docker-inspired liquid-glass header bar.
 * Starts 100% solid dark or solid light on initial page load, then transitions
 * smoothly into frosted translucent glass as GradientASCII expands behind it.
 */
export function SiteHeader() {
  const [glassReady, setGlassReady] = React.useState(false);
  const [docsWrapped, setDocsWrapped] = React.useState(false);
  const activeSection = useActiveNavSection();

  React.useEffect(() => {
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    const glassTimer = window.setTimeout(
      () => {
        setGlassReady(true);
      },
      reduce ? 0 : 460,
    );
    const docsTimer = window.setTimeout(
      () => {
        setDocsWrapped(true);
      },
      reduce ? 0 : 760,
    );
    return () => {
      window.clearTimeout(glassTimer);
      window.clearTimeout(docsTimer);
    };
  }, []);

  return (
    <header className="pointer-events-none fixed inset-x-0 top-3 z-50 px-3 sm:px-5">
      <div
        data-glass={glassReady ? "true" : "false"}
        className="site-header-bar pointer-events-auto mx-auto flex h-14 max-w-[1160px] items-center justify-between gap-2 rounded-xl border px-3 sm:px-6"
      >
        <a
          href="#top"
          aria-label="audioreconstruction home"
          className="-mx-2 inline-flex min-w-0 shrink items-center gap-0.5 rounded-lg px-2 py-2.5 transition-transform duration-200 ease-out hover:scale-[1.015] active:scale-[0.99] motion-reduce:transition-none sm:-mx-2.5 sm:shrink-0 sm:px-2.5"
        >
          <img
            src="/assets/brand/logo-design.svg"
            alt=""
            width={1739}
            height={798}
            className="h-[18px] w-auto shrink-0 select-none sm:h-5 dark:invert"
            draggable={false}
          />
          <span className="font-display hidden truncate text-[11px] leading-none font-bold tracking-[-0.045em] text-foreground min-[420px]:block min-[480px]:text-sm sm:text-[22px]">
            audioreconstruction
          </span>
        </a>

        <nav
          aria-label="Primary"
          className="hidden items-center gap-7 text-sm font-medium text-foreground/85 md:flex"
        >
          <a
            href="#story"
            aria-current={activeSection === "story" ? "true" : undefined}
            className={cn(
              "nav-link transition-colors hover:text-foreground",
              activeSection === "story" && "text-foreground",
            )}
          >
            Story
          </a>
          <a
            href="#evidence"
            aria-current={activeSection === "evidence" ? "true" : undefined}
            className={cn(
              "nav-link transition-colors hover:text-foreground",
              activeSection === "evidence" && "text-foreground",
            )}
          >
            Spectrogram
          </a>
          <a
            href="#try"
            aria-current={activeSection === "try" ? "true" : undefined}
            className={cn(
              "nav-link transition-colors hover:text-foreground",
              activeSection === "try" && "text-foreground",
            )}
          >
            Install
          </a>
          <DocsConstructionButton
            variant="header"
            wrapped={docsWrapped}
            onActivate={() => toast("Docs will be available soon")}
          />
        </nav>

        <div className="flex shrink-0 items-center gap-2 sm:gap-2.5">
          <GitHubStarButton tooltipSide="bottom" />
          <ThemeToggle variant="icon" anchor="header" />
          <CossButton
            variant="outline"
            size="sm"
            render={<a href={APP_URL} />}
            className="group relative h-8 rounded-md px-2.5 text-xs font-medium shadow-none transition-[box-shadow,transform] duration-150 ease-out active:scale-[0.97] motion-reduce:transition-none sm:px-3 sm:text-[13px] pointer-coarse:after:absolute pointer-coarse:after:inset-x-0 pointer-coarse:after:-inset-y-1.5 pointer-coarse:after:content-['']"
          >
            <span>open app</span>
            <ArrowUpRight
              className="size-3.5 transition-transform duration-200 ease-out group-hover:-translate-y-0.5 motion-reduce:transition-none"
              aria-hidden="true"
            />
          </CossButton>

          <CardNav
            className="md:hidden"
            items={[
              {
                label: "Story",
                href: "#story",
                description: "The listening journey",
              },
              {
                label: "Spectrogram",
                href: "#evidence",
                description: "See the reconstruction",
              },
              {
                label: "Install",
                href: "#try",
                description: "Run it locally or hosted",
              },
              {
                label: "Docs",
                description: "Coming soon",
                muted: true,
                onSelect: () => toast("Docs will be available soon"),
              },
              {
                label: "PyPI",
                href: PYPI_URL,
                description: "Install the CLI",
              },
            ]}
          />
        </div>
      </div>
    </header>
  );
}

/**
 * Expansive hero atmospheric field powered solely by React Bits GradientASCII.
 * Plays the native horizon decode intro first on load, remains interactive across
 * the full hero stage (cursor scramble + click wave), and adapts contrast for
 * both dark obsidian and warm light paper modes.
 */
export function HeroAtmosphere() {
  const paused = useAnimationPaused();
  const reducedMotion = useReducedMotion();
  const { resolvedTheme } = useTheme();
  const mounted = useIsMounted();
  const isLight = mounted && resolvedTheme === "light";

  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden">
      {/* Stage 0: Big interactive GradientASCII horizon (0ms intro bloom) */}
      <div aria-hidden="true" className="pointer-events-auto absolute inset-0">
        {/* Dark scheme in dark mode. Light mode swaps the muddy warm stop for
            a bright on-brand gold (docs-tape yellow) and boosts intensity so
            the horizon pops against warm paper instead of washing out. */}
        <GradientASCII
          key={String(reducedMotion)}
          paused={paused}
          colors={
            isLight
              ? ["#c8820c", "#d9531a", "#8f3a63", "#5f2fae"]
              : ["#c57430", "#d94e1f", "#a14469", "#7946c4"]
          }
          shape="horizon"
          characters=" =+xX0S8#@"
          cellSize={18}
          density={isLight ? 0.9 : 0.84}
          glyphOpacity={isLight ? 1 : 0.9}
          glow={isLight ? 0.46 : 0.23}
          depthOfField={0}
          flicker={0.2}
          softness={isLight ? 0.38 : 0.5}
          scale={1.06}
          flow={0.55}
          speed={0.9}
          gradientOpacity={isLight ? 1 : 0.92}
          grain={0.07}
          mouseInteraction={true}
          scrambleRadius={0.14}
          clickEffect="wave"
          intro={true}
          lightMode={false}
          className="h-full w-full"
        />
      </div>

      {/* Bottom-only readability shelf so the upper GradientASCII horizon stays wide open */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0"
        style={{
          background: isLight
            ? "linear-gradient(to top, rgba(246,244,239,0.97) 0%, rgba(246,244,239,0.86) 34%, rgba(246,244,239,0.28) 58%, transparent 78%)"
            : "linear-gradient(to top, rgba(7,8,10,0.97) 0%, rgba(7,8,10,0.84) 34%, rgba(7,8,10,0.26) 58%, transparent 78%)",
        }}
      />
    </div>
  );
}

export function HeroSpectrogramCompare() {
  return (
    <figure className="flex flex-col gap-2.5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 text-xs">
        <p className="font-medium text-foreground">
          &ldquo;Thriller&rdquo; by Michael Jackson
          <span className="hidden font-normal text-muted-foreground sm:inline">
            {" "}
            &middot; Matched Spek plots
          </span>
        </p>
        <a
          href="#evidence-samples"
          className="inline-flex items-center gap-1 font-medium text-signal transition-colors hover:underline"
        >
          <span>Download sample pair</span>
          <ArrowDown className="size-3" aria-hidden="true" />
        </a>
      </div>

      <div className="grid grid-cols-2 items-baseline gap-2 font-mono text-xs tracking-tight tabular-nums">
        <span className="text-left whitespace-nowrap text-muted-foreground">
          <span className="sm:hidden">MP3 256k (&lt;20 kHz)</span>
          <span className="hidden sm:inline">256 kbps MP3 (&lt;20 kHz)</span>
        </span>
        <span className="text-right whitespace-nowrap text-foreground">
          <span className="sm:hidden">FLAC (up to 22 kHz)</span>
          <span className="hidden sm:inline">Reconstructed FLAC (22 kHz)</span>
        </span>
      </div>

      <CompareSlider
        initial={0.5}
        beforeLabel="256 kbps MP3"
        afterLabel="Reconstructed FLAC"
        showTags={false}
        describedBy="hero-spectrogram-caption"
        label="Compare 256 kbps MP3 spectrogram against reconstructed FLAC spectrogram for Thriller"
        className="aspect-[4/3] h-auto w-full rounded-lg border border-border bg-[#070709]"
        before={
          <img
            src="/evidence/spectrograms/Thriller_256.png"
            alt="Spectrogram of Michael Jackson - Thriller at 256 kbps MP3 showing sharp high-frequency cutoff below 20 kHz"
            className="h-full w-full object-fill"
            draggable={false}
          />
        }
        after={
          <img
            src="/evidence/spectrograms/Thriller_256_reconstructed.png"
            alt="Spectrogram of reconstructed 44.1 kHz 16-bit FLAC showing estimated high-frequency energy extending to 22 kHz"
            className="h-full w-full object-fill"
            draggable={false}
          />
        }
      />

      <figcaption
        id="hero-spectrogram-caption"
        className="text-xs leading-relaxed text-muted-foreground"
      >
        Drag or use arrow keys to compare: the 256 kbps MP3 cuts off below 20&nbsp;kHz, while the
        reconstructed 44.1&nbsp;kHz / 16-bit FLAC estimates harmonic energy up to 22&nbsp;kHz.
      </figcaption>
    </figure>
  );
}

export function EvidenceSpectrogramExplorer() {
  const [mode, setMode] = React.useState<"slider" | "side-by-side">("slider");

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-0.5">
          <p className="text-sm font-medium text-foreground">
            &ldquo;Thriller&rdquo; by Michael Jackson{" "}
            <span className="font-mono text-xs text-muted-foreground tabular-nums">
              &middot; 0:00&ndash;5:58 &middot; 0&ndash;22 kHz &middot; 0 to &minus;120 dB
            </span>
          </p>
          <p className="text-xs text-muted-foreground">
            Matched Spek plots on identical time, frequency, and intensity axes.
          </p>
        </div>

        <div
          role="group"
          aria-label="Spectrogram view mode"
          className="inline-flex rounded-md border border-border bg-secondary/70 p-0.5 text-xs"
        >
          <button
            type="button"
            onClick={() => setMode("slider")}
            aria-pressed={mode === "slider"}
            className={cn(
              "rounded-[5px] px-3 py-1.5 font-medium transition-colors",
              mode === "slider"
                ? "bg-primary text-primary-foreground"
                : "text-muted-foreground hover:text-foreground",
            )}
          >
            Drag compare
          </button>
          <button
            type="button"
            onClick={() => setMode("side-by-side")}
            aria-pressed={mode === "side-by-side"}
            className={cn(
              "rounded-[5px] px-3 py-1.5 font-medium transition-colors",
              mode === "side-by-side"
                ? "bg-primary text-primary-foreground"
                : "text-muted-foreground hover:text-foreground",
            )}
          >
            Side by side
          </button>
        </div>
      </div>

      {mode === "slider" ? (
        <div className="space-y-2.5">
          <div className="grid grid-cols-2 items-baseline gap-2 font-mono text-xs tracking-tight tabular-nums">
            <span className="text-left whitespace-nowrap text-muted-foreground">
              <span className="sm:hidden">MP3 256k (&lt;20 kHz)</span>
              <span className="hidden sm:inline">256 kbps MP3 (&lt;20 kHz)</span>
            </span>
            <span className="text-right whitespace-nowrap text-foreground">
              <span className="sm:hidden">FLAC (up to 22 kHz)</span>
              <span className="hidden sm:inline">Reconstructed FLAC (22 kHz)</span>
            </span>
          </div>
          <CompareSlider
            initial={0.5}
            beforeLabel="256 kbps MP3"
            afterLabel="Reconstructed FLAC"
            showTags={false}
            describedBy="evidence-spectrogram-caption"
            label="Compare 256 kbps MP3 spectrogram against reconstructed FLAC spectrogram"
            className="aspect-[4/3] h-auto w-full rounded-lg border border-border bg-[#070709]"
            before={
              <img
                src="/evidence/spectrograms/Thriller_256.png"
                alt="256 kbps MP3 spectrogram of Thriller showing energy dropping off below 20 kHz"
                className="h-full w-full object-fill"
                draggable={false}
              />
            }
            after={
              <img
                src="/evidence/spectrograms/Thriller_256_reconstructed.png"
                alt="Reconstructed 44.1 kHz 16-bit FLAC spectrogram of Thriller showing estimated energy extending up to 22 kHz"
                className="h-full w-full object-fill"
                draggable={false}
              />
            }
          />
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          <div className="space-y-2 border border-border bg-background/60 p-3">
            <div className="flex items-center justify-between font-mono text-xs tabular-nums">
              <span className="font-medium text-foreground">Input MP3</span>
              <span className="text-muted-foreground">256 kbps &middot; 44.1 kHz</span>
            </div>
            <img
              src="/evidence/spectrograms/Thriller_256.png"
              alt="Input 256 kbps MP3 spectrogram of Thriller showing high-frequency cutoff below 20 kHz"
              className="aspect-[4/3] w-full border border-border bg-[#050507] object-fill"
            />
          </div>
          <div className="space-y-2 border border-border bg-background/60 p-3">
            <div className="flex items-center justify-between font-mono text-xs tabular-nums">
              <span className="font-medium text-foreground">Reconstructed FLAC</span>
              <span className="text-signal">16-bit &middot; 44.1 kHz</span>
            </div>
            <img
              src="/evidence/spectrograms/Thriller_256_reconstructed.png"
              alt="Reconstructed FLAC spectrogram of Thriller showing estimated high-frequency energy extending to 22 kHz"
              className="aspect-[4/3] w-full border border-border bg-[#050507] object-fill"
            />
          </div>
        </div>
      )}
    </div>
  );
}

const CLI_CODE_FILES: CodeFile[] = [
  {
    name: "quickstart.sh",
    language: "sh",
    code: CLI_FULL_SCRIPT,
  },
  {
    name: "verify.sh",
    language: "sh",
    code: `# Check ONNX runtime, model cache, and audio libs\naudioreconstructor doctor\n\n# Enhance a whole folder of MP3s\naudioreconstructor enhance --input ./library/ --output ./reconstructed/`,
  },
];

export function CliInstallPanel() {
  return (
    <div className="min-w-0 space-y-4">
      <CodeBlock
        files={CLI_CODE_FILES}
        className="w-full max-w-full rounded-lg border border-border bg-background/90 shadow-none"
        bodyClassName="h-[132px]"
      />

      <div className="flex min-w-0 items-center justify-between gap-3 rounded-lg border border-border bg-background/70 px-4 py-2.5">
        <div className="min-w-0 flex-1 overflow-x-auto">
          <code className="block font-mono text-xs whitespace-nowrap text-foreground sm:text-[13px]">
            <span className="mr-2 text-muted-foreground select-none">$</span>
            {CLI_STEPS[0].command}
          </code>
        </div>
        <CopyButton
          value={CLI_STEPS[0].command}
          label="Copy pip install audioreconstructor"
          className="shrink-0"
        />
      </div>

      <ol className="grid gap-3 pt-1 text-xs text-muted-foreground sm:grid-cols-3">
        {CLI_STEPS.map((item) => (
          <li key={item.step} className="leading-relaxed">
            <span className="mr-1.5 font-mono text-signal tabular-nums">0{item.step}</span>
            {item.label}
          </li>
        ))}
      </ol>
    </div>
  );
}

export function ThemeToggle({
  variant = "pill",
  anchor,
}: {
  variant?: "icon" | "pill";
  anchor?: "header" | "footer";
}) {
  const { resolvedTheme, setTheme } = useTheme();
  const mounted = useIsMounted();
  const isDark = !mounted || resolvedTheme === "dark";

  const handleToggle = (event: React.MouseEvent<HTMLButtonElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    const origin = {
      x: rect.left + rect.width / 2,
      y: rect.top + rect.height / 2,
    };
    const next = isDark ? "light" : "dark";
    triggerThemeReveal(() => setTheme(next), origin);
  };

  if (variant === "icon") {
    return (
      <button
        type="button"
        data-theme-toggle-anchor={anchor}
        onClick={handleToggle}
        aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
        className="group relative inline-flex size-8 items-center justify-center rounded-md border border-border bg-secondary/65 text-muted-foreground transition duration-200 ease-out hover:border-foreground/20 hover:bg-secondary hover:text-foreground active:scale-95 motion-reduce:transition-none pointer-coarse:after:absolute pointer-coarse:after:-inset-1 pointer-coarse:after:content-['']"
      >
        {isDark ? (
          <Sun
            className="size-3.5 transition-transform duration-300 ease-out group-hover:scale-110 group-hover:rotate-45 motion-reduce:transition-none motion-reduce:group-hover:transform-none"
            aria-hidden="true"
          />
        ) : (
          <Moon
            className="size-3.5 transition-transform duration-300 ease-out group-hover:scale-110 group-hover:-rotate-12 motion-reduce:transition-none motion-reduce:group-hover:transform-none"
            aria-hidden="true"
          />
        )}
        <span
          aria-hidden="true"
          className="pointer-events-none absolute top-full left-1/2 z-50 mt-2 -translate-x-1/2 translate-y-1 rounded-md border border-border bg-popover px-2.5 py-1 text-xs font-medium whitespace-nowrap text-popover-foreground opacity-0 shadow-md transition duration-200 ease-out group-hover:translate-y-0 group-hover:opacity-100 group-focus-visible:translate-y-0 group-focus-visible:opacity-100 motion-reduce:transition-none"
        >
          {isDark ? "Light theme" : "Dark theme"}
        </span>
      </button>
    );
  }

  return (
    <button
      type="button"
      data-theme-toggle-anchor={anchor}
      onClick={handleToggle}
      aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
      title={isDark ? "Switch to light theme" : "Switch to dark theme"}
      className="group inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-secondary/70 px-2.5 text-xs font-medium text-muted-foreground transition duration-200 ease-out hover:border-foreground/20 hover:bg-secondary hover:text-foreground active:scale-95 motion-reduce:transition-none"
    >
      {isDark ? (
        <>
          <Sun
            className="size-3.5 transition-transform duration-300 ease-out group-hover:scale-110 group-hover:rotate-45 motion-reduce:transition-none motion-reduce:group-hover:transform-none"
            aria-hidden="true"
          />
          <span>Light</span>
        </>
      ) : (
        <>
          <Moon
            className="size-3.5 transition-transform duration-300 ease-out group-hover:scale-110 group-hover:-rotate-12 motion-reduce:transition-none motion-reduce:group-hover:transform-none"
            aria-hidden="true"
          />
          <span>Dark</span>
        </>
      )}
    </button>
  );
}

const CREDIT_PREFIX = "made with ❤️ & thought by ";
const CREDIT_HANDLE = "@RohanPrasen";
const CREDIT_FULL = CREDIT_PREFIX + CREDIT_HANDLE;

// Line caret (|) that keeps blinking, including after typing finishes.
function BlockCaret() {
  return (
    <span
      aria-hidden="true"
      className="typewriter-caret ml-0.5 inline-block h-[1.05em] w-[1.5px] translate-y-[0.12em] bg-signal align-baseline"
    />
  );
}

// Types the credit line once (after the Aurora has finished, driven by
// `active`), from empty — no initial tagline. The block caret persists and
// keeps blinking once typing is done.
function FooterTypewriterTagline({ active }: { active: boolean }) {
  const [text, setText] = React.useState("");

  // Single self-scheduling loop. All setState runs inside timeout callbacks
  // (async), so it never fires synchronously in the effect body.
  React.useEffect(() => {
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
      {/* Invisible sizer holds the final line's dimensions so typing causes zero CLS */}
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
            className="font-medium text-foreground underline decoration-signal/60 underline-offset-3 transition-colors hover:text-signal hover:decoration-signal"
          >
            {typedHandle}
          </a>
        ) : null}
        {active && <BlockCaret />}
      </span>
    </span>
  );
}

/**
 * Interactive Aurora Footer powered by React Bits ElectricLogo (emblem only)
 * and full-bleed Aurora, with boxy-to-squircle top corners synced to scroll
 * entry, a synced typewriter credit line, and animated text+icon links.
 */
export function InteractiveAuroraFooter() {
  const paused = useAnimationPaused();
  const { resolvedTheme } = useTheme();
  const mounted = useIsMounted();
  const isLight = mounted && resolvedTheme === "light";

  const footerRef = React.useRef<HTMLElement>(null);
  const [footerInView, setFooterInView] = React.useState(false);
  const [squircleReady, setSquircleReady] = React.useState(false);
  const [typewriterReady, setTypewriterReady] = React.useState(false);

  React.useEffect(() => {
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

  // Choreography aligned to Aurora's cubic ease-out curve:
  // 1. Aurora unfurls (1 - (1 - t/2400)^3 hits 70% visually at ~790ms) while bar stays boxy
  // 2. At 70% Aurora (790ms), the footer bar glides boxy -> squircle AND the
  //    typewriter starts, in sync (both begin on the same beat).
  React.useEffect(() => {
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
    }, 790);

    return () => window.clearTimeout(startTimer);
  }, [footerInView]);

  return (
    <footer
      ref={footerRef}
      className="relative flex min-h-[68svh] flex-col overflow-hidden bg-background sm:min-h-[72svh] lg:min-h-[75svh]"
    >
      {/* Full-bleed Interactive React Bits Aurora background (unfurls on viewport entry, matched height in dark & light modes) */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0"
        style={{
          maskImage:
            "linear-gradient(to top, rgba(0,0,0,1) 0%, rgba(0,0,0,0.96) 76%, transparent 100%)",
          WebkitMaskImage:
            "linear-gradient(to top, rgba(0,0,0,1) 0%, rgba(0,0,0,0.96) 76%, transparent 100%)",
        }}
      >
        <Aurora
          paused={paused}
          colorStops={
            isLight ? ["#f59e0b", "#e11d48", "#6d28d9"] : ["#f0a024", "#d94e1f", "#5b27b0"]
          }
          direction="bottom"
          amplitude={1.15}
          blend={0.5}
          speed={1.0}
          height={0.68}
          scale={1.0}
          glow={0.72}
          brightness={isLight ? 1.34 : 1.12}
          layers={2}
          mouseInteraction={true}
          intro={true}
          lightMode={isLight}
          opacity={1}
        />
      </div>

      {/* Clean borderless footer container (no side margin lines) */}
      <div className="relative z-10 mx-auto flex w-full max-w-[1160px] flex-1 flex-col justify-between">
        {/* Monumental React Bits ElectricLogo centered inside the 75svh Aurora stage */}
        <div className="flex flex-1 items-center justify-center px-4 pt-12 pb-6 sm:px-8 sm:pt-14 sm:pb-8">
          <div
            role="img"
            aria-label="audioreconstruction electric emblem showing discrete digital blocks weaving into continuous acoustic waves"
            className="group relative mx-auto h-[270px] w-full max-w-[1060px] select-none sm:h-[380px] lg:h-[470px]"
          >
            {/* Subtle ambient hover halo behind the electric emblem */}
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -inset-6 scale-102 rounded-full opacity-100 blur-2xl"
              style={{
                background: isLight
                  ? "radial-gradient(ellipse 56% 52% at 50% 50%, color-mix(in srgb, var(--signal) 15%, transparent) 0%, color-mix(in srgb, var(--signal) 6%, transparent) 48%, transparent 74%)"
                  : "radial-gradient(ellipse 56% 52% at 50% 50%, color-mix(in srgb, var(--signal) 14%, transparent) 0%, color-mix(in srgb, var(--signal) 6%, transparent) 48%, transparent 74%)",
              }}
            />

            <div
              className="relative h-full w-full"
              style={{
                maskImage:
                  "radial-gradient(ellipse 48% 48% at 50% 50%, black 58%, transparent 100%)",
                WebkitMaskImage:
                  "radial-gradient(ellipse 48% 48% at 50% 50%, black 58%, transparent 100%)",
                filter: isLight ? "drop-shadow(0 8px 22px rgba(120, 53, 15, 0.22))" : undefined,
              }}
            >
              <ElectricLogo
                paused={paused}
                src="/assets/brand/logo-emblem-mask.png"
                interactive={false}
                scale={0.78}
                thickness={isLight ? 1.65 : 1.5}
                bend={0.38}
                crackle={1.55}
                speed={2.15}
                arcs={0.9}
                strands={4}
                flicker={0.45}
                intensity={isLight ? 1.24 : 0.88}
                glow={isLight ? 0.64 : 0.62}
                fill={isLight ? 1.7 : 0.56}
                color={isLight ? "#fff7e2" : "#e8b874"}
                glowColor={isLight ? "#b85c14" : "#c98018"}
                theme="dark"
                className="h-full w-full"
              />
            </div>
          </div>
        </div>

        {/* Footer utility bar: stays boxy until Aurora hits 70%, glides to squircle, then starts typewriter */}
        <div
          data-squircle={squircleReady ? "true" : "false"}
          className="footer-bar-squircle mx-3 flex flex-col justify-between gap-5 border-x border-t border-border bg-background/48 px-5 py-5 backdrop-blur-2xl backdrop-saturate-200 sm:mx-0 sm:flex-row sm:items-center sm:gap-4 sm:px-8"
        >
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <a
              href="#top"
              className="text-sm font-semibold tracking-tight text-foreground transition-colors hover:text-signal"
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
              href="/privacy"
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
              href="/terms-of-service"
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
              className="group relative inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-secondary/70 px-2.5 text-xs font-medium text-foreground/90 transition duration-200 ease-out hover:border-signal/40 hover:bg-secondary hover:text-foreground active:scale-95 motion-reduce:transition-none pointer-coarse:after:absolute pointer-coarse:after:inset-x-0 pointer-coarse:after:-inset-y-1.5 pointer-coarse:after:content-['']"
            >
              <span>Portfolio</span>
              <ArrowUpRight
                className="size-3.5 text-muted-foreground transition-transform duration-200 ease-out group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-signal motion-reduce:transition-none motion-reduce:group-hover:transform-none"
                aria-hidden="true"
              />
            </a>
          </div>
        </div>
      </div>
    </footer>
  );
}
