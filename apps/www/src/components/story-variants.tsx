"use client"

import * as React from "react"
import { ArrowDown, ArrowUpRight, Download, Star, Terminal } from "lucide-react"

import { CompareSlider } from "@workspace/ui/components/compare-slider"
import { Button as CossButton } from "@workspace/ui/components/coss-button"
import { CopyButton } from "@workspace/ui/components/copy-button"
import { PixelCard } from "@workspace/ui/components/pixel-card"
import { useReducedMotion } from "@workspace/ui/hooks/use-reduced-motion"
import { cn } from "@workspace/ui/lib/utils"
import { useTheme } from "next-themes"
import { toast } from "sonner"

// Graphite pixels on the dark card; soft warm-grey pixels on the light-paper
// card so the dark command text stays readable in light theme.
const PIXEL_COLORS_DARK = "#3a3d44,#2b2e35,#4a4e57"
const PIXEL_COLORS_LIGHT = "#cfc9bd,#d9d4c9,#c2bbac"

import { useAnimationPaused } from "@/components/landing-interactive"
import { StoryFilm } from "@/components/story-film"
import { APP_URL, CLI_STEPS, GITHUB_URL, SAMPLE_CLIPS } from "@/lib/site"

/* -------------------------------------------------------------------------- */
/*  Shared scroll-progress hook (rAF-throttled, respects reduced motion)       */
/* -------------------------------------------------------------------------- */

function useElementScrollProgress(
  ref: React.RefObject<HTMLElement | null>,
  enabled: boolean
) {
  const [progress, setProgress] = React.useState(0)

  React.useEffect(() => {
    const node = ref.current
    if (!node || !enabled) return

    let raf = 0
    const update = () => {
      raf = 0
      const rect = node.getBoundingClientRect()
      const vh = window.innerHeight || 800
      const start = vh * 0.78
      const end = -rect.height + vh * 0.45
      const denom = start - end
      const raw = denom > 0 ? (start - rect.top) / denom : 0
      const clamped = Math.max(0, Math.min(1, raw))
      setProgress(clamped)
    }

    const onScroll = () => {
      if (!raf) raf = window.requestAnimationFrame(update)
    }

    raf = window.requestAnimationFrame(update)
    window.addEventListener("scroll", onScroll, { passive: true })
    window.addEventListener("resize", onScroll, { passive: true })
    return () => {
      if (raf) window.cancelAnimationFrame(raf)
      window.removeEventListener("scroll", onScroll)
      window.removeEventListener("resize", onScroll)
    }
  }, [ref, enabled])

  return progress
}

/* -------------------------------------------------------------------------- */
/*  Shared Single-Card Spectrogram Compare (NO side-by-side toggle!)           */
/* -------------------------------------------------------------------------- */

const SPECTROGRAM_PRESETS = [
  { label: "Show MP3", val: 1 },
  { label: "Split", val: 0.5 },
  { label: "Show FLAC", val: 0 },
] as const

