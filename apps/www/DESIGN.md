---
name: Audioreconstruction
description: Matte-obsidian hi-fi editorial design system for the Audioreconstruction public site (apps/www), pairing honest audio evidence with warm listening-room photography.
colors:
  bone-ink: "#f4f4f6"
  signal-amber: "#e5951a"
  brass-ember: "#b86414"
  aurora-indigo: "#46237a"
  obsidian-ground: "#07080a"
  spectrogram-well: "#070709"
  graphite-card: "#0c0d10"
  graphite-surface: "#111317"
  slate-panel: "#13151a"
  slate-hover: "#171a21"
  muted-slate: "#969ba6"
  hairline-border: "rgba(255, 255, 255, 0.085)"
  input-border: "rgba(255, 255, 255, 0.14)"
  destructive-red: "#e05a47"
  destructive-tint: "#f28b7d"
  light-paper: "#f6f4ef"
  light-card: "#fdfcf9"
  light-secondary: "#ece9e1"
  light-muted: "#edeae2"
  light-accent: "#e5e1d7"
  light-ink: "#0f1115"
  light-muted-ink: "#4f5561"
  light-signal-amber: "#b8660a"
  light-destructive: "#c43d2b"
  light-border: "rgba(15, 17, 21, 0.11)"
  light-input-border: "rgba(15, 17, 21, 0.15)"
typography:
  display:
    fontFamily: "\"Almarai\", Geist, system-ui, sans-serif"
    fontSize: "clamp(1.85rem, 3.2vw, 2.85rem)"
    fontWeight: 700
    lineHeight: 1.08
    letterSpacing: "-0.03em"
  headline:
    fontFamily: "\"Almarai\", Geist, system-ui, sans-serif"
    fontSize: "2.25rem"
    fontWeight: 700
    lineHeight: 1.08
    letterSpacing: "-0.025em"
  title:
    fontFamily: "\"Almarai\", Geist, system-ui, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 700
    lineHeight: 1.3
    letterSpacing: "-0.02em"
  body:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.625
    letterSpacing: "0em"
  label:
    fontFamily: "Geist Mono, ui-monospace, SFMono-Regular, monospace"
    fontSize: "0.75rem"
    fontWeight: 400
    lineHeight: 1.4
    letterSpacing: "-0.01em"
    fontFeature: "\"tnum\""
  code:
    fontFamily: "Geist Mono, ui-monospace, SFMono-Regular, monospace"
    fontSize: "0.8125rem"
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: "0em"
rounded:
  sm: "0.3rem"
  md: "0.425rem"
  lg: "0.5rem"
  xl: "0.7rem"
  2xl: "0.925rem"
  full: "9999px"
spacing:
  xs: "8px"
  sm: "12px"
  md: "16px"
  lg: "24px"
  xl: "32px"
  nav-height: "56px"
  section-sm: "80px"
  section-lg: "112px"
components:
  button-primary:
    backgroundColor: "{colors.bone-ink}"
    textColor: "{colors.obsidian-ground}"
    rounded: "{rounded.lg}"
    padding: "0 20px"
    height: "40px"
  button-primary-nav:
    backgroundColor: "transparent"
    textColor: "{colors.bone-ink}"
    rounded: "{rounded.md}"
    padding: "0 12px"
    height: "32px"
  button-download-mp3:
    backgroundColor: "{colors.obsidian-ground}"
    textColor: "{colors.bone-ink}"
    rounded: "{rounded.lg}"
    padding: "0 12px"
    height: "36px"
  button-download-flac:
    backgroundColor: "{colors.graphite-card}"
    textColor: "{colors.bone-ink}"
    rounded: "{rounded.lg}"
    padding: "0 12px"
    height: "36px"
  surface-card:
    backgroundColor: "{colors.graphite-card}"
    textColor: "{colors.bone-ink}"
    rounded: "{rounded.2xl}"
    padding: "24px"
  segmented-toggle:
    backgroundColor: "{colors.slate-panel}"
    textColor: "{colors.muted-slate}"
    rounded: "{rounded.lg}"
    padding: "2px"
  code-block:
    backgroundColor: "{colors.obsidian-ground}"
    textColor: "{colors.bone-ink}"
    rounded: "{rounded.xl}"
    padding: "12px 0"
  compare-slider-handle:
    backgroundColor: "{colors.obsidian-ground}"
    textColor: "{colors.bone-ink}"
    rounded: "{rounded.full}"
    size: "40px"
  theme-toggle:
    backgroundColor: "{colors.slate-panel}"
    textColor: "{colors.muted-slate}"
    rounded: "{rounded.lg}"
    padding: "0 10px"
    height: "32px"
