"use client"

import * as React from "react"
import { motion, type MotionValue } from "motion/react"

/**
 * Precision-machined audiophile industrial vector hardware art for the
 * scroll-driven Story Film.
 *
 * Crafted specifically for the black + rotating Prism stage: frosted dark
 * anodized glass chassis, top-lit specular metallic hairline rims (white ink),
 * anisotropic vinyl sheen, backlit VU meter ticks, and warm Signal Amber
 * (#fbbf24 / #f59e0b / #d97706) accents.
 */

/* -------------------------------------------------------------------------- */
/*  ACT 1: Record Sleeve & Machined Vinyl Disc                                 */
/* -------------------------------------------------------------------------- */

export function PrecisionSleeveBackSvg({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 280 280"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="prism-sleeve-back" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#12141b" stopOpacity="0.92" />
          <stop offset="100%" stopColor="#08090d" stopOpacity="0.96" />
        </linearGradient>
        <linearGradient id="prism-rim-subtle" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.48" />
          <stop offset="50%" stopColor="#ffffff" stopOpacity="0.16" />
          <stop offset="100%" stopColor="#ffffff" stopOpacity="0.32" />
        </linearGradient>
      </defs>
      <rect
        x="14"
        y="16"
        width="248"
        height="248"
        rx="11"
        fill="url(#prism-sleeve-back)"
        stroke="url(#prism-rim-subtle)"
        strokeWidth="1.35"
      />
      {/* Deep inner pocket shadow */}
      <rect
        x="240"
        y="18"
        width="20"
        height="244"
        rx="2"
        fill="#030406"
        fillOpacity="0.72"
      />
    </svg>
  )
}

export function PrecisionSleeveFrontSvg({
  className,
}: {
  className?: string
}) {
  return (
    <svg
      viewBox="0 0 280 280"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="prism-jacket-body" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#171922" stopOpacity="0.94" />
          <stop offset="55%" stopColor="#0e1016" stopOpacity="0.96" />
          <stop offset="100%" stopColor="#090a0e" stopOpacity="0.98" />
        </linearGradient>
        <linearGradient id="prism-jacket-rim" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.82" />
          <stop offset="42%" stopColor="#ffffff" stopOpacity="0.28" />
          <stop offset="100%" stopColor="#ffffff" stopOpacity="0.52" />
        </linearGradient>
        <linearGradient id="prism-sleeve-art" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#fbbf24" stopOpacity="0.26" />
          <stop offset="48%" stopColor="#d97706" stopOpacity="0.12" />
          <stop offset="100%" stopColor="#1c1208" stopOpacity="0.45" />
        </linearGradient>
        <radialGradient id="prism-sleeve-glow" cx="44%" cy="50%" r="54%">
          <stop offset="0%" stopColor="#fbbf24" stopOpacity="0.34" />
          <stop offset="55%" stopColor="#d97706" stopOpacity="0.1" />
          <stop offset="100%" stopColor="#f59e0b" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="prism-glass-sheen" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.14" />
          <stop offset="32%" stopColor="#ffffff" stopOpacity="0.02" />
          <stop offset="100%" stopColor="#ffffff" stopOpacity="0" />
        </linearGradient>
      </defs>

      {/* Main precision jacket body with crisp semicircular thumb-cut on right */}
      <path
        d="M 24 16 H 252 A 6 6 0 0 1 258 22 V 118 A 22 22 0 0 0 258 162 V 258 A 6 6 0 0 1 252 264 H 24 A 10 10 0 0 1 14 254 V 26 A 10 10 0 0 1 24 16 Z"
        fill="url(#prism-jacket-body)"
        stroke="url(#prism-jacket-rim)"
        strokeWidth="1.4"
      />

      {/* Subtle diagonal glass reflection across top-left corner */}
      <path
        d="M 24 17 H 180 L 110 263 H 24 A 9 9 0 0 1 15 254 V 26 A 9 9 0 0 1 24 17 Z"
        fill="url(#prism-glass-sheen)"
      />

      {/* Pressed spine groove */}
      <line
        x1="31"
        y1="17"
        x2="31"
        y2="263"
        stroke="#ffffff"
        strokeWidth="0.9"
        strokeOpacity="0.22"
      />
      <line
        x1="33"
        y1="17"
        x2="33"
        y2="263"
        stroke="#000000"
        strokeWidth="0.9"
        strokeOpacity="0.55"
      />

      {/* Recessed amber-lit album artwork window */}
      <rect
        x="45"
        y="34"
        width="186"
        height="156"
        rx="7"
        fill="url(#prism-sleeve-art)"
        stroke="#f59e0b"
        strokeWidth="0.95"
        strokeOpacity="0.48"
      />
      <rect
        x="45"
        y="34"
        width="186"
        height="156"
        rx="7"
        fill="url(#prism-sleeve-glow)"
      />

      {/* Subtle acoustic calibration hairline crosshairs inside artwork */}
      <line
        x1="54"
        y1="112"
        x2="222"
        y2="112"
        stroke="#fbbf24"
        strokeWidth="0.6"
        strokeOpacity="0.16"
        strokeDasharray="2 4"
      />
      <line
        x1="120"
        y1="44"
        x2="120"
        y2="180"
        stroke="#fbbf24"
        strokeWidth="0.6"
        strokeOpacity="0.16"
        strokeDasharray="2 4"
      />

      {/* Concentric acoustic wave rings & harmonic resonance arcs */}
      <circle
        cx="120"
        cy="112"
        r="50"
        stroke="#fbbf24"
        strokeWidth="0.9"
        strokeOpacity="0.4"
      />
      <circle
        cx="120"
        cy="112"
        r="34"
        stroke="#fbbf24"
        strokeWidth="1.05"
        strokeOpacity="0.68"
      />
      <circle
        cx="120"
        cy="112"
        r="19"
        stroke="#fde68a"
        strokeWidth="1.2"
        strokeOpacity="0.92"
      />
      <circle cx="120" cy="112" r="5" fill="#fbbf24" />
      <circle cx="120" cy="112" r="2" fill="#fffbeb" />

      {/* Stereo dispersion arcs */}
      <path
        d="M 142 84 C 178 93, 198 103, 211 112 C 198 121, 178 131, 142 140"
        stroke="#fde68a"
        strokeWidth="1.1"
        strokeOpacity="0.72"
        strokeLinecap="round"
      />
      <path
        d="M 150 96 C 174 102, 188 107, 196 112 C 188 117, 174 122, 150 128"
        stroke="#f59e0b"
        strokeWidth="0.85"
        strokeOpacity="0.55"
        strokeLinecap="round"
      />

      {/* Micro corner registration marks on artwork plate */}
      <path d="M 52 45 V 41 H 56" stroke="#fbbf24" strokeWidth="0.8" strokeOpacity="0.5" />
      <path d="M 224 45 V 41 H 220" stroke="#fbbf24" strokeWidth="0.8" strokeOpacity="0.5" />
      <path d="M 52 179 V 183 H 56" stroke="#fbbf24" strokeWidth="0.8" strokeOpacity="0.5" />
      <path d="M 224 179 V 183 H 220" stroke="#fbbf24" strokeWidth="0.8" strokeOpacity="0.5" />

      {/* Sleeve technical typography */}
      <text
        x="46"
        y="217"
        fill="#fafafa"
        fontSize="10.5"
        fontWeight="600"
        letterSpacing="0.16em"
        fontFamily="var(--font-geist-mono), monospace"
      >
        SIDE A · 44.1 KHZ
      </text>
      <text
        x="46"
        y="236"
        fill="#ffffff"
        fillOpacity="0.54"
        fontSize="8.5"
        letterSpacing="0.16em"
        fontFamily="var(--font-geist-mono), monospace"
      >
        LIVE ROOM · STEREO
      </text>

      {/* Catalog gold seal dot */}
      <circle cx="224" cy="222" r="5" fill="#f59e0b" fillOpacity="0.18" />
      <circle cx="224" cy="222" r="2.6" fill="#fbbf24" />
    </svg>
  )
}

