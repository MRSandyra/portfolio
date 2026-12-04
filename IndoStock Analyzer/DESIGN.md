---
name: IndoStock Analyzer
description: Clear evidence wayfinding for traceable Indonesian equity analysis.
colors:
  wayfinding-yellow: "#ffcc00"
  caution-yellow-soft: "#f7df7a"
  sign-black: "#0b0b0b"
  frame-black: "#1a1a1a"
  cool-paper: "#f7f7f4"
  working-gray: "#eeeeea"
  divider-gray: "#d9d9d3"
  outline-gray: "#96968f"
  secondary-gray: "#555550"
  white: "#ffffff"
  available-green: "#2f7768"
  failure-red: "#b83a3a"
  source-blue: "#276c91"
  focus-blue: "#246bce"
typography:
  display:
    fontFamily: "Atkinson Next, Segoe UI, sans-serif"
    fontSize: "clamp(4.6rem, 7vw, 6rem)"
    fontWeight: 700
    lineHeight: 0.8
    letterSpacing: "-0.04em"
  headline:
    fontFamily: "Atkinson Next, Segoe UI, sans-serif"
    fontSize: "clamp(1.9rem, 3.2vw, 3.35rem)"
    fontWeight: 700
    lineHeight: 0.95
    letterSpacing: "-0.035em"
  title:
    fontFamily: "Atkinson Next, Segoe UI, sans-serif"
    fontSize: "1.18rem"
    fontWeight: 700
    lineHeight: 1.2
  body:
    fontFamily: "Atkinson Next, Segoe UI, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.45
  label:
    fontFamily: "Atkinson Next, Segoe UI, sans-serif"
    fontSize: "0.76rem"
    fontWeight: 750
    lineHeight: 1.2
    letterSpacing: "0.075em"
rounded:
  square: "0px"
spacing:
  tight: "0.5rem"
  control: "0.75rem"
  panel: "1.5rem"
  section: "4.5rem"
components:
  import-button:
    backgroundColor: "{colors.wayfinding-yellow}"
    textColor: "{colors.sign-black}"
    typography: "{typography.label}"
    rounded: "{rounded.square}"
    padding: "0.72rem 1rem"
  search-field:
    backgroundColor: "{colors.white}"
    textColor: "{colors.sign-black}"
    typography: "{typography.body}"
    rounded: "{rounded.square}"
    padding: "0.7rem 0.75rem"
  filter-option-active:
    backgroundColor: "{colors.wayfinding-yellow}"
    textColor: "{colors.sign-black}"
    typography: "{typography.body}"
    rounded: "{rounded.square}"
    padding: "0.88rem 0.65rem"
  method-badge:
    backgroundColor: "{colors.sign-black}"
    textColor: "{colors.white}"
    typography: "{typography.label}"
    rounded: "{rounded.square}"
    padding: "0.36rem 0.55rem"
  row-action:
    backgroundColor: "{colors.sign-black}"
    textColor: "{colors.white}"
    rounded: "{rounded.square}"
    size: "2.2rem"
  checkpoint-active:
    backgroundColor: "{colors.wayfinding-yellow}"
    textColor: "{colors.sign-black}"
    typography: "{typography.body}"
    rounded: "{rounded.square}"
    padding: "0.65rem 0.75rem"
  selected-record:
    backgroundColor: "{colors.sign-black}"
    textColor: "{colors.white}"
    rounded: "{rounded.square}"
    padding: "1.55rem 1.65rem"
---

# Design System: IndoStock Analyzer

## Overview

**Creative North Star: "Clear Evidence Wayfinding"**

Clear Evidence Wayfinding treats analysis as a signed route through facts, gaps, and sources. It borrows the decisive orientation of a transport terminal—yellow direction fields, sign black, square icon plates, thin frames, and edge-locked arrows—while keeping the familiar controls and high scanability an Operate surface needs.