---

# Design System: Audioreconstruction

## Overview

**Creative North Star: "The Matte-Obsidian Listening Room"**

Audioreconstruction (`apps/www`) pairs ultra-crisp matte-obsidian hi-fi minimalism with warm, grounded listening-room photography. The interface treats music and acoustic evidence with the restraint of a reference amplifier faceplate: a dark default ground lit only at the hero and footer horizons by a slow amber-indigo WebGL aurora, hairline-ruled graphite panels, high-contrast bone-white actions, and a single warm amber signal reserved for focus, harmonic accents, and reconstructed FLAC cues.

Density stays calm and scannable so the listener reaches real proof immediately. Above the fold, the promise ("Carry the MP3. Make the FLAC when you need it.") sits directly over a live split showcase combining a matched 256 kbps MP3 vs. reconstructed FLAC spectrogram slider with three everyday listening scenes (dance floor, metro with pocket USB-C DAC, and home stereo). The system ships dark by default (`defaultTheme="dark"` in `apps/www/components/theme-provider.tsx`) while preserving a full warm-paper light theme toggle (`ThemeToggle` and the `D` keyboard shortcut) that maintains WCAG 2.1 AA contrast across every surface and label.

This visual world explicitly refuses noisy AI-audio waveform gimmicks, decorative studio-rack knobs that imply specialist expertise is required, generic icon-card feature grids, and fabricated badges or testimonials.

**Key Characteristics:**
- Matte-obsidian dark default (`#07080a`) paired with a warm-paper light counterpart (`#f6f4ef`), both governed by CSS custom properties in `apps/www/app/globals.css`, with a feathered radial-blur View Transitions reveal (`triggerThemeReveal`) from header and footer theme toggles (`D` hotkey).
- Hero atmospheric field powered solely by warm brass/obsidian `@react-bits/GradientASCII` (`HeroAtmosphere`); interactive `@react-bits/Aurora` lives exclusively in the footer behind the monumental extracted geometric `BrandMark` emblem (`InteractiveAuroraFooter`).
- Shared primitives sourced exclusively from `@workspace/ui` (`@coss`, `@xevrion`, and `@react-bits` registries configured in `apps/www/components.json`).
- Honest, matched acoustic evidence (`CompareSlider` with `<figure>`/`<figcaption>`, `aria-describedby`, and dynamic `aria-valuetext` over identical-axis Spek spectrograms + downloadable MP3/FLAC clips) paired with warm photography of real listening setups.
- Continuous `1160px` architectural `border-x` hairline column with unified `px-5 sm:px-8` alignment and smooth `lenis` scrolling (`lerp: 0.12`, `anchors: { offset: -64 }`, `respectReducedMotion: true`).

## Colors

A dark matte-obsidian monochrome chassis anchored by bone-white primary ink, a disciplined warm amber signal, and a subtle indigo shader depth stop—mirrored cleanly onto warm editorial paper in light mode.

### Primary
- **Bone Ink** (`#f5f5f7` in `.dark`, `--foreground` / `--primary`): Primary display ink, body headings, and solid primary CTA background (`CossButton` default variant). On light mode (`:root`), inverts to **Light Ink** (`#111318`).
- **Signal Amber** (`#e5951a` in `.dark`, `--signal` / `--ring`): The system's single chromatic UI accent. Used for keyboard `:focus-visible` rings, text caret (`caret-color`), 28% text-selection wash (`color-mix(in srgb, var(--signal) 28%, transparent)`), the upper two harmonic bars in `BrandMark`, scene index numerals (`01`–`03`), CLI step numbers, terminal icon tint, and the subtle tint/border on Reconstructed FLAC download links (`border-signal/35 bg-signal/12`). Darkens to **Light Signal Amber** (`#b4690e`) in `:root` to preserve contrast on warm paper.

