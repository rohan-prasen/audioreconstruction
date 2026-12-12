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

<!-- impeccable:design-map -->
Name: Audioreconstruction
Colors: primary: bone-ink #f4f4f6; secondary: aurora-violet #5b27b0; neutral: obsidian-ground #07080a; semantic: destructive-red #e05a47; primary: signal-amber #e5951a; primary: light-ink #0f1115 (+20 more in the sidecar)
Fonts: Almarai (display, headline, title); Geist (body); Geist Mono (label)
Spacing: gutter-mobile 20px, gutter-desktop 32px, header-height 56px, section-y-sm 48px, section-y-lg 56px, container 1160px
Radius: sm 0.3rem, md 0.425rem, lg 0.5rem, xl 0.7rem, 2xl 0.925rem, full 9999px
North Star: "The Matte-Obsidian Listening Room"
Rules:
- The Signal Restraint Rule. Signal Amber marks focus, active state, and reconstructed-FLAC outputs only — never fill primary CTA buttons or large surfaces with amber.
- The Dual-Theme Parity Rule. Every semantic surface, ink, border, focus ring, and shader stop maps through CSS custom properties (`:root`/`.dark`) or `useTheme()` so toggling themes preserves at least 4.5:1 contrast for body text and status labels in both modes.
- The Tabular Telemetry Rule. Every numeric readout — bitrates, frequencies (`0–22 kHz`), file sizes, allowances (`10 min / 24h`), numbered CLI steps — uses `Geist Mono` with `tabular-nums` so figures align cleanly and never jitter.
- (+3 more)
Elevation:
- Raised Control (`--shadow-raised`): .dark
- Header Glass Shadow: .dark
Don't:
- Don't add generic AI-audio waveform animations, glowing equalizer bars, studio-mixer knobs, or generic 3-up icon-card grids.
- Don't use `transition-all` / `transition: all` anywhere — name the exact properties (the codebase standardized on this after an earlier pass removed six `transition-all` instances).
- Don't add ambient drop shadows to cards or primary buttons (`shadow-none` is intentional; shadow is reserved for the `CompareSlider` handle and the header's glass transition).
- Don't fabricate testimonials, user counts, pricing tiers, or claims of exact lossless master recovery.
- Don't reorder the `#try` choices — Local CLI (`audioreconstructor`) always precedes the hosted `open app` path.
Map: src/styles/global.css
Map: src/components/landing-interactive.tsx
Map: public/fonts/geist-sans-variable.woff2
Map: src/layouts/Layout.astro
Map: public/fonts/geist-mono-variable.woff2
Full: .impeccable/design-full.md (read a section when you need its detail)
