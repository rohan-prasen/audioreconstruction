"use client"

import * as React from "react"
import {
  motion,
  useMotionTemplate,
  useScroll,
  useSpring,
  useTransform,
  type MotionValue,
} from "motion/react"
import Prism from "@workspace/ui/components/Prism"
import { useReducedMotion } from "@workspace/ui/hooks/use-reduced-motion"

import {
  PrecisionCableSvg,
  PrecisionDacSvg,
  PrecisionHiFiSvg,
  PrecisionPhoneSvg,
  PrecisionSleeveBackSvg,
  PrecisionSleeveFrontSvg,
  PrecisionSparkSvg,
  PrecisionVinylSvg,
} from "@/components/story-precision-art"
import { LISTENING_SCENES } from "@/lib/site"
import { useAnimationPaused } from "@/components/landing-interactive"

const RECORD_SCENE = LISTENING_SCENES[0]
const ON_THE_GO_CHARS = Array.from("On the go")
const PRISM_BRAND_COLORS = ["#f0a024", "#d94e1f", "#6d28d9"]

function useViewportWidth() {
  const [vw, setVw] = React.useState(1280)

  React.useEffect(() => {
    const update = () => setVw(window.innerWidth || 1280)
    update()
    window.addEventListener("resize", update, { passive: true })
    return () => window.removeEventListener("resize", update)
  }, [])

  return vw
}

/**
 * Scroll-driven staggered letter reveal + Signal Amber underline for "On the go".
 */
function OnTheGoPayoff({ progress }: { progress: MotionValue<number> }) {
  const underlineLength = useTransform(progress, [4.65, 4.94], [0, 1])

  return (
    <div className="inline-flex flex-col items-center">
      <span className="sr-only">On the go</span>
      <div
        className="flex items-baseline font-display text-3xl font-bold tracking-[-0.03em] sm:text-5xl"
        aria-hidden="true"
      >
        {ON_THE_GO_CHARS.map((char, idx) => (
          <PayoffLetter
            key={`${char}-${idx}`}
            char={char}
            index={idx}
            total={ON_THE_GO_CHARS.length}
            progress={progress}
          />
        ))}
      </div>
      <svg
        viewBox="0 0 220 10"
        fill="none"
        className="mt-2 h-2.5 w-44 sm:w-56"
        aria-hidden="true"
      >
        <motion.path
          d="M 4 5 H 216"
          stroke="#e5951a"
          strokeWidth="2.6"
          strokeLinecap="round"
          style={{ pathLength: underlineLength }}
        />
      </svg>
    </div>
  )
}

function PayoffLetter({
  char,
  index,
  total,
  progress,
}: {
  char: string
  index: number
  total: number
  progress: MotionValue<number>
}) {
  const step = 0.20 / total
  const start = 4.55 + index * step
  const end = start + 0.16
  const opacity = useTransform(progress, [start, end], [0, 1])
  const y = useTransform(progress, [start, end], [14, 0])

  return (
    <motion.span style={{ opacity, y }} className="inline-block whitespace-pre">
      {char}
    </motion.span>
  )
}