### Secondary
- **Aurora Indigo** (`#3a2166` hero / `#2f1b52` footer in dark mode; `#6b4fa1` in light mode): Used strictly as the secondary color stop in `HeroShader` and `FooterShader` (`@react-bits/SoftAurora`) and their radial-gradient fallback floor. Never applied to text, buttons, borders, or surface fills.

### Neutral
- **Obsidian Ground** (`#0b0c0e`, `--background` / `--primary-foreground` / `--signal-foreground`): Primary dark canvas, primary button text, and base behind translucent bars.
- **Spectrogram Well** (`#070709`): Dedicated deep black well behind the matched Spek spectrogram images in `HeroSpectrogramCompare` and `EvidenceSpectrogramExplorer` so the plot's dark noise floor blends seamlessly inside its rounded frame.
- **Graphite Card** (`#121418`, `--card`): Elevated container ground for the hero split showcase (`bg-card/90`), evidence figure, downloadable clip list, story image frames, and try-choice cards.
- **Graphite Surface** (`#14161a`, `--popover` / `--muted`): Popover surfaces and muted inset fills.
- **Slate Panel** (`#181b20`, `--secondary`): Inline `<code>` badges, segmented toggle track (`bg-secondary/70`), and the footer `ThemeToggle` pill (`bg-secondary/60`).
- **Slate Hover** (`#1b1e24`, `--accent`): Hover background for interactive strips (`hover:bg-accent/50`) and neutral download links (`hover:bg-accent`).
- **Muted Slate** (`#9a9ea8`, `--muted-foreground`): Secondary copy, nav links at rest, spectrogram axis captions, and metadata descriptions (meets WCAG AA on `#0b0c0e` and `#121418`).
- **Hairline Border & Input Border** (`rgba(255, 255, 255, 0.09)` `--border`, `rgba(255, 255, 255, 0.14)` `--input`): Crisp 1px structural dividers and control strokes.
- **Destructive Red & Tint** (`#e05a47` `--destructive`, `#f28b7d` `--destructive-foreground`): Reserved for error/destructive button variants in `@workspace/ui`.
- **Light Mode Neutral Set** (`:root`): **Light Paper** (`#f7f6f3` `--background`), **Light Card** (`#ffffff` `--card` / `--popover`), **Light Secondary** (`#eceae4` `--secondary`), **Light Muted** (`#eeece6` `--muted`), **Light Accent** (`#e8e4dc` `--accent`), **Light Ink** (`#111318` `--foreground` / `--primary`), **Light Muted Ink** (`#525763` `--muted-foreground`), **Light Destructive** (`#c43d2b`), **Light Border** (`rgba(17, 19, 24, 0.11)`), and **Light Input Border** (`rgba(17, 19, 24, 0.14)`).

### Named Rules
**The Signal Restraint Rule.** Signal Amber (`#e5951a` dark / `#b4690e` light) marks focus, harmonic cues, and reconstructed FLAC outputs only—never fill primary CTA buttons or large card surfaces with amber. Primary buttons stay monochrome Bone Ink on Obsidian Ground (or Light Ink on Light Paper).

**The Dual-Theme Parity Rule.** Every semantic surface, ink, border, focus ring, and shader stop must map through CSS custom properties (`:root` and `.dark`) or `useTheme()` so toggling themes preserves at least 4.5:1 contrast for body text and status labels in both modes.

## Typography

**Display Font:** `Almarai` (self-hosted WOFF2 at `apps/www/public/fonts/almarai-400-latin.woff2` and `apps/www/public/fonts/almarai-700-latin.woff2`, bound via `@font-face` and `--font-heading` / `.font-display`; fallback `Geist, system-ui, sans-serif`)
**Body Font:** `Geist` (self-hosted via the `geist` package, imported in `apps/www/src/layouts/Layout.astro` as `--font-geist-sans`, bound to `--font-sans`; fallback `system-ui, sans-serif`)
**Label/Mono Font:** `Geist Mono` (self-hosted via the `geist` package, imported in `apps/www/src/layouts/Layout.astro` as `--font-geist-mono`, bound to `--font-mono`; fallback `ui-monospace, SFMono-Regular, monospace`)

**Character:** Compact, geometric bold `Almarai` display headlines bring authoritative hardware-label solidity, paired with neutral `Geist` prose for effortless reading and crisp `Geist Mono` telemetry for frequencies, bitrates, file sizes, and shell commands.