export function PrecisionVinylSvg({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 260 260"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <defs>
        <radialGradient id="prism-vinyl-base" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#1b1d24" />
          <stop offset="52%" stopColor="#0f1015" />
          <stop offset="86%" stopColor="#181920" />
          <stop offset="100%" stopColor="#0a0b0f" />
        </radialGradient>
        <linearGradient id="prism-vinyl-sheen" x1="15%" y1="10%" x2="85%" y2="90%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.18" />
          <stop offset="32%" stopColor="#ffffff" stopOpacity="0" />
          <stop offset="52%" stopColor="#fbbf24" stopOpacity="0.12" />
          <stop offset="70%" stopColor="#ffffff" stopOpacity="0" />
          <stop offset="100%" stopColor="#ffffff" stopOpacity="0.15" />
        </linearGradient>
        <linearGradient id="prism-vinyl-rim" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.65" />
          <stop offset="50%" stopColor="#ffffff" stopOpacity="0.2" />
          <stop offset="100%" stopColor="#ffffff" stopOpacity="0.48" />
        </linearGradient>
        <radialGradient id="prism-vinyl-label" cx="38%" cy="34%" r="68%">
          <stop offset="0%" stopColor="#fde68a" />
          <stop offset="45%" stopColor="#f59e0b" />
          <stop offset="100%" stopColor="#b45309" />
        </radialGradient>
      </defs>

      {/* Satin-black pressed vinyl disc */}
      <circle
        cx="130"
        cy="130"
        r="122"
        fill="url(#prism-vinyl-base)"
        stroke="url(#prism-vinyl-rim)"
        strokeWidth="1.35"
      />

      {/* Anisotropic diagonal light sheen across the grooves */}
      <circle cx="130" cy="130" r="120" fill="url(#prism-vinyl-sheen)" />

      {/* Precision concentric micro-grooves */}
      <circle cx="130" cy="130" r="113" stroke="#ffffff" strokeWidth="0.6" strokeOpacity="0.16" />
      <circle cx="130" cy="130" r="105" stroke="#ffffff" strokeWidth="0.55" strokeOpacity="0.12" />
      <circle cx="130" cy="130" r="97" stroke="#fbbf24" strokeWidth="0.65" strokeOpacity="0.22" />
      <circle cx="130" cy="130" r="89" stroke="#ffffff" strokeWidth="0.55" strokeOpacity="0.11" />
      <circle cx="130" cy="130" r="81" stroke="#ffffff" strokeWidth="0.55" strokeOpacity="0.14" />
      <circle cx="130" cy="130" r="73" stroke="#ffffff" strokeWidth="0.55" strokeOpacity="0.1" />
      <circle cx="130" cy="130" r="65" stroke="#fbbf24" strokeWidth="0.65" strokeOpacity="0.24" />
      <circle cx="130" cy="130" r="57" stroke="#ffffff" strokeWidth="0.55" strokeOpacity="0.14" />

      {/* Lead-in & run-out specular amber-gold groove glints */}
      <path
        d="M 46 82 A 96 96 0 0 1 82 46"
        stroke="#fde68a"
        strokeWidth="1.2"
        strokeOpacity="0.72"
        strokeLinecap="round"
      />
      <path
        d="M 214 178 A 96 96 0 0 1 178 214"
        stroke="#fbbf24"
        strokeWidth="1.2"
        strokeOpacity="0.64"
        strokeLinecap="round"
      />
      <path
        d="M 60 198 A 96 96 0 0 1 42 162"
        stroke="#ffffff"
        strokeWidth="0.9"
        strokeOpacity="0.25"
        strokeLinecap="round"
      />

      {/* Burnished amber metallic center label */}
      <circle
        cx="130"
        cy="130"
        r="41"
        fill="url(#prism-vinyl-label)"
        stroke="#fef3c7"
        strokeWidth="0.9"
        strokeOpacity="0.65"
      />
      <circle
        cx="130"
        cy="130"
        r="34"
        stroke="#1c1104"
        strokeWidth="0.75"
        strokeOpacity="0.34"
      />
      <text
        x="130"
        y="112"
        textAnchor="middle"
        fill="#140c03"
        fontSize="7.2"
        fontWeight="700"
        letterSpacing="0.14em"
        fontFamily="var(--font-geist-mono), monospace"
      >
        33 RPM
      </text>
      <text
        x="130"
        y="153"
        textAnchor="middle"
        fill="#140c03"
        fillOpacity="0.78"
        fontSize="6.4"
        fontWeight="600"
        letterSpacing="0.14em"
        fontFamily="var(--font-geist-mono), monospace"
      >
        STEREO
      </text>

      {/* Machined spindle hole */}
      <circle
        cx="130"
        cy="130"
        r="6.2"
        fill="#07080b"
        stroke="#fef3c7"
        strokeWidth="0.85"
        strokeOpacity="0.55"
      />
    </svg>
  )
}