The system is measured rather than theatrical: flat state layers replace ornamental depth, humanist type keeps dense data readable, and uncertainty remains visible beside every score. The visual world can support many report-viewing surfaces, but the dashboard's particular three-column composition is an expression of the system, not a global layout mandate.

**Key Characteristics:**

- High-contrast yellow, sign black, cool gray, and white organize the route.
- Square plates, thin frames, and direct labels make states legible at a glance.
- Atkinson Hyperlegible Next carries display, interface, and data roles with one humanist voice.
- Flat tonal layering and restrained motion keep attention on evidence and uncertainty.

## Colors

The palette behaves like signage: yellow orients, black anchors, cool grays structure work, and state colors appear only when they communicate meaning.

### Primary

- **Schiphol Wayfinding Yellow:** Marks the active route, selected records, report orientation, and high-priority actions.

### Secondary

- **Sign Black:** Grounds navigation, selected-detail surfaces, icon plates, and decisive actions.
- **Cool Working Grays:** Separate data regions, frames, dividers, secondary copy, and inactive controls without introducing decorative color.

### Tertiary

- **Available Green:** Reserved for confirmed available or successful states.
- **Failure Red:** Reserved for failures, errors, and unavailable evidence that requires attention.
- **Source Blue:** Reserved for source-oriented links and secondary informational actions.
- **Focus Blue:** Reserved for keyboard focus; it must remain distinct from content state colors.

### Neutral

- **Cool Paper:** The quiet application background around the working surface.
- **White:** The primary data surface and pictogram color on dark plates.
- **Frame Black:** Reinforces thin structural boundaries where sign black would be visually too heavy.

### Named Rules

**The Orientation Rule.** Yellow identifies the route, active selection, or primary wayfinding action; it is never ambient decoration.

**The Meaningful State Rule.** Green, red, blue, and soft yellow appear only when availability, failure, provenance, focus, or loading gives them a semantic job.

## Typography

**Display Font:** Atkinson Hyperlegible Next (with Segoe UI and sans-serif fallbacks)

**Body Font:** Atkinson Hyperlegible Next (with Segoe UI and sans-serif fallbacks)

**Character:** A single humanist variable family keeps monumental ticker codes, dense tables, and small evidence labels related. Tight display spacing creates sign-like authority; generous body line height protects comprehension.

### Hierarchy

- **Display** (700, fluid 4.6–6rem, 0.8 line height): Monumental ticker codes and other destination identifiers.
- **Headline** (700, fluid 1.9–3.35rem, 0.95 line height): Report bands and major section waypoints.
- **Title** (700, 1.18rem, 1.2 line height): Panel titles and local destinations.
- **Body** (400, 1rem, 1.45 line height): Explanations, evidence, methodology, and control content; long explanatory copy stays near 58–63 characters per line.
- **Label** (750, 0.76rem, 0.075em tracking): Uppercase badges, table headers, metadata, and compact status signals.

### Named Rules

**The One Humanist Voice Rule.** Use weight, scale, spacing, and case within Atkinson Hyperlegible Next before introducing another family.

**The Destination Scale Rule.** Monumental type names the current destination; dense supporting evidence stays compact and calm.

## Layout

Use framed, edge-aligned regions with a visible route from overview to evidence. The desktop dashboard demonstrates a narrow-filter, broad-comparison, selected-detail arrangement inside a maximum 1720px working canvas, but new surfaces should choose the fewest columns their task requires rather than copying that composition.

At 1180px, secondary navigation may recede and detail can move below comparison content. At 820px, major regions stack and horizontal filter sets may scroll. At 520px, secondary table columns may hide so ticker, score, and coverage remain usable. Preserve information priority rather than merely shrinking every region.

Spacing is compact inside controls and tables, moderate inside panels, and generous between major evidence sections. Alignment belongs to frames, baselines, and route edges; avoid floating islands of unrelated content.

## Elevation & Depth

The system is flat by default and uses no resting card shadows. Depth comes from black, white, yellow, and gray tonal layers, one-pixel frames, selected-row fills, and adjacency. The only implemented shadow is a low ambient lift on transient toast feedback; it is not a general card treatment.