### Hierarchy
- **Display** (`700`, `clamp(2.15rem, 3.8vw, 3.15rem)`, line-height `1.08`, tracking `-0.025em`): Hero `<h1>` only (`font-display`). Tight leading keeps the two-line promise unified above the showcase.
- **Headline** (`700`, `1.875rem` mobile / `2.25rem` `sm:`+, line-height `1.12`, tracking `-0.025em`, `text-balance`): Section `<h2>` headings across Story, Evidence, and Try sections.
- **Title** (`700`, `1.25rem`–`1.75rem`, line-height `1.3`, tracking `-0.02em`): Listening scene `<h3>` headings (`text-2xl sm:text-[1.75rem]`), choice card headings (`text-2xl`), and download list heading (`text-xl`).
- **Body** (`400`, `0.9375rem`–`1rem` / `15px`–`16px`, line-height `1.625` / `leading-relaxed`): Lead statements and editorial storytelling copy. Constrained to readable measures (`max-w-[34rem]` hero lead, `max-w-[50ch]` scene copy, `max-w-[60ch]`–`max-w-[62ch]` section intros).
- **Label** (`400`, `0.6875rem`–`0.75rem` / `11px`–`12px`, line-height `1.4`, `tabular-nums`): Spec strip (`tracking-[0.14em] uppercase`), scene indices (`01`–`03`), spectrogram axis notes, download file sizes, and hosted allowance figures.
- **Code** (`400`, `0.8125rem` / `13px`, line-height `1.5` / `leading-6`): Multi-file CLI `CodeBlock` panels, inline `<code>` pills (`12px`), and per-step copyable commands.

### Named Rules
**The Tabular Telemetry Rule.** Every numeric readout—bitrates, frequencies (`0–22 kHz`), timestamps (`0:00–5:57`), file sizes, allowances (`10 min / 24h`), and numbered scene or CLI steps—uses `Geist Mono` with `tabular-nums` so figures align cleanly and never jitter.

**The Self-Hosted Display Rule.** `Almarai` is served locally from `apps/www/public/fonts/` with `font-display: swap` rather than an external display stylesheet; never substitute a generic sans weight for `.font-display` headings.

## Layout

The page is built around a centered `1152px` (`max-w-6xl`) container with `20px` horizontal padding on mobile (`px-5`) expanding to `32px` on `sm:`+ (`sm:px-8`). A sticky `56px` (`h-14`) translucent navigation bar anchors the top edge.

- **Hero & Showcase:** Centered `768px` (`max-w-3xl`) headline and CTA stack (`pt-12 pb-16 sm:pt-16 sm:pb-20`), immediately followed by a `1024px` (`max-w-5xl`) split showcase panel (`lg:grid-cols-[1.08fr_1fr]`) placing the live spectrogram slider on the left and the three listening context strips on the right.
- **Editorial Story (`#story`):** Full-width sections separated by 1px `border-t border-border` dividers with generous vertical rhythm (`py-20 sm:py-28`). The three listening scenes stack with `space-y-16 sm:space-y-24` on a 12-column grid (`lg:grid-cols-12 lg:gap-12`): `7` columns for the `16:9` photograph, `5` columns for the heading, copy, and bottom-ruled detail strip. Scene `02` (The Metro) reverses column order on `lg:`+ (`lg:order-2` / `lg:order-1`) to vary scan rhythm.
- **Evidence (`#evidence`):** Subtle tonal band (`bg-card/35`) framing the full-width interactive `<figure>` spectrogram explorer (`p-5 sm:p-7`) and the stacked downloadable clip table (`divide-y divide-border`).
- **Choice Section (`#try`):** Asymmetric 12-column split (`gap-6 lg:grid-cols-12`) preserving the required `PRODUCT.md` order—**Choice 1 (Local CLI)** occupies `7` columns on the left, **Choice 2 (Hosted Web App)** occupies `5` columns on the right.
- **Breakpoints:** Standard Tailwind responsive breakpoints (`sm: 640px`, `md: 768px`, `lg: 1024px`). Primary nav links reveal at `md:`; two-column showcase, alternating editorial spreads, and 7/5 choice layout activate at `lg:`.

