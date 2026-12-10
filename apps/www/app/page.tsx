import type { CSSProperties } from "react"
import { ArrowRight } from "lucide-react"

import { Button as CossButton } from "@workspace/ui/components/coss-button"

import {
  HeroAtmosphere,
  InteractiveAuroraFooter,
  SiteHeader,
} from "@/components/landing-interactive"
import {
  CleanInstallTerminal,
  HostedAppLedgerCard,
  InstallMetaRow,
  PatchbayStory,
  SamplePairsMatrix,
  SingleSpectrogramCard,
} from "@/components/story-variants"

function GridCrosshair({ position }: { position: "tl" | "tr" | "bl" | "br" }) {
  const posClass = {
    tl: "-top-[5px] -left-[5px]",
    tr: "-top-[5px] -right-[5px]",
    bl: "-bottom-[5px] -left-[5px]",
    br: "-bottom-[5px] -right-[5px]",
  }[position]

  return (
    <span
      aria-hidden="true"
      className={`pointer-events-none absolute z-20 hidden size-[9px] text-foreground/30 sm:block ${posClass}`}
    >
      <svg viewBox="0 0 9 9" className="size-full" fill="none">
        <path d="M4.5 0V9M0 4.5H9" stroke="currentColor" strokeWidth="1" />
      </svg>
    </span>
  )
}

