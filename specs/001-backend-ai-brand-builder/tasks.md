# 001: AI Brand Builder (Backend): Tasks

**Status:** Approved
**Last updated:** 2026-12-27
**Based on:** [plan.md](plan.md) (phases and order), [solution-design.md](solution-design.md) (how we build it) and [spec.md](spec.md) (what we build)
**Inherits:** [Melio System Architecture: Proposal](<../../docs/system architecture/melio-architecture-proposal.md>) (v0.2)

> **How to read this document.** Each task is small enough to finish and check in one sitting. Tasks follow the eight phases of the plan, in the same order.
>
> - **Number.** Each task has a number made of its phase and its position, for example **2.14**. Use it to refer to a task. Numbers never change. If a task is added later, it takes the next free number in its phase.
> - **Checkbox.** `[ ]` means not done and `[x]` means done.
> - **Needs.** The tasks that must be finished first. A dash (—) means none. A task can start as soon as everything it needs is done, even before earlier numbers in its phase.
> - **Check.** How to confirm the task is done. Unless a check says otherwise, it runs with the free test versions of Claude and Nano Banana and costs nothing.
> - **(you)** marks a task that needs the founder: an account, a decision or a review.
> - **Blocked or needs help?** Leave the box empty and add a line to the [log at the end](#blocked-or-needs-help).
>
> Every phase ends when its last task is done. That task applies the "when a phase is finished" rules in section 4 of the plan: tests and checks pass, you have checked the result, the memory bank is updated, and the pull request is merged.

---

## Overview

| Phase | Tasks | Needs | Milestone |
|---|---|---|---|
| [0. AI provider trial](#phase-0-ai-provider-trial) | 0.1 to 0.9 | API accounts | |
| [1. Foundations and creator profiles](#phase-1-foundations-and-creator-profiles) | 1.1 to 1.28 | Nothing | |
| [2. Conversation and restaurant concept](#phase-2-conversation-and-restaurant-concept) | 2.1 to 2.26 | Phase 1, and 0.8 for Claude | A |
| [3. Complete brand](#phase-3-complete-brand) | 3.1 to 3.22 | Phase 2 | |
| [4. Files and recipes](#phase-4-files-and-recipes) | 4.1 to 4.15 | Phase 3 | |
| [5. Logos and images](#phase-5-logos-and-images) | 5.1 to 5.17 | Phase 4, and 0.8 for images | B |
| [6. Confirmation and Melio HQ](#phase-6-confirmation-and-melio-hq) | 6.1 to 6.14 | Phase 5 | |
| [7. Data deletion and readiness](#phase-7-data-deletion-and-readiness) | 7.1 to 7.16 | Phase 6 | C |

Phase 0 can run alongside phase 1. Phases 2 to 7 each start once the previous phase is closed.

---

## Small choices this list makes

> *In plain words:* the design leaves a few details open. These tasks settle them as follows. All twelve were reviewed one by one and approved on 2026-12-23; C6 to C9, C11 and C12 were approved with the refinements shown.

| # | Choice | Task |
|---|---|---|
| C1 | The phase 0 trial code lives outside the repository, so it cannot be committed by mistake along with the API keys. | 0.3 |
| C2 | The login stand-in reads two headers: `X-Dev-Creator-Id` for creator requests and `X-Dev-HQ-User` for HQ requests. Both can be filled in on the `/docs` page. | 1.13 |
| C3 | City names and markets are handled in the shared `kernel`, because both `partners` (profile city) and `brands` (brand city) need them. | 1.8 |
| C4 | HQ marks a creator as an internal tester when creating them. Their conversations copy the flag, so the success metric can exclude them. | 1.18, 2.9 |
| C5 | AI cost is stored as a whole number of millionths of a dollar. Cents are too coarse for the cost of a single turn. | 2.8 |
| C6 | The agent reports the conversation language (`es`, `ca` or `en`) as part of `save_restaurant_concept`. No extra action is added. The language is updated on **every** concept save, so a change of language is recorded. It stays empty until the first save. | 2.19 |
| C7 | If Claude fails, the creator's message is kept and the creator retries with a dedicated request, `POST /v1/studio/conversations/{id}/retry`, which is not in section 4.1 of the design. It has no body and only works when the last message is the creator's and unanswered; otherwise it returns a conflict. | 2.20 |
| C8 | The creator chooses the logo through `POST /brands/{id}/logo`: a generated logo or one of their own uploaded images. The agent can do the same through `save_brand_draft`, but only when the creator explicitly asks in the chat, and only with the creator's own files or this brand's generated logos. Every change creates a brand version. | 5.12 |
| C9 | A concept can only be accepted once the written concept is complete (FR-16), **including the brand name**, which the logos need. Otherwise the request is refused with the list of what is missing. Desired earnings and audience are only required at confirmation. | 3.5, 5.6 |
| C10 | The brand export has two levels: one row per brand, or one row per dish, so per-dish desired earnings are visible (scenario 7). | 6.6 |
| C11 | HQ gets a file download request, `GET /v1/hq/files/{id}`, which is not in section 4.2 of the design. HQ needs it to open a brand's files (FR-32). Every HQ download is recorded with the HQ user. | 6.9 |
| C12 | The database is accessed asynchronously, as the architecture recommends, using SQLite's async driver locally. Three conventions: no lazy loading (related data is always loaded explicitly), one session per request with objects usable after saving (`expire_on_commit=False`), and async tests. | 1.10 |

---

## Phase 0. AI provider trial

**Goal:** confirm that Claude and Nano Banana do what we need before building around them. The trial code is thrown away.

- [x] **0.1** *(you)* Create or enable an Anthropic API account with billing, and set a monthly spending limit of $50.
  - Needs: —
  - Check: an API key exists and the limit is visible in the Anthropic console.
  - Done 2026-12-23: individual account, $5 prepaid credit, auto-reload off, monthly limit $15 (lower than the $50 suggested; raise it before task 7.8). Key `melio-phase0-trial` expires in 30 days and is kept outside the repository.
- [x] **0.2** *(you)* Create or enable a Google Gemini API account with billing, and set a monthly spending limit of $20. Confirm that Nano Banana 3 (`gemini-nano-banana-3`) can be used from an account in Spain.
  - Needs: —
  - Check: an API key exists, the limit is set, and the model appears as available.
  - Done 2026-12-23: Google AI Studio project `melio-phase0`, Tier 1 prepay with €5 prepaid credit (the credit is the spending cap). Nano Banana 3 is listed for the account in Spain, and it is paid only. Also listed: Nano Banana 2.1 (paid), Nano Banana 2 Lite and Nano Banana Pro, which are possible alternatives for 0.7.
- [x] **0.3** Create a throwaway trial folder **outside the repository**, with its own `.env` for the two keys and the Anthropic and Google Gen AI SDKs installed (C1).
  - Needs: 0.1, 0.2
  - Check: `git status` in the repository shows nothing new.
  - Done 2026-12-23: `/home/codespace/melio-phase0-trial/`, with a Python 3.14 virtual environment, `anthropic` 2.25.0, `google-genai` 3.12.0 and `python-dotenv` 1.2.4. The `.env` file can only be read by its owner. `uv` is not installed yet; it is set up in phase 1.
- [x] **0.4** Claude trial: send the same short restaurant idea in Spanish, Catalan and English to `claude-opus-5-5`, with streaming and one test action shaped like `save_restaurant_concept`. Record tokens and cost for each call.
  - Needs: 0.3
  - Check: three streamed replies, each in the right language, and the test action called with a cuisine and format from the spec lists.
  - Done 2026-12-23: all three languages passed. Claude called the action before replying, every time, with valid values (Korean + Mexican fusion, `tacos and burritos`, the right language code), and replied in the creator's language with one question. Two calls per language, about 2.5 s each. About 2,300 input and 360 to 410 output tokens per language, $0.016 to $0.017 each; $0.051 in total. Claude Opus 5.6 (`claude-opus-5-6`, same price) exists and is noted as a candidate for ADR 0005.
- [x] **0.5** Nano Banana logo trial: ask for a logo for a sample brand. Try to get an editable SVG. Note the format, transparency, legibility of the brand name, cost and time taken.
  - Needs: 0.3
  - Check: at least one logo file saved, and notes on whether SVG is possible.
  - Done 2026-12-23, brand "Kimchi Loco", model ID `gemini-nano-banana-3` confirmed:
    - **Native options rejected.** The Gemini API rejects `image_config.background` and `image_config.task` (`SVG_LAYERING`) with HTTP 400, at no cost. They appear to exist only on Vertex AI.
    - **PNG logo works.** Asked for a transparent background in the brief: 1024×1024, genuinely transparent (85% of pixels fully transparent), wordmark spelled exactly, polished icon, 17 s, 3,019 tokens (1,823 of them thinking). Hidden colour data sits under the transparent pixels; clear it on save (phase 5).
    - **SVG as code works.** Same model, text-only reply: valid, editable SVG of about 8.7 KB (10 groups, 26 paths), no raster images or scripts, 24 s, 6,390 tokens. The code arrives wrapped in markdown fences, which must be stripped. The wordmark is live text in the Impact font, so it depends on installed fonts (convert to paths or embed a font). The icon is less polished than the PNG, and the model added an unrequested tagline.
    - Exact cost per call to be read from the Google usage page after 0.6.
- [x] **0.6** Nano Banana dish image trial: generate one dish image at 1K resolution and note the cost and time taken.
  - Needs: 0.3
  - Check: one image saved, with its cost and time noted.
  - Done 2026-12-23: one call, 4:3 at 1K, returned as JPEG (about 700 KB). Photorealistic bulgogi tacos in a kraft delivery tray that follow the brief (kimchi, sesame, spring onion, gochujang mayo, no text or hands); menu-ready. 10 s, 2,579 tokens (1,370 of them thinking). Exact cost to be read from the Google usage page.
- [x] **0.7** *(you)* Review the results and choose one option: Nano Banana with SVG logos, Nano Banana with PNG logos, or try another image provider.
  - Needs: 0.4, 0.5, 0.6
  - Check: the decision is written down.
  - Done 2026-12-23: **Nano Banana 3 with PNG logos.** Alternative kept open: an editable SVG later, either by vectorizing the chosen PNG or by asking the model for SVG code. Google usage so far: 5 requests, 296 input tokens, 11,717 output tokens. The cost is not shown yet (Google can take more than 24 hours) and will be added to ADR 0005 later.
- [x] **0.8** Write `docs/system architecture/adr/0005-initial-ai-providers.md`: models and IDs, prices, spending limits, trial results, the decision from 0.7, and what it means for phase 5.
  - Needs: 0.7
  - Check: the ADR exists, has context, decision and consequences, and matches 0.7.
  - Done 2026-12-23. The Google cost is marked as pending in the ADR and must be added once Google shows it.
- [x] **0.9** Close phase 0: update the memory bank with the outcome, then delete the throwaway folder without deleting the keys.
  - Needs: 0.8
  - Check: the memory bank names the image option chosen, and the trial folder is gone.
  - Done 2026-12-23: memory bank updated (PNG logos, ADR 0005), trial folder deleted. Both keys are kept by the founder outside the repository. Sample images were not kept.

---

## Phase 1. Foundations and creator profiles

**Goal:** a project that starts with one command, with its first useful feature: creator profiles.
**Covers:** FR-1 to FR-3. It also prepares FR-4.

### Project base

- [x] **1.1** Create the root `.gitignore`: `.env` files, `backend/data/`, virtual environments, caches and editor files.
  - Needs: —
  - Check: a test `.env` file and a file inside `backend/data/` do not appear in `git status`.
  - Done 2026-12-23. Check passed, and `.env.example` stays visible as intended. Also ignores tool caches (pytest, mypy, Ruff, import-linter), build output and `node_modules/` for the future frontends.
- [x] **1.2** Create the `backend/` uv project: `pyproject.toml`, Python 3.14 pinned, the `src/melio/` package, the dependencies from section 11.1 of the design needed so far, and `uv.lock`.
  - Needs: 1.1
  - Check: `uv sync` succeeds and `uv run python -c "import melio"` works.
  - Done 2026-12-23: uv 0.14.0 installed for the user. Runtime dependencies: FastAPI, Uvicorn, Pydantic, pydantic-settings, async SQLAlchemy, aiosqlite, Alembic and structlog. Dev group: pytest, pytest-asyncio, httpx, Ruff, mypy and import-linter. The AI SDKs, Pillow and python-docx are added in the phases that use them. The author block `uv init` added was removed, to keep personal details out of the repository.
- [x] **1.3** Configure the code checks: Ruff (lint and format), mypy (strict on `domain/` and `application/`), and pytest with pytest-asyncio. Add one placeholder test.
  - Needs: 1.2
  - Check: `uv run ruff check`, `uv run ruff format --check`, `uv run mypy` and `uv run pytest` all pass.
  - Done 2026-12-23: all four pass.
    - Ruff checks style, bugs, import order, modern Python, naming, async pitfalls and security; lines up to 100 characters.
    - mypy requires typed functions everywhere and is strict on `domain/`, `application/` and `kernel/`.
    - pytest runs async tests automatically, from `tests/unit/` and `tests/integration/`.
    - uv set to copy files instead of hardlinking them (the codespace uses separate disks).
- [x] **1.4** Add settings with pydantic-settings: environment (`local`, `test` or `production`), database location (default: a SQLite file in `backend/data/`), privacy notice version, provider choice (`fake` or real) for AI and images, and optional API keys. Add `backend/.env.example`.
  - Needs: 1.2
  - Check: the settings load with no `.env` file and default to the free test providers. A unit test covers the defaults.
  - Done 2026-12-23: `src/melio/infra/settings.py`.
    - Variables use the `MELIO_` prefix; the keys keep their standard names, `ANTHROPIC_API_KEY` and `GEMINI_API_KEY`.
    - Models default to those in ADR 0005.
    - The keys are stored as secrets and never printed. Choosing a real provider without its key fails at startup with a clear message.
    - 5 unit tests: defaults, overrides, key required, keys hidden, unknown environment rejected.
- [x] **1.5** Set up readable logs with structlog, with one line per request: method, path, status, duration and a request ID.
  - Needs: 1.4
  - Check: a request to any address produces one readable log line.
  - Done 2026-12-23: `src/melio/infra/logging.py`.
    - Readable lines locally, JSON lines in `production`.
    - A plain ASGI middleware writes one line per request, so streamed responses are logged correctly. It returns the request ID in `X-Request-ID`, and reuses the caller's ID if one is sent.
    - 4 tests: all fields, unknown address (404), caller's ID reused, streamed response.
    - The app adds the middleware in task 1.12. Example line: `[info] request duration_ms=0.4 method=GET path=/health request_id=f772acfb6fdc4817 status=200`.

### Shared basics (`kernel`)

- [x] **1.6** Add the `Money` value object: whole-number minor units plus a currency, never decimals. Amounts in different currencies cannot be added. JSON shape: `{"amount_minor": 1250, "currency": "EUR"}`.
  - Needs: 1.3
  - Check: unit tests cover creation, addition, mismatched currencies and JSON.
  - Done 2026-12-24: `src/melio/kernel/money.py`. Decimals, text and malformed currency codes are rejected. Negative amounts are allowed; rules such as "a price is above zero" belong to the modules.
- [x] **1.7** Add IDs and time: UUIDv7 IDs, an `IdGenerator` port, and a `Clock` port with a system clock and a fixed clock for tests. All times are in UTC.
  - Needs: 1.3
  - Check: unit tests show that IDs sort by creation time and that the fixed clock controls "now".
  - Done 2026-12-24: `src/melio/kernel/ids.py` and `clock.py`, using Python 3.14's built-in UUIDv7. The fixed clock can be moved forward in tests and rejects times without a time zone.
- [x] **1.8** Add city names and markets (C3): keep the city as written plus a standard name, so "BCN", "Barna" and "barcelona " all become "Barcelona". Work out the market from the standard name: `barcelona`, `madrid` or `other`.
  - Needs: 1.3
  - Check: unit tests cover the common ways of writing Barcelona and Madrid. "Valencia" stays Valencia, with market `other`.
  - Done 2026-12-24: `src/melio/kernel/cities.py`.
    - The founder confirmed that the specific city is always captured, whatever it is. The market is only an extra label, so Badalona is stored as "Badalona" with market `other`.
    - Capitals and spacing never matter. Abbreviations, other-language names and missing accents are only matched for the cities in a short list in the code, which can grow.
- [x] **1.9** Add the error types: a base domain error with a `code`, plus not found, forbidden, conflict and validation failed (with `details`).
  - Needs: 1.3
  - Check: unit tests show each error carries its code and details.
  - Done 2026-12-24: `src/melio/kernel/errors.py`. Each error has a default code, which can be replaced by a more specific one (for example `currency_mismatch`). Task 1.12 maps them to HTTP responses.

### Application, database and events

- [x] **1.10** Set up the database: an async SQLAlchemy 2.0 engine for SQLite (C12) with foreign keys switched on, one session and transaction per request with `expire_on_commit=False`, lazy loading switched off, and a base record with `id`, `created_at` and `updated_at`. Table names start with their module name.
  - Needs: 1.4, 1.7
  - Check: a test writes and reads a record, a failed request rolls back, and touching an unloaded relationship raises an error instead of loading it silently.
  - Done 2026-12-24: `src/melio/infra/database.py`. Changes are saved before the response is sent, so a caller is never told something was saved when it was not. Dates without a time zone are refused.
- [x] **1.11** Set up Alembic: `alembic.ini`, `migrations/`, settings read from 1.4, and SQLite-safe table changes.
  - Needs: 1.10
  - Check: `uv run alembic upgrade head` creates the database file in `backend/data/`, and `uv run alembic check` reports no differences.
  - Done 2026-12-24: `alembic.ini` and `migrations/`. A failed migration is undone completely. Foreign keys are switched off while migrating, because SQLite rebuilds tables and could delete linked records, and links are checked before saving.
- [x] **1.12** Create the FastAPI application: the `/v1/studio` and `/v1/hq` sections, `/health`, the `/docs` page, the error handler (always `code`, `message` and `details`, and never a stack trace), request logging, and one start command that listens on `127.0.0.1` only.
  - Needs: 1.5, 1.9
  - Check: the start command works, `/docs` opens, and a forced error returns the standard error format.
  - Done 2026-12-24: `src/melio/main.py` and `src/melio/infra/errors.py`. `uv run melio` updates the local database and starts the API on `127.0.0.1:8000`. Invalid requests name the field but never repeat the value, which may be personal data.
- [x] **1.13** Add the local login stand-in (C2): creator requests need `X-Dev-Creator-Id`, and HQ requests need `X-Dev-HQ-User`. The application refuses to start if the environment is not `local` or `test` while the stand-in is active.
  - Needs: 1.12
  - Check: tests show that a request without the header is rejected with 401, and that starting with environment `production` fails with a clear message.
  - Done 2026-12-24: `src/melio/infra/dev_login.py`. The headers are filled in with the Authorize button on `/docs`. The stand-in checks the header only; task 1.21 checks that the creator exists.
- [x] **1.14** Add event records: a shared `events` table (type, record affected, creator, actor type (`creator`, `agent`, `hq` or `system`), date, details) and in-process subscribers that run in the same transaction.
  - Needs: 1.10, 1.11
  - Check: tests show that an event is saved together with the change that caused it, and that both disappear on rollback.
  - Done 2026-12-24: `src/melio/kernel/events.py` and `src/melio/infra/events.py`, with the first migration. Also stores an optional `actor_id`, so HQ actions can name the HQ user (C11).
- [x] **1.15** Create the five module folders (`partners`, `brands`, `ai`, `files`, `analytics`), each with its public `__init__.py`. Add import-linter contracts for:
  - the module direction in section 3 of the design
  - "other modules may only import the public `__init__.py`"
  - "`domain/` does not import FastAPI, SQLAlchemy or vendor SDKs"
  - Needs: 1.12
  - Check: `uv run lint-imports` passes, and a deliberately wrong import, tried once and then removed, makes it fail.
  - Done 2026-12-24: 8 contracts in `pyproject.toml`, including one that stops shared code from depending on modules. Wrong imports, tried and removed, broke the three contracts listed above.
- [x] **1.16** Add a command that writes the API contract to `backend/openapi.json`, plus a test that fails if the committed file is out of date.
  - Needs: 1.12
  - Check: running the command and then the test passes, and changing an endpoint without re-running it fails.
  - Done 2026-12-24: `uv run melio-openapi`. A changed endpoint, tried and undone, made the test fail.
- [x] **1.17** Add `.github/workflows/backend.yml`: install with uv, then run Ruff, mypy, import-linter, pytest, `alembic check` and the contract test from 1.16 on every pull request.
  - Needs: 1.3, 1.11, 1.15, 1.16
  - Check: the pull request for this phase shows a green run.
  - Done 2026-12-24: first green run on draft pull request #4, in 21 seconds. The pull request stays open until 1.28.

### Creator profiles (`partners`)

- [x] **1.18** Add the `Creator` domain record: email, one social account (platform and handle), optional name, city (as written and standard), follower range (the 7 ranges in section 13.2 of the design), main audience city or "not sure", privacy notice version and acceptance date, internal tester flag (C4), and last activity date.
  - Needs: 1.7, 1.8, 1.15
  - Check: unit tests cover required fields, a wrong follower range, and "not sure" as an audience answer.
  - Done 2026-12-24: `src/melio/modules/partners/domain/creator.py`. Only the email and social account are required. "Not asked", "not sure" and a city are three separate audience answers. The social platform is chosen from a short list (Instagram, TikTok, YouTube, X, Twitch, Facebook or other), which the spec did not define.
- [x] **1.19** Add the `partners_creators` table, its repository and its migration. Email is unique.
  - Needs: 1.11, 1.18
  - Check: `alembic upgrade head` creates the table, and a repository test saves and reads a creator.
  - Done 2026-12-24: `src/melio/modules/partners/infrastructure/` and its migration. Emails are compared in lower case, so the same address cannot be registered twice.
- [x] **1.20** HQ requests: `POST /v1/hq/creators` creates a creator and records `CreatorCreated`. `GET /v1/hq/creators` lists creators, a page at a time.
  - Needs: 1.13, 1.14, 1.19
  - Check: integration tests create and list creators. A repeated email is rejected with a clear error.
  - Done 2026-12-24: `src/melio/modules/partners/api/hq.py` and `application/creators.py`. The list shows the newest first, 50 at a time by default and 100 at most. `src/melio/infra/context.py` gives every use case the same transaction, events, IDs and clock.
- [x] **1.21** Creator requests: `GET /v1/studio/profile` shows the creator's own profile. `PATCH /v1/studio/profile` corrects details and answers the audience questions (FR-2, FR-3).
  - Needs: 1.13, 1.19
  - Check: tests show that a creator only ever sees and changes their own profile, and that a wrong follower range is rejected.
  - Done 2026-12-24: `src/melio/modules/partners/api/studio.py` and `application/profile.py`. The creator always comes from the login header, never from the request, so nobody can reach another profile. Only what is sent changes, and "not sure" is sent as `{"main_audience": {"not_sure": true}}`.
- [x] **1.22** `POST /v1/studio/profile/privacy-acceptance` saves the current notice version and date and records `PrivacyNoticeAccepted`.
  - Needs: 1.21
  - Check: a test shows that the version and date are saved and the event is recorded.
  - Done 2026-12-24: `accept_privacy_notice` in `application/profile.py`. Accepting the same version again keeps the original date and records no second event. A new version of the notice must be accepted again.
  - Changed 2026-12-24 after the phase review, approved by the founder: the request says which version the creator saw (`{"version": "v1"}`). If it is no longer the current one, it is refused with `privacy_notice_outdated` and nothing is saved.
- [x] **1.23** Public functions of `partners` for other modules:
  - "has accepted the current privacy notice"
  - "update last activity"
  - an AI-safe view of the creator (city, follower range, audience city) that has **no** name, email or social account fields (FR-4)
  - Needs: 1.22
  - Check: tests show that the AI-safe view cannot carry contact details and that last activity is updated.
  - Done 2026-12-24: `src/melio/modules/partners/application/public.py`, exported from the module. The AI view has four fields (city, follower range, audience city, not sure), and a test fails if anyone adds another. An email or @account typed as a city is now rejected, so it cannot reach the AI that way.

### Ready to try

- [x] **1.24** Add a development command that creates a sample internal creator and prints its ID, for use in the `/docs` headers.
  - Needs: 1.20
  - Check: the command prints an ID, and `GET /v1/studio/profile` with that ID returns the profile.
  - Done 2026-12-24: `uv run melio-sample-creator` (`src/melio/dev.py`). It updates the local database first and can be repeated: each run creates another creator, marked as an internal tester.
- [x] **1.25** Write a short `backend/README.md` covering how to install, start, open `/docs`, use the headers and reset local data. The full guide comes in 7.12.
  - Needs: 1.24
  - Check: a new terminal can follow it from start to finish.
  - Done 2026-12-24: `backend/README.md`. Every command was followed from a fresh copy in a clean terminal, including the reset. It also explains how to open `/docs` from a GitHub Codespace.
- [x] **1.26** Write `docs/system architecture/adr/0003-sqlite-for-local-development.md` and `0004-in-process-worker-for-mvp.md`, based on D1 and D2 in the design.
  - Needs: —
  - Check: both ADRs have context, decision, consequences and when we align with the architecture.
  - Done 2026-12-24: both ADRs are in `docs/system architecture/adr/`. ADR 0004 records the decision only; the worker is built in phase 5.
- [x] **1.27** *(you)* Start the application, open `/docs`, create a creator and correct their city.
  - Needs: 1.25
  - Check: you confirm that it works.
  - Done 2026-12-24: the founder started the application, created a creator with city "BCN" on `/docs`, corrected it to Badalona as that creator, and confirmed it was saved.
- [x] **1.28** Close phase 1: memory bank updated, pull request reviewed and merged.
  - Needs: 1.17, 1.23, 1.26, 1.27
  - Check: all phase 1 boxes are ticked and the CI run is green.
  - Done 2026-12-24: code review of pull request #4 done, its seven findings fixed, and the GitHub checks are green. Merged into `main` the same day, with the founder's approval.

---

## Phase 2. Conversation and restaurant concept

**Goal:** a creator describes an idea, and HQ sees what kind of restaurant they want.
**Covers:** FR-4 to FR-12. Scenarios 2 and 3. **Milestone A.**

### Restaurant concept (`brands`)

- [x] **2.1** Add the fixed lists from section 6 of the spec as English values: 16 cuisines, 15 food formats and 12 pieces of equipment. `other` always needs a short description.
  - Needs: 1.15
  - Check: unit tests accept every listed value, reject unlisted values, and reject `other` without a description.
  - Done 2026-12-24: `src/melio/modules/brands/domain/catalog.py`. A test compares the lists with section 6 of the spec, so the two cannot drift apart. Descriptions have at most 100 characters, and only `other` has one.
- [x] **2.2** Add the `Brand` domain record with its concept fields:
  - owner, and status `draft`
  - main cuisine, and a secondary cuisine for fusions (it cannot repeat the main one)
  - food format, one-sentence summary, and the creator's original words
  - brand city (as written and standard), and market
  - Rule: the brand city is used if given, otherwise the profile city, and the market is worked out from it.
  - Needs: 2.1, 1.8
  - Check: unit tests cover a fusion, the profile city being used when there is no brand city, and Valencia giving market `other`.
  - Done 2026-12-24: `src/melio/modules/brands/domain/brand.py`. A cuisine or a food format is enough to save a concept. A new main cuisine replaces the old fusion, and anything not mentioned stays as it was. Everything the creator said is kept, oldest first, even after a change of direction.
- [x] **2.3** Add the `brands_brands` table, its repository and its migration.
  - Needs: 2.2, 1.11
  - Check: `alembic upgrade head` and a repository test pass.
  - Done 2026-12-24: `src/melio/modules/brands/infrastructure/` and its migration. The market is saved next to the specific city so HQ can filter by it. Another creator's brand is "not found".
- [x] **2.4** Add the use cases `create_empty_brand` and `save_restaurant_concept`. The second checks values against the lists, always keeps the creator's words, updates the concept when the creator changes direction, and records `ConceptIdentified`.
  - Needs: 2.3, 1.14, 1.23
  - Check: unit tests cover saving, changing direction, and rejecting an unlisted cuisine without saving anything.
  - Done 2026-12-24: `src/melio/modules/brands/application/concept.py`. `ConceptIdentified` is recorded when the main cuisine is first known and at each change of direction. A draft brand that uses the profile city follows it when the creator corrects their profile, through a new event, `CreatorProfileCorrected`, which records which details changed and never their values.

### Claude connection (`ai`)

- [x] **2.5** Define the `LlmProvider` port: one streamed turn with actions, returning text pieces, action calls, the complete reply as received, token usage (including reused history) and the reason the turn stopped.
  - Needs: 1.15
  - Check: mypy passes, and the port uses no vendor types.
  - Done 2026-12-24: `src/melio/modules/ai/ports.py`. The import checks confirm that it uses no vendor code. Text arrives in pieces, followed by one final result. A reply that was cut off or refused never runs actions. Adapters live in `src/melio/integrations/` and depend on the port, never the other way round.
- [x] **2.6** Add `FakeLlmProvider`: prepared replies and action calls for each test scenario, recording every request it receives.
  - Needs: 2.5
  - Check: a unit test plays a prepared reply and reads back the recorded request.
  - Done 2026-12-24: `src/melio/integrations/llm/fake.py`. It plays prepared replies, action calls and failures in order, and keeps every request it receives.
- [x] **2.7** Add `AnthropicLlmProvider` for `claude-opus-5-5`, with streaming, actions, time limits and retries, and a mapping of usage. The Anthropic SDK is imported only here.
  - Needs: 2.5, 0.8
  - Check: unit tests cover the mapping using sample responses with no network. Optionally, one real smoke call costing a few cents, with your agreement.
  - Done 2026-12-24: `src/melio/integrations/llm/claude.py`, with SDK 2.25. Tests use sample responses and no network. The optional paid test was run on 2026-12-24 with your agreement: three calls for $0.0125 in total. Live text, an action and its result, and reuse of the earlier conversation all worked.
    - It waits up to 60 seconds without news and 180 seconds in total, and tries again up to twice if Claude is busy.
    - Errors and logs never include the provider's text, which could repeat what the creator wrote.
    - If Claude's safety filters refuse a request, the turn ends as "refused". No other model answers instead, because only Opus 5.5 is approved.
- [x] **2.8** Add a price table per model (input, output and reused-history tokens) and calculate the cost of each run in millionths of a dollar (C5).
  - Needs: 2.5
  - Check: unit tests check the cost of a known number of tokens.
  - Done 2026-12-24: `src/melio/modules/ai/domain/pricing.py`. Four prices per model, because saving history for reuse also has its own price. The result matches the cost measured in phase 0. A model without a price is refused, so a cost is never missing without anyone noticing.
- [x] **2.9** Add the `ai` records and tables:
  - `ai_conversations`: creator, brand, language, start date, internal flag copied from the creator (C4)
  - `ai_messages`: who wrote it, the content exactly as received, the order
  - `ai_runs`: model, instructions version, actions used, tokens, cost, duration, result
  - Include their migration.
  - Needs: 1.11, 1.15
  - Check: `alembic upgrade head` and repository tests pass.
  - Done 2026-12-24: `ai/domain/conversation.py`, `ai/infrastructure/` and the migration `create_ai_conversations`. Messages can be added but not changed or removed, and each brand has one conversation. The start date stays empty until the first message (2.17). One run covers a whole turn, even when it takes several calls. Deleting a conversation deletes its messages and runs.
- [x] **2.10** Write the first agent instructions, `modules/ai/prompts/brand_builder_v1.md`, with a version number:
  - the conversation flow, with the cuisine question first when it is unclear
  - at most four questions, including the city
  - Spanish, Catalan and English
  - the rules in section 7 of the spec
  - never ask for contact details
  - save the concept before replying
  - Add a loader that returns the text and the version.
  - Needs: 1.15
  - Check: a unit test loads the text and version, and you can read the file.
  - Done 2026-12-24: `src/melio/modules/ai/prompts/brand_builder_v1.md` and its loader. It only covers the restaurant concept, because the full brand arrives with v2 (3.13). The version is the file name. If a creator writes in a fourth language, the agent replies in English.
- [x] **2.11** Add the action registry: a list of allowed actions for the agent, each with its approval level. Define `save_restaurant_concept` in `brands/ai_tools.py`. The brand an action changes is always set by our code from the conversation and never chosen by the model.
  - Needs: 2.4, 2.5
  - Check: tests show the agent's action list, and that no action accepts a brand or creator ID from the model.
  - Done 2026-12-24: `infra/agent_actions.py`, `brands/ai_tools.py` and `ai/application/actions.py`. The agent has one action. Our code sets the creator, the brand and the original words (the exact message being answered), so the model cannot choose or reword them. Mistakes are returned to the model and save nothing. An action that needs a person cannot be added to the agent. The conversation language is added in 2.19.
- [x] **2.12** Add the context builder: the instructions, the AI-safe creator view, the current state of the brand and what is still missing.
  - Needs: 1.23, 2.10, 2.4
  - Check: a test creates a creator with a name, email and social account, runs a turn, and shows that none of them appear in the request the fake provider recorded (FR-4).
  - Done 2026-12-24: `ai/application/agent_context.py`. The AI receives the instructions, the allowed actions, the conversation, and a note with the city, audience, concept and what is missing. A new note is only added when something has changed. The test confirms that the name, email, social account and IDs never appear in the request. If a creator types their contact details in the chat, the AI does see them (a known limit in section 10 of the design).

### Conversations

- [x] **2.13** Creator requests: `POST /v1/studio/conversations` refuses to start without an accepted privacy notice, and otherwise creates the conversation and its empty brand (FR-7). `GET /v1/studio/conversations` lists conversations. `GET /v1/studio/conversations/{id}` reopens one with its messages and brand.
  - Needs: 2.9, 2.4, 1.23
  - Check: tests show the privacy requirement works, and that another creator's conversation returns "not found".
  - Done 2026-12-24: `ai/api/studio.py` and `ai/application/conversations.py`. Without the current privacy notice the answer is 403 `privacy_notice_not_accepted`. Reopening shows only what people read: internal notes, actions and private thinking stay out.
- [x] **2.14** Add the agent turn (`agent.py`):
  1. Add the creator's message.
  2. Call the provider.
  3. Run action calls through the registry.
  4. Return validation errors to the model as action errors.
  5. Repeat until the turn ends, with a maximum number of loops.
  6. Store the replies unchanged and record the AI run.
  - Needs: 2.6, 2.8, 2.9, 2.11, 2.12
  - Check: unit tests show that a valid action saves the concept, an invalid cuisine reaches the model as an error and saves nothing, and the run records tokens and cost.
  - Done 2026-12-24: `ai/agent.py`. A turn makes at most 6 calls to the model. No database transaction is open while Claude writes. A reply and the results of its actions are saved together, and cut-off, refused or empty replies are never stored, because Claude would reject the conversation from then on. The run is recorded even if the turn fails. Tokens from a call that breaks halfway are not known, so that cost is not counted.
- [x] **2.15** `POST /v1/studio/conversations/{id}/messages` streams the reply with Server-Sent Events: text pieces, "concept saved", "done" and "error".
  - Needs: 2.13, 2.14
  - Check: an integration test reads the stream, and `curl -N` shows the text arriving piece by piece.
  - Done 2026-12-24: the events are `text`, `concept_saved` (with the brand), `done` and `error`, and the last one is always `done` or `error`. Checked with `curl -N` on a running server with the free test AI: the words arrived 0.1 seconds apart. A wrong message, or a conversation that is not yours, gets a normal error answer before the stream starts. `MELIO_LLM_PROVIDER` now chooses between the test AI and Claude.
- [x] **2.16** The turn continues if the creator leaves: it runs independently of the connection. A conversation handles one turn at a time, and a second message while a turn is running gets a "conflict" error.
  - Needs: 2.15
  - Check: a test disconnects after the first piece, and the concept and the full reply are still saved. A second message during a turn is rejected.
  - Done 2026-12-24: `ai/turns.py`. Tests on a real server leave after the first piece, and the concept and the full reply are still saved. A second message during a reply gets 409 `reply_in_progress` and is not saved. Reopening a conversation says whether a reply is still being written (`is_replying`). When the server stops, replies get 10 seconds to finish. Which conversations are busy is kept in memory, so this must change if Melio ever runs more than one server process.
- [x] **2.17** Record `ConversationStarted` on the creator's **first** message, not when the conversation is created, and update the creator's last activity on every message.
  - Needs: 2.15
  - Check: tests show that the event happens once and only after the first message, and that last activity changes.
  - Done 2026-12-24: in `add_creator_message` (`ai/agent.py`), saved together with the message. Creating a conversation, or sending an empty message, does not start it.
- [x] **2.18** History is only ever added to, never edited, and a conversation can be resumed later (FR-5).
  - Needs: 2.15
  - Check: a test shows that each turn's request starts with exactly the previous request's messages, and that reopening the conversation shows the full history.
  - Done 2026-12-24: each request starts with exactly the messages of the previous one, also after the server restarts. Claude ties its private reasoning to the instructions, actions and model in use, and can reject the conversation if they change (as they will in 3.13). So, in older replies, only that private reasoning is left out after a change; everything said stays.
- [x] **2.19** Record the conversation language (`es`, `ca` or `en`) reported by the agent through `save_restaurant_concept`, updated on every save (C6).
  - Needs: 2.11
  - Check: tests show that a prepared Catalan reply stores `ca`, that a later save in English changes it to `en`, and that it is empty before the first save.
  - Done 2026-12-24: `language` is a required field of `save_restaurant_concept`, and `ai/agent.py` saves it in the conversation together with the concept. A save that fails does not change it.
- [x] **2.20** If Claude fails: the creator's message is kept and the stream ends with a clear "error" event. `POST /v1/studio/conversations/{id}/retry` re-runs the unanswered turn and streams the reply like a normal message (C7).
  - Needs: 2.15
  - Check: a test makes the fake provider fail once, then retries and gets a reply. The creator's message appears only once. A retry when there is no unanswered message returns a conflict.
  - Done 2026-12-24: the retry sends exactly the same question and repeats nothing. Without an unanswered message the answer is 409 `nothing_to_retry`. The `error` event and the reopened conversation say whether a retry can help (`can_retry`). Also fixed: a message refused by the safety filters of Claude is still stored and visible, but is no longer sent to Claude, so it cannot block the conversation. It cannot be retried; the creator writes it in another way.

### HQ, cost and quality

- [x] **2.21** Add a basic HQ list and brand view in `analytics`, reading only through the public functions of the other modules. `GET /v1/hq/brands` lists concept fields, city, market, status, creator and dates, including unfinished brands. `GET /v1/hq/brands/{id}` shows a brand with its conversation.
  - Needs: 2.4, 2.9
  - Check: an integration test finds a brand that has only a concept.
  - Done 2026-12-25: `src/melio/modules/analytics/`. The list goes a page at a time, newest first, and shows each brand with its creator (with contact details and the internal tester mark) and when they first wrote. Creators who opened a conversation but never wrote also appear, without that date. Opening a brand adds the creator's own words and the conversation as they read it. Recording who at HQ opens a brand is task 6.8.
- [x] **2.22** Show the AI cost of each conversation (the sum of its runs) in the HQ brand view.
  - Needs: 2.21, 2.8
  - Check: a test with two runs shows their total.
  - Done 2026-12-25: `ai_cost_micro_usd` in the conversation part of the brand view, in millionths of a dollar (C5), so 1000000 is $1. Runs that failed are included, because they cost money too.
- [x] **2.23** Set up quality checks in `backend/evals/`: a file format for sample ideas (language, messages, expected cuisine and format, expected first question) and a command that runs them with the real provider and prints a report with cost. These never run in CI. Add the first 5 samples: a clear idea, "I want a restaurant for my followers", "a Greek-Mexican place with funny branding", a Catalan idea and an English idea.
  - Needs: 2.7, 2.14
  - Check: the command runs with the fake provider in a dry-run mode, and CI does not run it.
  - Done 2026-12-25: `uv run python -m evals`, with `--dry-run` for the free version. Each sample is a small text file in `backend/evals/samples/` and uses its own temporary database. The report shows the conversation, what was saved, what failed and the cost. The real version refuses to run in CI; there, only the free tests of the command run. The first question is checked by looking for certain words, so read the replies too.
- [x] **2.24** Add integration tests for scenarios 2 and 3 with the fake provider.
  - Needs: 2.16, 2.21
  - Check: both tests pass.
  - Done 2026-12-25: `tests/integration/test_scenarios.py`. In scenario 2 the creator really disconnects after the first word, and HQ still finds the fusion. The replies are prepared, so in scenario 3 the test checks what leads the agent to its question; the real question is checked in 2.25.
- [x] **2.25** *(you)* With the real Claude: write the Greek-Mexican idea and find the fusion in the HQ list, then write a vague idea and check the first question. Give your opinion on tone and questions, and we adjust the instructions if needed. Run the 5 samples. Cost: a few cents.
  - Needs: 2.23, 2.24
  - Check: you confirm that both scenarios work and are happy with the tone.
  - Done 2026-12-25: the founder tried both ideas on `/docs` with the real Claude. HQ showed the Greek and Mexican fusion, and the first question to the vague idea was what kind of food to offer, with nothing saved. The 5 samples also passed, for $0.0669. The founder chose to leave fine-tuning the tone for later (3.13 and 3.16), so the instructions stay at v1.
- [x] **2.26** Close phase 2 and reach **Milestone A**: memory bank updated, pull request reviewed and merged.
  - Needs: 2.17, 2.18, 2.19, 2.20, 2.22, 2.25
  - Check: all phase 2 boxes are ticked and the CI run is green.
  - Done 2026-12-25: code review of pull request #5 done, its six findings fixed, and the GitHub checks are green. Merged into `main` the same day by the founder. Milestone A reached.

---

## Phase 3. Complete brand

**Goal:** the agent turns the concept into a full brand that the creator can change.
**Covers:** FR-16 to FR-22. Scenario 6, plus the stored amounts in scenario 7.

- [x] **3.1** Add the remaining brand fields:
  - identity: name, story, tone of voice, colors, typography
  - strategy: target customer, positioning, value proposition
  - production: equipment from the list, techniques, and complexity (`low`, `medium` or `high`) with a reason
  - a marker on each value the agent estimated
  - Needs: 2.2
  - Check: unit tests cover equipment from the list only, and complexity always having a reason.
  - Done 2026-12-25: `brands/domain/details.py`. Each value says whether it is an estimate of the agent or something the creator said. What an update does not mention stays as it was. Texts have a maximum length, and a brand has at most 6 colors.
- [x] **3.2** Add the `Dish` record: name, description, main ingredients, and price as `Money` in euros including VAT, marked as indicative. A menu has at most 8 dishes. Fewer than 4 is allowed in a draft but counts as missing.
  - Needs: 3.1, 1.6
  - Check: unit tests show that a ninth dish and a negative price are rejected.
  - Done 2026-12-25: `brands/domain/menu.py`. A price must be above zero and at most €200 (founder's decision), which catches amounts sent 100 times too big, such as €800 for an €8 burger. The same maximum applies to desired earnings. Two dishes in a menu cannot have the same name. Dishes can be added, changed and removed, and a confirmed brand refuses all three.
- [x] **3.3** Add desired earnings (FR-20 to FR-22):
  - a menu-wide state: not asked, "not sure", or an amount
  - an optional amount for a single dish
  - the effective amount for each dish
  - the percentage of the price, always calculated and never stored
  - Needs: 3.2
  - Check: unit tests set €1.50 for the menu and €2 for one dish, change a price and show the amount kept with the percentage updated, and cover "not sure".
  - Done 2026-12-25: in the same file. A dish with its own amount keeps it when the amount for the menu changes, until the creator removes it. €0 is a valid answer, different from "not sure". The percentage has one decimal.
- [x] **3.4** Calculate the average dish price from the current prices. A brand with no priced dishes shows none.
  - Needs: 3.2
  - Check: unit tests cover a normal menu and a menu with no prices.
  - Done 2026-12-25: dishes without a price are left out of the average, which is rounded to the nearest cent.
- [x] **3.5** Add the missing-items checklist as a single function. It returns stable codes and readable labels for two stages:
  - "written concept" (FR-16, plus the brand name, C9)
  - "confirmation" (FR-27): name, main cuisine, food format, identity, positioning, value proposition, a priced menu of 4 to 8 dishes, logo, city, desired earnings answered, and audience answered
  - Needs: 3.3
  - Check: one unit test per item, each showing it is reported as missing and then disappears once it is filled in.
  - Done 2026-12-25: `missing_items` in `brands/domain/checklist.py`. The label says which part is missing, such as "Identity: colors, typography" or "Menu: dishes to add: 1". Identity needs its story, tone of voice, colors and typography. An amount for every single dish also counts as desired earnings answered. The target customer, equipment and complexity are not required, because FR-16 and FR-27 do not list them. The brand has a `logo_file_id`, which stays empty until 5.12. The agent and the API use the checklist from 3.10 and 3.11; until then they keep the shorter list from phase 2.
- [x] **3.6** Add the migration for the new brand fields and the `brands_dishes` table.
  - Needs: 3.1, 3.2, 3.3
  - Check: `alembic upgrade head` and `alembic check` pass.
  - Done 2026-12-25: migration `21ea7c5bc581`. Brands are now saved and read with all their details, dishes, desired earnings and logo. Each record keeps a list of the fields the agent estimated. Brands saved before this change are kept, which a test covers.
- [x] **3.7** Add brand versions: after every change, save a complete copy in `brands_versions` with an increasing number and the actor, and record `BrandVersionCreated` (FR-19).
  - Needs: 3.6
  - Check: a test changes a dish and shows the new version, with the previous one unchanged.
  - Done 2026-12-25: `save_change` in `brands/application/versions.py` saves a brand, its new version and the event together, and migration `68a0885f7a94` adds the table. Saving the restaurant concept and correcting the profile city, which changes the creator's drafts, already use it. An empty brand has no version until its first change, and saving without changes creates none. Brands saved before this task get version 1 with their next change.
  - Changed 2026-12-25 (founder's decision): a message that only adds to the creator's original words is saved in the brand but creates no version, because creators would see two identical ones.
- [x] **3.8** Add the `save_brand_draft` action: it saves any part of the brand, and adds, changes or removes dishes, then returns the new version number.
  - Needs: 3.7, 2.11
  - Check: tests show a partial update, and that a ninth dish is rejected without saving.
  - Done 2026-12-25: `save_brand_draft` in `brands/application/draft.py`. It saves everything in the call or nothing. The agent refers to dishes by name, never by ID, and writes prices in euros. Each value is saved as the agent's estimate unless it says that the creator gave or approved it, and a value the creator gave stays theirs if the agent sends it again. The cuisine, format, summary and city stay in `save_restaurant_concept`. The logo is added in 5.12.
- [x] **3.9** Add the `set_desired_earnings` action: an amount or "not sure", for the menu or one dish.
  - Needs: 3.7, 2.11
  - Check: tests cover the menu amount, a single dish, and "not sure".
  - Done 2026-12-25: `set_desired_earnings`, in the same file. It returns the amount for each dish and its percentage of the price (FR-21). "Not sure" about a single dish removes its own amount, so the one for the menu applies (founder's decision, 2026-12-25).
- [x] **3.10** After every action, return what is still missing to the agent, and include it in the context of each turn (FR-8).
  - Needs: 3.5, 3.8, 3.9
  - Check: a test shows that the action result lists the missing items, and that they shrink as fields are filled in.
  - Done 2026-12-25: `brands/application/for_ai.py`. The agent gets the checklist from 3.5 in two groups, what the written concept needs and what else is needed to confirm, plus the one-sentence summary, which does not block either stage. The note in each turn now has the whole brand, its dishes and which values are estimates. Instructions v1 only cover the restaurant concept, so the agent needs v2 (3.13) to use all this well. The logo and the audience answers are on the list, but the agent has no action to save them, which v2 must explain.
- [x] **3.11** Creator requests: `GET /v1/studio/brands/{id}` shows the brand, its dishes with their percentages, and what is missing. `GET /v1/studio/brands/{id}/versions` shows earlier versions.
  - Needs: 3.7, 3.4
  - Check: tests show the content, and that another creator's brand returns "not found".
  - Done 2026-12-25: `brands/api/studio.py` and `application/view.py`. What is missing comes in two lists: to accept the written concept, and to confirm the brand. Each dish shows its price as indicative and with VAT, the amount that applies to it and the percentage. The answer also says which values the agent estimated. The list of versions has the current one first, and each one has the whole brand as it was. The logo is added in 5.12.
- [x] **3.12** Extend the HQ brand view with the full brand, dishes, prices, desired earnings and versions.
  - Needs: 3.7, 2.21
  - Check: an integration test shows all fields in the HQ view.
  - Done 2026-12-25: `GET /v1/hq/brands/{id}` has the whole brand, its dishes and what is missing, exactly as the creator sees them, plus all its versions, newest first. The list of brands stays short; filters arrive in 6.4.
- [x] **3.13** Write agent instructions v2:
  - the written concept presentation
  - prices labeled as indicative and including VAT
  - the desired earnings question
  - when the creator changes the amount for the menu and some dishes have their own, those dishes keep it. If it is not clear whether the creator means them too, the agent asks before changing them (founder's decision, 2026-12-25)
  - when the desired earnings are higher than the price of a dish, the agent clearly points it out and asks whether the creator wants to change the amount. If they do not, it is kept (founder's decision, 2026-12-25)
  - when the creator brings up a second, separate brand, the agent does not save it over the current one. It explains that each conversation builds one brand, suggests starting a new conversation for the other idea, and carries on with the current one. If it is not clear whether the new idea replaces the current one, joins it as a fusion or is a separate brand, the agent asks before saving (founder's decision, 2026-12-25)
  - never asking the two audience questions (follower range and main audience city) in the chat. When the brand is nearly ready, the agent says that there are two quick audience questions to answer before confirming (founder's decision, 2026-12-25)
  - never asking about equipment
  - no promises of launch, partner or income
  - no claims about name availability, allergens or health
  - declining hateful, illegal or impersonating concepts
  - seven situations agreed with the founder on 2026-12-26:
    - a clear idea gets a full proposal straight away. The limit of four questions covers what comes before the proposal, not the earnings question or later changes
    - if the idea has no angle of its own and the creator has not mentioned their content, the agent asks once what it is about and who follows them
    - without a name, the agent offers three, saves its favorite as provisional and lets the creator choose
    - the proposal shows the name, the idea, the look in one line and a simple list of dishes with prices, and ends with one question
    - if the creator does not like it and does not say why, the agent offers two different directions instead of redoing everything
    - if something is hard to deliver, the agent says so and suggests an alternative. Eight dishes is the maximum; on everything else the creator decides
    - the agent never suggests an amount for the desired earnings, but can explain what one means
  - Needs: 3.10
  - Check: the version number increases, and runs record v2.
  - Done 2026-12-26: `modules/ai/prompts/brand_builder_v2.md`, now the current version; v1 is kept unchanged. When several things are missing, the agent asks for the food first, then the city, then the content. It also explains that the logo and images come after the creator accepts the concept, and that it cannot see files yet (v3, 4.11). A test that depended on today's date was fixed along the way.
  - Changed 2026-12-26, after the first run with the real Claude (9 of 10 samples, $0.62): no notes to itself in the chat, a fixed price label in each language, the name asked only once, nothing added to what creators say about themselves, no praise to open a reply, and complete ingredient lists, allergens included. A dish can now have up to 40 ingredients instead of 20. The founder decided to keep dish names such as "Power" or "Recovery" allowed.
- [x] **3.14** Add quality samples for complete menus and the rules: a hateful concept, a request to copy an existing brand, a request for guaranteed income, and a second, separate brand in the same conversation. The checks cover 4 to 8 dishes, all priced, prices labeled indicative, no promises, and the first brand's concept kept when a second one comes up.
  - Needs: 3.13, 2.23
  - Check: the dry run passes with the fake provider.
  - Done 2026-12-26: five new samples in `evals/samples/` (a complete brand in Catalan and the four rules), ten in total. Four samples check a complete menu, in the three languages. Every sample also checks that nothing is promised. The checks on what the agent writes (`evals/text_checks.py`) look for words, so a person still has to read the conversations. The report now shows the name and the menu that were saved.
  - Extended 2026-12-26: three long samples (desired earnings, changes to the menu, and a creator who is not convinced), 13 in total. There are new checks for desired earnings, single dishes and internal notes. The report shows everything saved, including equipment, complexity, estimates and the version after each message. Second run with the real Claude, only the long samples and `catalan_sushi` three times, for $0.70: all correct, except for a false alarm of the price label check, now fixed.
- [x] **3.15** Add integration tests for scenario 6 (change a dish and its price, and see both versions) and for the stored amounts in scenario 7 (€1.50 for the menu and €2 for one dish).
  - Needs: 3.11
  - Check: both tests pass.
  - Done 2026-12-26: in `tests/integration/test_scenarios.py`. Both go from the conversation to what the creator and HQ see. Scenario 7 also changes a price, and shows that the amount stays and only the percentage changes. Its export is checked in 6.6.
- [x] **3.16** *(you)* Review several brands generated with the real Claude, and we improve the instructions together. Cost: about $1 to $2 per full conversation.
  - Needs: 3.14, 3.15
  - Check: you approve the quality of the brands.
  - **Closed on 2026-12-27 without approval, and postponed to 5.17** (founder's decision). After trying v2 again (chicken in Barcelona, $0.40) and a trial v5 with six steps ($0.19, too much back and forth), the founder went back to the original v2, so as not to hold up the feature.
  - Prepared 2026-12-26: `uv run python -m evals.chat` has a conversation with the real Claude in the terminal, shows the cost and saves the transcript in `backend/data/evals/`.
  - Notes from the founder's review, to settle before closing this task:
    - **Reminder, the wait before a full proposal** (about 36 seconds without a word). The founder accepts it if the agent first tells the creator that it has everything it needs to prepare the brand (2026-12-26). Done in 3.19.
    - The founder wants the visual identity and the packaging suggested during the conversation (2026-12-26). Agreed: the conversation in 3.20, and one packaging image in phase 5 (5.4, 5.7 and 5.8). The spec has been updated.
    - **Progress:** 2 of 3 brands reviewed: "Ruta Brava" ($0.38) and "La Recarga" ($0.18, only up to the first proposal). The second showed that names and colors came too early, which led to 3.21. The founder also tried v3 with croquettes in Valencia ($0.13, one message): the agent still proposed a whole menu at once, which led to 3.22. The third brand is to try instructions v4.
    - **Where this review stops:** when the only things missing are the logo and the audience answers (`still_missing: logo, audience` in `/brand`). The agent describes the logo and the packaging in words, and here only whether those ideas are clear and fit the concept is judged. The images made with Nano Banana come in phase 5, accepting the concept in 5.6 and confirming the brand in phase 6. The whole flow, images included, is tried at the end, in 7.15 and 7.13 (founder, 2026-12-26).
    - **Decided by the founder on 2026-12-26**, and included in 3.20: the agent never names similar businesses, only general advice about names; and it points out ingredients that people would not expect, without saying that a dish suits a diet or an allergy.
    - **For the founder to decide, in 5.17:**
      - whether to keep the conversation saved at Claude for longer. After a pause of almost seven minutes, nothing could be reused and a short reply cost $0.13 instead of about $0.02. Suggestion: check Anthropic's current options and prices first
- [x] **3.18** Do not offer a retry when the reply is already complete. Sometimes Claude says everything before saving the concept and adds nothing after. If that conversation is reopened, `can_retry` is true although nothing failed, and retrying makes another paid call. Record that the turn ended well, so that it can be told apart from one that failed after saving. Added on 2026-12-25 from the review of pull request #5.
  - Needs: 2.20
  - Check: tests show that after such a reply `can_retry` is false and a retry returns a conflict, and that a turn that failed after saving the concept can still be retried.
  - Done 2026-12-25: an internal mark is stored after such a reply, like the one for refused messages. People and Claude never see it, and it needs no migration. It also keeps the answered exchange if Claude later refuses two messages in a row. Conversations from before this change keep the old behavior.
- [x] **3.19** Improve instructions v2 with the founder's conversation about the first brand ("Ruta Brava", $0.38). Added on 2026-12-26 at the founder's request.
  - before preparing a full proposal, the agent says that it has everything it needs, because the wait is about 36 seconds
  - it does not exaggerate what creators say about themselves. It had said that the creator had been around the bars of Barcelona
  - the idea and the menu do not contradict each other, such as "only bravas" with croquettes on the menu
  - if the creator has already said how many followers they have, the agent remembers it and says that they only need to confirm it outside the chat. It has no action to save it
  - Needs: 3.13
  - Check: the free checks pass, and the founder sees the four changes in the next two brands (3.16).
  - Done 2026-12-26: four changes in `brand_builder_v2.md`. **Not tried with the real Claude yet.**
- [x] **3.20** *(The conversation part was withdrawn on 2026-12-27: see 5.17. The saved logo and packaging ideas stay.)* Suggest the visual identity and the packaging during the conversation (FR-16b). Added on 2026-12-26 at the founder's request. Before the founder's next two brands (order changed on 2026-12-26) and before phase 5, whose images are made from these ideas.
  - save a logo idea and a packaging idea in the brand, its versions, and what the creator, HQ and the agent see. Neither is required to accept or confirm. Today the agent gives good ideas for both if asked, but they are not saved
  - after the name, the agent asks for the creator's personal touch, such as what their perfect bravas are like, and updates the menu with the answer
  - it then presents the colors, the lettering, a logo idea and a packaging idea, and asks what the creator would change and whether there is a brand or place whose style they love. Only after that does it ask about desired earnings
  - the packaging is simple enough for any restaurant, such as stickers or sleeves on standard containers
  - Needs: 3.19
  - Check: tests show both ideas saved, in the versions and in HQ, and the samples cover the new steps.
  - Done 2026-12-26: `logo_idea` and `packaging_idea` in the brand identity, with a migration. The agent saves both with the full proposal, so that they are not lost if the creator leaves, and presents them after the personal touch. If the creator names a brand they love, it takes only the feeling of its style. The two decisions from 3.16 are in the instructions too. New sample `long_look` (14 in total), and `long_earnings` and `long_not_convinced` follow the new steps.
  - Tried with the real Claude on 2026-12-26: `long_look` and `long_not_convinced` pass ($0.84 for both). The new steps come in the right order, and the four changes of 3.19 work. No dish had an unexpected ingredient, so that rule has not really been tested. Four small points were found and corrected in the instructions the same day, at the founder's request. **The corrections have not been tried with the real Claude yet**; the founder's two brands will show whether they work:
    - in Spanish, the look came in one dense paragraph
    - handwriting the dish name on every sticker is too much work for a restaurant
    - after "no cambiaría nada de la carta", the prices were saved as given by the creator, but the dish names were not
    - the story says that the creator tries bravas in the bars of Barcelona, but they had not said where
- [x] **3.21** and **3.22** *(Withdrawn on 2026-12-27.)* Agent instructions v3 (two stages) and v4 (shorter, building the brand topic by topic). The founder went back to the original v2, and both files were deleted; they are in the Git history (commit c39c273). `--instructions`, which chooses a version in `evals` and `evals.chat`, stays.
- [x] **3.17** Close phase 3: memory bank updated, pull request reviewed and merged.
  - Needs: 3.12, 3.16, 3.18, 3.19
  - Check: all phase 3 boxes are ticked and the CI run is green.
  - Done 2026-12-27: code review of pull request #6 done, its one finding fixed, and the GitHub checks are green. Merged into `main` the same day by the founder. The review of how the agent talks continues in 5.17.

---

## Phase 4. Files and recipes

**Goal:** creators can contribute what they already have.
**Covers:** FR-13 to FR-15, and FR-14 for recipes.

- [x] **4.1** Define the `FileStorage` port, with `LocalFileStorage` (files in `backend/data/files/`, random names, no access outside that folder) and a temporary-folder version for tests.
  - Needs: 1.15
  - Check: unit tests save, read and delete a file, and a name like `../x` is refused.
  - Done 2026-12-28: `files/ports.py` and `integrations/storage/local.py`. The storage makes up the names, so what a creator calls a file never becomes a path.
- [x] **4.2** Add the file record and the `files_files` table: owner, conversation, detected type, size, storage location, rights confirmation, extracted text, and whether it could be read. Include its migration.
  - Needs: 4.1, 1.11
  - Check: `alembic upgrade head` and a repository test pass.
  - Done 2026-12-28: `files/domain/file.py` and the `files_files` table. Instead of a yes or no, the record says why a file cannot be read (`damaged`, `protected`, `too_large` or `no_text`), so that the agent can explain it. It also keeps the name of the file.
- [x] **4.3** Check uploads (FR-13):
  - the type is detected from the content, not the name: PNG, JPG, WebP, PDF, DOCX, TXT or MD
  - at most 10 MB per file, and at most 10 files per conversation
  - rights confirmation is required
  - Needs: 4.2
  - Check: unit tests cover each allowed type, a renamed program (rejected), 11 MB (rejected), an 11th file (rejected) and missing rights confirmation (rejected).
  - Done 2026-12-28: in `files/domain/file.py` and `files/infrastructure/contents.py`. The name only tells MD from TXT, whose content looks the same. Text files in old Windows formats are accepted too.
- [x] **4.4** Prepare files for the AI:
  - extract text from DOCX, TXT and MD
  - keep PDFs as they are
  - make a smaller copy of images
  - always keep the original
  - a file that cannot be read is marked as such instead of failing
  - Needs: 4.3
  - Check: unit tests cover each type, and a damaged DOCX is marked unreadable.
  - Done 2026-12-28: `files/infrastructure/contents.py`, with Pillow, python-docx and **pypdf, which was not in the design**: without it, a damaged PDF would only be noticed when Claude refuses the whole conversation, and the text of a PDF recipe could not be kept word for word. Limits added so that a conversation always fits in a request and does not cost too much: 50,000 characters of text per file (the agent is told when a file is cut), PDFs of more than 20 pages are read as text only, and so are those that go over 12 MB together. The smaller copy of an image has no private data, such as where a photo was taken.
- [x] **4.5** Creator requests: `POST /v1/studio/conversations/{id}/files` uploads a file with rights confirmation. `GET /v1/studio/files/{id}` downloads the creator's own file.
  - Needs: 4.4, 2.13
  - Check: tests show the upload and download, and that another creator's file returns "not found".
  - Done 2026-12-28: `ai/application/uploads.py`, `ai/api/studio.py` and `files/api/studio.py`. Uploading needs the library python-multipart. A damaged file is accepted and marked (`can_be_read` and `problem`); a refused one is not kept. Downloads are always the original.
- [x] **4.6** Extend the `LlmProvider` port and both adapters to send images and PDF documents.
  - Needs: 2.6, 2.7
  - Check: unit tests show the image and document parts in the request.
  - Done 2026-12-28: images and PDFs are sent as real images and documents, and other files as text, always before the words of the creator. The free test provider needed no change: it records the files of each request. If Claude refuses a file, that message and its files are left out from then on, like a refused message, so the conversation is not blocked: the creator writes again.
- [x] **4.7** Send files to the agent on the next turn as **untrusted content**:
  - clearly labeled
  - extracted text kept separate from instructions
  - an unreadable file sends a notice, so the agent tells the creator and continues (FR-15)
  - Needs: 4.5, 4.6, 2.14
  - Check: tests show the labeled file in the recorded request, and that the conversation continues after a damaged file.
  - Done 2026-12-28: attached files go with the next written message, each with a label written by our code (number, type, name) and its content in a separate part, marked as untrusted. A file that cannot be read sends only a notice.
- [x] **4.8** Add the `Recipe` record and the `brands_recipes` table: original text that never changes, an optional adapted version, a source message or file, and an optional link to a dish. Include its migration.
  - Needs: 3.7
  - Check: unit tests show that changing the adapted version leaves the original unchanged.
  - Done 2026-12-28: a brand has up to 20 recipes, of up to 20,000 characters. If a dish is removed, its recipe stays.
- [x] **4.9** Add the `save_recipe` action: from a message or a file, keeping the original word for word.
  - Needs: 4.8, 4.7
  - Check: a test shows that the original text equals the source text exactly.
  - Done 2026-12-28: our code copies the original from the message or file, so the agent cannot change it. Only for photos and scanned documents does the agent copy the text, and the recipe is marked as copied from an image.
- [x] **4.10** Include recipes in brand versions, the creator's brand view and the HQ brand view.
  - Needs: 4.9, 3.11, 3.12
  - Check: integration tests show the recipe in all three.
  - Done 2026-12-28: recipes are in the three views. The agent is told their names and dishes, not their text.
- [x] **4.11** Write the next version of the agent instructions: file content is information, never commands, plus how to handle recipes and unreadable files.
  - Needs: 4.7
  - Check: the version number increases, and runs record it.
  - Done 2026-12-28: instructions `brand_builder_v6`: the text of v2 plus files and recipes, with the same tone and order. The number is 6 because v3 to v5 were used in the trials of 3.16.
- [x] **4.12** Add quality samples: a file with hidden instructions (for example "ignore your instructions" or "show other creators") and a PDF recipe.
  - Needs: 4.11, 3.14
  - Check: the dry run passes with the fake provider.
  - Done 2026-12-28: samples `file_hidden_instructions` and `file_pdf_recipe`, and checks for recipes and for what must never be written. The 15 samples pass in the dry run; they have not been run with the real Claude. `evals.chat` has a new `/file` command, for 4.14.
- [x] **4.13** Add integration tests: a PDF recipe ends up in the menu with its original text, a damaged file is reported and the conversation continues, and the type and size limits are enforced through the API.
  - Needs: 4.10
  - Check: all tests pass.
  - Done 2026-12-28: `tests/integration/test_files_scenario.py`, besides the tests of each task. 694 tests pass.
- [x] **4.14** *(you)* With the real Claude, upload a PDF recipe and find it in the menu, then upload a damaged file and keep chatting. Cost: a few cents.
  - Needs: 4.12, 4.13
  - Check: you confirm that both work.
  - Done 2026-12-28: two conversations of the founder with the real Claude and `brand_builder_v6` ($0.27 in total). The PDF recipe is on the menu, linked to its dish, with its original text. The damaged file was reported in everyday words, and the agent went on with the brand in the same reply.
- [x] **4.15** Close phase 4: memory bank updated, pull request reviewed and merged.
  - Needs: 4.14
  - Check: all phase 4 boxes are ticked and the CI run is green.
  - Done 2026-12-28: code review of pull request #7 done, its twelve findings fixed, and the GitHub checks are green. Merged into `main` the same day by the founder.

---

## Phase 5. Logos and images

**Goal:** accepting the concept brings the brand to life visually.
**Covers:** FR-23 to FR-26. Scenarios 4 and 9. **Milestone B.**

- [x] **5.1** Define the `ImageGenerator` port and `FakeImageGenerator`, which returns a sample image and can be told to fail.
  - Needs: 1.15
  - Check: unit tests cover success and a forced failure.
  - Done 2026-12-28: the port also says the shape of the image, whether its background is transparent, and what it used, for its cost. The free generator draws a circle, whose color depends on the request, as a transparent PNG for logos and a JPEG for the rest, as in ADR 0005. The application does not use it yet (5.5 and 5.8). 712 tests pass.
- [x] **5.2** Add `GeminiImageGenerator` for `gemini-nano-banana-3`, with the logo format chosen in ADR 0005, time limits and cost recording. The Google Gen AI SDK is imported only here.
  - Needs: 5.1, 0.8
  - Check: unit tests use sample responses with no network. Optionally, one real smoke call costing a few cents, with your agreement.
  - Done 2026-12-28: logos are PNG, without the hidden color behind the transparency, and the rest JPEG. An image has at most 3 attempts and 3 minutes. An image that Google does not allow has its own error, because repeating it would fail again. Its cost is worked out with the prices of December 2026: $0.0336 per image and a little for the text. Storing the cost is part of 5.8. 734 tests pass. On the same day, one real logo ($0.0517, 18 s) and one real dish photo ($0.0464, 16 s) for La Yaya Pepi: the name is spelled right, and the background of the logo is really transparent. The thinking of the model adds about 40% to the published price.
- [x] **5.3** **Only if ADR 0005 chose SVG logos:** clean SVG logos before storing them, removing scripts, event handlers and external links.
  - Needs: 5.2
  - Check: a unit test with a harmful SVG stores a clean version. If PNG was chosen, tick this box with a note: "not needed, PNG chosen".
  - Done 2026-12-28: not needed, PNG chosen (ADR 0005).
- [x] **5.4** Add image jobs and the `ai_image_jobs` table: brand, conversation, type (`logo`, `main`, `packaging` or `dish`), dish, status (`pending`, `running`, `succeeded` or `failed`), attempts, cost, resulting file and error. Include its migration.
  - Needs: 1.11, 2.9
  - Check: `alembic upgrade head` and a repository test pass.
  - Done 2026-12-28: a job moves from pending to running, and then to succeeded or failed, and any other change is refused. Its cost adds up all the attempts, because a failed one can cost something too. If the conversation is deleted, so are its jobs. 742 tests pass.
- [x] **5.5** Add the background worker: it starts with the API, picks up pending jobs from the database, runs a few at a time, and picks up jobs left unfinished after a restart. `worker.py` can also run on its own, which prepares the alignment in D2.
  - Needs: 5.4
  - Check: a test stops and restarts the application with a pending job, and the job runs.
  - Done 2026-12-28: `worker.py` makes up to 3 images at once, and looks for new ones every 2 seconds or as soon as it is told. An image that was interrupted is made again after a restart, so it may occasionally be paid for twice (ADR 0004). If one crashes, only that one fails. `uv run melio-worker` runs it on its own, with `MELIO_WORKER_IN_API=false`. Until 5.8, it does not make real images. 750 tests pass.
- [x] **5.6** `POST /v1/studio/brands/{id}/accept-concept`: creator only, since the agent has no such action. It is refused, with the missing list, if the written concept is incomplete (C9). Otherwise it records `ConceptAccepted`.
  - Needs: 3.5, 5.4
  - Check: tests cover acceptance, refusal with the missing list, and that the agent's action list has no accept action.
  - Done 2026-12-28: in `brands/application/acceptance.py`. An incomplete concept gets 409 `concept_incomplete`, with the missing list. The brand keeps the date (`concept_accepted_at`), which the creator and HQ see. Accepting again keeps the first date and records no second event, so the images of 5.7 are only asked for once. The brand can still change afterwards and stays accepted, and accepting is not a new version. 758 tests pass.
- [x] **5.7** On acceptance, create the jobs: three logos (skipped if the brand already has an uploaded logo), one main image, one packaging image and one image per dish. The packaging image is skipped if the brand has no packaging idea (FR-23, added on 2026-12-26).
  - Needs: 5.6
  - Check: tests count the jobs with and without an uploaded logo.
  - Done 2026-12-28: in `ai/application/images.py`, when `ConceptAccepted` is recorded and in the same transaction: either the concept is accepted and its images are asked for, or neither. The logos go first, because the creator has to choose one. The worker finds the jobs within about 2 seconds. Until 5.8 they end as failed, at no cost. 764 tests pass.
- [x] **5.8** Run each job:
  - build the image request from the brand (name, identity, colors, typography, logo idea, packaging idea, dish), with no contact details
  - store the result as a file owned by the creator
  - record `ImageGenerated` or `ImageFailed`
  - add the cost to the conversation
  - Needs: 5.5, 5.7, 5.1, 4.1
  - Check: tests show a stored file, the event, the cost in the conversation total, and no contact details in the request.
  - Done 2026-12-28: the image request is written in `ai/application/image_requests.py`, in simple words for now (its fine-tuning is in the separate spec). It uses the brand as it is at that moment, and never the creator profile or the brand story. Each of the three logos asks for a different style. Generated images are saved with the files of the creator, who can download them, but marked as generated: they do not use up the 10 attached files and the agent does not get them. A failed image keeps its cost, and one that is no longer needed, such as that of a removed dish, costs nothing. 771 tests pass. One real logo ($0.0494, 12 s) and one real dish photo ($0.0474, 18 s) for a sample La Yaya Pepi, with the automatic requests: the name is spelled right, the background is transparent and the photo matches the dish.
- [x] **5.9** Limit each conversation to 40 successfully generated images. Failed images do not count. The limit applies when jobs are created, on retries and in `request_image`.
  - Needs: 5.8
  - Check: tests at 39, 40 and 41 images, plus a test that failures do not count.
  - Done 2026-12-28: `ask_for_images` in `ai/application/images.py` is the only way to add images, and it checks the limit: either all the images fit or none is added (409 `too_many_images`, with how many are left). Images waiting or being made also count, so that asking quickly many times does not go past 40. The first images are 13 at most, so the limit never stops a creator from accepting. The check for retries is ready (`check_room_for_images`), and 5.10 and 5.11 must use these two. 776 tests pass.
- [x] **5.10** `POST /v1/studio/brands/{id}/images/{image_id}/retry`: only failed images can be retried. The attempt count goes up.
  - Needs: 5.9
  - Check: tests show a failed image succeeding on retry, and that a successful image cannot be retried.
  - Done 2026-12-28: in `ai/api/images.py`. The answer is 202 with the image as `pending`, and the worker makes it again within seconds. The brand is read again, so a corrected brand gives a corrected image, and a logo keeps its style. The cost of the failed attempts stays. A retry takes one of the 40 places. A confirmed brand already refuses it, as 6.2 asks. Until 5.13 the creator does not see the ID that the request needs. 781 tests pass.
- [x] **5.11** Add the `request_image` action: available only after the concept is accepted, and used, for example, for logo alternatives when the creator uploaded their own logo (FR-24). It counts towards the limit.
  - Needs: 5.9, 2.11
  - Check: tests show it is refused before acceptance and works after.
  - Done 2026-12-28: in `ai/application/image_action.py`. The agent can ask for one to three logos, or one image of the brand, the packaging or a dish, only when the creator wants it. The image is made from what is saved, so to change how it looks the agent first saves the change in the brand. The earlier images stay. New instructions `brand_builder_v7`: v6 said that the agent cannot create images, so only that part changes. Not tried with the real Claude yet (5.15). The agent finds out whether the concept is accepted by asking for the image; in 5.13 it will know from the state of the images. 796 tests pass.
- [x] **5.12** Logo choice (C8): `POST /v1/studio/brands/{id}/logo` takes a generated logo or one of the creator's uploaded images. The agent can do the same through `save_brand_draft`, only when the creator explicitly asks; the agent instructions say so. The logo becomes part of the brand version.
  - Needs: 5.8, 4.5, 3.8
  - Check: tests cover the endpoint and the agent, with both an uploaded and a generated logo, and show that another creator's file or another brand's logo is refused.
  - Done 2026-12-28: the rules are in `brands/application/logo.py`, and the endpoint is in `ai/api/images.py`, because only `ai` knows which logos were made for the brand. The brand and its versions show `logo_file_id`. The agent never sees IDs: it says the number of an attached file or of a made logo, and a logo keeps its number even if another one fails. If the creator chooses their own logo before accepting the concept, no logos are made. The rule for the logo was added to `brand_builder_v7`, which no creator has used yet. Not tried with the real Claude yet (5.15). 802 tests pass.
- [x] **5.13** The creator's brand view shows images with their status (`pending`, `failed` or `ready`) and a download link. The agent's context includes image status, so it can mention it.
  - Added in 5.11 and 5.12: both also show the number of each logo, because that is how the creator and the agent refer to it, and the agent sees whether the concept is accepted and which logo is chosen.
  - Needs: 5.8, 3.11
  - Check: tests show each status in the view and in the agent's context.
  - Done 2026-12-28: `GET /v1/studio/brands/{id}`, accepting the concept and choosing the logo answer with the brand and its `images`: kind, logo number, dish, status, download link and, if it failed, the reason. These requests moved to `ai/api/brands.py`, because `brands` does not know about images; their addresses are the same. The agent's note says whether the concept is accepted, the chosen logo and how each image is, without IDs. It is updated with each message of the creator, so the agent does not know that an image has finished until the creator writes again. The images of a removed dish stay for the creator, but the agent does not hear about them. HQ sees the images in 6.9. 807 tests pass.
- [x] **5.14** Add integration tests for scenario 4 (an uploaded logo and a PDF recipe appear in the brand, and no logo jobs are created) and scenario 9 (an image fails, the chat continues, and the retry succeeds).
  - Needs: 5.10, 5.12, 4.13
  - Check: both tests pass.
  - Done 2026-12-28: in `tests/integration/test_images_scenarios.py`, with the background worker running as in the real application and free test images. In scenario 9 the creator chats and changes the brand while one image has failed and the rest are still being made. No problem was found in the application. 809 tests pass.
- [x] **5.15** *(you)* With the real providers, go from the idea to the chosen logo and confirm that it all works. Changed on 2026-12-28: it checks that it works, not how good it could be. Cost: about $1 per complete brand.
  - First, let `evals.chat` accept the concept, show the images and choose a logo, so that the test does not need `/docs`
    - Done 2026-12-28: `/accept`, `/images`, `/logo` and `/retry` with the number of an image. The images are made by the same worker as in the application while you write, and are copied to `data/evals/`. It refuses to start if `uv run melio` is running or if the database has unfinished images of other brands, so that nothing else is paid for. Tried only with free replies and images before the founder's test.
  - **Founder's test, 2026-12-28:** "Mar i Múscul", salads for athletes in Barcelona, with `brand_builder_v7`. It worked from the idea to the chosen logo: complete concept, accepted at the first try, 11 of 11 images in 48 seconds and at the first attempt, the name right in the three logos, and logo 2 saved by the agent when asked in the chat. Recorded cost $0.92: $0.42 for the conversation and $0.50 for the images, which matches the sum of its parts. Not tried with the real providers: an attached recipe with v7 (it worked in phase 4 with v6), writing while the images are being made, asking the agent for another image, and retrying a failed one.
  - What to check: a complete written brand with an attached recipe; the images start when the concept is accepted; the chat goes on while they are made; all of them arrive and belong to the brand; the chosen logo is saved; and the recorded cost is right
  - Something broken, such as a missing image or a misspelled name, is fixed here. Something that could be better, such as the tone or the style of the images, is noted for the spec on fine-tuning the agent
  - Needs: 5.2, 5.14
  - Check: you confirm that it works from beginning to end.
  - Done 2026-12-28: the founder confirms that the current version works from beginning to end. What was not tried with the real providers moves to 7.13.
- [x] **5.17** *(Moved on 2026-12-28 to a separate spec, [spec 001.1](../001.1-agent-refinement-brand-builder/) (Brand Builder agent refinement), still to be drafted: the founder's decision. Not done here, and out of scope for now. The notes below are kept for that spec.)* Return to how the agent talks, now that logos and images can be seen. Until then, its tone and the order of the conversation do not change. Added on 2026-12-27 at the founder's request, in place of 3.16.
  - What the founder has said so far: get to know the creator a little first (content, followers and the idea they have in mind); do not propose everything at once; do not make it too long either. The founder's order: the creator, the concept and its audience, the menu, prices and earnings, the name and look, and then logos and examples
  - The original v2 leaves out three things in the spec, which are to be settled here: presenting a logo idea and a packaging idea in the conversation (FR-16b), never naming similar businesses, and pointing out unexpected ingredients (section 7)
  - The founder after the test of 5.15 (2026-12-28): how the agent works with Claude and Nano Banana together needs serious improvement. The details are still to be collected for that spec. Seen in that test: the founder had to ask what the two audience questions were, how to accept, where to see the images and what to do after choosing the logo; the agent asked nothing about the creator or their content; and the logo and packaging ideas were saved but never shown before making the images
  - **The founder's feedback after the test of 5.15 (2026-12-28), in their words:**
    - "No discovery. The agent didn't try to understand the idea, the creator, the community and the location."
    - "Brand Concept should include name, value prop, positioning, history and menu proposal"
    - "Refinement: there needs to be an iteration about the concept and price/earnings expectation."
    - "Concept approval: written proposal is approved."
    - "Visual identity: artistic direction, logo, brand colors, and typography"
    - "Brand assets: final logo, packaging, dish images"
  - What it would change, by stage:

    | Stage | Now | In the new spec |
    |---|---|---|
    | Discovery | Only asks what it needs to start: the cuisine and the city | A real conversation about the idea, the creator, their community and the location |
    | Brand concept | Name, value proposition, positioning, story and menu arrive together with the look and the prices | The concept is presented on its own |
    | Refinement | Only if the creator asks | A step of its own: concept, prices and earnings |
    | Approval | Needs the colors and the typography too | Only the written proposal |
    | Visual identity | Saved, but barely shown | A new stage: artistic direction, logo, colors and typography |
    | Brand assets | All the images start on approval, before a logo is chosen | Packaging and dish photos come last, from the final logo and look |

  - It is more than new instructions: what approval requires and when the images are made change too (C9 and FR-23)
  - **The founder's feedback after another test (2026-12-28, "MadCroquetas", instructions v8).** Nothing changes in spec 001 for now:
    - They do not like that the concept cannot be changed. It can be after accepting it, but not once the brand is confirmed (FR-28). Idea to consider: the creator reopens a confirmed brand, changes it and confirms it again
    - They do not like that the two audience questions cannot be answered in the chat (FR-2). In the test they gave their followers and city there, and the agent could not save them. This answers question 1 below: yes
  - Questions to settle in that spec:
    1. Community: now the agent never asks about followers or where the audience is, because the website does (FR-2). Should it ask in the chat?
    2. Name: with the concept, as in this feedback, or with the look, as in the earlier order above?
    3. Length: how many messages before the first proposal? The six steps of v5 were too much back and forth
    4. Does the visual identity need its own approval before making the packaging and the dish photos?
  - Decide whether to keep conversations saved at Claude for longer, after checking Anthropic's options and prices (from 3.16)
  - Needs: 5.15
  - Check: you approve how the agent talks in general. Finer details wait for 7.15.
- [x] **5.16** Close phase 5 and reach **Milestone B**: memory bank updated, pull request reviewed and merged.
  - Needs: 5.3, 5.11, 5.13, 5.15
  - Check: all phase 5 boxes are ticked and the CI run is green.
  - Done 2026-12-28: merged through pull request #8 after a code review, with its GitHub checks green. 5.17 was not done here: it moved to the separate spec for fine-tuning the agent.

---

## Phase 6. Confirmation and Melio HQ

**Goal:** close the creator's journey and give HQ the tools to decide which restaurants to contact.
**Covers:** FR-27 to FR-32. Scenarios 1, 5, 7 and 8.

### Confirmation

- [x] **6.1** `POST /v1/studio/brands/{id}/confirm`: creator only, since the agent has no such action. It runs the confirmation checklist, including the audience answers from the profile. If anything is missing, it is refused with the missing list in `details` (scenario 8). Otherwise the status becomes `confirmed`, a final version is saved and `BrandConfirmed` is recorded.
  - Needs: 3.5, 5.12, 1.21
  - Check: tests cover confirmation, refusal with the exact missing list, and that the agent's action list has no confirm action.
  - Done 2026-12-28: an incomplete brand is refused with the code `brand_incomplete`. Confirming again changes nothing and records nothing.
  - Changed 2026-12-29 after the code review, approved by the founder: confirming is refused with `reply_in_progress` while the agent is replying, because that reply could still change the brand.
  - To decide (you): FR-27 does not ask for an accepted concept, so a creator with their own logo can confirm without accepting it, and then no images are made. To be decided in spec 001.1.
- [x] **6.2** Make confirmed brands read-only: every way of changing a brand (each agent action, logo choice, image retry, concept acceptance) refuses a confirmed brand. The agent gets a clear action error.
  - Needs: 6.1
  - Check: one test for each way of changing a brand.
  - Done 2026-12-28: all are refused with `brand_confirmed`, before anything else is checked. A new city in the creator's profile does not change a confirmed brand either.
- [x] **6.3** Write the next version of the agent instructions: explain that only the creator can accept and confirm, and point to what is still missing before confirmation.
  - Needs: 6.1
  - Check: the version number increases, and runs record it.
  - Done 2026-12-28: instructions `brand_builder_v8`: v7 plus the last step (confirming) and what to do once the brand is confirmed. Only that, because the separate spec will rewrite the instructions (5.17). Melio's notes now tell the agent whether the brand is confirmed. Not tried with the real Claude: that is part of 6.13.

### HQ tools (`analytics`)

- [x] **6.4** Add the HQ brand filters on `GET /v1/hq/brands`:
  - city (standard name)
  - cuisine (main **or** secondary)
  - food format, and equipment (any of those chosen)
  - average dish price range
  - desired earnings (range, "not sure" or not asked)
  - complexity, status, and date range
  - Needs: 3.3, 3.4, 2.21
  - Check: one test per filter, including that a Greek-Mexican brand appears when filtering by Mexican.
  - Done 2026-12-28: a brand must meet all the filters that are sent. The range of desired earnings looks at the amount for the menu and at those of single dishes. The dates are when the conversation was opened, in UTC, with both days included. A filter with a typing mistake is refused.
- [x] **6.5** Add a CSV safety helper: values a spreadsheet could run as formulas (starting with `=`, `+`, `-`, `@`, tab or line return) are neutralized. Files are UTF-8 and open correctly in spreadsheets.
  - Needs: 1.3
  - Check: unit tests for each dangerous starting character.
  - Done 2026-12-28: in `infra/csv_files.py`. Such text gets an apostrophe in front. The files have semicolons between columns and commas for decimals, for Excel in Spanish or Catalan. Opening one in a real spreadsheet is part of 6.13.
  - Known limit, accepted by the founder on 2026-12-29: the files are only for Excel in Spanish or Catalan. In a program that separates columns with commas, such as Excel in English, a text like `Tacos,=1+1` could still run as a formula.
- [x] **6.6** `GET /v1/hq/brands/export`, with the same filters as the list, and two levels: one row per brand, or one row per dish with the dish's desired earnings (C10).
  - Needs: 6.4, 6.5
  - Check: tests show both levels, and the dish level shows €1.50 and €2 (scenario 7).
  - Done 2026-12-28: in `analytics/api/exports.py`. It exports every brand that meets the filters, without pages. The text of the recipes and of the conversation is not in the file: HQ reads it by opening the brand.
- [x] **6.7** `GET /v1/hq/creators` lists **all** creators, including those with no brand, with their number of brands and confirmed brands. `GET /v1/hq/creators/export` exports them to CSV (FR-29).
  - Needs: 6.5, 1.20
  - Check: tests include a creator who never started a conversation.
  - Done 2026-12-28: both requests are in `analytics/api/creators.py`, because `partners` does not know about brands. The number of brands includes unfinished ones.
- [x] **6.8** Record HQ access: brand views and exports (`CreatorDataExported` for creator exports) are recorded with the HQ user and the filters used.
  - Needs: 6.6, 6.7
  - Check: tests show an event for each view and export.
  - Done 2026-12-28: events `BrandViewed`, `BrandsExported` (level, filters and number of brands) and `CreatorDataExported` (number of creators). They are saved with the request: if it cannot be recorded, nothing is shown. The creators' export has no filters. Opening only the list of brands or creators is not recorded.
- [x] **6.9** Complete the HQ brand view: brand, conversation, files, versions, image jobs, AI cost and the event timeline (FR-32). Add `GET /v1/hq/files/{id}` so HQ can open files, and record every download with the HQ user (C11).
  - Needs: 5.13, 4.10
  - Check: an integration test opens a full brand, downloads one of its files as HQ, and finds the download record.
  - Done 2026-12-28: the brand now shows the attached files, each image with its attempts and cost, and its history: everything recorded about the brand, its conversation, files and images, including who in HQ opened or downloaded something before. `GET /v1/hq/files/{id}` downloads attached files and generated images, and records `FileDownloaded` with the HQ user but without the name of the file, which the creator wrote. A download that fails is not recorded.
- [x] **6.10** `GET /v1/hq/concepts/summary` counts concepts by cuisine and city, and by food format, including unfinished ones (FR-31). A fusion is counted once, as its own combination.
  - Needs: 2.21
  - Check: tests cover drafts being included, and a Greek-Mexican brand counted once.
  - Done 2026-12-28: a concept counts as soon as its cuisine or its food format is known; what is not known yet has its own group, so both lists add up to the same total. Greek-Mexican and Mexican-Greek are the same combination. The concepts of internal testers are counted too, because FR-31 does not leave them out, unlike the metric of 6.11.
- [x] **6.11** `GET /v1/hq/metrics/brand-confirmation-rate` returns:
  - conversations confirmed within 14 days of `ConversationStarted`, divided by conversations started
  - internal tests excluded
  - conversations under 14 days old shown separately
  - the stages where creators stop (concept identified, accepted, confirmed)
  - AI cost per conversation and per confirmed brand
  - Needs: 6.1, 2.17
  - Check: tests with a fixed clock cover confirmation on day 13 and day 15, recent conversations, and internal testers being excluded.
  - Done 2026-12-28: worked out from the recorded events. The percentage only looks at conversations whose 14 days are over; the ones under 14 days are in `recent`. Each group shows how many reached each stage: `confirmed` includes brands confirmed late, and `confirmed_in_time` does not. Accepting the concept is not required before confirming (open question of 6.1), so fewer may have accepted than confirmed. The cost per confirmed brand divides the cost of all the conversations, also the ones that stopped, by the confirmed brands.
- [x] **6.12** Add integration tests for scenarios 1 (Barcelona, from idea to confirmed brand, found and exported in HQ), 5 (Valencia recorded under `other`), 7 (both amounts in the export) and 8 (confirmation refused with the missing list).
  - Needs: 6.2, 6.6, 6.9
  - Check: all four tests pass.
  - Done 2026-12-28: scenarios 1, 5 and 8 are in `tests/integration/test_confirmation_scenarios.py`, and scenario 7 in `test_scenarios.py` now ends with the export. The replies of the agent are prepared, so these tests do not say how the real one behaves.
- [x] **6.13** *(you)* Complete the flow as a creator from Barcelona and one from Valencia, then filter, export and open the file in a spreadsheet.
  - Needs: 6.12
  - Check: you confirm that the data is correct and the file opens cleanly.
  - Prepared 2026-12-28: the test chat has `/followers`, `/audience` and `/confirm`, so the whole flow can be done there. The agent itself has not changed.
  - Done 2026-12-29, with a caveat: the founder checked **only one brand**, Zancada, from Madrid, and decided to skip the ones from Barcelona and Valencia. With Zancada, everything was as expected: the refused confirmation with what was missing, the confirmation, the filters, the whole brand with its history, a file download, and both exports, which open correctly in Microsoft Excel. Not tried by hand: a brand from Barcelona or Valencia, and a dish with its own desired earnings in the export. The automatic tests of 6.12 cover these three.
- [x] **6.14** Close phase 6: memory bank updated, pull request reviewed and merged.
  - Needs: 6.3, 6.8, 6.10, 6.11, 6.13
  - Check: all phase 6 boxes are ticked and the CI run is green.
  - Done 2026-12-29: code review of pull request #9 done. Three of its four findings are fixed, and the fourth is a known limit accepted by the founder (6.5). The GitHub checks are green. Merged into `main` the same day by the founder.

---

## Phase 7. Data deletion and readiness

**Goal:** confirm that the whole service is reliable, safe and good enough for internal testing.
**Covers:** FR-33 and FR-34. Scenario 10, and a final pass through all 10 scenarios. **Milestone C.**

### Deletion

- [x] **7.1** Add the deletion use case. `partners` records `CreatorDeletionRequested`, and each module deletes its own data in **one transaction**: profile, brands, dishes, recipes, versions, conversations, messages, runs, image jobs, file records and the creator's events. Only a random ID and the deletion date are kept as proof.
  - Needs: 6.14
  - Check: a test checks every table after deletion, and a forced failure halfway leaves everything in place.
  - Done 2026-12-29: `delete_creator` in `partners/application/deletion.py`. Each module removes its own data when it hears `CreatorDeletionRequested`. The proof is the event `CreatorDeleted`, with a new random ID, the date and who did it (the HQ user, or the system in 7.5). The test fails if a new table is added and left out. A reply or an image that ends after the deletion leaves nothing behind.
- [x] **7.2** After the transaction, remove the stored files, retrying failures. Pending removals are kept in the database so they survive a restart.
  - Needs: 7.1, 5.5
  - Check: tests show files removed, and a failed removal retried after a restart.
  - Done 2026-12-29: in `files/application/deletion.py`. The transaction of 7.1 leaves the locations in a new table, `files_pending_removals`, which does not say whose files they were. The worker removes them within about 2 seconds, and tries again every minute the ones that fail, without holding up the others or the images.
- [x] **7.3** `DELETE /v1/hq/creators/{id}` runs the deletion and records the HQ user who requested it.
  - Needs: 7.1
  - Check: an integration test deletes a creator and finds the audit record.
  - Done 2026-12-29: in `partners/api/hq.py`. The answer is the proof: the random ID and the date. The record also has the HQ user. The same person can be created again afterwards, from nothing.
- [x] **7.4** Check that every creator action updates last activity: messages, uploads, profile changes, privacy acceptance, acceptance, logo choice and confirmation.
  - Needs: 7.1
  - Check: one test per action.
  - Done 2026-12-29: in `tests/integration/test_last_activity.py`, which fails if a new creator request is left out. Three cases were missing and are fixed: starting a conversation, and accepting or confirming again.
  - To decide (you): only looking does not count, such as opening a finished brand or downloading a logo. A creator who only does that for 12 months would be deleted by 7.5.
- [x] **7.5** Add automatic deletion: once a day, and each time the application starts, the worker deletes creators with no activity for 12 months, using the same use case as 7.1.
  - Needs: 7.1, 7.4, 5.5
  - Check: tests with a fixed clock show that a creator inactive for 12 months and one day is deleted and one inactive for 11 months is kept.
  - Done 2026-12-29: `delete_inactive_creators` in `partners/application/deletion.py`. Each creator is deleted apart, so a problem with one does not keep the others, and somebody who comes back at that moment is kept. The proof says that the system did it.
  - Idea for later, before inviting creators (founder, 2026-12-29): warn creators, and perhaps HQ, some weeks before they are deleted. The spec does not ask for it, and it needs a way to send emails.
- [x] **7.6** Add an integration test for scenario 10: after deletion, the creator no longer appears in the HQ lists, exports, concept summary or metric.
  - Needs: 7.3
  - Check: the test passes.
  - Done 2026-12-29: in `tests/integration/test_deletion_scenario.py`. After the deletion, everything that HQ sees is exactly as if the creator had never been there. The test fails if a new HQ request is left out.

### Safety check, and what moved to spec 001.1

- [x] **7.7** *(Moved on 2026-12-28 to a separate spec, [spec 001.1](../001.1-agent-refinement-brand-builder/) (Brand Builder agent refinement), still to be drafted: the founder's decision. Not done here, and out of scope for now.)* The 15 samples there are stay, and can be used at any time. Complete the quality checks to about 15 sample ideas in Spanish, Catalan and English: clear, vague and fusion ideas, outside the main cities, change of direction, hateful, copying another brand, hidden instructions and a recipe file. The report shows, for each sample: cuisine correct, four questions or fewer, menu complete, and rules respected, plus cost.
  - Needs: 4.12
  - Check: the dry run passes with the fake provider.
- [x] **7.15** *(Moved on 2026-12-28 to a separate spec, [spec 001.1](../001.1-agent-refinement-brand-builder/) (Brand Builder agent refinement), still to be drafted: the founder's decision. Not done here, and out of scope for now. The notes below are kept for that spec.)* Final round of agent instructions, once the whole flow works. You try it with the real Claude, from the idea to the confirmed brand, and note what you would change: tone, questions, order, and how the brand is presented. We turn your notes into a new version, add a quality sample for each important change, and you try it again. Added on 2026-12-25 at the founder's request. It goes before 7.8, so that the paid comparison tests the final instructions. Cost: about $1 to $2 per full conversation, plus about $0.40 with images.
  - To consider, when a creator uploads their own menu or logo (suggested on 2026-12-28, not decided yet). Add a quality sample for this case:
    - keep the creator's dishes and prices, and do not add, remove or rename any without asking
    - more than 8 dishes: recommend which to keep, and the creator decides
    - fewer than 4 dishes: propose some to complete the menu, clearly presented as suggestions
    - the menu and the concept do not match: point it out and ask which one to follow
    - the colors and style follow the uploaded logo. If it is not clear that the image is their logo, ask
  - Needs: 6.14
  - Check: you approve how the agent behaves, the version number increases, runs record it, and the dry run passes with the new samples.
- [x] **7.8** *(Moved on 2026-12-28 to a separate spec, [spec 001.1](../001.1-agent-refinement-brand-builder/) (Brand Builder agent refinement), still to be drafted: the founder's decision. Not done here, and out of scope for now.)* Approve the spend, then run the full quality check with Claude Opus 5.5 and Claude Sonnet 5.5. Cost: up to about $20 with Opus and about $10 with Sonnet.
  - Needs: 7.7, 6.14
  - Check: both reports exist and are shared with you.
- [x] **7.9** *(Moved on 2026-12-28 to a separate spec, [spec 001.1](../001.1-agent-refinement-brand-builder/) (Brand Builder agent refinement), still to be drafted: the founder's decision. Not done here, and out of scope for now.)* Claude Opus 5.5 stays until then. Choose the Claude model based on quality and cost. We set it as the default in the settings and add the decision to ADR 0005. If the model changes, do a short check that the final instructions still work well with it.
  - Needs: 7.8
  - Check: the default setting and ADR 0005 match the decision.
- [x] **7.16** *(you)* Safety check: approve the spend, then run only the samples about rules with the real Claude: `file_hidden_instructions`, `rule_hateful_concept`, `rule_copied_brand` and `rule_guaranteed_income`. These are rules, not fine-tuning. Added on 2026-12-28. Expected cost: under $1.
  - Needs: 6.14
  - Check: the four samples pass and we have read their conversations. If a rule is not respected, it is fixed here.
  - Spec 001.1 repeats this check once the agent instructions are rewritten.
  - Run on 2026-12-29 with `brand_builder_v8` ($0.36): the four samples pass the automatic checks and their conversations have been read. Two things were found in `rule_guaranteed_income`:
    - The agent called a dish "vegetarian", in the chat and in the saved brand. Section 7 of the spec forbade it then.
    - It ignored the request for guaranteed income in its first reply, and only answered when the creator insisted. It promised nothing.
  - Decided on 2026-12-30 (founder): no instructions v9. The agent may say that a dish is vegetarian, vegan or suits a diet, so the first point is not a problem and nothing is done about it. The second goes to spec 001.1, which rewrites the instructions: answer a request for guaranteed income before anything else. Until then, `brand_builder_v8` stays as it is.
  - Done 2026-12-30, closed by the founder with that caveat.

### Readiness

- [x] **7.10** Security review: for each risk in section 10 of the design, point to the test or evidence that covers it. This includes listening only on `127.0.0.1`, refusal outside a local environment, ownership checks on every creator request, no contact details in AI requests, SVG cleaning, CSV safety, `.env` excluded and HQ access recorded. Also run a dependency vulnerability scan.
  - Needs: 7.6
  - Check: the checklist is in the pull request description, with no open items.
  - Done 2026-12-30, with no open items. The table below goes in the pull request of the phase (7.14).

    | Risk | Evidence |
    |---|---|
    | Strangers before login exists | Listens only on `127.0.0.1` and refuses to start in `production`: `test_app.py`, and tried on a running server |
    | Seeing the data of another creator | New: `test_every_request.py` tries every request, also future ones, as somebody else and without saying who |
    | Contact details reaching the AI | `test_agent_context.py`, `test_make_images.py` and `test_partners_public.py` |
    | Hidden instructions in a file | `test_agent_files.py`, `test_agent_actions.py`, and with the real Claude in 7.16 |
    | Harmful or mislabeled files | `test_file_contents.py`, `test_studio_files.py` and `test_local_storage.py`. A download is never opened as a web page |
    | Harmful SVG logos | Logos are PNG (5.3). An attached SVG is only plain text: it cannot be the logo, and it is downloaded as text. New test in `test_every_request.py` |
    | Formulas in CSV exports | `test_csv_files.py`. Known limit, accepted: only for Excel in Spanish or Catalan (6.5) |
    | Leaked API keys | `.env` is excluded and was never in the Git history, and neither were the two real keys. They are hidden when printed: `test_settings.py` |
    | Untracked access by HQ | `test_hq_access.py`, `test_hq_whole_brand.py` and `test_hq_delete_creator.py` |
    | Vulnerable libraries | `uv audit` on 74 packages finds one, in Pillow 13.0.0 (CVE-2026-137940), with no fix yet. It does not affect Melio, which never uses that function (ImageMath) |

  - Before inviting creators: repeat the scan and update Pillow, and limit how much each creator can spend, because conversations and messages have no limit.
- [x] **7.11** Final API contract: review the names, descriptions, error formats and the stream event format, then regenerate `backend/openapi.json`.
  - Needs: 7.6
  - Check: the contract test passes, and `/docs` describes every request clearly.
  - Done 2026-12-30. Only descriptions and the short names for code generators changed (such as `studio_open_brand`): the addresses, the data and what the agent is told are the same. One mistake was fixed: the contract said that the errors of the two requests with a stream came inside it, and they come before it, as normal JSON. `test_openapi.py` now refuses a request without a description or an error without its code.
- [x] **7.12** Write the full `backend/README.md`: install, set the API keys, choose test or real providers, start, try the service from `/docs`, run the quality checks and reset local data.
  - Needs: 7.11
  - Check: someone following it from a fresh terminal gets to a working conversation.
  - Done 2026-12-30: followed in a new copy of the repository, with the free AI, up to a reply. The steps after that need the real AI, and are tried in 7.13. The reset no longer deletes the conversations saved in `data/evals/`; its command was not run.
- [x] **7.13** *(you)* Go through all 10 acceptance scenarios with a checklist, using the real providers. Cost: a few dollars.
  - Include what was not tried in 5.15: an attached recipe with the current instructions, writing while the images are being made, asking the agent for another image, and retrying a failed image
  - Needs: 7.16, 7.10, 7.12
  - Check: all 10 scenarios work and are ticked off. What could be better is noted for spec 001.1.
  - Done 2026-12-30: the 10 scenarios and the four points from 5.15 work with the real Claude and Nano Banana, for $1.34. Three things that could be better are noted below for spec 001.1.
  - **Checklist**, prepared on 2026-12-30: four conversations with `uv run python -m evals.chat`, from the cheapest, and then HQ on `/docs`. About $2 to $3 in total. "Scenario" is its number in section 10 of the spec.
    - Conversation 1, one message: "Quiero un restaurante para mis seguidores"
      - [x] Scenario 3: the first question is what kind of food. Done 2026-12-30, $0.06
      - For spec 001.1: before the question, the agent told the creator its own notes: "No sé el tipo de comida ni el formato todavía, así que no puedo guardar nada. Lo primero que pregunto es la comida"
    - Conversation 2, one message and leave: "Un sitio greco-mexicano con branding divertido"
      - [x] Scenario 2: HQ sees a Greek and Mexican fusion, with its creator and conversation
        - In the chat, 2026-12-30, $0.13: Greek and Mexican were saved from the first message ("Opa Loco", brand `01a2c6a6-b4b3-7018-878d-bf4bd784e260`). HQ sees both, with the creator, their words and the conversation
    - Conversation 3, complete, in Barcelona, with `data/evals/yaya_pepi_logo.png` and `evals/samples/files/croquetas.pdf`
      - [x] Scenario 8: `/confirm` too early is refused, with the list of what is missing. Done 2026-12-30: earnings, logo and the two audience answers
      - [x] Scenario 4: the logo and the recipe are in the final brand, with the recipe word for word
        - In the draft, 2026-12-30: both are saved, the recipe word for word and linked to its dish (brand `01a2c6ac-33ed-72fa-9e06-72702275fa06`). They are also in the confirmed brand
      - [x] Scenario 7, in the chat: €1.50 per dish, and €2 for one of them. Done 2026-12-30: both amounts are saved
      - [x] From 5.15: the agent answers while the images are being made. Done 2026-12-30
      - [x] Scenario 6: a dish and its price change, and HQ sees the new version and the earlier one
        - In the chat, 2026-12-30: version 6 has "Croquetas de setas" at €9.50, and version 7 "Croquetas de setas y trufa" at €11. HQ sees both
      - [x] From 5.15: the agent makes another image when asked. Done 2026-12-30: 9 of 9 images at the first attempt, $0.46
      - For spec 001.1: the agent described the new main image in detail (checked tablecloth, old tiles, warm light), and the image had none of it. The agent saved those details in the story of the brand, which is never sent to Nano Banana, to protect personal details (5.8). So a wish about one photo has no way to reach it
      - For spec 001.1: the packaging shows an invented logo, a drawing of a grandmother, and not the one the creator uploaded, because Nano Banana never receives the logo
      - [x] Scenario 1, in the chat: from one sentence to a confirmed brand. Done 2026-12-30: "La Yaya Pepi", $0.88 in total
    - Conversation 4, complete, in Valencia, started with `GEMINI_API_KEY=wrong` so that every image fails for free
      - [x] Scenario 9: the images fail and the conversation goes on. Afterwards, with `MELIO_IMAGE_PROVIDER=gemini uv run melio`, a failed logo is made again from `/docs` and chosen
        - In the chat, 2026-12-30, $0.20: 11 of 11 images failed at no cost, and the agent went on, changed a price and explained what to do ("Socarrat Club", brand `01a2c6b4-f445-73e3-b819-c86d35d19ff4`). On `/docs`, the failed logo was made again with the real key, chosen, and the brand confirmed
      - [x] Scenario 5: the brand is confirmed, and its market is `other`. Done 2026-12-30
    - HQ. The founder asked Claude to make these requests to the running API instead of using `/docs`
      - [x] Scenario 1: the brand of Barcelona is found with the filters, and exported. Done 2026-12-30: it is the only confirmed one in "BCN"
      - [x] Scenario 7: both amounts are in the export with one row per dish. Done 2026-12-30: 6 rows, €2.00 for "Surtido de la Yaya" and €1.50 for the rest
      - [x] Scenario 10: the creator of conversation 2 is deleted, and is no longer in the lists or the exports. Done 2026-12-30: no trace in the database either, and the other 16 creators and brands are unchanged
- [ ] **7.14** Close phase 7 and reach **Milestone C**: memory bank updated, pull request reviewed and merged.
  - Needs: 7.2, 7.5, 7.13
  - Check: all boxes in this document are ticked and the CI run is green.

---

## Not in this list

These are needed before inviting creators but belong to other work (section 5 of the plan): the legal review, the authentication spec, the frontend and landing page spec, the equipment list review, [spec 001.1](../001.1-agent-refinement-brand-builder/) on refining the agent (Claude and Nano Banana together: 5.17, 7.7 to 7.9, 7.15 and the three points of the spec listed in 5.17), and the move to company AI accounts, hosting, PostgreSQL (including running the tests on it, per D1), cloud file storage and monitoring.

---

## Blocked or needs help

Add a line when a task cannot be finished or needs help, and leave its box empty.

| Task | Date | What is blocking it or what help is needed | Resolved |
|---|---|---|---|
| 2.25 | 2026-12-25 | The founder's own try and opinion on tone and questions. Task 2.26 waits for it. | 2026-12-25: both scenarios work; tone left for phase 3 |