### Named Rules
**The Evidence-First Rhythm Rule.** Place concrete proof (the interactive spectrogram slider and listening strips) inside the opening hero band, and maintain generous `80px`–`112px` (`py-20 sm:py-28`) vertical breathing room separated by single 1px hairlines between major story sections.

## Elevation & Depth

`apps/www` is flat by default. Depth is communicated through stepped tonal surfaces (`#0b0c0e` ground → `#121418` card → `#181b20` secondary → `#1b1e24` hover) and 1px hairline borders rather than ambient card drop shadows.

Translucent layering is used sparingly where foreground geometry crosses scrolling content or the WebGL shader: the sticky header uses `bg-background/80 backdrop-blur-md` and the hero showcase uses `bg-card/90 backdrop-blur-sm`. Primary buttons and showcase/code cards explicitly suppress shadows (`shadow-none`).

### Shadow Vocabulary
- **Raised Control (`--shadow-raised`)** (`box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.1), 0 8px 24px -6px rgba(0, 0, 0, 0.65)` in `.dark`; `0 0 0 1px rgba(17, 19, 24, 0.08), 0 4px 16px -4px rgba(17, 19, 24, 0.12)` in `:root`): Reserved for floating interactive controls that sit directly over media—specifically the circular drag handle (and optional overlay tags) inside `@workspace/ui/components/compare-slider`.

### Named Rules
**The Hairline Over Shadow Rule.** Panels, cards, and primary buttons sit flat inside 1px `--border` hairlines (`shadow-none`). Reserve `--shadow-raised` strictly for floating controls that must detach visually from photographic or spectrogram imagery underneath.

## Shapes

Corner geometry derives mathematically from `--radius: 0.75rem` (`12px`) in `apps/www/app/globals.css`:
- Small (`--radius-sm`, `0.45rem` / `7.2px`): Compact micro-badges and small icon buttons.
- Medium (`--radius-md`, `0.6375rem` / `10.2px`): Segmented toggle buttons inside an `lg` track.
- Large (`--radius-lg`, `0.75rem` / `12px`): Primary `CossButton` actions, download links, theme toggle, and side-by-side spectrogram frames.
- Extra Large (`--radius-xl`, `1.0125rem` / `16.2px`): Nested containers inside `2xl` cards—hero spectrogram frame, listening strips, `CodeBlock`, CLI step list, and hosted allowance `<dl>`.
- Double Extra Large (`--radius-2xl`, `1.3125rem` / `21px`): Outer architectural containers—hero showcase panel, editorial `16:9` image frames, evidence figure, clip list, and choice cards.
- Full (`9999px`): Circular `CompareSlider` handle (`40px`), `CopyButton` hit circle (`32px` visible / `40px` hit target), floating `Copied` tooltip pill, and custom scrollbar thumb.

Media frames keep strict aspect integrity: `16:9` (`aspect-[16/9] object-cover`) for listening scene photographs and exact `640:346` (`aspect-[640/346] object-fill`) for matched Spek spectrograms so before/after axes align to the pixel.

The inline `BrandMark` (`18×18` SVG in `apps/www/app/page.tsx`) consists of five pill-rounded vertical bars (`rx="0.9"`): three lower bars in `currentColor` (`0.55`, `0.8`, `1.0` opacity) followed by two upper harmonic bars in `var(--signal)` (`1.0`, `0.75` opacity).

## Components

Every shared UI primitive is authored in `apps/ui/src/components/` (`@workspace/ui`) and consumed in `apps/www` via imports, backed by the `@coss`, `@xevrion`, and `@react-bits` registries in `apps/www/components.json`.

