---
name: Audioreconstruction
description: Matte-obsidian hi-fi editorial design system for the Audioreconstruction public site (apps/www), pairing honest audio evidence with a warm amber-violet atmosphere.
colors:
  obsidian-ground: "#07080a"
  bone-ink: "#f4f4f6"
  graphite-card: "#0c0d10"
  graphite-surface: "#111317"
  slate-panel: "#13151a"
  slate-hover: "#171a21"
  muted-slate: "#969ba6"
  signal-amber: "#e5951a"
  destructive-red: "#e05a47"
  destructive-tint: "#f28b7d"
  hairline-border: "rgba(255, 255, 255, 0.085)"
  input-border: "rgba(255, 255, 255, 0.14)"
  aurora-violet: "#5b27b0"
  ascii-ember: "#d94e1f"
  light-paper: "#f6f4ef"
  light-ink: "#0f1115"
  light-card: "#fdfcf9"
  light-secondary: "#ece9e1"
  light-muted: "#edeae2"
  light-accent: "#e5e1d7"
  light-muted-ink: "#4f5561"
  light-signal-amber: "#9a5305"
  light-ring-amber: "#b8660a"
  light-destructive: "#c43d2b"
  light-border: "rgba(15, 17, 21, 0.11)"
  light-input-border: "rgba(15, 17, 21, 0.15)"
typography:
  display:
    fontFamily: "\"Almarai\", \"Geist\", system-ui, sans-serif"
    fontSize: "clamp(2.15rem, 4.1vw, 3.55rem)"
    fontWeight: 700
    lineHeight: 1.06
    letterSpacing: "-0.03em"
  headline:
    fontFamily: "\"Almarai\", \"Geist\", system-ui, sans-serif"
    fontSize: "1.875rem"
    fontWeight: 700
    lineHeight: 1.06
    letterSpacing: "-0.025em"
  title:
    fontFamily: "\"Almarai\", \"Geist\", system-ui, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 700
    lineHeight: 1.1
    letterSpacing: "-0.015em"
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
    letterSpacing: "0em"
    fontFeature: "\"tnum\""
rounded:
  sm: "0.3rem"
  md: "0.425rem"
  lg: "0.5rem"
  xl: "0.7rem"
  2xl: "0.925rem"
  full: "9999px"
spacing:
  gutter-mobile: "20px"
  gutter-desktop: "32px"
  header-height: "56px"
  section-y-sm: "48px"
  section-y-lg: "56px"
  container: "1160px"
components:
  button-primary:
    backgroundColor: "{colors.bone-ink}"
    textColor: "{colors.obsidian-ground}"
    rounded: "{rounded.md}"
    padding: "0 20px"
    height: "40px"
  button-primary-hover:
    backgroundColor: "color-mix(in srgb, {colors.bone-ink} 90%, transparent)"
  button-outline:
    backgroundColor: "transparent"
    textColor: "{colors.bone-ink}"
    rounded: "{rounded.md}"
    padding: "0 12px"
    height: "32px"
  icon-button:
    backgroundColor: "color-mix(in srgb, {colors.slate-panel} 65%, transparent)"
    textColor: "{colors.muted-slate}"
    rounded: "{rounded.md}"
    size: "32px"
  nav-link:
    backgroundColor: "transparent"
    textColor: "color-mix(in srgb, {colors.bone-ink} 85%, transparent)"
    padding: "0"
  nav-link-active:
    textColor: "{colors.bone-ink}"
  surface-card:
    backgroundColor: "{colors.graphite-card}"
    textColor: "{colors.bone-ink}"
    rounded: "{rounded.xl}"
    padding: "16px"
---

# Design System: Audioreconstruction

## Overview

**Creative North Star: "The Matte-Obsidian Listening Room"**

Audioreconstruction (`apps/www`, Astro + React islands) pairs ultra-crisp matte-obsidian hi-fi minimalism with a warm amber-violet atmosphere. The interface treats music and acoustic evidence with the restraint of a reference amplifier faceplate: a dark default ground (`#07080a`) lit only at the hero and footer horizons by interactive `GradientASCII`/`Aurora` WebGL shaders in warm brass, copper, and deep violet, hairline-ruled graphite panels, high-contrast bone-white actions, and a single warm amber signal reserved for focus, active state, and reconstructed-FLAC cues.