export default function LandingPage() {
  return (
    <div id="top" className="relative min-h-svh bg-background text-foreground">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3.5 focus:py-2 focus:text-sm focus:font-medium focus:text-primary-foreground"
      >
        Skip to content
      </a>

      {/* Floating Docker-inspired Liquid-Glass Navigation */}
      <SiteHeader />

      <main id="main-content">
        {/* HERO: Full-bleed big interactive GradientASCII horizon (0ms) -> Header turns translucent glass (460ms) -> Blur-in Text (520ms) -> CTAs & Boxes (840ms-1040ms) */}
        <section className="relative">
          {/* Upper Big Editorial Hero Canvas sized to fit the laptop viewport cleanly (100svh) */}
          <div className="relative overflow-hidden">
            <HeroAtmosphere />

            <div className="relative z-10 mx-auto flex min-h-[580px] max-w-[1160px] flex-col justify-end border-x border-border px-5 pt-44 pb-10 sm:min-h-[92svh] sm:px-8 sm:pt-52 sm:pb-14 lg:min-h-[100svh] lg:pt-56 lg:pb-16">
              <div className="grid gap-7 lg:grid-cols-12 lg:items-end lg:gap-8">
                <div className="lg:col-span-8">
                  <h1
                    className="hero-blur-in font-display text-[clamp(2.15rem,4.1vw,3.55rem)] leading-[1.06] font-bold tracking-[-0.03em] text-foreground"
                    style={
                      {
                        "--delay": "520ms",
                        "--dur": "740ms",
                        "--rise": "16px",
                      } as CSSProperties
                    }
                  >
                    Carry the MP3.
                    <br />
                    <span className="lg:whitespace-nowrap">
                      Make the FLAC when you need it.
                    </span>
                  </h1>

                  <p
                    className="hero-blur-in mt-4 max-w-[46ch] text-base leading-relaxed text-pretty text-muted-foreground sm:mt-5"
                    style={
                      {
                        "--delay": "680ms",
                        "--dur": "680ms",
                        "--rise": "12px",
                      } as CSSProperties
                    }
                  >
                    Our model estimates detail lost during compression and gives
                    you a reconstructed FLAC to keep.
                  </p>

                  <div
                    className="hero-box-in mt-6 flex flex-wrap items-center gap-x-4 gap-y-2.5"
                    style={
                      {
                        "--delay": "840ms",
                        "--dur": "620ms",
                        "--rise": "12px",
                      } as CSSProperties
                    }
                  >
                    <CossButton
                      id="hero-primary-cta"
                      size="lg"
                      render={<a href="#try" />}
                      className="h-10 rounded-md px-5 text-sm font-semibold shadow-none"
                    >
                      Give this a try?
                    </CossButton>

                    <a
                      href="#try-cli"
                      className="inline-flex items-center gap-1.5 rounded-md py-2 text-sm text-foreground/85 transition-colors hover:text-foreground sm:px-2"
                    >
                      <span>Or install audioreconstructor CLI</span>
                      <ArrowRight className="size-3.5" aria-hidden="true" />
                    </a>
                  </div>
                </div>

                {/* Right Column: Grounded Audio Specification Rail */}
                <div
                  className="hero-box-in lg:col-span-4"
                  style={
                    {
                      "--delay": "940ms",
                      "--dur": "620ms",
                      "--rise": "12px",
                    } as CSSProperties
                  }
                >
                  <dl className="divide-y divide-border rounded-md border border-border bg-background/82 px-4 backdrop-blur-md">
                    <div className="flex items-center justify-between gap-4 py-2.5 text-xs">
                      <dt className="text-muted-foreground">Output format</dt>
                      <dd className="font-mono text-foreground tabular-nums">
                        44.1 kHz &middot; 16-bit FLAC
                      </dd>
                    </div>
                    <div className="flex items-center justify-between gap-4 py-2.5 text-xs">
                      <dt className="text-muted-foreground">Where it runs</dt>
                      <dd className="font-medium text-foreground">
                        Hosted app or local CLI
                      </dd>
                    </div>
                    <div className="flex items-center justify-between gap-4 py-2.5 text-xs">
                      <dt className="text-muted-foreground">Guest access</dt>
                      <dd className="font-medium text-foreground tabular-nums">
                        10 min / 24h &middot; no sign-up
                      </dd>
                    </div>
                  </dl>
                </div>
              </div>
            </div>
          </div>

          {/* Compact mobile jump strip anchored cleanly between upper hero and proof stage */}
          <nav
            aria-label="Section navigation"
            className="mx-auto flex max-w-[1160px] items-center justify-between border-x border-t border-border bg-card/60 px-5 py-2 text-xs font-medium text-muted-foreground md:hidden"
          >
            <a
              href="#story"
              className="py-1 transition-colors hover:text-foreground"
            >
              Story
            </a>
            <a
              href="#evidence"
              className="py-1 transition-colors hover:text-foreground"
            >
              Spectrogram
            </a>
            <a
              href="#evidence-samples"
              className="py-1 transition-colors hover:text-foreground"
            >
              Samples
            </a>
            <a
              href="#try-cli"
              className="py-1 transition-colors hover:text-foreground"
            >
              Install
            </a>
          </nav>
        </section>

        {/* Main Continuous Architectural Column for Lower Sections */}
        <div className="mx-auto max-w-[1160px] border-x border-border">
          {/* STORY (Variant 3 — Continuous Patchbay) */}
          <section
            id="story"
            className="relative scroll-mt-20 border-t border-border"
          >
            <GridCrosshair position="tl" />
            <GridCrosshair position="tr" />
            <PatchbayStory />
          </section>

          {/* SPECTROGRAM (Variant 2 — Calibration Single Card + Quick-Snap Presets) */}
          <section
            id="evidence"
            className="relative scroll-mt-20 border-t border-border bg-card/45"
          >
            <GridCrosshair position="tl" />
            <GridCrosshair position="tr" />
            <div className="flex flex-col gap-3 border-b border-border px-5 py-12 sm:px-8 sm:py-14 lg:flex-row lg:items-end lg:justify-between">
              <h2 className="font-display text-3xl leading-[1.06] font-bold tracking-[-0.025em] text-balance text-foreground sm:text-4xl">
                Inspect the spectrum.
              </h2>
              <p className="max-w-[46ch] text-sm leading-relaxed text-muted-foreground sm:text-[15px]">
                Drag across the upper band of Thriller (18 to 22 kHz) to see
                where the 256 kbps MP3 cuts off and where the reconstructed FLAC
                estimates high-frequency detail.
              </p>
            </div>

            <figure className="px-5 py-8 sm:px-8 sm:py-10">
              <SingleSpectrogramCard variant="calibration" showPresets />
            </figure>

            <SamplePairsMatrix compact />
          </section>

          {/* INSTALL (Variant 2 — Full-Width Command Deck + Compact Hosted App Dock) */}
          <section
            id="try"
            className="relative scroll-mt-20 border-t border-border"
          >
            <GridCrosshair position="tl" />
            <GridCrosshair position="tr" />
            <div
              id="try-cli"
              className="scroll-mt-20 space-y-6 border-b border-border px-5 py-12 sm:px-8 sm:py-14"
            >
              <div className="flex flex-wrap items-end justify-between gap-4">
                <div className="space-y-2">
                  <h2 className="font-display text-3xl leading-[1.06] font-bold tracking-[-0.025em] text-foreground sm:text-4xl">
                    Install audioreconstructor
                  </h2>
                  <p className="max-w-[56ch] text-sm leading-relaxed text-muted-foreground sm:text-[15px]">
                    Run the local Rust-backed ONNX engine offline on macOS,
                    Linux, or Windows.
                  </p>
                </div>
                <InstallMetaRow />
              </div>
              <CleanInstallTerminal layout="deck" />
            </div>

            <div className="bg-card/55 px-5 py-8 sm:px-8 sm:py-10">
              <HostedAppLedgerCard compact />
            </div>
          </section>
        </div>
      </main>

      {/* MONUMENTAL INTERACTIVE AURORA + EXTRACTED LOGO EMBLEM FOOTER */}
      <InteractiveAuroraFooter />
    </div>
  )
}