### Shadow Vocabulary

- **Transient Ambient:** A soft 8px/24px shadow at 25% black supports floating toast feedback only.

### Named Rules

**The Flat Route Rule.** Resting surfaces stay flat; use tone, frame, and state before elevation.

## Shapes

The form language is square and infrastructural. Controls, fields, badges, cards, icon plates, and selected states use zero radius; one-pixel strokes create boundaries, while two-pixel borders are reserved for emphatic actions and transient feedback. Pictograms sit in square plates and use simple rounded-line SVG strokes for legibility.

**The Square Plate Rule.** Do not soften the system with default rounded cards or pill controls; a square silhouette is part of the wayfinding identity.

## Components

Components are direct, framed, and stateful. Every active, unavailable, loading, or selected condition must be readable in text as well as color.

### Buttons

- **Shape:** Square-edged with compact, confident padding and no decorative shadow.
- **Primary:** Wayfinding yellow on sign black; used for importing a report or advancing along the main route.
- **Dark action:** Sign black on white for local actions; source-oriented hover may shift to Source Blue.
- **Hover / Focus:** Hover swaps tone without changing geometry. Keyboard focus uses a 3px Focus Blue outline with clear offset; press feedback moves by only 1px.

### Chips

- **Style:** Compact uppercase labels with a one-pixel border, strong weight, and measured tracking.
- **State:** Method and calibration badges use sign black; report-type badges inherit the orientation field. Chips describe state and never masquerade as recommendations.

### Cards / Containers

- **Corner Style:** Square, always.
- **Background:** White and working gray for inspection surfaces; sign black for the selected record and warnings about analytical boundaries.
- **Shadow Strategy:** Flat at rest, with one-pixel frames and tonal separation.
- **Internal Padding:** Compact panels use about 1–1.65rem; major sections use a broader responsive inset.

### Inputs / Fields

- **Style:** White fill, one-pixel secondary-gray border, square edge, and an inline pictogram where it improves scanning.
- **Focus:** A 3px Focus Blue outline outside the field wrapper.
- **Error / Disabled:** Preserve the entered value and explain the failure explicitly; do not rely on red alone.

### Navigation

Navigation sits on sign black with white or muted-gray labels. The active destination turns yellow and gains a two-pixel underline; hover uses a shallow black tonal step. On narrower working widths, secondary navigation may hide while the product identity and report import remain available.

### Evidence Checkpoint

Evidence checkpoints are framed route stops with a square code plate, component name, explicit availability text, and numeric value. The selected stop becomes yellow with a reversed black code plate; hover changes the frame before it changes the fill.

### Selected Record

The selected record uses a sign-black field, monumental yellow ticker code, tabular-numeric score, explicit coverage, and a vertical evidence route. This is the signature inspection surface, not a generic promotional card.

**The Explicit State Rule.** Pair color with direct labels, counts, coverage, or status text whenever state affects interpretation.

## Do's and Don'ts

### Do:

- **Do** use yellow to sign the active route, selected record, or primary wayfinding action.
- **Do** preserve explicit uncertainty, coverage, failure, calibration, and provenance labels beside analytical values.
- **Do** use square icon plates, thin frames, and edge alignment to connect related evidence.
- **Do** maintain keyboard-visible focus and reduced-motion behavior on every interactive pattern.
- **Do** adapt layouts around task priority; keep comparison and evidence readable before preserving any particular column count.

### Don't:

- **Don't** turn exploratory scores into buy, sell, or performance recommendations.
- **Don't** use state colors decoratively or make color the only carrier of meaning.
- **Don't** add rounded dashboard cards, soft pills, gradients, or resting shadows that weaken the signage language.
- **Don't** hide partial data, source failures, unavailable components, or calibration limits to make results appear cleaner.
- **Don't** promote the dashboard's three-column first viewport into a universal composition rule.