Density stays calm and scannable so the listener reaches real proof immediately. Above the fold, the promise ("Carry the MP3. Make the FLAC when you need it.") sits over a full-bleed interactive `GradientASCII` horizon, followed by a scroll-driven photographic story (`StoryFilm`/`ScrollImageStory`), matched MP3-vs-reconstructed-FLAC spectrogram comparisons (`CompareSlider`), and a two-path install section (local CLI first, hosted web app second). The system ships dark-only at the HTML level (`<html class="dark">` in `Layout.astro`) with a full warm-paper light theme available via `next-themes` + the header/footer `ThemeToggle`, each toggle driving a radial View Transitions reveal (`triggerThemeReveal`).

This visual world explicitly refuses noisy AI-audio waveform gimmicks, decorative studio-rack knobs, generic 3-up icon-card grids, and fabricated badges or testimonials.

**Key Characteristics:**
- Matte-obsidian dark default (`#07080a`) paired with a warm-paper light counterpart (`#f6f4ef`), both governed by CSS custom properties in `src/styles/global.css`.
- Hero atmosphere powered solely by warm-amber `GradientASCII` (`HeroAtmosphere`); footer atmosphere powered solely by violet-amber `Aurora` behind the extracted `ElectricLogo` emblem (`InteractiveAuroraFooter`).
- Shared primitives sourced exclusively from `@workspace/ui`, composed in `apps/www/src/components/`.
- Honest, matched acoustic evidence (`CompareSlider`, identical time/frequency/intensity axes, `<figure>`/`<figcaption>`) paired with a scroll-driven photographic listening story.
- Continuous `1160px` architectural container with unified `px-5 sm:px-8` alignment and Lenis smooth scrolling (`lerp: 0.12`, anchor-aware, `respectReducedMotion: true`).
- Every hover-driven micro-interaction is gated to real pointers (`@media (hover: hover) and (pointer: fine)`, enforced sitewide via a `@custom-variant hover`/`group-hover` override) so touch taps never get stuck mid-animation.

## Colors

A dark matte-obsidian monochrome chassis anchored by bone-white primary ink, a disciplined warm amber signal, and a deep violet/ember shader pair — mirrored cleanly onto warm editorial paper in light mode.

### Primary
- **Bone Ink** (`#f4f4f6` `.dark` `--foreground`/`--primary`): Primary display ink, body headings, solid primary CTA background (`CossButton` default variant), nav-link active color. Inverts to **Light Ink** (`#0f1115`) in `:root`.
- **Signal Amber** (`#e5951a` `.dark` `--signal`/`--ring`): The system's single chromatic UI accent. Used for `:focus-visible` rings, text caret, ~28% text-selection wash, the active-nav underline, CLI step numerals, terminal icon tint, and the tint/border on reconstructed-FLAC download links. Darkens to **Light Signal Amber** (`#9a5305`, with a distinct **Light Ring Amber** `#b8660a` for focus rings) in `:root` to preserve contrast on warm paper.

### Secondary
- **Aurora Violet** (`#5b27b0`/`#7946c4` hero horizon stops, `#5b27b0` footer `Aurora` stop; `#6d28d9` in light mode): The cool counterweight to Signal Amber. Defined as inline hex values in the `colors`/`colorStops` arrays passed to `GradientASCII` (`src/components/landing-interactive.tsx`, `HeroAtmosphere`) and `Aurora` (`InteractiveAuroraFooter`) — not a CSS custom property — used strictly inside those two shader components (never on text, buttons, or borders).
- **ASCII Ember** (`#d94e1f`): The warm mid-stop shared by both shaders, bridging amber and violet in the gradient. Same inline-array source as Aurora Violet above (`src/components/landing-interactive.tsx`).

### Neutral
- **Obsidian Ground** (`#07080a` `--background`): Primary dark canvas.
- **Graphite Card** (`#0c0d10` `--card`): Elevated container ground — install-step `PixelCard`s, spectrogram card, hosted-app card.
- **Graphite Surface** (`#111317` `--popover`): Popover/tooltip surfaces.
- **Slate Panel** (`#13151a` `--secondary`): Segmented-preset tracks, icon-button fill, footer utility bar details.
- **Slate Hover** (`#171a21` `--accent`): Hover background for interactive strips and download-link rows.
- **Muted Slate** (`#969ba6` `--muted-foreground`): Secondary copy, nav links at rest, spectrogram captions, metadata (WCAG AA on `#07080a` and `#0c0d10`).
- **Hairline Border & Input Border** (`rgba(255,255,255,0.085)` `--border`, `rgba(255,255,255,0.14)` `--input`): 1px structural dividers and control strokes.
- **Destructive Red & Tint** (`#e05a47` `--destructive`, `#f28b7d` `--destructive-foreground`): Reserved for error/destructive variants in `@workspace/ui`.
- **Light Mode Neutral Set** (`:root`): **Light Paper** (`#f6f4ef` `--background`), **Light Card** (`#fdfcf9` `--card`/`--popover`), **Light Secondary** (`#ece9e1` `--secondary`), **Light Muted** (`#edeae2` `--muted`), **Light Accent** (`#e5e1d7` `--accent`), **Light Muted Ink** (`#4f5561` `--muted-foreground`), **Light Destructive** (`#c43d2b`), **Light Border** (`rgba(15,17,21,0.11)`), **Light Input Border** (`rgba(15,17,21,0.15)`).

