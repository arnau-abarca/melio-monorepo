# Project Progress

Last updated: 2026-12-28

## Completed
- Reviewed the company brief and the Melio Studio, Melio Kitchen and Melio HQ product briefs.
- Proposed a shared architecture for all three products: a modular monolith, layered modules, selective ports and adapters, and asynchronous background work.
- Aligned the proposed backend with the team's bootcamp experience: Python and FastAPI.
- Kept the proposed frontend stack aligned with the team's experience: TypeScript, React, Next.js and Tailwind.
- Updated the architecture proposal to state the team's frontend training and explicitly name React in the frontend technology table.
- Wrote the spec for the backend AI Brand Builder in `specs/001-backend-ai-brand-builder/spec.md` and resolved its open product questions. Approved.
- Wrote the solution design for the same feature and resolved its open questions. Approved.
- Wrote the draft implementation plan (`plan.md`), with eight phases ordered by dependency.
- Aligned the architecture proposal with the real folder names (`docs/system architecture/`, `specs/<nnn>-<slug>/`).
- Wrote the draft task list (`tasks.md`): 139 numbered tasks across phases 0 to 7, with dependencies, checks and 12 small choices for review.
- Reviewed and approved the task list and its choices C1 to C12.
- Phase 1, tasks 1.1 to 1.5: root `.gitignore`, `backend/` uv project (Python 3.14), Ruff, mypy and pytest configured, settings (`infra/settings.py`, `.env.example`), and request logging (`infra/logging.py`). 11 tests pass.
- Phase 1, tasks 1.6 to 1.9: shared `kernel` with `Money`, UUIDv7 IDs, clocks, city names and markets, and error types. 68 tests pass in total.
- Phase 1, tasks 1.10 to 1.17: async SQLite database, Alembic migrations, FastAPI application with the standard error format, local login stand-in, event records, the five module folders with import-linter contracts, and `openapi.json`. 95 tests pass in total. The GitHub checks (`.github/workflows/backend.yml`) run on every pull request; the first run, on draft pull request #4, is green.
- Phase 1, tasks 1.18 to 1.23: the `partners` module. HQ creates and lists creators; creators see and correct their profile, answer the audience questions and accept the privacy notice; other modules get a view for the AI without contact details (FR-1 to FR-4). All tests pass.
- Phase 1, tasks 1.24 to 1.26: `uv run melio-sample-creator`, `backend/README.md`, and ADRs 0003 (SQLite locally) and 0004 (worker inside the application).
- Phase 1, task 1.27: the founder created a creator and corrected their city on `/docs`.
- Phase 1 closed: pull request #4 merged into `main` on 2026-12-24.
- Phase 1, task 1.28: code review of pull request #4, with its seven findings fixed (simultaneous changes, bulk changes, personal data in logs, contact details typed as a city, Barcelona spellings, email checks and the privacy notice version). 177 tests pass.
- Phase 2, tasks 2.1 to 2.4: the restaurant concept in the `brands` module (fixed lists, brand record, table, creating an empty brand and saving the concept). Draft brands follow a corrected profile city. 225 tests pass.
- Phase 2, tasks 2.5 to 2.8: the `LlmProvider` port, the free test version, the Claude adapter (tested without network, plus one paid test of three calls for $0.0125) and the cost of each run. 254 tests pass.
- Phase 2, tasks 2.9 to 2.12: tables for conversations, messages and AI runs; agent instructions `brand_builder_v1`; the action registry with `save_restaurant_concept`; and the context builder, with a test that contact details never reach the provider. 294 tests pass.
- Phase 2, tasks 2.13 to 2.16: creators start, list and reopen conversations, send messages and receive the reply live (Server-Sent Events). Turns run in the background, one at a time per conversation. 335 tests pass.
- Phase 2, tasks 2.17 to 2.20: `ConversationStarted` on the first message, last activity, history that only grows and can be resumed, conversation language, and retry after a failure. A refused message no longer blocks a conversation. 350 tests pass.
- Phase 2, tasks 2.21 to 2.24: HQ lists all brands and opens one with its conversation and AI cost (`analytics`), quality checks in `backend/evals/` with five samples, and tests of scenarios 2 and 3. 376 tests pass. The five samples also passed with the real Claude ($0.0669).
- Phase 2, task 2.25: the founder tried scenarios 2 and 3 with the real Claude and both work. Fine-tuning the tone is left for phase 3.
- Phase 2, code review of pull request #5, with its six findings fixed (a false error after a complete reply, a conversation that could stay blocked after a refusal, retrying a refused message, a false error when only the run record fails, cities over 100 characters, and the quality checks with an empty key). 382 tests pass.
- Phase 2 closed: pull request #5 merged into `main` on 2026-12-25. Milestone A reached: a creator's message becomes demand data that HQ can use.
- Phase 3, task 3.18: a retry is no longer offered when the reply was already complete. 383 tests pass.
- Phase 3, tasks 3.1 to 3.4: rules for identity, strategy, production, dishes, desired earnings and the average price, in the `brands` domain. 432 tests pass.
- Phase 3, task 3.5: one checklist of what a brand still needs, to accept the written concept and to confirm the brand. The agent and the API start using it in 3.10 and 3.11. 450 tests pass.
- Phase 3, task 3.6: the brand details, dishes, desired earnings and logo are saved in the database (`brands_brands` and the new `brands_dishes`). 458 tests pass.
- Phase 3, task 3.7: every change to a brand keeps a complete copy with a number and who made it (`brands_versions`), and records `BrandVersionCreated`. 467 tests pass.
- Phase 3, tasks 3.8 to 3.10: the agent can fill in and change the whole brand and its dishes (`save_brand_draft`) and record desired earnings (`set_desired_earnings`). After every action and in every turn it is told what is still missing. 498 tests pass.
- Phase 3, task 3.11: creators can see their brand, with its dishes, percentages and what is missing, and all its versions (`GET /v1/studio/brands/{id}` and `/versions`). 505 tests pass.
- Phase 3, task 3.12: HQ opens a brand with all its details, dishes, prices, desired earnings, missing items and versions. 506 tests pass.
- Phase 3, task 3.13: agent instructions `brand_builder_v2`, which cover the whole written brand, the menu and the desired earnings. 517 tests pass.
- Phase 3, task 3.14: 13 quality samples, with checks for complete menus, price labels, desired earnings, promises, internal notes and what must never be saved. 555 tests pass. Three runs with the real Claude ($0.62, $0.70 and $0.26) led to improvements in instructions v2.
- Phase 3, task 3.15: tests of scenario 6 (a dish and its price change, with both versions) and of the stored amounts of scenario 7, for the creator and HQ. 557 tests pass.
- Phase 3, task 3.19: four improvements to instructions v2 after the founder's first brand. `uv run python -m evals.chat` has a conversation with the real Claude in the terminal.
- Phase 3, task 3.20: a logo idea and a packaging idea can be saved in the brand and its versions.
- Phase 3, tasks 3.16, 3.21 and 3.22: the founder tried several versions of the instructions and went back to the original v2 on 2026-12-27. The others were deleted, and the review of how the agent talks is postponed to 5.17. 570 tests and the free run of the 13 samples pass.
- Phase 3, code review of pull request #6, with its one finding fixed (a brand that was announced and saved but never shown could not be retried). 572 tests pass.
- Phase 3 closed: pull request #6 merged into `main` on 2026-12-27. The agent creates a complete written brand that the creator can change.
- Phase 4, tasks 4.1 to 4.5: creators attach images, PDFs, Word documents and text to a conversation, with limits and a check that each file can be read, and download them (`files` module, local storage).
- Phase 4, tasks 4.6 to 4.10: the agent sees the files as untrusted content, and saves recipes with their original text, word for word, in the brand, its versions and HQ.
- Phase 4, tasks 4.11 to 4.13: agent instructions `brand_builder_v6` (v2 plus files and recipes), two more quality samples (15 in total) and a test of the whole flow. 694 tests and the free run of the samples pass.
- Phase 4, task 4.14: the founder tried a PDF recipe and a damaged file with the real Claude ($0.27), and both work.
- Phase 4, code review of pull request #7, with its twelve findings fixed (recipes saved cut short, from the wrong message or as a scanner's watermark, words of a recipe that were not found, text lost in Word documents, good PDFs reported as damaged, 16-bit scans seen as blank, RTF accepted as text, files not mentioned after a refusal, too few steps for several recipes, and files left behind by a failed upload). 707 tests pass.
- Phase 4 closed: pull request #7 merged into `main` on 2026-12-28. Creators can share files, and their recipes are kept with the original text.
- Phase 5, task 5.1: the `ImageGenerator` port and a free test generator. 712 tests pass.
- Phase 5, task 5.2: the Nano Banana 3 adapter and the price of each image. 734 tests pass. A real logo and a real dish photo came out well ($0.10 in total).
- Phase 5, tasks 5.3 and 5.4: SVG cleaning is not needed, and image jobs are saved in the database (`ai_image_jobs`). 742 tests pass.
- Phase 5, task 5.5: the background worker, which starts with the API and resumes unfinished images after a restart. 750 tests pass.
- Phase 5, task 5.6: the creator accepts the written concept (`POST /v1/studio/brands/{id}/accept-concept`). The agent cannot. 758 tests pass.
- Phase 0 (AI provider trial) completed: Claude Opus 5.5 handled all three languages and called the concept action correctly ($0.05). Nano Banana 3 is available from Spain and makes good transparent PNG logos and dish photos. Native SVG is not available through the Gemini API. Recorded in ADR 0005.

## Pending
- Implement the AI Brand Builder backend: phases 5 to 7, continuing with task 5.7. Fine-tuning how the agent behaves (5.17, 7.7 to 7.9 and 7.15) moved to a separate spec, not written yet.
- Add the Google cost of the phase 0 trial to ADR 0005.
- Write separate specs for the frontend and landing page with waiting list, and for authentication.
- Complete the legal review, and have someone with kitchen experience review the equipment list.
- Review and finalize the foundational architecture proposal.
- Resolve open infrastructure and provider decisions via ADRs when needed.
- Write product/feature-specific specs and solution designs before implementation.