/* -------------------------------------------------------------------------- */
/*  ACT 2: Smartphone + Machined USB-C to 3.5 mm Inline DAC                    */
/* -------------------------------------------------------------------------- */

export function PrecisionPhoneSvg({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 150 258"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="prism-phone-chassis" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#171922" stopOpacity="0.94" />
          <stop offset="100%" stopColor="#090a0f" stopOpacity="0.98" />
        </linearGradient>
        <linearGradient id="prism-phone-rim" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.82" />
          <stop offset="45%" stopColor="#ffffff" stopOpacity="0.26" />
          <stop offset="100%" stopColor="#ffffff" stopOpacity="0.55" />
        </linearGradient>
        <linearGradient id="prism-phone-glass" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.12" />
          <stop offset="38%" stopColor="#ffffff" stopOpacity="0" />
          <stop offset="100%" stopColor="#ffffff" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="prism-mp3-badge" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#fbbf24" />
          <stop offset="100%" stopColor="#d97706" />
        </linearGradient>
      </defs>

      {/* Outer machined titanium body */}
      <rect
        x="11"
        y="9"
        width="128"
        height="240"
        rx="24"
        fill="url(#prism-phone-chassis)"
        stroke="url(#prism-phone-rim)"
        strokeWidth="1.5"
      />
      {/* Inner OLED bezel */}
      <rect
        x="18"
        y="17"
        width="114"
        height="224"
        rx="18"
        fill="#07080c"
        stroke="#ffffff"
        strokeWidth="0.75"
        strokeOpacity="0.18"
      />
      {/* Subtle diagonal glass reflection */}
      <path
        d="M 36 18 H 104 L 46 180 H 19 V 35 A 17 17 0 0 1 36 18 Z"
        fill="url(#prism-phone-glass)"
      />

      {/* Side hardware buttons */}
      <rect x="8.5" y="64" width="2.5" height="22" rx="1.2" fill="#ffffff" fillOpacity="0.45" />
      <rect x="8.5" y="94" width="2.5" height="32" rx="1.2" fill="#ffffff" fillOpacity="0.38" />
      <rect x="139" y="80" width="2.5" height="34" rx="1.2" fill="#ffffff" fillOpacity="0.45" />

      {/* Recessed Dynamic Island */}
      <rect x="57" y="25" width="36" height="6" rx="3" fill="#ffffff" fillOpacity="0.22" />

      {/* MP3 Format Badge + Bitrate */}
      <rect x="30" y="42" width="42" height="17" rx="4.5" fill="url(#prism-mp3-badge)" />
      <text
        x="51"
        y="53.5"
        textAnchor="middle"
        fill="#0d0802"
        fontSize="8.5"
        fontWeight="700"
        letterSpacing="0.06em"
        fontFamily="var(--font-geist-mono), monospace"
      >
        MP3
      </text>
      <text
        x="81"
        y="53.5"
        fill="#ffffff"
        fillOpacity="0.58"
        fontSize="7.4"
        letterSpacing="0.06em"
        fontFamily="var(--font-geist-mono), monospace"
      >
        256 KBPS
      </text>

      {/* Active Track 1 Row (Amber highlighted with mini EQ bars) */}
      <rect
        x="28"
        y="71"
        width="94"
        height="27"
        rx="6"
        fill="#f59e0b"
        fillOpacity="0.14"
        stroke="#fbbf24"
        strokeWidth="1"
        strokeOpacity="0.72"
      />
      <circle cx="40" cy="84.5" r="3" fill="#fbbf24" />
      <text
        x="48"
        y="84"
        fill="#fafafa"
        fontSize="7.3"
        fontWeight="600"
        fontFamily="var(--font-geist-mono), monospace"
      >
        01_track.mp3
      </text>
      {/* Mini animated-style waveform bars */}
      <line x1="49" y1="91" x2="88" y2="91" stroke="#fbbf24" strokeWidth="1.2" strokeOpacity="0.55" strokeLinecap="round" />
      <rect x="105" y="81" width="2" height="7" rx="1" fill="#fbbf24" />
      <rect x="109" y="78" width="2" height="10" rx="1" fill="#fde68a" />
      <rect x="113" y="82.5" width="2" height="5.5" rx="1" fill="#f59e0b" />

      {/* Track 2 Row */}
      <rect
        x="28"
        y="105"
        width="94"
        height="24"
        rx="5.5"
        fill="#ffffff"
        fillOpacity="0.03"
        stroke="#ffffff"
        strokeWidth="0.75"
        strokeOpacity="0.18"
      />
      <circle cx="40" cy="117" r="2.6" stroke="#ffffff" strokeWidth="0.9" strokeOpacity="0.48" />
      <text
        x="49"
        y="119.5"
        fill="#ffffff"
        fillOpacity="0.62"
        fontSize="7.2"
        fontFamily="var(--font-geist-mono), monospace"
      >
        02_salsa.mp3
      </text>

      {/* Track 3 Row */}
      <rect
        x="28"
        y="136"
        width="94"
        height="24"
        rx="5.5"
        fill="#ffffff"
        fillOpacity="0.03"
        stroke="#ffffff"
        strokeWidth="0.75"
        strokeOpacity="0.14"
      />
      <circle cx="40" cy="148" r="2.6" stroke="#ffffff" strokeWidth="0.9" strokeOpacity="0.38" />
      <text
        x="49"
        y="150.5"
        fill="#ffffff"
        fillOpacity="0.48"
        fontSize="7.2"
        fontFamily="var(--font-geist-mono), monospace"
      >
        03_night.mp3
      </text>

      {/* Scrubber & Play Transport */}
      <line
        x1="31"
        y1="184"
        x2="119"
        y2="184"
        stroke="#ffffff"
        strokeWidth="1.5"
        strokeOpacity="0.2"
        strokeLinecap="round"
      />
      <line
        x1="31"
        y1="184"
        x2="86"
        y2="184"
        stroke="#fbbf24"
        strokeWidth="2.1"
        strokeLinecap="round"
      />
      <circle cx="86" cy="184" r="3.8" fill="#fde68a" />
      <circle cx="86" cy="184" r="7" fill="#fbbf24" fillOpacity="0.18" />
      <polygon points="71,199 82,205 71,211" fill="#fafafa" />

      {/* Bottom USB-C Gold-Rimmed Receptacle (centered at x=75, y=248) */}
      <rect
        x="61"
        y="243.5"
        width="28"
        height="7"
        rx="3.5"
        fill="#08090d"
        stroke="#fbbf24"
        strokeWidth="1.35"
      />
      <line
        x1="68"
        y1="247"
        x2="82"
        y2="247"
        stroke="#fde68a"
        strokeWidth="1.2"
        strokeLinecap="round"
      />
    </svg>
  )
}

