---
name: audioreconstruction Hosted App
description: A restrained SaaS workspace for reconstructing audio and collecting finished FLACs.
---

# audioreconstruction Hosted App

## Overview

The hosted app should feel as polished and responsive as Vercel and Linear. Use crisp alignment, restrained density, clear action hierarchy, and quiet feedback. Keep the audioreconstruction wordmark and the matte, warm character of the [shared design system](../DESIGN.md).

Use the shared design system as the source for color, typography, spacing, and radius tokens. This document specifies how to apply those tokens to the workspace as it is built.

## Colors

- Use Obsidian Ground and Bone Ink in dark mode, and Light Paper and Light Ink in light mode. Use the matching graphite or light card surfaces, hairline borders, and muted ink to distinguish sections and secondary information.
- Keep primary controls monochrome. Reserve Signal Amber and its light-mode counterparts for keyboard focus, active cues, and completed FLAC affordances. Use ink and a surface change for selected rows. Pair errors and statuses with readable labels.
- Keep the workspace and sign-in pages matte. Use solid surfaces with subtle tonal differences, and save the public site's violet and ember effects for its storytelling surfaces.

## Typography

Use Almarai for compact page titles where a brand moment is useful, Geist for interface text, and Geist Mono with tabular figures for allowance, file size, duration, and progress. Give filenames and the current action the strongest weight in their rows. Use sentence case for labels and actions.

**The Tight Title Rule.** Page and brand titles — the workspace heading and the auth heading — carry tight tracking (-0.035em) and match each other. Interface and body text keep normal tracking. Titles, subheads, and short status labels drop trailing periods; full-sentence status and helper text keeps normal punctuation.

## Layout

Use the shared header height and responsive gutters. Keep the header compact, with the brand and identity controls easy to find. Align the uploader, allowance, and job tracker to a shared grid. Keep one primary action prominent in each state. Give the track list stable columns on wide screens and stack metadata under the filename on narrow screens, with the file action still easy to reach.

## Elevation & Depth

Separate surfaces with spacing, hairlines, and modest tonal steps. Keep inline work flat. Use an overlay and any shared elevation sparingly for menus and dialogs so their relationship to the underlying task stays clear.

## Shapes

Use the shared medium radius for controls and the larger panel radii for the uploader and job containers. Reserve pills for compact status labels. Apply the same corner geometry to Clerk surfaces where the theme supports it.

## Components

- Use shared `@workspace/ui` primitives for buttons, fields, dialogs, progress, and alerts. Match Clerk's controls to their surfaces, typography, and focus treatment. Keep the guest action easy to find alongside sign-in.
- On the dedicated Clerk sign-in and sign-up pages, center the card at optical center of the viewport with the audioreconstruction mark above it, matching the entry screen. Let the card keep Clerk's natural width.
- Show allowance and file limits beside the uploader. Keep track rows in place as upload, job, and file statuses change. Show each completed file's download action in its row and explain failed or rejected files there.
- Make motion brief, interruptible, and tied to an action or meaningful state change. Use subtle fades and named property transitions for controls and status updates. Keep the layout steady through polling. Respect reduced-motion preferences and leave native scrolling in charge.

## Do's and Don'ts

- Maintain at least 4.5:1 contrast for body text and status labels in both themes. Use visible keyboard focus and announce meaningful job and file updates to assistive technology.
- Show real progress when the app can measure it. For queued work, describe the current state in plain language and keep available actions visible.
- Pair every relative countdown with its exact local reset time in brackets, e.g. "resets in 19h 32m (at 2:14 pm)", so the reset moment is unambiguous.
- Keep decorative glows, waveform loops, scroll choreography, and ambient animation out of the workspace.