export function SingleSpectrogramCard({
  variant = "calibration",
  showPresets = true,
}: {
  variant?: "instrument" | "calibration" | "reference"
  showPresets?: boolean
}) {
  const [splitPos, setSplitPos] = React.useState(0.5)

  return (
    <div
      className={cn(
        "overflow-hidden rounded-xl border border-border bg-card",
        variant === "instrument" && "bg-card/95",
        variant === "calibration" && "bg-background/90",
        variant === "reference" && "bg-card/80"
      )}
    >
      {/* Top Instrument Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-background/60 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-2 font-mono text-xs font-medium text-foreground">
          <span
            aria-hidden="true"
            className="size-1.5 shrink-0 rounded-full bg-signal"
          />
          <span>&ldquo;Cradles&rdquo; &middot; Sub Urban</span>
        </div>

        {showPresets && (
          <div
            role="group"
            aria-label="Spectrogram view presets"
            className="inline-flex items-center gap-0.5 rounded-[7px] border border-border bg-secondary/70 p-0.5 font-mono text-xs tabular-nums"
          >
            {SPECTROGRAM_PRESETS.map((preset) => {
              const isActive = Math.abs(splitPos - preset.val) < 0.03
              return (
                <button
                  key={preset.label}
                  type="button"
                  aria-pressed={isActive}
                  onClick={() => setSplitPos(preset.val)}
                  className={cn(
                    "relative min-h-8 rounded-[4px] px-3 py-1 transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring pointer-coarse:after:absolute pointer-coarse:after:inset-x-0 pointer-coarse:after:-inset-y-1.5 pointer-coarse:after:content-['']",
                    isActive
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:text-foreground"
                  )}
                >
                  {preset.label}
                </button>
              )
            })}
          </div>
        )}
      </div>

      {/* Single Interactive Compare Stage */}
      <div className="relative p-4 sm:p-6">
        <div className="space-y-3">
          {/* Wrapping left/right codec legend (zero collision at 375px mobile) */}
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1.5 font-mono text-xs tabular-nums">
            <span className="inline-flex items-center gap-1.5 text-muted-foreground">
              <span
                aria-hidden="true"
                className="size-1.5 rounded-full bg-muted-foreground/65"
              />
              320 kbps MP3
            </span>
            <span className="inline-flex items-center gap-1.5 font-medium text-signal">
              Reconstructed FLAC
              <span
                aria-hidden="true"
                className="size-1.5 rounded-full bg-signal"
              />
            </span>
          </div>

          <div className="relative">
            <CompareSlider
              value={splitPos}
              onValueChange={setSplitPos}
              handleTop="42%"
              beforeLabel="320 kbps MP3"
              afterLabel="Reconstructed FLAC"
              showTags={false}
              describedBy="evidence-spectrogram-caption"
              label="Compare 320 kbps MP3 spectrogram against reconstructed FLAC spectrogram"
              className="aspect-[1562/988] h-auto w-full rounded-lg border border-border bg-[#070709] outline outline-1 -outline-offset-1 outline-black/10 dark:outline-white/10"
              before={
                <img
                  src="/evidence/spectrograms/cradles_input.png"
                  width={1562}
                  height={988}
                  alt="Spectrogram of the 320 kbps MP3 input of Cradles by Sub Urban"
                  className="h-full w-full object-cover"
                  draggable={false}
                />
              }
              after={
                <img
                  src="/evidence/spectrograms/cradles_reconstructed.png"
                  width={1562}
                  height={988}
                  alt="Spectrogram of the reconstructed FLAC for the same passage of Cradles by Sub Urban"
                  className="h-full w-full object-cover"
                  draggable={false}
                />
              }
            />
          </div>
        </div>

        {/* Semantic Caption + Clear In-Page Sample Anchor */}
        <div className="mt-4 flex flex-wrap gap-x-4 gap-y-2 text-xs">
          <a
            href="/evidence/spectrograms/cradles_input.png"
            target="_blank"
            rel="noreferrer"
            className="underline underline-offset-4"
          >
            Open full-size MP3 plot
          </a>
          <a
            href="/evidence/spectrograms/cradles_reconstructed.png"
            target="_blank"
            rel="noreferrer"
            className="underline underline-offset-4"
          >
            Open full-size FLAC plot
          </a>
        </div>
        <div className="mt-5 flex flex-wrap items-end justify-between gap-4 border-t border-border pt-4">
          <figcaption
            id="evidence-spectrogram-caption"
            className="max-w-[58ch] text-sm leading-relaxed text-muted-foreground"
          >
            <strong className="font-medium text-foreground">
              What the plot shows:
            </strong>{" "}
            The MP3 has little visible energy above 20 kHz; the reconstructed
            FLAC shows additional energy in that range. Both plots use the same
            time, frequency and intensity scales. A spectrogram does not show
            exact master recovery. Let your ears decide.
          </figcaption>
          <a
            href="#evidence-samples"
            className="inline-flex shrink-0 items-center gap-1.5 rounded-sm font-mono text-xs font-medium text-foreground underline decoration-signal/60 underline-offset-4 transition-colors hover:text-signal hover:decoration-signal focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
          >
            <span>Sample MP3 &amp; FLAC pair below</span>
            <ArrowDown className="size-3.5 text-signal" aria-hidden="true" />
          </a>
        </div>
      </div>
    </div>
  )
}