### Buttons
Tactile, crisp, and shadow-free, with generous keyboard focus indicators (`2px solid var(--ring)` with `2px` offset).
- **Shape:** Gently rounded rectangle (`0.75rem` / `12px` radius, `rounded-lg`).
- **Primary (`@coss` via `@workspace/ui/components/coss-button`):** Solid Bone Ink fill (`#f5f5f7`) with Obsidian Ground text (`#0b0c0e`) in dark mode (inverted in light mode), `font-semibold`, `shadow-none`. Used at `size="sm"` (`32px` height, `px-3.5`, `13px`) for header `open app`, and `size="lg"` (`40px`–`44px` height, `px-5` or `w-full`, `14px`) for `Give this a try?` and the hosted card `open app` button.
- **Hover / Focus:** `hover:bg-primary/90`, `data-pressed:bg-primary/90`, focus ring `2px` in `--ring` (`#e5951a` dark / `#b4690e` light). Coarse pointers expand hit target to at least `44px × 44px`.
- **Download Links (`#evidence`):** `36px` (`h-9`) inline links with `12px` horizontal padding (`px-3`), `12px` medium label, and mono `tabular-nums` file size. Neutral MP3 links use `border-border bg-background hover:bg-accent`; Reconstructed FLAC links pair a subtle Signal Amber tint (`border-signal/35 bg-signal/12 hover:bg-signal/20`) with a `text-signal` download icon.
- **Theme Toggle (`components/landing-interactive.tsx`):** Compact `32px` (`h-8`) pill (`rounded-lg border-border bg-secondary/60 px-2.5 text-xs`) switching between `Sun` ("Light") and `Moon` ("Dark") with global `D` hotkey support (ignored when typing in form fields).

### Cards / Containers
Flat matte architectural frames defined by 1px hairline borders and concentric inner radii.
- **Corner Style:** `21px` (`rounded-2xl`) outer frame, nesting `16.2px` (`rounded-xl`) inner blocks.
- **Background:** Graphite Card (`#121418`, or `bg-card/90 backdrop-blur-sm` over the hero shader) in dark mode; pure white (`#ffffff`) in light mode.
- **Shadow Strategy:** Flat (`shadow-none`), relying on 1px `--border` hairlines and subtle ground shifts (`bg-background/55`–`bg-background/80` inset wells).
- **Internal Padding:** `16px`–`24px` (`p-4 sm:p-6`) in the hero showcase; `20px`–`28px` (`p-5 sm:p-7`) on the evidence figure; `24px`–`32px` (`p-6 sm:p-8`) on choice cards.
- **Listening Context Strips:** Interactive horizontal anchors (`grid-cols-[1fr_132px] sm:grid-cols-[1fr_196px]`) pairing mono scene number + bold short title on the left with a `74px`-tall cropped scene photograph on the right (`group-hover:scale-[1.04]` over `300ms ease-out`, disabled under `prefers-reduced-motion`).

### Navigation
Quiet, single-row translucent utility bar that stays out of the hero's way while keeping `open app` reachable from anywhere on the page.
- **Structure:** Sticky `56px` (`h-14`) header with `border-b border-border bg-background/80 backdrop-blur-md`. Left: `BrandMark` + `Audioreconstruction` (`15px`, `font-semibold`, `tracking-tight`). Center (`md:flex`): `Story`, `Spectrogram`, `CLI` (`14px`, `text-muted-foreground hover:text-foreground`, `gap-7`). Right: `open app` `CossButton` (`size="sm"`). Includes an accessible `Skip to content` anchor (`sr-only focus:not-sr-only`).

### Matched Spectrogram Compare (`@xevrion` via `@workspace/ui/components/compare-slider`)
The primary proof instrument on the page, rendered both in the hero showcase (`HeroSpectrogramCompare`) and the full-width evidence section (`EvidenceSpectrogramExplorer`, which adds a `Drag compare` / `Side by side` segmented toggle).
- **Behavior:** Clips the `after` (Reconstructed FLAC) spectrogram over the `before` (256 kbps MP3) spectrogram at `aspect-[640/346]` inside a `#070709` well with `showTags={false}` and mono caption bars above.
- **Interaction & Motion:** Writes `clip-path` and `transform` directly to the DOM via `motion/react` `useMotionValue` (zero React re-renders during drag). Clicks and keyboard steps (`ArrowLeft`/`ArrowRight`/`ArrowUp`/`ArrowDown` at `5%` increments, `Home`/`End`) glide over `200ms` with `cubic-bezier(0.23, 1, 0.32, 1)`; `prefers-reduced-motion` jumps immediately. Touch drags enforce a `4px` horizontal slop (`touch-pan-y`) so vertical scrolling never fights the slider. The `40px` circular handle scales to `0.96` (`150ms ease-out`) while dragging and carries `--shadow-raised`.