function PrecisionPointer({
  direction = "down-right",
  className,
}: {
  direction?: "down-right" | "down-left"
  className?: string
}) {
  return (
    <svg
      viewBox="0 0 48 44"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      {direction === "down-right" ? (
        <path
          d="M 8 6 V 24 Q 8 34 18 34 H 40 M 34 28 L 41 34 L 34 40"
          stroke="#e5951a"
          strokeWidth="1.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      ) : (
        <path
          d="M 40 6 V 24 Q 40 34 30 34 H 8 M 14 28 L 7 34 L 14 40"
          stroke="#e5951a"
          strokeWidth="1.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      )}
    </svg>
  )
}

/**
 * Braided Stereo Pair Scroll Slider — mirrors the signature Silk Mask Wipe
 * stereo cable along the bottom edge of the Story Film, sweeping smoothly
 * from 0% to 100% as the visitor scrolls through all three acts.
 */
function BraidedScrollSlider({
  progress,
  opacity,
}: {
  progress: MotionValue<number>
  opacity: MotionValue<number>
}) {
  const rightInsetPct = useTransform(progress, [1, 7], [100, 0])
  const clipPath = useMotionTemplate`inset(-12px ${rightInsetPct}% -12px 0)`

  return (
    <motion.div
      aria-hidden="true"
      style={{ opacity }}
      className="pointer-events-none absolute inset-x-5 bottom-4 z-50 mx-auto max-w-[780px] sm:inset-x-10 sm:bottom-6"
    >
      <div className="h-7 w-full">
        <svg
          viewBox="0 0 1100 32"
          preserveAspectRatio="none"
          className="h-full w-full overflow-visible"
        >
          <defs>
            <linearGradient
              id="film-wire-primary"
              x1="0%"
              y1="0%"
              x2="100%"
              y2="0%"
            >
              <stop offset="0%" stopColor="var(--signal)" stopOpacity="0.45" />
              <stop offset="50%" stopColor="var(--signal)" stopOpacity="1" />
              <stop
                offset="100%"
                stopColor="var(--signal)"
                stopOpacity="0.9"
              />
            </linearGradient>
            <linearGradient
              id="film-wire-secondary"
              x1="0%"
              y1="0%"
              x2="100%"
              y2="0%"
            >
              <stop
                offset="0%"
                stopColor="var(--foreground)"
                stopOpacity="0.2"
              />
              <stop
                offset="60%"
                stopColor="var(--signal)"
                stopOpacity="0.65"
              />
              <stop
                offset="100%"
                stopColor="var(--signal)"
                stopOpacity="0.4"
              />
            </linearGradient>
          </defs>
          {/* Resting braided stereo tracks */}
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
          {/* Scroll-driven glowing stereo wipe */}
          <motion.g style={{ clipPath }}>
            <path
              d="M 0 16 C 180 29, 370 3, 550 16 C 730 29, 920 3, 1100 16"
              fill="none"
              stroke="url(#film-wire-secondary)"
              strokeLinecap="round"
              className="patchbay-wire-secondary"
            />
            <path
              d="M 0 16 C 180 3, 370 29, 550 16 C 730 3, 920 29, 1100 16"
              fill="none"
              stroke="url(#film-wire-primary)"
              strokeLinecap="round"
              className="patchbay-wire-primary"
            />
          </motion.g>
        </svg>
      </div>
    </motion.div>
  )
}

/**
 * Reduced-motion static fallback: renders all three Signal Amber illustrated
 * story beats in normal vertical page flow inside the container — zero zoom
 * or sticky pinning.
 */
function ReducedMotionStory() {
  return (
    <div className="[--background:#050507] [--border:rgba(255,255,255,0.16)] [--card:#0d0e12] [--foreground:#fafafa] [--muted-foreground:rgba(255,255,255,0.82)] [--signal:#fbbf24] [--story-surface:#0b0c10] divide-y divide-border bg-[#050507] text-[#fafafa]">
      {/* Beat 1: The record */}
      <article
        id="scene-dance-floor"
        className="scroll-mt-24 px-5 py-14 sm:px-10 sm:py-16"
      >
        <div className="mx-auto grid max-w-[960px] items-center gap-10 md:grid-cols-12">
          <div className="flex items-center justify-center md:col-span-6">
            <div className="relative flex w-full max-w-[360px] items-center">
              <div className="relative z-10 w-[58%]">
                <PrecisionSleeveBackSvg className="absolute inset-0 h-full w-full" />
                <PrecisionSleeveFrontSvg className="relative h-full w-full" />
              </div>
              <div className="-ml-[11%] w-[53%]">
                <PrecisionVinylSvg className="h-full w-full" />
              </div>
            </div>
          </div>

          <div className="space-y-3 md:col-span-6">
            <h3 className="font-display text-2xl leading-[1.12] font-bold tracking-[-0.02em] sm:text-3xl">
              {RECORD_SCENE.heading}
            </h3>
            <p className="text-sm leading-relaxed text-muted-foreground sm:text-base">
              {RECORD_SCENE.body}
            </p>
            <p className="pt-2 font-mono text-xs text-signal">
              {RECORD_SCENE.detail}
            </p>
          </div>
        </div>
      </article>

      {/* Beat 2: On the go */}
      <article
        id="scene-metro"
        className="scroll-mt-24 px-5 py-14 sm:px-10 sm:py-16"
      >
        <div className="mx-auto flex max-w-[900px] flex-col items-center gap-8 text-center">
          <p className="font-display text-xl font-bold tracking-[-0.02em] sm:text-2xl">
            You&rsquo;ve got MP3s. Take your music with you.
          </p>

          <figure className="flex w-full max-w-[430px] flex-col items-center gap-4">
            <div className="flex w-full items-center justify-center">
              <PrecisionDacSvg className="relative z-10 -mr-[4%] w-[46%]" />
              <div className="relative aspect-[258/150] w-[54%]">
                <PrecisionPhoneSvg className="absolute top-1/2 left-1/2 w-[58.14%] -translate-x-1/2 -translate-y-1/2 rotate-90" />
              </div>
            </div>
            <figcaption className="text-sm text-muted-foreground">
              Play your reconstructed FLAC through me.
            </figcaption>
          </figure>

          <p className="font-display text-3xl font-bold tracking-[-0.03em] sm:text-4xl">
            On the go
          </p>
        </div>
      </article>

      {/* Beat 3: Back home */}
      <article
        id="scene-home"
        className="scroll-mt-24 px-5 py-14 sm:px-10 sm:py-16"
      >
        <div className="mx-auto flex max-w-[920px] flex-col items-center gap-8">
          <p className="text-center font-display text-xl font-bold tracking-[-0.02em] sm:text-2xl">
            I need a good audio source to sound my best.
          </p>

          <div className="flex w-full max-w-[680px] items-center justify-center">
            <div className="relative w-full max-w-[580px]">
              <PrecisionHiFiSvg staticSound className="w-[74%]" />
              <div className="pointer-events-none absolute top-[37%] left-[63%] w-[40%]">
                <PrecisionCableSvg className="w-full" />
              </div>
            </div>
          </div>

          <div className="max-w-[46ch] space-y-2 text-center">
            <p className="font-display text-xl leading-snug font-bold tracking-[-0.02em] text-balance sm:text-2xl">
              Play the FLAC you made with AudioReconstruction on your home{" "}
              <span className="whitespace-nowrap">hi-fi, too.</span>
            </p>
            <p className="text-xs text-muted-foreground sm:text-sm">
              AudioReconstruction reconstructs the audio. Your DAC and hi-fi
              play it.
            </p>
          </div>
        </div>
      </article>
    </div>
  )
}

export function StoryFilm() {
  const reducedMotion = useReducedMotion()
  const paused = useAnimationPaused()

  return reducedMotion || paused ? <ReducedMotionStory /> : <AnimatedStoryFilm />
}

function AnimatedStoryFilm() {
  const vw = useViewportWidth()
  const isMobile = vw < 768

  const runwayRef = React.useRef<HTMLDivElement>(null)
  const { scrollYProgress } = useScroll({
    target: runwayRef,
    offset: ["start start", "end end"],
  })

  // Each whole number is a resting frame, one viewport of travel apart.
  // Continuous scroll (via the page's Lenis instance) drives this directly —
  // no discrete wheel/touch/keyboard stop-snapping.
  const beat = useTransform(scrollYProgress, [0, 1], [0, 8])
  const s = useSpring(beat, { stiffness: 145, damping: 27, mass: 1 })

  const xInsetClosed = vw > 1160 ? (vw - 1160) / 2 + 20 : vw >= 640 ? 24 : 16
  const camera = [0, 0.92, 7.45, 7.95]
  const frameInsetX = useTransform(s, camera, [xInsetClosed, 0, 0, xInsetClosed])
  const frameInsetTop = useTransform(s, camera, isMobile ? [84, 0, 0, 84] : [88, 0, 0, 88])
  const frameInsetBottom = useTransform(s, camera, isMobile ? [24, 0, 0, 24] : [36, 0, 0, 36])
  const frameRadius = useTransform(s, camera, [16, 0, 0, 16])
  const frameBorderOpacity = useTransform(s, camera, [1, 0, 0, 1])
  const stageScale = useTransform(s, camera, [0.92, 1, 1, 0.92])
  const clipPath = useMotionTemplate`inset(${frameInsetTop}px ${frameInsetX}px ${frameInsetBottom}px ${frameInsetX}px round ${frameRadius}px)`

  // 2. The disc slides out while the listening-room copy fades in.
  const record = [1.04, 1.32, 2.04, 2.35]
  const act1Opacity = useTransform(s, record, [0, 1, 1, 0])
  const act1Y = useTransform(s, record, [22, 0, 0, -14])
  const act1Scale = useTransform(s, [1.04, 1.4], [0.96, 1])
  const act1PointerEvents = useTransform(s, v => v >= 1.04 && v < 2.35 ? "auto" : "none")
  const recordPullX = useTransform(s, [1.18, 1.83], isMobile ? [0, 162] : [0, 424])
  const recordRotate = useTransform(s, [1.18, 1.83], [0, 56])
  const recordCopyOpacity = useTransform(s, [1.32, 1.96], [0, 1])
  const recordCopyY = useTransform(s, [1.32, 1.96], [16, 0])

  // 3–5. Introduce the phone, bring in the DAC, then seat its connector.
  const act2Opacity = useTransform(s, [2.35, 2.82, 5.04, 5.35], [0, 1, 1, 0])
  const act2PointerEvents = useTransform(s, v => v >= 2.35 && v < 5.35 ? "auto" : "none")
  const phoneIntroY = useTransform(s, [2.35, 2.9], [24, 0])
  const phonePromptOpacity = useTransform(s, [2.4, 2.94, 4.2, 4.65], [0, 1, 1, 0.45])
  const dacEnterOpacity = useTransform(s, [3.1, 3.78], [0, 1])
  const dacCalloutOpacity = useTransform(s, [3.2, 3.9, 4.2, 4.65], [0, 1, 1, 0.45])
  const dacCalloutY = useTransform(s, [3.2, 3.9], [12, 0])
  const dacSlideX = useTransform(s, [3.1, 3.85, 4.04, 4.54], [-210, -108, -108, 0])
  const phoneRotate = useTransform(s, [4.04, 4.54], [0, 90])
  const phoneShiftX = useTransform(s, [4.04, 4.54], [32, 0])
  const tableLineScaleX = useTransform(s, [4.1, 4.54], [0, 1])
  const usbSparkOpacity = useTransform(s, [4.51, 4.58, 4.78], [0, 1, 0])
  const usbSparkScale = useTransform(s, [4.51, 4.72], [0.6, 1.15])
  const payoffOpacity = useTransform(s, [4.54, 4.74], [0, 1])

  // 6–8. Establish the hi-fi, connect the jack, then leave just the Prism.
  const home = [5.35, 5.88, 7.05, 7.43]
  const act3Opacity = useTransform(s, home, [0, 1, 1, 0])
  const act3Y = useTransform(s, home, [18, 0, 0, -16])
  const act3Scale = useTransform(s, [7.05, 7.43], [1, 0.96])
  const act3PointerEvents = useTransform(s, v => v >= 5.35 && v < 7.43 ? "auto" : "none")
  const hifiEnterY = useTransform(s, [5.35, 5.88], [22, 0])
  const hifiPromptOpacity = useTransform(s, [5.45, 5.92], [0, 1])
  const cableOpacity = useTransform(s, [6.08, 6.3], [0, 1])
  const cablePathLength = useTransform(s, [6.15, 6.57], [0.18, 1])
  const cablePlugX = useTransform(s, [6.15, 6.57], [116, 0])
  const hifiSparkOpacity = useTransform(s, [6.54, 6.61, 6.78], [0, 1, 0])
  const hifiSoundOpacity = useTransform(s, [6.57, 6.82], [0, 1])
  const takeawayOpacity = useTransform(s, [6.57, 6.94], [0, 1])
  const takeawayY = useTransform(s, [6.57, 6.94], [16, 0])
  const chromeOpacity = useTransform(s, [1.04, 1.32, 7.05, 7.43], [0, 1, 1, 0])

  return (
    <div
      ref={runwayRef}
      className="relative h-[900svh] w-full"
    >
      {/* Semantic in-page anchor targets at each Act's natural scroll offset */}
      <span
        id="scene-dance-floor"
        aria-hidden="true"
        className="pointer-events-none absolute top-[200svh] left-0 h-px w-px scroll-mt-4"
      />
      <span
        id="scene-metro"
        aria-hidden="true"
        className="pointer-events-none absolute top-[500svh] left-0 h-px w-px scroll-mt-4"
      />
      <span
        id="scene-home"
        aria-hidden="true"
        className="pointer-events-none absolute top-[700svh] left-0 h-px w-px scroll-mt-4"
      />

      {/* Sticky full-viewport stage breaking out of the 1160px container, strictly under SiteHeader (z-50) */}
      <div className="sticky top-0 z-30 ml-[calc(50%-50vw)] h-svh w-screen overflow-hidden">
        {/* Camera Zoom Frame powered by React Bits Prism — always black stage + white ink */}
        <motion.div
          style={{ clipPath }}
          className="[--background:#050507] [--border:rgba(255,255,255,0.16)] [--card:#0d0e12] [--foreground:#fafafa] [--muted-foreground:rgba(255,255,255,0.84)] [--signal:#fbbf24] [--story-surface:#0b0c10] relative h-full w-full bg-[#050507] text-[#fafafa]"
        >
          {/* React Bits Prism Background (midground brand palette matching Hero GradientASCII + Footer Aurora) */}
          <div aria-hidden="true" className="pointer-events-none absolute inset-0">
            <div className="h-full w-full opacity-90">
              <Prism
                colors={PRISM_BRAND_COLORS}
                animationType="rotate"
                timeScale={0.5}
                height={3.5}
                baseWidth={5.5}
                scale={3.6}
                hueShift={0}
                colorFrequency={1.15}
                noise={0}
                glow={0.78}
                saturation={1.2}
                hoverStrength={2}
                inertia={0.05}
                resolution={0.5}
                interactive={true}
                intro={true}
                lightMode={false}
              />
            </div>
            {/* Balanced studio legibility vignette so white hardware art & copy stay crisp */}
            <div
              className="absolute inset-0"
              style={{
                background:
                  "radial-gradient(ellipse 78% 68% at 50% 45%, rgba(5, 5, 7, 0.28) 0%, rgba(5, 5, 7, 0.48) 72%, rgba(5, 5, 7, 0.76) 100%)",
              }}
            />
          </div>

          {/* Container border hairline visible only during zoom-in and pullback */}
          <motion.div
            aria-hidden="true"
            style={{
              opacity: frameBorderOpacity,
              left: frameInsetX,
              right: frameInsetX,
              top: frameInsetTop,
              bottom: frameInsetBottom,
              borderRadius: frameRadius,
            }}
            className="pointer-events-none absolute z-40 border border-border"
          />

          {/* Inner artwork & copy canvas with safe top padding so SiteHeader is never covered */}
          <motion.div
            style={{ scale: stageScale }}
            className="relative mx-auto flex h-full w-full max-w-[1180px] flex-col justify-center px-5 pt-22 pb-16 sm:px-10 sm:pt-24 sm:pb-20"
          >
            {/* ============================================================ */}
            {/*  ACT 1: THE RECORD (Larger 310px Sleeve + 286px Vinyl)       */}
            {/* ============================================================ */}
            <motion.div
              style={{
                opacity: act1Opacity,
                y: act1Y,
                scale: act1Scale,
                pointerEvents: act1PointerEvents,
              }}
              className="absolute inset-0 flex flex-col justify-center px-5 pt-22 pb-18 sm:px-10 sm:pt-24"
            >
              <div className="mx-auto flex w-full max-w-[980px] flex-col items-center gap-7 sm:gap-9">
                <div className="relative mx-auto h-[210px] w-[360px] sm:h-[324px] sm:w-[800px]">
                  <div className="absolute top-1/2 left-1 z-10 h-[196px] w-[196px] -translate-y-1/2 sm:left-14 sm:h-[310px] sm:w-[310px]">
                    <PrecisionSleeveBackSvg className="h-full w-full" />
                  </div>

                  <motion.div
                    style={{ x: recordPullX, rotate: recordRotate }}
                    className="absolute top-1/2 left-3 z-20 h-[182px] w-[182px] -translate-y-1/2 sm:left-16 sm:h-[288px] sm:w-[288px]"
                  >
                    <PrecisionVinylSvg className="h-full w-full" />
                  </motion.div>

                  <div className="absolute top-1/2 left-1 z-30 h-[196px] w-[196px] -translate-y-1/2 sm:left-14 sm:h-[310px] sm:w-[310px]">
                    <PrecisionSleeveFrontSvg className="h-full w-full" />
                  </div>
                </div>

                {/* Listening-room copy appears as the record opens */}
                <motion.div
                  style={{ opacity: recordCopyOpacity, y: recordCopyY }}
                  className="mx-auto max-w-[60ch] space-y-2.5 text-center [text-shadow:0_2px_18px_rgba(5,5,7,0.88)] sm:space-y-3"
                >
                  <h3 className="font-display text-2xl leading-[1.1] font-bold tracking-[-0.025em] sm:text-3xl">
                    {RECORD_SCENE.heading}
                  </h3>
                  <p className="text-sm leading-relaxed text-muted-foreground sm:text-base">
                    {RECORD_SCENE.body}
                  </p>
                  <p className="pt-1 font-mono text-xs text-signal">
                    {RECORD_SCENE.detail}
                  </p>
                </motion.div>
              </div>
            </motion.div>

            {/* ============================================================ */}
            {/*  ACT 2: ON THE GO (Bigger Phone + Machined USB-C DAC)        */}
            {/* ============================================================ */}
            <motion.div
              style={{ opacity: act2Opacity, pointerEvents: act2PointerEvents }}
              className="absolute inset-0 flex flex-col justify-center px-5 pt-22 pb-18 sm:px-10 sm:pt-24"
            >
              <div className="mx-auto flex w-full max-w-[980px] flex-col items-center gap-4 sm:gap-5">
                <div className="grid w-full max-w-[820px] grid-cols-1 items-end gap-3 sm:grid-cols-2 sm:gap-8">
                  <motion.div
                    style={{ opacity: dacCalloutOpacity, y: dacCalloutY }}
                    className="order-2 flex flex-col items-center text-center sm:order-1 sm:items-start sm:text-left"
                  >
                    <p className="max-w-[28ch] text-sm leading-snug font-medium text-muted-foreground sm:text-base">
                      &ldquo;Play your reconstructed FLAC through me.&rdquo;
                    </p>
                    <PrecisionPointer
                      direction="down-right"
                      className="mt-1 hidden h-8 w-8 opacity-85 sm:block"
                    />
                  </motion.div>

                  <motion.div
                    style={{ opacity: phonePromptOpacity }}
                    className="order-1 flex flex-col items-center text-center sm:order-2 sm:items-end sm:text-right"
                  >
                    <p className="max-w-[24ch] font-display text-xl leading-tight font-bold tracking-[-0.02em] sm:text-2xl">
                      You&rsquo;ve got MP3s. Take your music with you.
                    </p>
                    <PrecisionPointer
                      direction="down-left"
                      className="mt-1 hidden h-8 w-8 opacity-85 sm:block"
                    />
                  </motion.div>
                </div>

                {/* Larger Exact-Coordinate Mechanical Stage (1.14x on desktop, 0.54x on mobile) */}
                <div className="relative flex h-[190px] w-full items-center justify-center sm:h-[326px]">
                  <div className="relative h-[290px] w-[740px] shrink-0 origin-center scale-[0.52] min-[420px]:scale-[0.58] sm:scale-95 md:scale-[1.12]">
                    <motion.div
                      aria-hidden="true"
                      style={{ scaleX: tableLineScaleX }}
                      className="pointer-events-none absolute top-[224px] left-[50px] h-px w-[640px] origin-center bg-border"
                    />

                    <motion.div
                      style={{
                        opacity: dacEnterOpacity,
                        x: dacSlideX,
                      }}
                      className="absolute top-[111px] left-[176px] z-20 h-[68px] w-[220px]"
                    >
                      <PrecisionDacSvg className="h-full w-full" />
                    </motion.div>

                    <motion.div
                      style={{
                        y: phoneIntroY,
                        x: phoneShiftX,
                        rotate: phoneRotate,
                      }}
                      className="absolute top-[16px] left-[425px] z-10 h-[258px] w-[150px] origin-center"
                    >
                      <PrecisionPhoneSvg className="h-full w-full" />
                    </motion.div>

                    <motion.div
                      style={{
                        opacity: usbSparkOpacity,
                        scale: usbSparkScale,
                      }}
                      className="pointer-events-none absolute top-[117px] left-[355px] z-30 h-14 w-14"
                    >
                      <PrecisionSparkSvg className="h-full w-full" />
                    </motion.div>
                  </div>
                </div>

                <motion.div
                  style={{ opacity: payoffOpacity }}
                  className="min-h-[60px] pt-1 text-center sm:min-h-[76px]"
                >
                  <OnTheGoPayoff progress={s} />
                </motion.div>
              </div>
            </motion.div>

            {/* ============================================================ */}
            {/*  ACT 3: BACK HOME (Bigger Hi-Fi + Gold-Plated 3.5 mm Cable)  */}
            {/* ============================================================ */}
            <motion.div
              style={{
                opacity: act3Opacity,
                y: act3Y,
                scale: act3Scale,
                pointerEvents: act3PointerEvents,
              }}
              className="absolute inset-0 flex flex-col justify-center px-5 pt-22 pb-18 sm:px-10 sm:pt-24"
            >
              <div className="mx-auto flex w-full max-w-[980px] flex-col items-center gap-5 sm:gap-7">
                <motion.div
                  style={{ opacity: hifiPromptOpacity }}
                  className="w-full max-w-[780px] text-center sm:text-left"
                >
                  <p className="inline-block max-w-[30ch] font-display text-xl leading-tight font-bold tracking-[-0.02em] sm:text-2xl">
                    &ldquo;I need a good audio source to sound my best.&rdquo;
                  </p>
                </motion.div>

                {/* Larger Exact-Coordinate Hi-Fi Stage (1.14x on desktop) */}
                <div className="relative flex h-[185px] w-full items-center justify-center sm:h-[312px]">
                  <div className="relative h-[270px] w-[660px] shrink-0 origin-center scale-[0.55] min-[420px]:scale-[0.61] sm:scale-95 md:scale-[1.14]">
                    <motion.div
                      style={{ y: hifiEnterY }}
                      className="absolute top-0 left-0 z-10 h-[270px] w-[420px]"
                    >
                      <PrecisionHiFiSvg
                        soundOpacity={hifiSoundOpacity}
                        className="h-full w-full"
                      />
                    </motion.div>

                    <motion.div
                      style={{
                        opacity: cableOpacity,
                        x: cablePlugX,
                      }}
                      className="absolute top-[100px] left-[356px] z-20 h-[110px] w-[260px]"
                    >
                      <PrecisionCableSvg
                        pathProgress={cablePathLength}
                        className="h-full w-full"
                      />
                    </motion.div>

                    <motion.div
                      style={{ opacity: hifiSparkOpacity }}
                      className="pointer-events-none absolute top-[128px] left-[350px] z-30 h-14 w-14"
                    >
                      <PrecisionSparkSvg className="h-full w-full" />
                    </motion.div>
                  </div>
                </div>

                <motion.div
                  style={{ opacity: takeawayOpacity, y: takeawayY }}
                  className="mx-auto max-w-[44ch] space-y-2 text-center [text-shadow:0_2px_18px_rgba(5,5,7,0.88)]"
                >
                  <p className="font-display text-xl leading-snug font-bold tracking-[-0.02em] text-balance sm:text-[1.75rem]">
                    Play the FLAC you made with AudioReconstruction on your home{" "}
                    <span className="whitespace-nowrap">hi-fi, too.</span>
                  </p>
                  <p className="text-xs text-muted-foreground sm:text-sm">
                    AudioReconstruction reconstructs the audio. Your DAC and
                    hi-fi play it.
                  </p>
                </motion.div>
              </div>
            </motion.div>

            {/* Bottom Scroll Indicator: Signature Braided Stereo Pair Silk Wipe Slider */}
            <BraidedScrollSlider progress={s} opacity={chromeOpacity} />
          </motion.div>
        </motion.div>
      </div>
    </div>
  )
}