/* -------------------------------------------------------------------------- */
/*  Shared Clean Install Terminal (zero duplicate pip install bar!)            */
/* -------------------------------------------------------------------------- */

const INSTALL_TABS = [
  {
    id: "pip",
    label: "pip",
    install: "pip install audioreconstructor",
    setup: "audioreconstructor setup",
    enhance: "audioreconstructor enhance song.mp3",
  },
  {
    id: "uv",
    label: "uv",
    install: "uv tool install audioreconstructor",
    setup: "audioreconstructor setup",
    enhance: "audioreconstructor enhance song.mp3",
  },
  {
    id: "batch",
    label: "batch",
    install: "audioreconstructor doctor",
    setup: "audioreconstructor enhance ./library/ --output ./flac/",
    enhance: "audioreconstructor version",
  },
] as const

export function CleanInstallTerminal({
  layout = "stacked",
}: {
  layout?: "stacked" | "deck" | "spec"
}) {
  const [activeTab, setActiveTab] =
    React.useState<(typeof INSTALL_TABS)[number]["id"]>("pip")
  const { resolvedTheme } = useTheme()
  const pixelColors =
    resolvedTheme === "light" ? PIXEL_COLORS_LIGHT : PIXEL_COLORS_DARK

  const current =
    INSTALL_TABS.find((t) => t.id === activeTab) ?? INSTALL_TABS[0]
  const fullScript = `${current.install}\n${current.setup}\n${current.enhance}`

  if (layout === "deck") {
    return (
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-background px-4 py-3.5 sm:px-5">
          <div className="flex min-w-0 flex-1 items-center gap-3 overflow-x-auto">
            <span className="shrink-0 font-mono text-xs text-signal select-none">
              $
            </span>
            <code className="font-mono text-sm font-medium whitespace-nowrap text-foreground sm:text-base">
              {current.install}
            </code>
          </div>
          <div className="flex items-center gap-2">
            <div className="inline-flex rounded-md border border-border bg-secondary/70 p-0.5 font-mono text-[11px]">
              {INSTALL_TABS.slice(0, 2).map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  aria-pressed={activeTab === tab.id}
                  className={cn(
                    "rounded-[4px] px-2.5 py-1 transition-colors",
                    activeTab === tab.id
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:text-foreground"
                  )}
                >
                  {tab.label}
                </button>
              ))}
            </div>
            <CopyButton
              value={current.install}
              label={`Copy ${current.install}`}
              silent
              onCopy={() => toast("Copied to clipboard")}
            />
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-3">
          {[
            {
              num: "01",
              title: "Install",
              cmd: current.install,
              note: "Native Rust + ONNX Runtime binary via PyPI.",
            },
            {
              num: "02",
              title: "Fetch weights",
              cmd: current.setup,
              note: "Downloads & verifies the model once locally.",
            },
            {
              num: "03",
              title: "Reconstruct",
              cmd: current.enhance,
              note: "Writes a 44.1 kHz / 16-bit FLAC to keep.",
            },
          ].map((step, idx) => (
            <PixelCard
              key={step.num}
              active={idx === 0}
              colors={pixelColors}
              className="min-h-[150px] rounded-lg border border-border bg-card/70"
            >
              <div className="flex h-full min-w-0 flex-col justify-between gap-2.5 p-3.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs text-signal tabular-nums">
                    {step.num} &middot; {step.title}
                  </span>
                  <CopyButton
                    value={step.cmd}
                    label={`Copy ${step.cmd}`}
                    silent
                    onCopy={() => toast("Copied to clipboard")}
                  />
                </div>
                <code className="overflow-x-auto font-mono text-xs whitespace-nowrap text-foreground">
                  $ {step.cmd}
                </code>
                <p className="text-[11px] leading-relaxed text-muted-foreground">
                  {step.note}
                </p>
              </div>
            </PixelCard>
          ))}
        </div>
        <p className="text-xs text-muted-foreground">
          If copying fails, select the command and copy it manually.
        </p>
      </div>
    )
  }

  if (layout === "spec") {
    return (
      <div className="divide-y divide-border overflow-hidden rounded-xl border border-border bg-background/85">
        {CLI_STEPS.map((item) => (
          <div
            key={item.step}
            className="flex items-center justify-between gap-4 px-4 py-3.5 transition-colors hover:bg-accent/30 sm:px-5"
          >
            <div className="min-w-0 flex-1 space-y-1">
              <div className="flex items-center gap-2.5 font-mono text-[11px] tabular-nums">
                <span className="text-signal">0{item.step}</span>
                <span className="text-muted-foreground">{item.label}</span>
              </div>
              <code className="block overflow-x-auto font-mono text-xs whitespace-nowrap text-foreground sm:text-[13px]">
                <span className="mr-2 text-muted-foreground select-none">
                  $
                </span>
                {item.command}
              </code>
            </div>
            <CopyButton
              value={item.command}
              label={`Copy ${item.command}`}
              className="shrink-0"
            />
          </div>
        ))}
      </div>
    )
  }

  return (
    <div className="overflow-hidden rounded-xl border border-border bg-background/90">
      <div className="flex items-center justify-between gap-2 border-b border-border bg-card/70 px-3.5 py-2">
        <div className="inline-flex items-center gap-1 font-mono text-xs">
          {INSTALL_TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              aria-pressed={activeTab === tab.id}
              className={cn(
                "rounded-md px-2.5 py-1 transition-colors",
                activeTab === tab.id
                  ? "bg-secondary font-medium text-foreground"
                  : "text-muted-foreground hover:text-foreground"
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>
        <CopyButton value={fullScript} label="Copy all install commands" />
      </div>

      <div className="divide-y divide-border/70 px-4 py-1 font-mono text-xs sm:text-[13px]">
        {[current.install, current.setup, current.enhance].map((cmd, idx) => (
          <div
            key={cmd}
            className="flex items-center justify-between gap-3 py-2.5"
          >
            <div className="min-w-0 flex-1 overflow-x-auto whitespace-nowrap">
              <span className="mr-2.5 text-signal/80 select-none">
                0{idx + 1}
              </span>
              <span className="mr-2 text-muted-foreground select-none">$</span>
              <span className="text-foreground">{cmd}</span>
            </div>
            <CopyButton
              value={cmd}
              label={`Copy ${cmd}`}
              className="shrink-0"
            />
          </div>
        ))}
      </div>
    </div>
  )
}

/* -------------------------------------------------------------------------- */
/*  Continuous Patchbay Story (Monumental Poster Bands + Weaving USB-C Wire)   */
/* -------------------------------------------------------------------------- */

export function PatchbayStory() {
  const bayRef = React.useRef<HTMLDivElement>(null)
  const paused = useAnimationPaused()
  const reducedMotion = useReducedMotion()
  const progress = useElementScrollProgress(bayRef, paused && !reducedMotion)

  return (
    <div className="relative">
      {/* Poster headline left, subhead right — normal flow */}
      <div
        ref={bayRef}
        className="relative grid gap-x-10 gap-y-5 overflow-hidden px-5 pt-[4.5rem] pb-[3.25rem] sm:px-8 lg:grid-cols-12 lg:items-end"
      >
        <h2 className="font-display max-w-[16ch] text-[clamp(2.15rem,4.4vw,3.55rem)] leading-[1.04] font-bold tracking-[-0.03em] text-balance text-foreground lg:col-span-7">
          The music stays the same. Only where you listen changes.
        </h2>

        <p className="max-w-[48ch] text-sm leading-relaxed text-muted-foreground sm:text-[15px] lg:col-span-5 lg:pb-2 lg:text-base">
          Use music you already have. Keep the file you make. Follow the cable
          from the room where you fell in love with the track to the pocket DAC
          on your commute and the home system waiting at night.
        </p>

        {(paused || reducedMotion) && (
          <div aria-hidden="true" className="mt-10 h-8 w-full lg:col-span-12">
            <svg
              viewBox="0 0 1100 32"
              preserveAspectRatio="none"
              className="h-full w-full overflow-visible"
            >
              <defs>
                <linearGradient
                  id="stereo-wire-primary"
                  x1="0%"
                  y1="0%"
                  x2="100%"
                  y2="0%"
                >
                  <stop
                    offset="0%"
                    stopColor="var(--signal)"
                    stopOpacity="0.45"
                  />
                  <stop
                    offset="50%"
                    stopColor="var(--signal)"
                    stopOpacity="1"
                  />
                  <stop
                    offset="100%"
                    stopColor="var(--signal)"
                    stopOpacity="0.88"
                  />
                </linearGradient>
                <linearGradient
                  id="stereo-wire-secondary"
                  x1="0%"
                  y1="0%"
                  x2="100%"
                  y2="0%"
                >
                  <stop
                    offset="0%"
                    stopColor="var(--foreground)"
                    stopOpacity="0.18"
                  />
                  <stop
                    offset="60%"
                    stopColor="var(--signal)"
                    stopOpacity="0.65"
                  />
                  <stop
                    offset="100%"
                    stopColor="var(--signal)"
                    stopOpacity="0.35"
                  />
                </linearGradient>
              </defs>
              {/* Resting braided tracks */}
              <path
                d="M 0 16 C 180 3, 370 29, 550 16 C 730 3, 920 29, 1100 16"
                fill="none"
                stroke="var(--border)"
                strokeWidth="1.5"
              />
              <path
                d="M 0 16 C 180 29, 370 3, 550 16 C 730 29, 920 3, 1100 16"
                fill="none"
                stroke="var(--border)"
                strokeWidth="1.25"
                strokeOpacity="0.7"
              />
              {/* Hardware-composited clip-path group */}
              <g
                className="patchbay-wire-wipe"
                style={{
                  clipPath: reducedMotion
                    ? undefined
                    : `inset(-12px ${Math.max(0, (1 - progress * 1.15) * 100)}% -12px 0)`,
                }}
              >
                <path
                  d="M 0 16 C 180 29, 370 3, 550 16 C 730 29, 920 3, 1100 16"
                  fill="none"
                  stroke="url(#stereo-wire-secondary)"
                  strokeLinecap="round"
                  className="patchbay-wire-secondary"
                />
                <path
                  d="M 0 16 C 180 3, 370 29, 550 16 C 730 3, 920 29, 1100 16"
                  fill="none"
                  stroke="url(#stereo-wire-primary)"
                  strokeLinecap="round"
                  className="patchbay-wire-primary"
                />
              </g>
            </svg>
          </div>
        )}
      </div>

      {/* Continuous Scroll-Driven Hand-Drawn Illustrated Film */}
      <StoryFilm />
    </div>
  )
}

/* -------------------------------------------------------------------------- */
/*  Shared Sample Downloads Strip + Hosted App Card                            */
/* -------------------------------------------------------------------------- */

export function SamplePairsMatrix({ compact = false }: { compact?: boolean }) {
  return (
    <div id="evidence-samples" className="scroll-mt-20">
      <div className="flex flex-wrap items-baseline justify-between gap-2 bg-background/45 px-5 py-3.5 sm:px-8">
        <h3 className="font-display text-base font-bold tracking-[-0.015em] text-foreground sm:text-lg">
          Download a matched pair for your own player
        </h3>
        <span className="text-xs text-muted-foreground">
          In-browser A/B playback is planned for a later release.
        </span>
      </div>

      <div
        className={cn(
          "divide-y divide-border",
          compact &&
            SAMPLE_CLIPS.length > 1 &&
            "grid divide-y lg:grid-cols-3 lg:divide-x lg:divide-y-0"
        )}
      >
        {SAMPLE_CLIPS.map((clip) => (
          <div
            key={clip.id}
            className={cn(
              "flex flex-col gap-3.5 px-5 py-4 transition-colors hover:bg-accent/30 sm:px-8",
              !compact && "sm:flex-row sm:items-center sm:justify-between"
            )}
          >
            <div className="min-w-0 space-y-0.5">
              <p className="text-sm font-semibold text-foreground">
                {clip.label}
              </p>
              <p className="text-xs text-muted-foreground">
                {clip.description}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <a
                href={clip.mp3Href}
                download={clip.mp3Filename}
                className="inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-background px-2.5 text-xs font-medium text-foreground transition-colors hover:bg-accent"
              >
                <Download
                  className="size-3 text-muted-foreground"
                  aria-hidden="true"
                />
                <span>MP3</span>
                <span className="font-mono text-[11px] text-muted-foreground tabular-nums">
                  {clip.mp3Size}
                </span>
              </a>

              <a
                href={clip.flacHref}
                download={clip.flacFilename}
                className="inline-flex h-8 items-center gap-1.5 rounded-md border border-signal/35 bg-signal/12 px-2.5 text-xs font-medium text-foreground transition-colors hover:bg-signal/20"
              >
                <Download className="size-3 text-signal" aria-hidden="true" />
                <span>FLAC</span>
                <span className="font-mono text-[11px] text-muted-foreground tabular-nums">
                  {clip.flacSize}
                </span>
              </a>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

export function HostedAppLedgerCard() {
  return (
    <div className="flex min-w-0 flex-col gap-6">
      {/* Top band: heading on the left, the open-app CTA on the right */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between sm:gap-8">
        <div className="space-y-1.5">
          <h3 className="font-display text-xl font-bold tracking-[-0.02em] text-foreground sm:text-2xl">
            Or run it in your browser first
          </h3>
          <p className="max-w-[46ch] text-sm leading-relaxed text-muted-foreground">
            Upload an MP3 straight from your phone or desktop and download the
            reconstructed FLAC as soon as it finishes. No install required.
          </p>
        </div>

        <div className="space-y-2.5 sm:w-[240px] sm:shrink-0">
          <CossButton
            size="lg"
            render={<a href={APP_URL} />}
            className="h-11 w-full rounded-md text-sm font-semibold shadow-none"
          >
            open app
            <ArrowUpRight className="size-4" aria-hidden="true" />
          </CossButton>
          <p className="text-center text-xs text-muted-foreground">
            Choose sign-in or one-click guest access on entry.
          </p>
        </div>
      </div>

      {/* Bottom band: allowance ledger spanning the full width */}
      <dl className="divide-y divide-border border-t border-border text-sm">
        <div className="flex items-center justify-between gap-4 py-2.5">
          <dt className="text-muted-foreground">Continue as guest</dt>
          <dd className="font-mono text-xs text-foreground tabular-nums">
            10 min / 24h &middot; up to 5 tracks
          </dd>
        </div>
        <div className="flex items-center justify-between gap-4 py-2.5">
          <dt className="text-muted-foreground">Signed in</dt>
          <dd className="font-mono text-xs text-foreground tabular-nums">
            100 min / 24h &middot; up to 7 tracks
          </dd>
        </div>
        <div className="flex items-center justify-between gap-4 py-2.5">
          <dt className="text-muted-foreground">File limit</dt>
          <dd className="font-mono text-xs text-foreground tabular-nums">
            25 MB per MP3 &middot; same model
          </dd>
        </div>
      </dl>
    </div>
  )
}

export function InstallMetaRow() {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
      <p className="inline-flex items-center gap-2 font-mono text-xs text-muted-foreground">
        <Terminal className="size-3.5 text-signal" aria-hidden="true" />
        <span>
          Runs offline via ONNX Runtime &middot; macOS, Linux, Windows
        </span>
      </p>
      <a
        href={GITHUB_URL}
        target="_blank"
        rel="noreferrer"
        className="group inline-flex items-center gap-1.5 text-xs font-medium text-foreground/85 transition-colors hover:text-foreground"
      >
        <Star
          className="size-3.5 fill-signal text-signal transition-transform duration-300 ease-out group-hover:scale-125 group-hover:rotate-[20deg] motion-reduce:transition-none"
          aria-hidden="true"
        />
        <span>Star on GitHub</span>
      </a>
    </div>
  )
}