### CLI Code Block & Copy Controls (`@xevrion` via `@workspace/ui/components/code-block` & `copy-button`)
Presents copyable installation and verification workflows inside Choice 1 (`CliInstallPanel`).
- **CodeBlock:** Tabbed `quickstart.sh` and `verify.sh` shell viewer (`rounded-xl border-border bg-background/80 shadow-none`, fixed `144px` scroll body). Active tab indicator animates via `motion/react` `layoutId` spring (`duration: 0.3, bounce: 0`; `0ms` when reduced motion is active). Panels crossfade with a `4px` blur swap (`200ms` enter / `150ms` exit, opacity-only when reduced motion is active). Sticky left line numbers (`tabular-nums`) and `light-dark()` OKLCH syntax highlighting (`oklch(0.5 0.14 285)` / `oklch(0.78 0.11 285)` keywords, `oklch(0.5 0.1 155)` / `oklch(0.8 0.1 155)` flags/strings).
- **CopyButton:** Paired with each individual CLI step (`01`, `02`, `03`). `32px` circle (`40px` hit target via `after:-inset-1`), `active:scale-[0.96]`, choreographed sheet-merge (`120ms`, `cubic-bezier(0.77, 0, 0.175, 1)`) followed by SVG checkmark path draw (`220ms`, `cubic-bezier(0.65, 0, 0.35, 1)`), floating pill tooltip (`150ms` enter / `100ms` exit, resets after `1600ms`), and `aria-live="polite"` status text.

### Atmospheric Shaders (`@react-bits/GradientASCII` & `@react-bits/Aurora`)
- **Hero (`HeroAtmosphere`):** Powered solely by `@workspace/ui/components/GradientASCII` in warm tube-amber / brass / matte obsidian (`["#e5951a", "#b86414", "#261d14", "#f3e3c6"]` dark, `["#b8660a", "#9c4d12", "#d8c3a5", "#e8a84a"]` light) spanning the upper hero band with pointer-transparent directional legibility veils (`pointer-events-none`) so cursor scramble and click waves remain interactive while preserving high text contrast on mobile and desktop.
- **Footer (`InteractiveAuroraFooter`):** Powered exclusively by `@workspace/ui/components/Aurora` paired with the extracted geometric-only `BrandMark` emblem mask (`/assets/brand/logo-emblem-mask.png`) lit by a cursor-tracked specular radial highlight. `Aurora` pauses automatically via `IntersectionObserver`, `visibilitychange`, and halts `requestAnimationFrame` cleanly after one static frame whenever `prefers-reduced-motion: reduce` is active (including runtime `matchMedia` changes).

## Do's and Don'ts

### Do:
- **Do** author every new shared UI primitive or styled control in `apps/ui/src/` (`@workspace/ui`) first and import it into `apps/www` rather than defining duplicate component code locally.
- **Do** preserve dark matte obsidian (`#0b0c0e`) as the default theme and verify any new token or control against both `.dark` and `:root` light-paper (`#f7f6f3`) for at least 4.5:1 WCAG 2.1 AA contrast.
- **Do** keep Signal Amber (`#e5951a` / `#b4690e`) scarce—use it for keyboard focus rings, caret/selection, `BrandMark` upper harmonics, numeric step markers, and subtle FLAC affordances only.
- **Do** render every spectrogram comparison on identical time, frequency (`0–22 kHz`), and intensity (`0 to −120 dB`) axes inside a `#070709` well with a text `<figcaption>` explaining what is visually encoded.
- **Do** pair every numeric metric, timestamp, file size, and index with `Geist Mono` and `tabular-nums`.
- **Do** honor `prefers-reduced-motion: reduce` across all transitions, image hover zooms, slider glides, code-block swaps, and WebGL shader pacing.

### Don't:
- **Don't** add generic AI-audio waveform animations, glowing equalizer bars, studio-mixer knobs, or generic 3-up icon-card grids.
- **Don't** apply `SoftAurora` or Aurora Indigo (`#3a2166`) behind dense body copy, cards, or interactive UI controls; keep the shader strictly to masked hero and footer horizons.
- **Don't** add ambient drop shadows to cards or primary buttons (`shadow-none` is intentional; only floating media controls like the `CompareSlider` handle use `--shadow-raised`).
- **Don't** fabricate testimonials, user counts, pricing tiers, or claims of exact lossless master recovery.
- **Don't** reorder the `#try` choices—Local CLI (`audioreconstructor`) always precedes the hosted `open app` path per `PRODUCT.md`.
