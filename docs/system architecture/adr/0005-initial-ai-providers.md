# ADR 0005: Initial AI providers for the AI Brand Builder

**Status:** Accepted
**Date:** 2026-12-23
**Feature:** [001: AI Brand Builder (Backend)](../../../specs/001-backend-ai-brand-builder/solution-design.md), phase 0 (tasks 0.1 to 0.7)
**Related:** [Architecture proposal](../melio-architecture-proposal.md) §4.4 (ports and adapters) and §7.1 Q7 (LLM provider strategy)

> *In plain words:* before building the brand builder, we tested the two AI services the design had chosen, one for conversation and one for images. Both work from Spain and are good enough. We keep both, and we make logos as PNG images rather than editable SVG files for now.

## Context

The solution design chose Claude Opus 5.5 for the conversation and Nano Banana 3 for images, behind the `LlmProvider` and `ImageGenerator` ports. Two things were not confirmed:

1. Whether Nano Banana 3 is available to an account in Spain.
2. Whether it can produce editable logos (SVG).

Phase 0 tested both providers with throwaway code outside the repository, using the founder's personal accounts (solution design §13.2).

## What we tested and found

### Accounts and spending caps

| Provider | Account | Cap |
|---|---|---|
| Anthropic | Individual, $5 prepaid credit, auto-reload off | Monthly limit $15 (raise it before the phase 7 quality check, task 7.8) |
| Google AI Studio | Project `melio-phase0`, Tier 1 prepay | €5 prepaid credit |

### Conversation: Claude Opus 5.5 (`claude-opus-5-5`)

The same idea ("a Korean tacos brand for my followers in Barcelona") was sent in Spanish, Catalan and English, with streaming and one action shaped like `save_restaurant_concept`, whose cuisine and format accept only the values in the spec lists.

- **Language:** the reply came back in the creator's language every time.
- **Action:** Claude called it **before** replying in all three languages, with valid values: `Korean` + `Mexican` fusion, `tacos and burritos`, and the right language code. Our validation accepted every call.
- **Reply:** a short summary of the concept and one question, with no promises.
- **Speed:** two calls per language (the action, then the reply), about 2.5 s each.
- **Cost:** about 2,300 input and 360 to 410 output tokens per language, $0.016 to $0.017 each; **$0.051** for the whole test. That is well under the design's estimate of up to $1.40 for a full 20-turn conversation.

### Images: Nano Banana 3 (`gemini-nano-banana-3`)

- **Availability:** listed and usable from an account in Spain, on the paid tier only. The account also lists Nano Banana 2.1 (`gemini-nano-banana-2.1`), Nano Banana 2 (`gemini-3.1-flash-image`), Nano Banana 2 Lite (`gemini-3.1-flash-lite-image`) and Nano Banana Pro (`gemini-3-pro-image`).
- **Native transparency and SVG layering:** the Gemini API rejects `image_config.background` and `image_config.task` (`SVG_LAYERING`) with HTTP 400, at no cost. The SDK documents them, but they appear to be available only on Vertex AI.
- **PNG logo:** with "transparent background" in the brief, the result was 1024×1024 with real transparency (85% of pixels fully transparent), the brand name spelled exactly and a polished icon. 17 s.
  - The transparent pixels still carry hidden colour data, which some tools display. Clear it when saving.
- **SVG logo, written as code by the same model (text-only reply):** valid and editable, about 8.7 KB (10 groups, 26 paths), with no embedded raster images or scripts. 24 s. Drawbacks:
  - the code arrives wrapped in markdown fences
  - the wordmark depends on an installed font (Impact)
  - the icon is less polished than the PNG
  - the model added a tagline nobody asked for
- **Dish image:** 4:3 at 1K, returned as JPEG. Photorealistic and faithful to the brief; ready for a menu. 10 s.
- **Usage:** 5 requests, 296 input tokens and 11,717 output tokens (thinking included). **Cost: pending.** Google had not shown it yet when this ADR was written, and it can take more than 24 hours. Add it here once it appears.

## Decision

1. **Conversation:** keep **Claude Opus 5.5** (`claude-opus-5-5`) behind `LlmProvider`, as in the solution design.
2. **Images:** keep **Nano Banana 3** (`gemini-nano-banana-3`) behind `ImageGenerator`, through the Gemini API with an AI Studio key.
3. **Logos are generated as PNG** with a transparent background requested in the brief. Editable SVG is not part of this feature.

## Consequences

- **Phase 5:**
  - The `GeminiImageGenerator` adapter does not send `background` or `task`.
  - Logos are stored as PNG, after clearing the colour data under transparent pixels; dish and main images as the JPEG returned.
  - Task 5.3 (SVG cleaning) is not needed. Mark it "not needed, PNG chosen".
- **Speed:** images take 10 to 25 s each, which confirms that they must run in the background worker (solution design §7.4).
- **Data handling:** both providers process creator content outside Melio, as the privacy notice and the legal review already assume. Before real creators use the service, both must run on company accounts on paid terms (solution design §12, release stage 2).
- **Phase 2:** the trial supports the design's choice to have Claude call `save_restaurant_concept` before replying. Validating the action input in our code worked as designed.

## Alternatives kept open

- **Editable SVG logos later:** vectorize the chosen PNG when a brand is confirmed, or ask the model for SVG code as tested above (strip the fences, convert text to paths, clean the SVG). Either can be added behind `ImageGenerator` without changing business logic.
- **Native SVG layering or transparency:** possibly available through Vertex AI. Revisit if the hosting decision moves to Google Cloud.
- **Claude Opus 5.6** (`claude-opus-5-6`): a newer model at the same price as Opus 5.5 ($4 / $20 per million tokens). Add it as a candidate in the phase 7 model comparison (task 7.8) alongside Opus 5.5 and Sonnet 5.5.
- **Other image models:** Nano Banana Pro and Nano Banana 2 / 2 Lite are listed on the same account, if cost or quality calls for a change.
