---
name: "Melio — Electric Magenta Design System"
description: "Bold, expressive, AI-native food platform design system pairing Electric Magenta and Luminous Orchid with Deep Slate and Warm Paper."
---

## Overview

Melio is an AI-native food technology company connecting creators with engaged audiences (**Melio Studio**) to restaurants with spare kitchen capacity (**Melio Kitchen**), orchestrated centrally by **Melio HQ**.

This design system translates the **Bold & Expressive · Electric Magenta** brand guidelines into a cohesive digital interface language:
- **Brand Personality:** Creator-driven, AI-native, hospitality-warm, and unmistakable.
- **Design Style:** Architectural Minimalism with High-Contrast Neutral Surfaces and Single-Hue Tonal Accents.
- **Surface Polarity:** Light-first for **Melio Studio** (`#F6F4EF` Warm Paper / `#FFFFFF` Pure White) and **Melio Kitchen** (high-contrast `#FFFFFF` ticket surfaces for kitchen glare legibility); dark-first (`#0F172A` Deep Slate) for **Melio HQ** telemetry and mobile splash screens.
- **Do's and Don'ts:**
  - **Do** keep the Single-Hue Tonal Arches mark (`#C026D3` on light, `#E879F9` on dark) strictly single-hue with `#0F172A` or `#FFFFFF` wordmark ink.
  - **Do** differentiate Melio Studio, Melio Kitchen, and Melio HQ solely via uppercase `Spline Sans Mono` descriptor tags (`STUDIO`, `KITCHEN`, `HQ`)—never separate icons or distinct brand hues.
  - **Don't** render body text or wordmarks in Electric Magenta on white, never place magenta-on-magenta, and never force Melio's platform magenta onto downstream creator virtual restaurant menus.

## Colors

Electric Magenta (`#C026D3`) anchors the brand mark and active AI indicators, while Deep Orchid (`#A21CAF`) guarantees WCAG AA contrast (`>= 4.5:1`) for interactive buttons, links, and small text on light surfaces. On dark surfaces (`#0F172A`), Luminous Orchid (`#E879F9`) provides crisp visibility.

- **Brand Keys:** `electric-magenta` (`#C026D3`), `deep-orchid` (`#A21CAF`), `luminous-orchid` (`#E879F9`), `magenta-mist` (`#FDF4FF`), `deep-slate` (`#0F172A`), `warm-paper` (`#F6F4EF`).
- **Light Mode:** Warm Paper (`#F6F4EF`) canvas with Pure White (`#FFFFFF`) elevated cards, Deep Slate (`#0F172A`) primary ink, and Warm Stone (`#57534E`) secondary ink.
- **Dark Mode:** Deep Slate (`#0F172A`) canvas with elevated slate containers (`#1E293B`), crisp white ink, and Luminous Orchid (`#E879F9`) accents.

```yaml
colors:
  electric-magenta: "#C026D3"
  deep-orchid: "#A21CAF"
  luminous-orchid: "#E879F9"
  magenta-mist: "#FDF4FF"
  deep-slate: "#0F172A"
  warm-paper: "#F6F4EF"
  warm-stone: "#57534E"
  hairline: "#E2DFD7"
  success: "#15803D"
  on-success: "#FFFFFF"
  warning: "#B45309"
  on-warning: "#FFFFFF"
  error: "#B91C1C"
  on-error: "#FFFFFF"
  light:
    primary: "#A21CAF"
    on-primary: "#FFFFFF"
    primary-container: "#FDF4FF"
    on-primary-container: "#701A75"
    secondary: "#0F172A"
    on-secondary: "#FFFFFF"
    surface: "#F6F4EF"
    on-surface: "#0F172A"
    surface-container: "#FFFFFF"
    surface-container-low: "#FAF9F6"
    on-surface-variant: "#57534E"
    outline: "#CBD5E1"
    outline-variant: "#E2DFD7"
  dark:
    primary: "#E879F9"
    on-primary: "#3B0764"
    primary-container: "#581C87"
    on-primary-container: "#FAE8FF"
    secondary: "#F8FAFC"
    on-secondary: "#0F172A"
    surface: "#0F172A"
    on-surface: "#F8FAFC"
    surface-container: "#1E293B"
    surface-container-low: "#162032"
    on-surface-variant: "#94A3B8"
    outline: "#475569"
    outline-variant: "#334155"
```

## Typography