export function PrecisionDacSvg({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 280 86"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="prism-dac-body" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#1b1e28" stopOpacity="0.96" />
          <stop offset="100%" stopColor="#0a0c11" stopOpacity="0.98" />
        </linearGradient>
        <linearGradient id="prism-dac-rim" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.82" />
          <stop offset="50%" stopColor="#ffffff" stopOpacity="0.28" />
          <stop offset="100%" stopColor="#ffffff" stopOpacity="0.52" />
        </linearGradient>
        <linearGradient id="prism-dac-cord" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="#d97706" />
          <stop offset="50%" stopColor="#fde68a" />
          <stop offset="100%" stopColor="#f59e0b" />
        </linearGradient>
        <radialGradient id="prism-led-halo" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#fde68a" stopOpacity="0.85" />
          <stop offset="50%" stopColor="#f59e0b" stopOpacity="0.28" />
          <stop offset="100%" stopColor="#f59e0b" stopOpacity="0" />
        </radialGradient>
      </defs>

      {/* Left 3.5 mm female headphone jack housing */}
      <rect
        x="10"
        y="25"
        width="54"
        height="36"
        rx="7"
        fill="url(#prism-dac-body)"
        stroke="url(#prism-dac-rim)"
        strokeWidth="1.4"
      />
      {/* Gold audio collar on 3.5 mm entry */}
      <rect x="13" y="30" width="5" height="26" rx="2" fill="#fbbf24" />
      <text
        x="40"
        y="46.5"
        textAnchor="middle"
        fill="#fafafa"
        fontSize="10"
        fontWeight="600"
        letterSpacing="0.06em"
        fontFamily="var(--font-geist-mono), monospace"
      >
        3.5
      </text>
      {/* Strain relief boot */}
      <rect
        x="64"
        y="36"
        width="9"
        height="14"
        rx="2.5"
        fill="#161820"
        stroke="#ffffff"
        strokeWidth="0.9"
        strokeOpacity="0.32"
      />

      {/* Braided copper-amber shielded pigtail */}
      <path
        d="M 73 43 C 96 36, 118 50, 141 43"
        stroke="url(#prism-dac-cord)"
        strokeWidth="4.6"
        strokeLinecap="round"
      />
      <path
        d="M 73 43 C 96 36, 118 50, 141 43"
        stroke="#090a0e"
        strokeWidth="1.25"
        strokeLinecap="round"
        strokeDasharray="3 5"
        opacity="0.72"
      />

      {/* Machined anodized inline DAC chassis */}
      <rect
        x="141"
        y="19"
        width="84"
        height="48"
        rx="10"
        fill="url(#prism-dac-body)"
        stroke="url(#prism-dac-rim)"
        strokeWidth="1.45"
      />
      {/* Inner milled bevel */}
      <rect
        x="146"
        y="24"
        width="74"
        height="38"
        rx="6"
        fill="#f59e0b"
        fillOpacity="0.1"
        stroke="#fbbf24"
        strokeWidth="0.7"
        strokeOpacity="0.32"
      />
      {/* Illuminated amber DAC status LED + radial bloom */}
      <circle cx="158" cy="43" r="10.5" fill="url(#prism-led-halo)" />
      <circle cx="158" cy="43" r="3.4" fill="#fde68a" />
      <text
        x="192"
        y="47"
        textAnchor="middle"
        fill="#fafafa"
        fontSize="12.5"
        fontWeight="700"
        letterSpacing="0.14em"
        fontFamily="var(--font-geist-mono), monospace"
      >
        DAC
      </text>

      {/* Right USB-C connector neck with machined grip lines */}
      <rect
        x="225"
        y="30"
        width="25"
        height="26"
        rx="4"
        fill="url(#prism-dac-body)"
        stroke="url(#prism-dac-rim)"
        strokeWidth="1.35"
      />
      <line x1="232" y1="35" x2="232" y2="51" stroke="#ffffff" strokeWidth="0.9" strokeOpacity="0.32" />
      <line x1="237" y1="35" x2="237" y2="51" stroke="#ffffff" strokeWidth="0.9" strokeOpacity="0.32" />
      <line x1="242" y1="35" x2="242" y2="51" stroke="#ffffff" strokeWidth="0.9" strokeOpacity="0.32" />

      {/* Gold-plated USB-C male tongue (tip at x=276, center y=43) */}
      <rect
        x="250"
        y="34"
        width="26"
        height="18"
        rx="3.5"
        fill="#16120b"
        stroke="#fbbf24"
        strokeWidth="1.5"
      />
      <line
        x1="256"
        y1="43"
        x2="271"
        y2="43"
        stroke="#fde68a"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
    </svg>
  )
}