### Named Rules
**The Signal Restraint Rule.** Signal Amber marks focus, active state, and reconstructed-FLAC outputs only — never fill primary CTA buttons or large surfaces with amber. Primary buttons stay monochrome Bone Ink on Obsidian Ground (or Light Ink on Light Paper).

**The Dual-Theme Parity Rule.** Every semantic surface, ink, border, focus ring, and shader stop maps through CSS custom properties (`:root`/`.dark`) or `useTheme()` so toggling themes preserves at least 4.5:1 contrast for body text and status labels in both modes.

## Typography

**Display Font:** `Almarai` (self-hosted WOFF2 at `public/fonts/almarai-{400,700}-latin.woff2`, bound via `@font-face` in `src/styles/global.css` to `--font-heading`/`.font-display`; fallback `Geist, system-ui, sans-serif`).
**Body Font:** `Geist` (self-hosted variable WOFF2 at `public/fonts/geist-sans-variable.woff2`, bound in `src/layouts/Layout.astro` to `--font-geist-sans` → `--font-sans`).
**Label/Mono Font:** `Geist Mono` (self-hosted variable WOFF2 at `public/fonts/geist-mono-variable.woff2`, bound to `--font-geist-mono` → `--font-mono`).

**Character:** Compact, geometric bold `Almarai` display headlines bring authoritative hardware-label solidity, paired with neutral `Geist` prose for effortless reading and crisp `Geist Mono` telemetry for frequencies, bitrates, allowances, and shell commands.

### Hierarchy
- **Display** (`700`, `clamp(2.15rem, 4.1vw, 3.55rem)`, line-height `1.06`, tracking `-0.03em`): Hero `<h1>` only (`font-display`).
- **Headline** (`700`, `1.875rem` → `2.25rem` `sm:`, line-height `1.06`, tracking `-0.025em`, `text-balance`): Section `<h2>` headings (Evidence, Install).
- **Title** (`700`, `1rem`–`1.5rem`, line-height `1.1`–`1.3`, tracking `-0.015em`–`-0.02em`): Hosted-card and download-list `<h3>` headings.
- **Body** (`400`, `0.875rem`–`1rem`, line-height `1.625`/`leading-relaxed`): Lead statements and section intros, constrained to readable measures (`max-w-[46ch]`–`max-w-[62ch]`).
- **Label** (`400`, `0.6875rem`–`0.8125rem`, line-height `1.4`, `tabular-nums`): Spec strip, scene/CLI step numerals, spectrogram axis notes, file sizes, hosted-allowance figures.

### Named Rules
**The Tabular Telemetry Rule.** Every numeric readout — bitrates, frequencies (`0–22 kHz`), file sizes, allowances (`10 min / 24h`), numbered CLI steps — uses `Geist Mono` with `tabular-nums` so figures align cleanly and never jitter.

**The Self-Hosted Display Rule.** `Almarai` is served locally with `font-display: swap`; never substitute a generic sans weight for `.font-display` headings.

## Layout

The page is built around a centered `1160px` container with `20px` horizontal padding on mobile (`px-5`) expanding to `32px` on `sm:`+ (`sm:px-8`). A floating, pill-shaped liquid-glass navigation bar (`56px` / `h-14`) sits `12px` from the top edge (`top-3`), independent of the content container.

- **Hero:** Full-bleed interactive `GradientASCII` horizon sized to the viewport (`100svh` on `lg:`+), with the headline/CTA stack anchored to the bottom (`flex flex-col justify-end`).
- **Story (`#story`):** A `500svh` scroll-linked runway (`ScrollImageStory`) with a `sticky` stage — photographs and headline reveal are driven entirely by scroll progress, not discrete sections.
- **Evidence (`#evidence`) & Install (`#try`):** Both sit inside the shared `1160px` column, each opening with a heading row (`py-12 sm:py-14`) before its content.
- **Breakpoints:** Standard Tailwind breakpoints (`sm: 640px`, `lg: 1024px`). Primary nav reveals at `md:`; hero spec rail and asymmetric Install/evidence rows activate at `lg:`.