A three-font functional hierarchy balances expressive creator warmth with operational legibility:
- **Outfit** (`700` Bold, `-0.03em` tracking) for the `melio` wordmark and display headlines.
- **Instrument Sans** (`400`, `500`, `600`, `700`) for all UI controls, menus, conversational AI copy, and body text.
- **Spline Sans Mono** (`400`, `500`, `600`) for tabular order telemetry, margins, prep times, and sub-brand descriptor tags (`STUDIO`, `KITCHEN`, `HQ`).

```yaml
typography:
  display-lg:
    fontFamily: "Outfit"
    fontSize: 42px
    fontWeight: 700
    lineHeight: 46px
    letterSpacing: -1.2px
  display-lg-mobile:
    fontFamily: "Outfit"
    fontSize: 32px
    fontWeight: 700
    lineHeight: 36px
    letterSpacing: -0.9px
  headline-lg:
    fontFamily: "Outfit"
    fontSize: 32px
    fontWeight: 700
    lineHeight: 38px
    letterSpacing: -0.8px
  headline-md:
    fontFamily: "Outfit"
    fontSize: 24px
    fontWeight: 700
    lineHeight: 28px
    letterSpacing: -0.5px
  title-lg:
    fontFamily: "Instrument Sans"
    fontSize: 18px
    fontWeight: 700
    lineHeight: 24px
    letterSpacing: -0.2px
  title-md:
    fontFamily: "Instrument Sans"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 22px
    letterSpacing: -0.1px
  body-lg:
    fontFamily: "Instrument Sans"
    fontSize: 15px
    fontWeight: 400
    lineHeight: 23px
    letterSpacing: 0px
  body-md:
    fontFamily: "Instrument Sans"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 21px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Instrument Sans"
    fontSize: 13px
    fontWeight: 400
    lineHeight: 19px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Instrument Sans"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0px
  label-md:
    fontFamily: "Instrument Sans"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 16px
    letterSpacing: 0.1px
  label-sm:
    fontFamily: "Spline Sans Mono"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 15px
    letterSpacing: 0.9px
```

## Layout & Spacing

The layout uses a **Fluid Grid** on mobile (`16px` page margins, `12px` gutters) and a **Fixed-Max-Width 12-Column Grid** (`max-width: 1200px`, `24px` gutters, `32px` page margins) on desktop. A strict `4px` base unit (`8px` primary rhythm) separates internal component padding from outer section spacing.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 12px
  gutter-lg: 16px
  gutter-xl: 24px
  section: 32px
  page-margin: 24px
```

## Elevation & Depth

Hierarchy relies on **tonal surface layering and hairline borders** rather than heavy drop shadows:
- On light surfaces, Pure White (`#FFFFFF`) cards sit on Warm Paper (`#F6F4EF`) separated by `1px` hairline borders (`#E2DFD7`).
- On dark **Melio HQ** surfaces, elevated panels step up from `#0F172A` to `#1E293B` with subtle `rgba(255, 255, 255, 0.1)` borders.
- Ambient shadows (`0 6px 18px rgba(15, 23, 42, 0.08)`) are reserved strictly for floating popovers, modals, and app icon tiles.

## Shapes

Clean geometric rounding echoes the curvature of the Single-Hue Tonal Arches while keeping operational tables and tickets crisp.

```yaml
rounded:
  sm: 6px
  DEFAULT: 10px
  md: 12px
  lg: 16px
  xl: 20px
  full: 9999px
```

## Motion & Micro-interaction

Motion is crisp, responsive, and understated. Interactive state changes land within `120ms`, while conversational AI cards and drawers enter smoothly with deceleration. Honor `prefers-reduced-motion` and animate only `transform` and `opacity`.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 240ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 160ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
```

## Voice & Content Strategy

- **Tone of Voice:** Direct, culinary-smart, encouraging, and zero-jargon.
- **Capitalisation:** Sentence case for headings, buttons, and body copy; uppercase `Spline Sans Mono` strictly for sub-brand descriptor tags (`STUDIO`, `KITCHEN`, `HQ`) and telemetry eyebrows.
- **Button & Action Labels:** Outcome-oriented verb phrases ("Launch brand", "Match kitchens", "Approve menu")—never generic "OK" or "Submit".
- **AI Presence:** Expressive and helpful; pair Electric Magenta tonal arch indicators with concrete next steps and live metrics.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
- **Typography** → `@components/typography.html` — `typography-display`, `typography-body`, `typography-label`