/* -------------------------------------------------------------------------- */
/*  Precision Connection Spark (Signal Amber pulse on seat)                    */
/* -------------------------------------------------------------------------- */

export function PrecisionSparkSvg({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 60 60"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <circle cx="30" cy="30" r="14" fill="#fbbf24" fillOpacity="0.16" />
      <circle cx="30" cy="30" r="3.5" fill="#fef3c7" />
      <line x1="30" y1="6" x2="30" y2="17" stroke="#fde68a" strokeWidth="1.8" strokeLinecap="round" />
      <line x1="30" y1="43" x2="30" y2="54" stroke="#fde68a" strokeWidth="1.8" strokeLinecap="round" />
      <line x1="12" y1="14" x2="20" y2="21" stroke="#f59e0b" strokeWidth="1.5" strokeLinecap="round" />
      <line x1="40" y1="39" x2="48" y2="46" stroke="#f59e0b" strokeWidth="1.5" strokeLinecap="round" />
      <line x1="48" y1="14" x2="40" y2="21" stroke="#f59e0b" strokeWidth="1.5" strokeLinecap="round" />
      <line x1="20" y1="39" x2="12" y2="46" stroke="#f59e0b" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}

/* -------------------------------------------------------------------------- */
/*  ACT 3: Home Hi-Fi System + Gold-Plated 3.5 mm TRS Cable                    */
/* -------------------------------------------------------------------------- */

export function PrecisionHiFiSvg({
  soundOpacity,
  staticSound = false,
  className,
}: {
  soundOpacity?: MotionValue<number>
  staticSound?: boolean
  className?: string
}) {
  return (
    <svg
      viewBox="0 0 420 270"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="prism-hifi-chassis" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#171a23" stopOpacity="0.94" />
          <stop offset="100%" stopColor="#090a0f" stopOpacity="0.98" />
        </linearGradient>
        <linearGradient id="prism-hifi-rim" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.82" />
          <stop offset="48%" stopColor="#ffffff" stopOpacity="0.26" />
          <stop offset="100%" stopColor="#ffffff" stopOpacity="0.5" />
        </linearGradient>
        <linearGradient id="prism-vu-glow" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="#fde68a" stopOpacity="0.34" />
          <stop offset="55%" stopColor="#f59e0b" stopOpacity="0.16" />
          <stop offset="100%" stopColor="#78350f" stopOpacity="0.24" />
        </linearGradient>
        <radialGradient id="prism-woofer" cx="44%" cy="40%" r="58%">
          <stop offset="0%" stopColor="#262936" />
          <stop offset="62%" stopColor="#12141c" />
          <stop offset="100%" stopColor="#08090d" />
        </radialGradient>
      </defs>

      {/* Precision Sound Wave Dispersion Arcs */}
      <motion.g style={staticSound ? undefined : { opacity: soundOpacity }}>
        <path
          d="M 28 76 A 54 54 0 0 0 28 144"
          stroke="#fde68a"
          strokeWidth="1.7"
          strokeLinecap="round"
        />
        <path
          d="M 13 62 A 74 74 0 0 0 13 158"
          stroke="#f59e0b"
          strokeWidth="1.2"
          strokeOpacity="0.62"
          strokeLinecap="round"
        />
        <path
          d="M 380 76 A 54 54 0 0 1 380 144"
          stroke="#fde68a"
          strokeWidth="1.7"
          strokeLinecap="round"
        />
        <path
          d="M 395 62 A 74 74 0 0 1 395 158"
          stroke="#f59e0b"
          strokeWidth="1.2"
          strokeOpacity="0.62"
          strokeLinecap="round"
        />
      </motion.g>

      {/* Mid-Century Credenza Console */}
      <g>
        <rect
          x="26"
          y="186"
          width="356"
          height="52"
          rx="6"
          fill="url(#prism-hifi-chassis)"
          stroke="url(#prism-hifi-rim)"
          strokeWidth="1.4"
        />
        <line x1="142" y1="187" x2="142" y2="237" stroke="#ffffff" strokeWidth="1" strokeOpacity="0.28" />
        <line x1="266" y1="187" x2="266" y2="237" stroke="#ffffff" strokeWidth="1" strokeOpacity="0.28" />
        {/* Brass drawer pulls */}
        <line x1="72" y1="212" x2="96" y2="212" stroke="#fbbf24" strokeWidth="1.8" strokeLinecap="round" />
        <line x1="312" y1="212" x2="336" y2="212" stroke="#fbbf24" strokeWidth="1.8" strokeLinecap="round" />

        {/* Vinyl record spines stacked in center shelf */}
        <g strokeWidth="1.4" strokeLinecap="round">
          <line x1="158" y1="194" x2="158" y2="231" stroke="#ffffff" strokeOpacity="0.52" />
          <line x1="167" y1="194" x2="167" y2="231" stroke="#fbbf24" strokeOpacity="0.88" />
          <line x1="176" y1="194" x2="176" y2="231" stroke="#ffffff" strokeOpacity="0.4" />
          <line x1="185" y1="194" x2="185" y2="231" stroke="#ffffff" strokeOpacity="0.62" />
          <line x1="194" y1="194" x2="194" y2="231" stroke="#f59e0b" strokeOpacity="0.72" />
          <line x1="205" y1="194" x2="210" y2="231" stroke="#ffffff" strokeOpacity="0.48" />
          <line x1="218" y1="194" x2="223" y2="231" stroke="#fbbf24" strokeOpacity="0.9" />
          <line x1="230" y1="194" x2="235" y2="231" stroke="#ffffff" strokeOpacity="0.42" />
          <line x1="244" y1="194" x2="244" y2="231" stroke="#ffffff" strokeOpacity="0.55" />
        </g>

        {/* Tapered console legs */}
        <line x1="48" y1="238" x2="40" y2="262" stroke="#ffffff" strokeWidth="1.5" strokeOpacity="0.62" strokeLinecap="round" />
        <line x1="360" y1="238" x2="368" y2="262" stroke="#ffffff" strokeWidth="1.5" strokeOpacity="0.62" strokeLinecap="round" />
      </g>

      {/* Left Bookshelf Speaker */}
      <g>
        <rect
          x="44"
          y="54"
          width="72"
          height="128"
          rx="9"
          fill="url(#prism-hifi-chassis)"
          stroke="url(#prism-hifi-rim)"
          strokeWidth="1.45"
        />
        <rect
          x="49"
          y="59"
          width="62"
          height="118"
          rx="6"
          fill="#ffffff"
          fillOpacity="0.02"
          stroke="#ffffff"
          strokeWidth="0.65"
          strokeOpacity="0.14"
        />
        {/* Silk-dome tweeter */}
        <circle cx="80" cy="86" r="12.5" fill="#101218" stroke="#fbbf24" strokeWidth="1.2" strokeOpacity="0.82" />
        <circle cx="80" cy="86" r="5" fill="#f59e0b" />
        <circle cx="80" cy="86" r="2" fill="#fef3c7" />
        {/* Woven mid-bass woofer */}
        <circle cx="80" cy="138" r="24" fill="url(#prism-woofer)" stroke="#ffffff" strokeWidth="1.35" strokeOpacity="0.72" />
        <circle cx="80" cy="138" r="15.5" stroke="#fbbf24" strokeWidth="0.95" strokeOpacity="0.48" />
        <circle cx="80" cy="138" r="7.2" fill="#fafafa" fillOpacity="0.92" />
      </g>

      {/* Right Bookshelf Speaker */}
      <g>
        <rect
          x="292"
          y="54"
          width="72"
          height="128"
          rx="9"
          fill="url(#prism-hifi-chassis)"
          stroke="url(#prism-hifi-rim)"
          strokeWidth="1.45"
        />
        <rect
          x="297"
          y="59"
          width="62"
          height="118"
          rx="6"
          fill="#ffffff"
          fillOpacity="0.02"
          stroke="#ffffff"
          strokeWidth="0.65"
          strokeOpacity="0.14"
        />
        {/* Silk-dome tweeter */}
        <circle cx="328" cy="86" r="12.5" fill="#101218" stroke="#fbbf24" strokeWidth="1.2" strokeOpacity="0.82" />
        <circle cx="328" cy="86" r="5" fill="#f59e0b" />
        <circle cx="328" cy="86" r="2" fill="#fef3c7" />
        {/* Woven mid-bass woofer */}
        <circle cx="328" cy="138" r="24" fill="url(#prism-woofer)" stroke="#ffffff" strokeWidth="1.35" strokeOpacity="0.72" />
        <circle cx="328" cy="138" r="15.5" stroke="#fbbf24" strokeWidth="0.95" strokeOpacity="0.48" />
        <circle cx="328" cy="138" r="7.2" fill="#fafafa" fillOpacity="0.92" />
      </g>

      {/* Center Stereo Integrated Amplifier */}
      <g>
        <rect
          x="130"
          y="110"
          width="148"
          height="72"
          rx="7"
          fill="url(#prism-hifi-chassis)"
          stroke="url(#prism-hifi-rim)"
          strokeWidth="1.45"
        />
        {/* Top ventilation louvers */}
        <line x1="146" y1="115" x2="184" y2="115" stroke="#ffffff" strokeWidth="0.8" strokeOpacity="0.22" strokeDasharray="3 3" />
        <line x1="222" y1="115" x2="260" y2="115" stroke="#ffffff" strokeWidth="0.8" strokeOpacity="0.22" strokeDasharray="3 3" />

        {/* Warmly Backlit Amber Analog VU Meter */}
        <rect
          x="144"
          y="123"
          width="54"
          height="28"
          rx="4"
          fill="url(#prism-vu-glow)"
          stroke="#fbbf24"
          strokeWidth="1.1"
          strokeOpacity="0.78"
        />
        <path
          d="M 151 144 A 22 22 0 0 1 191 144"
          stroke="#ffffff"
          strokeWidth="0.9"
          strokeOpacity="0.58"
        />
        {/* VU dB graduation ticks */}
        <line x1="155" y1="138" x2="157" y2="140" stroke="#ffffff" strokeWidth="0.8" strokeOpacity="0.6" />
        <line x1="171" y1="129" x2="171" y2="132" stroke="#ffffff" strokeWidth="0.8" strokeOpacity="0.6" />
        <line x1="186" y1="138" x2="184" y2="140" stroke="#fbbf24" strokeWidth="0.9" />
        {/* Illuminated needle */}
        <line
          x1="171"
          y1="147"
          x2="182"
          y2="130"
          stroke="#fde68a"
          strokeWidth="1.75"
          strokeLinecap="round"
        />
        <circle cx="171" cy="147" r="2" fill="#fbbf24" />

        {/* Machined Volume Dial with subtle radial bezel */}
        <circle cx="246" cy="146" r="16" fill="#12141c" stroke="#ffffff" strokeWidth="1.35" strokeOpacity="0.78" />
        <circle cx="246" cy="146" r="11.5" fill="#f59e0b" fillOpacity="0.1" stroke="#fbbf24" strokeWidth="0.7" strokeOpacity="0.45" />
        <line x1="246" y1="146" x2="255" y2="137" stroke="#fde68a" strokeWidth="1.9" strokeLinecap="round" />

        {/* Recessed Tone & Source selectors */}
        <circle cx="212" cy="136" r="5.2" fill="#101218" stroke="#ffffff" strokeWidth="1.1" strokeOpacity="0.65" />
        <circle cx="212" cy="156" r="5.2" fill="#101218" stroke="#ffffff" strokeWidth="1.1" strokeOpacity="0.65" />

        {/* Power LED + toggle switches */}
        <circle cx="150" cy="166" r="2.8" fill="#fde68a" />
        <line x1="162" y1="166" x2="174" y2="166" stroke="#ffffff" strokeWidth="1.3" strokeLinecap="round" strokeOpacity="0.52" />
        <line x1="182" y1="166" x2="194" y2="166" stroke="#ffffff" strokeWidth="1.3" strokeLinecap="round" strokeOpacity="0.52" />
      </g>

      {/* Gold-ringed side 3.5 mm AUX input jack at x=378, y=156 */}
      <g>
        <rect
          x="362"
          y="149"
          width="16"
          height="14"
          rx="2.5"
          fill="#101218"
          stroke="#fbbf24"
          strokeWidth="1.4"
        />
        <circle cx="378" cy="156" r="4" fill="#fde68a" />
        <text
          x="370"
          y="141"
          textAnchor="middle"
          fill="#fbbf24"
          fontSize="9"
          fontWeight="700"
          letterSpacing="0.08em"
          fontFamily="var(--font-geist-mono), monospace"
        >
          IN
        </text>
      </g>
    </svg>
  )
}

export function PrecisionCableSvg({
  pathProgress,
  className,
}: {
  pathProgress?: MotionValue<number>
  className?: string
}) {
  return (
    <svg
      viewBox="0 0 260 110"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="prism-cable-grad" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="#fde68a" />
          <stop offset="50%" stopColor="#f59e0b" />
          <stop offset="100%" stopColor="#b45309" stopOpacity="0.72" />
        </linearGradient>
        <linearGradient id="prism-plug-body" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="#232633" />
          <stop offset="100%" stopColor="#0d0f15" />
        </linearGradient>
      </defs>

      {/* Gold-plated 3.5 mm TRS tip & barrel (aligned with y=56) */}
      <g>
        {/* Tip + Ring + Sleeve */}
        <path
          d="M 4 56 L 11 52.5 H 34 V 59.5 H 11 Z"
          fill="#fbbf24"
          stroke="#fef3c7"
          strokeWidth="0.95"
        />
        {/* Black TRS insulator bands */}
        <line x1="17" y1="52.5" x2="17" y2="59.5" stroke="#090a0e" strokeWidth="1.8" />
        <line x1="25" y1="52.5" x2="25" y2="59.5" stroke="#090a0e" strokeWidth="1.8" />
        {/* Machined anodized plug barrel */}
        <rect
          x="34"
          y="46"
          width="34"
          height="20"
          rx="4"
          fill="url(#prism-plug-body)"
          stroke="#ffffff"
          strokeWidth="1.35"
          strokeOpacity="0.78"
        />
        {/* Knurled grip lines */}
        <line x1="44" y1="49" x2="44" y2="63" stroke="#ffffff" strokeWidth="0.9" strokeOpacity="0.34" />
        <line x1="50" y1="49" x2="50" y2="63" stroke="#ffffff" strokeWidth="0.9" strokeOpacity="0.34" />
        <line x1="56" y1="49" x2="56" y2="63" stroke="#ffffff" strokeWidth="0.9" strokeOpacity="0.34" />
        {/* Strain relief collar */}
        <rect
          x="68"
          y="50.5"
          width="9"
          height="11"
          rx="2"
          fill="#181a22"
          stroke="#fbbf24"
          strokeWidth="1"
          strokeOpacity="0.7"
        />
      </g>

      {/* Luminous gold-amber shielded cable */}
      {pathProgress ? (
        <motion.path
          d="M 77 56 C 118 56, 134 34, 174 44 C 210 53, 224 74, 256 64"
          stroke="url(#prism-cable-grad)"
          strokeWidth="2.8"
          strokeLinecap="round"
          style={{ pathLength: pathProgress }}
        />
      ) : (
        <path
          d="M 77 56 C 118 56, 134 34, 174 44 C 210 53, 224 74, 256 64"
          stroke="url(#prism-cable-grad)"
          strokeWidth="2.8"
          strokeLinecap="round"
        />
      )}
    </svg>
  )
}
