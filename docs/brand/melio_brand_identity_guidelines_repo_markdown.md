# Melio — Brand & Identity Guidelines (Electric Magenta · Digital & AI)

> Repo-ready brand specification for digital products, marketing campaigns, and AI coding agents.

---

## 1. Brand Essence & Strategy

- **Vision:** Build the world's most customer-centric food system.
- **Mission:** Make eating well an everyday possibility for everyone—without choosing between quality, convenience, and affordability.
- **Core Symbolism:** Two overlapping arches of a **single hue** (Creators/Demand on the left, Kitchens/Supply on the right) carving out a negative-space **bowl** in the center.
- **Personality:** Bold & Expressive, Creator-First, Single-Hue Clarity, AI-Native, Appetite & Warmth.

---

## 2. The Mark: Construction, Clearspace & Sizes

- **ViewBox:** `68 × 48` (`1.417 : 1` aspect ratio), `20u` arch radius, `14u` negative-space bowl cutout.
- **Minimum Clearspace:** `0.5×` mark height on all four sides.
- **Minimum Digital Mark Size:** `24px` width (`16px` for favicons using the Solid 2-Tone Micro fallback).
- **Minimum Horizontal Lockup:** `88px` total width.

---

## 3. Product Architecture & Visual Rules

Melio uses an **endorsed monolithic architecture** for its three core platforms, separated cleanly from downstream consumer food brands:

1. **Layer 01 · Core Hub — `melio HQ`**: Central AI orchestration, matching, and unit economics. Defaults to dark slate (`#0F172A`) with Luminous Orchid (`#E879F9`) telemetry highlights.
2. **Layer 02A · Demand Generation — `melio Studio`**: Creator conversational AI workspace. Light-first (`#FFFFFF` / `#F6F4EF`) with expressive Electric Magenta (`#C026D3`) AI prompts and Magenta Mist (`#FDF4FF`) cards.
3. **Layer 02B · Supply & Fulfillment — `melio Kitchen`**: Restaurant operations OS. High-contrast `#FFFFFF` ticket surfaces with `#0F172A` ink for kitchen glare legibility.
4. **Layer 03 · Consumer Output — Creator Virtual Food Brands (House of Brands)**: Independent consumer identities, colors, typography, and packaging. Never force Melio's Electric Magenta onto consumer menus (optional subtle `Powered by melio` footer endorsement).

### Visual Treatment Rules
- **Monolithic Mark Unity:** Studio, Kitchen, and HQ never get separate icons or custom hue palettes.
- **Descriptor Tag Syntax:** Differentiate products solely via an uppercase `Spline Sans Mono` descriptor pill (`STUDIO`, `KITCHEN`, `HQ`)—in `#FDF4FF` with `#A21CAF` text (`#F5D0FE` border) on light stages, or `#E879F9` (`14%` fill, `35%` border) with `#E879F9` text on dark stages.

---

## 4. Approved Logo Treatments

| Treatment | Surface | Arch Fills (Left / Right) | Wordmark Ink | Use Case |
| :--- | :--- | :--- | :--- | :--- |
| **01 · Primary Light** | `#FFFFFF` / `#F6F4EF` | `#C026D3` (`46%` / `88%`) | `#0F172A` | Default for Studio, Kitchen, web & light cards |
| **02 · Dark Inverted** | `#0F172A` | `#E879F9` (`50%` / `92%`) | `#FFFFFF` | HQ, dark mode & mobile splash screens |
| **03 · Monochrome Ink** | `#F6F4EF` / `#FFFFFF` | `#0F172A` (`45%` / `92%`) | `#0F172A` | Thermal kitchen receipts, legal docs & stamps |
| **03B · Monochrome White** | `#0F172A` / Dark photo | `#FFFFFF` (`45%` / `92%`) | `#FFFFFF` | Dark single-ink stamps, watermarks & overlays |
| **04 · Solid 2-Tone Micro** | `#FFFFFF` | `#F0ABFC` / `#C026D3` (100%) | N/A (Mark only) | `16px–24px` favicons & low-DPI surfaces |

### Good Use vs. Bad Use
- **Do:** Use clean neutral stages (`#FFFFFF`, `#F6F4EF`, `#0F172A`), protect the mark inside a solid pill container over food photography, and use `#FDF4FF` for soft AI highlight surfaces.
- **Don't:** Never split the two arches into different hues, tint the `melio` wordmark magenta on white, fill in the negative-space bowl, outline/stroke the arches, stretch or rotate the mark, or place magenta on a magenta background.

---

## 5. Color Architecture

| Role | Token | Hex | Usage |
| :--- | :--- | :--- | :--- |
| **Primary Brand** | `electric-magenta` | `#C026D3` | Light-mode mark, active AI indicators, decorative accents |
| **Accessible Primary** | `deep-orchid` | `#A21CAF` | Primary buttons, links, small text on white (`>= 4.5:1` WCAG AA) |
| **Dark Mode Brand** | `luminous-orchid` | `#E879F9` | Dark-surface mark, dark-mode highlights, AI glows |
| **Soft Surface Tint** | `magenta-mist` | `#FDF4FF` | AI prompt bubbles, selected rows, sub-brand pill backgrounds |
| **Primary Ink / Dark Stage** | `deep-slate` | `#0F172A` | Wordmark ink on light, primary headings, dark-mode ground |
| **Primary Surface** | `surface-container` | `#FFFFFF` | Card stages, kitchen pass tickets |
| **Canvas Ground** | `warm-paper` | `#F6F4EF` | App canvas background |
| **Secondary Ink** | `warm-stone` | `#57534E` | Supporting copy, captions, metadata |

---

## 6. Digital Typography

- **Wordmark & Display:** `Outfit` (`700` Bold, `-0.03em` tracking, headlines `24px–48px`) — geometric warmth echoing the arches.
- **UI, Menus & Body:** `Instrument Sans` (`400`, `500`, `600`, `700`, body `13px–16px`) — crisp legibility for dense product UI.
- **Data, Prices & AI Tags:** `Spline Sans Mono` (`400`, `500`, `600`, labels `10px–13px`) — tabular clarity for order IDs, margins, prep times, and product tags.

---

## 7. App Icons & Digital Surfaces

Use the standalone tonal arches mark inside a rounded squircle container (`25%` corner radius) for mobile apps, social avatars, and browser favicons:

- **Light App Icon:** `#FFFFFF` background with `#E2DFD7` border and `#C026D3` arches (`46%` / `88%`).
- **Dark App Icon / Favicon:** `#0F172A` background with `#E879F9` arches (`50%` / `92%`) — primary favicon and HQ / splash icon.
- **Magenta Mist App Icon:** `#FDF4FF` background with `#F5D0FE` border and `#C026D3` arches (`46%` / `88%`) — AI feature & Studio highlight tile.

---

## 8. AI-Friendly Brand & Interface Principles

1. **SVG-First Portability:** Always render the mark as clean inline SVG or via the standalone `.svg` assets.
2. **Quiet Intelligence:** Use Electric Magenta tonal arch pulses for AI thinking states—never generic rainbow gradients or sci-fi sparkles.
3. **Voice & Copy:** Direct, culinary-smart, encouraging, zero-jargon. Use outcome-oriented verb phrases on buttons (`Launch brand`, `Match kitchens`, `Approve menu`).
