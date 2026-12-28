# Technical Context

Last updated: 2026-12-28

## Foundational architecture
- Shared backend for Studio, Kitchen and HQ; organize modules by business capability, not by product.
- Proposed pattern: modular monolith with layered modules and selective hexagonal ports/adapters at external boundaries.
- Use background jobs and domain events for asynchronous or slow work; keep the MVP manual-first where appropriate.
- AI capabilities should call application use cases through scoped tools, not access the database directly.

## Proposed stack
- Backend: Python, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL and pgvector.
- Frontend: TypeScript, React, Next.js and Tailwind.
- Frontend/backend contract: FastAPI-generated OpenAPI; generate the TypeScript API client from that contract.
- Vendors and hosting choices in the proposal are options, not final selections; confirm them through ADRs or feature solution designs.

## Choices for spec 001 (solution design approved)
- Conversation: Claude Opus 5.5 (`claude-opus-5-5`). Images: Nano Banana 3 (`gemini-nano-banana-3`). Both sit behind ports and can be replaced.
- Modules: `partners`, `brands`, `ai`, `files` and `analytics`.
- Images: google-genai, only in `integrations/images/gemini.py`. Published price in December 2026: $0.0336 per 1K image; about $0.05 in practice, with the thinking of the model.
- Worker: `melio/worker.py` starts with the API (`MELIO_WORKER_IN_API`), or on its own with `uv run melio-worker`. Only one can run at a time.
- Files: Pillow (images), pypdf (PDF text and pages), python-docx (Word) and python-multipart (uploads). Stored in the local data folder behind the `FileStorage` port.
- Deviations from the proposal: SQLite locally and PostgreSQL once deployed, a worker that starts with the API, a local stand-in for login, `creator_id` instead of `organization_id`, and no external monitoring tools yet.
- AI accounts: the founder's personal accounts for internal testing, then company accounts before inviting creators. Anthropic: $5 prepaid, $15 monthly limit. Google AI Studio project `melio-phase0`: Tier 1 prepay, €5.
- Phase 0 findings (ADR 0005): logos are PNG with a transparent background requested in the brief. The Gemini API rejects `image_config.background` and `image_config.task`. Images take 10 to 25 s, so they run in the background worker. Claude Opus 5.6 (same price) is a candidate for the phase 7 model comparison.
- Details and reasons: `specs/001-backend-ai-brand-builder/solution-design.md`, sections 2.2, 3, 6 and 13.2.

## Conversation model
- The port is `src/melio/modules/ai/ports.py`; its adapters are in `src/melio/integrations/llm/` (`claude.py`, `fake.py`). Adapters depend on modules, never the other way round, and `main.py` will plug them in.
- Claude Opus 5.5 rejects an altered history, so conversations are only added to and replies are stored exactly as received. Changing information goes in a `SystemNote`, never in the instructions. Thinking cannot be switched off; effort is `medium`.
- Agent instructions are in `src/melio/modules/ai/prompts/`, one file per version. Once creators have used a version, add a new one instead of editing it.
- A module offers the agent an action in its `ai_tools.py` with `AgentAction` (`infra/agent_actions.py`). The creator, the brand and the creator's own words always come from our code (`ActionScope`), never from the model.
- The agent's turn is in `src/melio/modules/ai/agent.py`, and `turns.py` runs it in the background. Busy conversations are kept in memory, so this only works with one server process. Never store a cut-off or empty reply: Claude would reject the conversation from then on. `RefusalMark` and `CompleteMark` record how a turn ended; they are stored with the messages but never sent to Claude or shown to people.
- Claude ties its private thinking to the instructions, actions and model in use. The Claude adapter marks each reply with its `origin` and leaves out older thinking when any of them changes, so new instructions do not break earlier conversations.
- `MELIO_LLM_PROVIDER` chooses between the free test AI (`fake`, the default) and Claude (`anthropic`, paid).
- Functions that read every creator's data are named `..._for_hq` or live in `application/hq.py`. Only `analytics` and HQ requests may use them, never a creator's request.
- Quality checks: `uv run python -m evals --dry-run` is free; without `--dry-run` it uses the real Claude and costs money. Samples are in `backend/evals/samples/`. Run them after changing the agent instructions. To talk with the agent by hand: `uv run python -m evals.chat` (real Claude, paid; `--free` for a fixed reply). `--instructions brand_builder_v1` chooses a version in both.
- Brand rules are in `src/melio/modules/brands/domain/`: `brand.py`, `details.py` (identity with the optional logo and packaging ideas, strategy, production), `menu.py` (dishes, earnings, average price) and `checklist.py` (what is still missing; its codes never change). `Detail` holds a value and whether the agent estimated it. In an update, an empty field means "nothing new".
- In the brand tables, `estimated_fields` lists the columns that the agent estimated. A new required column needs a default in its migration for the records already saved.
- Use cases that change a brand save it with `save_change` (`src/melio/modules/brands/application/versions.py`), never with the repository's `save`, so that no change is left without a version. Versions are stored as JSON copies of `Brand`: a new field needs a default, and renaming or removing one needs a migration, or earlier versions cannot be read.
- In responses, `BrandContentOut` (`brands/api/schemas.py`) is the whole brand, now or in a version; `BrandOut` is the short form used in lists.
- The agent sees a brand through `src/melio/modules/brands/application/for_ai.py`, without IDs. It refers to dishes by name and uses euros (12.5), which `ai_tools.py` turns into `Money`. Values are estimates unless the agent lists them in `stated`.
- Prices of the AI models are in `src/melio/modules/ai/domain/pricing.py`. A new model needs a price there.

## Local development
- `uv` is installed per user in `~/.local/bin`; add it to `PATH` if a terminal cannot find it.
- Run from `backend/`: `uv sync`, then `uv run melio` to update the local database and start the API at `http://127.0.0.1:8000/docs`.
- `uv run melio-sample-creator` creates a test creator and prints its ID for `/docs`. The full steps are in `backend/README.md`.
- Checks: `uv run ruff check`, `uv run ruff format --check`, `uv run mypy`, `uv run lint-imports`, `uv run pytest` and `uv run alembic check`.
- After changing the API: `uv run melio-openapi`. After changing a table: `uv run alembic revision --autogenerate -m "..."`, then review the file.
- uv uses `link-mode = "copy"` because the codespace cache and the project sit on different disks.

## Product context
- Studio supports creators and demand generation.
- Kitchen supports restaurant partners and production; its dedicated application may come after the MVP.
- HQ supports internal acquisition, operations, coordination and business intelligence.
- The products share core entities such as partners, brands, deployments and orders.

## Source documents
- `melio-company-brief.md`: company vision, business model, operating model, hypotheses and shared product context.
- `docs/products/melio-studio.md`: Studio users, value proposition, modules and MVP approach.
- `docs/products/melio-kitchen.md`: Kitchen users, value proposition, modules and MVP approach.
- `docs/products/melio-hq.md`: HQ users, operational capabilities, modules and MVP approach.
- Consult the relevant source documents before proposing product behavior; this memory file is a navigation aid, not a replacement for them.

## Documentation conventions
- Foundational proposal: `docs/system architecture/melio-architecture-proposal.md`.
- Each feature should have a functional spec and a solution design that references the foundational proposal, identifies deviations, and defines impacted modules, API contracts, data changes, integrations, AI controls, metrics, security and rollout.
- Feature documents live in `specs/<nnn>-<slug>/` as `spec.md`, `solution-design.md`, `plan.md` and `tasks.md`, in that order.
- Project documentation is written in English. Solution designs explain each section in plain language for non-technical readers.
- Record significant architectural decisions as ADRs.