### Named Rules
**The Scroll-Reveal Parity Rule.** Below-fold static content (Evidence heading, spectrogram card, sample list, Install heading/terminal, hosted-app card) fades/rises in once via `.reveal-up` (IntersectionObserver-driven `data-revealed` attribute, `opacity`+`translateY(14px)`, `640ms cubic-bezier(0.16, 1, 0.3, 1)`) so nothing on the page teleports in without transition.

## Elevation & Depth

`apps/www` is flat by default. Depth is communicated through stepped tonal surfaces (`#07080a` ground → `#0c0d10` card → `#13151a` secondary → `#171a21` hover/accent) and 1px hairline borders rather than ambient card drop shadows.

Translucent layering is reserved for geometry that floats over scrolling content or a WebGL shader: the floating header crossfades from a solid bar to `backdrop-blur(36px) saturate(200%)` glass once the hero intro settles (`.site-header-bar[data-glass="true"]`), and the footer utility bar sits on `bg-background/48 backdrop-blur-2xl` over the `Aurora` shader. Primary buttons and surface cards explicitly suppress shadows (`shadow-none`).

### Shadow Vocabulary
- **Raised Control (`--shadow-raised`)** (`.dark`: `0 0 0 1px rgba(255,255,255,0.09), 0 10px 28px -8px rgba(0,0,0,0.72)`; `:root`: `0 0 0 1px rgba(15,17,21,0.08), 0 6px 20px -6px rgba(15,17,21,0.12)`): Reserved for floating interactive controls that sit directly over media — the `CompareSlider` drag handle.
- **Header Glass Shadow** (`.dark`: `inset 0 1px 0 rgba(255,255,255,0.15), 0 12px 32px -12px rgba(0,0,0,0.74)`; `:root`: `inset 0 1px 0 rgba(255,255,255,0.92), 0 10px 28px -12px rgba(15,17,21,0.16)`): Applied only once the header crosses into its glass state.

### Named Rules
**The Hairline Over Shadow Rule.** Panels, cards, and primary buttons sit flat inside 1px `--border` hairlines (`shadow-none`). Reserve shadow strictly for floating controls or the header's deliberate glass transition.

## Shapes

Corner geometry derives mathematically from `--radius: 0.5rem` (`8px`) in `src/styles/global.css`:
- Small (`--radius-sm`, `0.3rem`/`4.8px`): Compact micro-badges.
- Medium (`--radius-md`, `0.425rem`/`6.8px`): Primary buttons (`Give this a try?`, `open app`), icon buttons, segmented presets.
- Large (`--radius-lg`, `0.5rem`/`8px`): Download links, `CompareSlider` frame, install-step `PixelCard`s.
- Extra Large (`--radius-xl`, `0.7rem`/`11.2px`): Spectrogram card, floating header bar.
- Double Extra Large (`--radius-2xl`, `0.925rem`/`14.8px`): Outer architectural containers where used.
- Full (`9999px`): `CompareSlider` handle, `CopyButton` hit circle, icon buttons, scrollbar thumb.

One deliberate exception: the footer utility bar starts perfectly boxy (`border-radius: 0`) and glides to a `28px` squircle (`corner-shape: squircle`) only once the footer's `Aurora` reveal crosses 70%, synced to the credit-line typewriter — a one-time choreographed corner morph outside the standard radius scale.

Media frames keep strict aspect integrity: `4/3` for hero spectrogram compares, `1562/988` for the evidence spectrogram card, so before/after axes align to the pixel.

## Components

Every shared UI primitive is authored in `apps/ui/src/components/` (`@workspace/ui`) and consumed in `apps/www` via imports.

### Buttons
Tactile, shadow-free, with generous keyboard focus rings (`2px solid var(--ring)`, `2px` offset) and `active:scale-[0.97]` press feedback on every CTA.
- **Shape:** `rounded-md` (`6.8px`) on every current CTA instance — header `open app` (`size="sm"`, `32px`), hero `Give this a try?` and hosted-card `open app` (`size="lg"`, `40px`–`44px`).
- **Primary:** Solid Bone Ink fill, Obsidian Ground text (inverted in light mode), `font-semibold`, `shadow-none`.
- **Flying-arrow hover:** `open app` buttons animate their trailing `ArrowUpRight` as a two-icon pair inside an `overflow-hidden size-4` box — the current icon exits top-right (`translate-x-full -translate-y-full`, fading past the clip) while a duplicate enters from bottom-left to the same spot (`200ms ease-out`, transform-only).
- **Text-magnify hover (hero CTA only):** `Give this a try?` has no icon; instead its label scales to `1.05` on hover (`350ms cubic-bezier(0.4,0,0.2,1)`, GPU-composited via `transform-gpu`/`will-change-transform`) to read as clickable without adding an affordance icon.

### Icon Buttons
- **Shape:** `32px` (`size-8`) circle-adjacent square, `rounded-md`, `bg-secondary/65` with `border-border`.
- **Used by:** `GitHubStarButton` (with an orbiting `star-glint` badge and a bottom tooltip) and `ThemeToggle` (icon variant, `Sun`/`Moon` swap with a `View Transitions` radial reveal keyed to click position).
- **Hover:** Icon-level `scale`/`rotate` micro-interactions, gated sitewide to `(hover: hover) and (pointer: fine)`.

### Navigation
- **Structure:** Floating pill bar (`56px`, `rounded-xl`), independent of page content, cross-fading from solid to liquid glass `460ms` after load.
- **Active-section indicator (`nav-link`):** An `IntersectionObserver`-driven scrollspy (`rootMargin: -45% 0 -50% 0`) tracks which of `#story`/`#evidence`/`#try` is crossing the reading line and sets `aria-current` + a `::after` underline that scales `0 → 1` (`scaleX`, transform-origin left, `250ms cubic-bezier(0.16,1,0.3,1)`) under the active link.
- **Mobile:** Collapses to a `CardNav` hamburger menu (`md:hidden`) with the same section links plus a "Docs — coming soon" entry.

### Matched Spectrogram Compare (`@workspace/ui/components/compare-slider`)
The primary proof instrument — a single calibration card (`SingleSpectrogramCard`) with `Show MP3` / `Split` / `Show FLAC` quick-snap presets, clipping the reconstructed-FLAC spectrogram over the MP3 original at a fixed aspect inside a `#070709` well.

### Scroll-Driven Photo Story (`@workspace/ui/components/scroll-image-story`)
A `motion/react`-powered runway: seven listening-context photographs fade/scale/translate through a spring-smoothed scroll progress value, framed by a headline that reveals word-by-word and closes on a golden-spiral SVG draw-in before handing off to the next section.

### Install Steps (`PixelCard`)
Three numbered steps (`01 Install` / `02 Fetch weights` / `03 Reconstruct`) in `rounded-lg` cards over a graphite ground, each with a theme-aware pixel-noise field and a per-step `CopyButton`.

### Scroll Reveal (`.reveal-up`)
A reusable `IntersectionObserver` + CSS-transition pattern (see Layout's Named Rule) applied to every below-fold static block, so entrances read as one consistent system down the page.

## Do's and Don'ts

### Do:
- **Do** author every new shared UI primitive in `apps/ui/src/` (`@workspace/ui`) first and import it into `apps/www` rather than defining duplicate component code locally.
- **Do** preserve dark matte obsidian (`#07080a`) as the default theme and verify any new token against both `.dark` and `:root` for at least 4.5:1 WCAG 2.1 AA contrast.
- **Do** keep Signal Amber scarce — focus rings, active-nav underline, numeric accents, and FLAC-specific affordances only.
- **Do** render every spectrogram comparison on identical time/frequency/intensity axes with a text `<figcaption>` explaining what is visually encoded.
- **Do** pair every numeric metric, timestamp, file size, and index with `Geist Mono` and `tabular-nums`.
- **Do** gate any `hover:`/`group-hover:` transform behind real pointers — the sitewide `@custom-variant hover`/`group-hover` override in `global.css` already does this; don't bypass it with inline `:hover` styles.
- **Do** use the site's strong easing tokens (`cubic-bezier(0.16, 1, 0.3, 1)` entrances, `cubic-bezier(0.4, 0, 0.2, 1)` continuous hover morphs) instead of a bare CSS `ease`/`ease-out` keyword on any deliberate animation.
- **Do** honor `prefers-reduced-motion: reduce` across every transition, shader, scroll reveal, and scrollspy effect.

### Don't:
- **Don't** add generic AI-audio waveform animations, glowing equalizer bars, studio-mixer knobs, or generic 3-up icon-card grids.
- **Don't** use `transition-all` / `transition: all` anywhere — name the exact properties (the codebase standardized on this after an earlier pass removed six `transition-all` instances).
- **Don't** add ambient drop shadows to cards or primary buttons (`shadow-none` is intentional; shadow is reserved for the `CompareSlider` handle and the header's glass transition).
- **Don't** fabricate testimonials, user counts, pricing tiers, or claims of exact lossless master recovery.
- **Don't** reorder the `#try` choices — Local CLI (`audioreconstructor`) always precedes the hosted `open app` path.
