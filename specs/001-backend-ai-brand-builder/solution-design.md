# 001: AI Brand Builder (Backend) — Solution Design

**Status:** Approved
**Last updated:** 2026-12-21
**Spec:** [spec.md](spec.md)
**Inherits:** [Melio System Architecture — Proposal](<../../docs/system architecture/melio-architecture-proposal.md>) (v0.2), called "the architecture" below

> **How to read this document.** Each section opens with an *"In plain words"* note for non-technical readers. The detail that follows is for engineers and AI coding agents.

---

## 1. Summary

> *In plain words:* we are building the "engine" behind the brand builder. It has no screens yet. A creator's message comes in, an AI agent answers, and everything useful is saved in an organized way so Melio HQ can analyze it.

There are five parts:

| Part | What it does | Restaurant comparison |
|---|---|---|
| **API** | Receives every request and sends back answers. The future website will connect to it. | The waiter |
| **AI agent** | Talks with the creator and proposes the brand | The chef creating the dish |
| **Business rules** | Decide what is allowed, such as when a brand can be confirmed | The house rules |
| **Database and file storage** | Keep profiles, conversations, brands and files | The storeroom |
| **Background worker** | Generates images while the creator keeps chatting | The kitchen assistant |

The most important design choice is that **the AI proposes and our code decides**. The agent can only save information through a short list of actions we define. Each action checks the data before storing it. The agent cannot confirm a brand, delete data or see another creator's work.

```mermaid
flowchart LR
    C[Creator<br/>future website] --> API[API<br/>FastAPI]
    HQ[Melio HQ team] --> API
    API --> AG[AI agent]
    AG <--> CL[Claude<br/>conversation]
    AG -- "allowed actions only" --> BR[Business rules]
    API --> BR
    BR --> DB[(Database)]
    BR -- "concept accepted" --> W[Background worker]
    W <--> NB[Nano Banana<br/>images]
    W --> FS[(File storage)]
    W --> DB
    API --> FS
```

### What happens when a creator sends their first idea

1. The API saves the message.
2. The agent sends the conversation to Claude.
3. Claude identifies the cuisine and format and uses the "save restaurant concept" action **before** replying.
4. Our code checks that the cuisine and format are on the approved lists, then saves them.
5. The reply appears word by word. If no cuisine could be identified, it asks what kind of food the creator wants to offer.

If the creator closes the page halfway through, the agent still finishes the turn. This is what allows HQ to see the concept of someone who writes one message and leaves (FR-10).

---

## 2. How this design respects the architecture

> *In plain words:* the architecture sets 12 "house rules". This section shows how each one is followed, and where we deliberately take a simpler path for now.

### 2.1 Principles

| # | Principle | How it is respected here |
|---|---|---|
| P1 | Organize by business capability, not by product | Code is grouped into `partners`, `brands`, `ai`, `files` and `analytics`. There is no "studio" or "hq" module. Both products use the same modules through separate API addresses. |
| P2 | Modules own their data | Each table belongs to one module. Other modules must ask for the data through its public functions. An automatic check (import-linter) enforces this. |
| P3 | Business logic is independent of frameworks and vendors | Rules such as "what is needed to confirm a brand" are plain Python. They know nothing about FastAPI, the database, Claude or Google. |
| P4 | Ports & adapters at the edges | Claude, Nano Banana and file storage each sit behind an interface we own. Changing provider means writing one new adapter. |
| P5 | AI agents are first-class clients, not backdoors | The agent uses the same business rules as people and never touches the database directly. Every AI action is recorded. Accepting a concept and confirming a brand always need a person. |
| P6 | Manual first, automate progressively | HQ creates creator profiles, analyzes the results and decides which restaurants to contact by hand, supported by filters and CSV exports. Automatic analysis may follow in a later spec (section 9.1). |
| P7 | Events record what happened | Facts such as `ConceptIdentified` and `BrandConfirmed` are recorded with their date. The success metric is calculated from them. |
| P8 | Money, time and identity are handled rigorously | €12.50 is stored as `1250` plus `EUR`, never as a decimal. Dates are stored in UTC. Every record has a permanent unique ID. |
| P9 | Secure and private by default | The service only accepts connections from the same computer until login exists. Creators can only reach their own data. Contact details are kept out of AI requests. See section 10. |
| P10 | Boring technology, clear language boundary | Python and FastAPI, as planned. The API contract (`openapi.json`) is generated automatically for the future TypeScript frontend. |
| P11 | Spec-driven development | This document follows `spec.md` and the template in section 4.10 of the architecture. Decisions that differ are listed below and will be recorded as ADRs (short decision records). |
| P12 | Measure what validates the hypothesis | The brand confirmation rate is built in from the first version. See section 9. |

The overall pattern is also inherited: a modular monolith (one application with clear internal divisions), with each module split into interface, application, domain and infrastructure layers.

### 2.2 Where we differ, and why

| # | The architecture says | What we do now | Why | When we align |
|---|---|---|---|---|
| D1 | PostgreSQL, one schema per module | SQLite locally, with each table name starting with its module name | It is a single file with nothing to install, so the project runs in any terminal | Before deployment. We use SQLAlchemy, which supports both, and run the tests on PostgreSQL first. |
| D2 | Separate worker with a job library and an event outbox | The worker starts together with the API. Pending jobs and events are stored in the database. | One command starts everything. The proposed job library, Procrastinate, requires PostgreSQL. | At deployment, by running `worker.py` separately |
| D3 | Managed login provider | A local stand-in that says which creator is acting | Authentication is a separate spec | Authentication spec |
| D4 | Every partner-owned record carries an `organization_id` | Records carry a `creator_id` | Organizations do not exist until authentication does, and each creator works alone for now | Authentication spec |
| D5 | Langfuse, Sentry and OpenTelemetry for monitoring | Readable logs, with AI usage and cost stored in our own database | Extra accounts add little while only the team uses it | Before inviting creators |

D1 and D2 need care. SQLite and PostgreSQL behave slightly differently, so we avoid database-specific features. Restarting the application never loses an image job, because pending jobs are read back from the database.

---

## 3. Modules impacted

> *In plain words:* each module is a department with its own responsibility and its own records.

All modules are new, since there is no code in the repository yet.

| Module | Responsibility | Requirements |
|---|---|---|
| `partners` | Creator profiles, privacy notice acceptance, audience answers, deletion requests | FR-1 to FR-4, FR-33, FR-34 |
| `brands` | Restaurant concept, brand, menu, recipes, prices, desired earnings, versions, confirmation | FR-9 to FR-12, FR-14, FR-16 to FR-22, FR-24, FR-27, FR-28 |
| `ai` | Conversations, agent, instructions given to the AI, image jobs, usage and cost | FR-4 to FR-8, FR-23, FR-25, FR-26 |
| `files` | Uploads, file checks, text extraction, storage | FR-13, FR-15 |
| `analytics` | HQ lists, filters, counts, exports and the success metric | FR-29 to FR-32 |

To avoid tangles, modules only depend on each other in one direction:

- `files` and `partners` depend on no other module.
- `brands` can use `partners` and `files`.
- `ai` can use `brands`, `partners` and `files`.
- `analytics` can read from all of them, and none of them depends on it.

When a module needs to tell others that something happened, it publishes an event. For example, `partners` announces that a creator must be deleted and each module removes its own data.

The other modules in the architecture (`acquisition`, `matching`, `orders` and so on) are not created until a feature needs them.

---

## 4. Use cases and API contracts

> *In plain words:* the API is a menu of things the future website can ask for. Creators and HQ have separate sections of the menu.

### 4.1 For creators (`/v1/studio`)

| Request | What it does |
|---|---|
| `GET /profile` | Show my profile |
| `PATCH /profile` | Correct my details or answer the audience questions |
| `POST /profile/privacy-acceptance` | Accept the current privacy notice |
| `POST /conversations` | Start a conversation. Requires an accepted privacy notice. |
| `GET /conversations` | List my conversations |
| `GET /conversations/{id}` | Reopen a conversation |
| `POST /conversations/{id}/messages` | Send a message and receive the reply as it is written |
| `POST /conversations/{id}/retry` | Answer the last message again after a failure |
| `POST /conversations/{id}/files` | Attach a file and confirm I have the rights to it |
| `GET /files/{id}` | Download one of my files or images |
| `GET /brands/{id}` | See my brand, its images and what is still missing |
| `GET /brands/{id}/versions` | See earlier versions |
| `POST /brands/{id}/accept-concept` | Accept the direction and start generating images |
| `POST /brands/{id}/logo` | Choose a logo |
| `POST /brands/{id}/images/{image_id}/retry` | Retry a failed image |
| `POST /brands/{id}/confirm` | Confirm the brand |

### 4.2 For Melio HQ (`/v1/hq`)

| Request | What it does |
|---|---|
| `POST /creators` | Create a creator profile |
| `GET /creators` | List all creators |
| `GET /creators/export` | Export creators to CSV |
| `DELETE /creators/{id}` | Delete everything about a creator |
| `GET /brands` | List and filter brands, including by equipment and average dish price |
| `GET /brands/export` | Export the filtered list to CSV |
| `GET /brands/{id}` | Open a brand with its conversation, files and versions |
| `GET /files/{id}` | Download a creator's file or an image made for them |
| `GET /concepts/summary` | Count concepts by cuisine and city, including unfinished ones |
| `GET /metrics/brand-confirmation-rate` | See the success metric |

### 4.3 Conventions

- Every request and response is checked against a defined shape (Pydantic).
- Errors always have the same format: `code`, `message` and `details`. Rejecting a confirmation returns the list of missing items in `details`.
- Replies are streamed with Server-Sent Events, a standard way for a website to receive text as it is written.
- FastAPI provides an interactive page at `/docs`, where the team can try every request in the browser before a frontend exists.

---

## 5. Domain model and events

> *In plain words:* this is how the information is organized. It matters most for HQ, because well-organized data can be filtered and counted, and free text cannot.

### 5.1 Main records

| Record | Module | What it holds |
|---|---|---|
| Creator | `partners` | Email, social account, optional name, city, follower range, main audience city, privacy notice version and acceptance date |
| Brand | `brands` | Owner, status, main and secondary cuisine, food format, summary, original description, city, market, identity, strategy, equipment, techniques, complexity |
| Dish | `brands` | Name, description, main ingredients, price, desired earnings |
| Recipe | `brands` | Original recipe, adapted recipe, source message or file |
| Brand version | `brands` | A complete copy of the brand after each change |
| Conversation | `ai` | Creator, brand, language, dates, whether it is an internal test |
| Message | `ai` | Who wrote it and its content |
| AI run | `ai` | Model, version of the instructions, actions used, tokens, cost, duration, result |
| Image job | `ai` | Type, status, attempts, cost, resulting file |
| File | `files` | Owner, type, size, location, whether Melio generated it, rights confirmation (attached files only), extracted text |
| Event | shared | What happened, to which record, when, and who did it |

A creator can have several conversations, and each conversation has exactly one brand. The brand is created empty when the conversation starts and is filled in as the creator talks.

### 5.2 Main rules in code

- **City and market.** The city given for the brand is used, or the profile city if there is none. The market is calculated from it: `barcelona`, `madrid` or `other`. The specific city is always kept, so HQ can see which cities are behind `other`.
- **City names.** Cities are stored as the creator wrote them and under a standard name, so "BCN" and "Barcelona" count as the same city.
- **Fixed lists.** Cuisine, food format and equipment only accept the values in section 6 of the spec. `other` requires a description.
- **Fusions.** Filtering by Mexican finds brands where Mexican is the main or the secondary cuisine. The summary counts them separately, so a fusion is not counted twice.
- **Average dish price.** Calculated from the current dish prices, never typed in. A brand with no priced dishes shows no average.
- **Desired earnings.** Three states are kept apart: not asked, "not sure", and an amount. The percentage is always calculated from the current price and never stored.
- **Confirmation.** One function checks everything in FR-27. The creator, the agent and HQ all see the same list of missing items.
- **Read-only.** A confirmed brand rejects any change, whether it comes from a person or the agent.

### 5.3 Events

`CreatorCreated`, `PrivacyNoticeAccepted`, `ConversationStarted`, `ConceptIdentified`, `BrandVersionCreated`, `ConceptAccepted`, `ImageGenerated`, `ImageFailed`, `BrandConfirmed`, `CreatorDeletionRequested`, `CreatorDataExported`

`ConversationStarted` is recorded when the creator sends their first idea, which is how the spec defines the metric.

---

## 6. Integrations

> *In plain words:* external services plug into standard sockets, so we can replace one without rebuilding the rest.

| Socket (port) | Real adapter | Test adapter |
|---|---|---|
| `LlmProvider` | `AnthropicLlmProvider`, using Claude Opus 5.5 (`claude-opus-5-5`) | Prepared replies |
| `ImageGenerator` | `GeminiImageGenerator`, using Nano Banana 3 (`gemini-nano-banana-3`) | A sample image |
| `FileStorage` | `LocalFileStorage`, a folder on the computer. Cloud storage is added at deployment. | A temporary folder |

The test adapters also allow the whole application to run **without API keys and at no cost**, which is useful for automated tests and for building the frontend later.

**Why we call Claude directly.** Anthropic also offers a service that hosts the agent for us. We run the agent in our own application because the conversation data is what HQ needs, and because it keeps the provider replaceable (P4).

**Files sent to the AI.** Images are reduced in size first. PDFs are sent as they are, because Claude can read them. Text is extracted from DOCX, TXT and MD files. The original file is always kept.

---

## 7. AI design

> *In plain words:* the agent is like a new team member with written instructions, a short list of permitted tasks and a record of everything it does.

### 7.1 What the agent can do

| Action | Approval level | Notes |
|---|---|---|
| `save_restaurant_concept` | `auto` | Used as soon as the cuisine or format is known |
| `save_brand_draft` | `auto` | Saves any part of the brand and creates a new version |
| `save_recipe` | `auto` | Keeps the original text unchanged |
| `set_desired_earnings` | `auto` | An amount, or "not sure", for the menu or one dish |
| `request_image` | `auto`, only after the concept is accepted | Counts towards the 40-image limit |
| Accept the concept | `requires_approval` | Creator only. The agent has no such action. |
| Confirm the brand | `requires_approval` | Creator only. The agent has no such action. |
| Delete data or view other creators | Not available | |

After each action, our code tells the agent what is still missing. This keeps the conversation moving and avoids asking for something already provided.

### 7.2 Agent instructions

The instructions are stored in the repository as a text file with a version number, and each AI run records which version it used. They cover the conversation flow, the limit of four questions, the three languages and the rules in section 7 of the spec.

Limits that must never fail are enforced in code: the approved lists, the image limit, the confirmation checklist and access to data. Limits on behavior, such as the number of questions, depend on the instructions, so we measure them with the evaluation below.

### 7.3 Conversation history

Messages sent to Claude are only ever added, never edited or removed. Claude Opus 5.5 can reject a conversation whose history has been altered, and an unchanged history also costs less because Claude can reuse it. Claude's complete replies are stored as received.

### 7.4 Images

1. The creator accepts the written concept.
2. The system creates the jobs: three logos, one main image, one packaging image and one per dish. Logos are skipped if the creator uploaded one.
3. The worker generates them while the creator keeps chatting.
4. If one fails, it is marked as failed and the creator can retry it.

Only successful images count towards the limit of 40.

### 7.5 Checking quality

We will prepare about 15 sample ideas in Spanish, Catalan and English. They include clear, vague and fusion ideas, a creator from outside the main cities, a hateful concept and a file with hidden instructions.

For each one we check that the cuisine is correct, the agent asks no more than four questions, the menu is complete and the rules are respected. We use the same ideas to compare Claude Opus 5.5 with Claude Sonnet 5.5, which costs half as much. These checks use real AI calls, so they are run on request and not automatically.

*Changed on 2026-12-28: the comparison of models and any further tuning of the agent moved to a separate spec. This feature only runs a small safety check with the real Claude (task 7.16).*

### 7.6 Estimated cost

| Item | Estimate |
|---|---|
| Conversation with Claude Opus 5.5 | Up to about $1.40, for 20 turns without large attachments |
| 12 images at 1K resolution | About $0.60 |
| Maximum of 40 images | About $2.00 |

These are estimates from published prices. Those of the images were raised on 2026-12-28, after two real ones cost about $0.05 each: the model also charges for its thinking. The real cost is recorded for every conversation.

---

## 8. Data and migrations

> *In plain words:* a migration is a saved step that changes the structure of the database. It lets every computer end up with the same structure without losing data.

- **Alembic** manages the migrations. Each build phase adds its own.
- The database file and uploaded files live in `backend/data/`, which is never uploaded to GitHub.
- **Deletion (FR-33).** The profile, conversations, brands, events and file records are deleted together, so a failure cannot leave half of them behind. The stored files are removed immediately afterwards and retried if needed. We keep only a random ID and the deletion date as proof.
- **Retention (FR-34).** Once a day, and each time the application starts, the worker deletes creators with no activity for 12 months.

---

## 9. Metrics and analytics

> *In plain words:* the numbers come from recorded facts, not from someone counting by hand.

- **Brand confirmation rate:** conversations confirmed within 14 days, divided by conversations started. Conversations less than 14 days old are shown separately, because they still have time to finish. Internal tests are excluded.
- **Demand by concept:** the number of concepts by cuisine, food format and city, whether finished or not.
- **Where creators stop:** how many identified a concept, accepted it and confirmed the brand.
- **AI cost** per conversation and per confirmed brand.

These support the Studio validation metric, monthly orders per creator, which can only be measured once brands are selling.

### 9.1 Possible next step: automatic analysis in Melio HQ

In this version, the HQ team analyzes the results by hand. Once enough creator concepts have been collected, a separate internal spec may automate this, for example by detecting demand patterns or suggesting which restaurants to contact first.

We are not building any of that now, but this design prepares for it:

- **Comparable data.** Cuisine, food format, city, prices, desired earnings and equipment are stored as separate fields from the first creator onwards.
- **Full context.** Original descriptions, conversations, brand versions and dated events are kept, so new questions can be asked of older data within the retention period.
- **A clear place to add it.** Automatic analysis would read through the `analytics` module, without changing how the brand builder works.
- **People still decide.** It would suggest, and the HQ team would choose which restaurants to contact (P5).

---

## 10. Security, privacy and tenancy

> *In plain words:* creators trust us with their ideas and contact details, so protection is part of the first version.

| Risk | Protection |
|---|---|
| Strangers using the service before login exists | It only accepts connections from the same computer. It refuses to start in any other environment while the local stand-in for login is active. |
| A creator seeing someone else's brand | Every request checks ownership, and automated tests cover it |
| Contact details reaching the AI | Name, email and social account are never added to AI requests, and the agent never asks for them |
| Hidden instructions inside a file | File content is labeled as untrusted, and the agent has no dangerous actions to abuse |
| Harmful or mislabeled files | Type is checked from the content, not just the name. Size and number are limited. |
| Harmful content in SVG logos | They are cleaned before being stored |
| Harmful formulas in CSV exports | Values that a spreadsheet could run as formulas are neutralized |
| Leaked API keys | They live in a local `.env` file that is excluded from GitHub |
| Untracked access by HQ | Exports, brand views and deletions are recorded |

**Known limitation:** if a creator types their email in the chat, or it appears in a document they upload, that content does reach the AI provider. The privacy notice must say so.

**For the legal review:** creator content is processed by Anthropic and Google, possibly outside the EU. The review must cover this together with the points already listed in the spec. It should also confirm that the privacy notice allows Melio to analyze creator concepts, including automatically.

---

## 11. Technologies and files

> *In plain words:* these are the tools we will use and the files we will create. You do not need to know them all. The key ones are Python, FastAPI and the database.

### 11.1 Technologies

| Technology | What we use it for | In the architecture? |
|---|---|---|
| **Python 3.14** | Programming language | Yes (3.12 or later) |
| **FastAPI** and **Uvicorn** | The API and the program that runs it | Yes |
| **Pydantic** | Checking that data has the right shape | Yes |
| **SQLAlchemy** and **Alembic** | Talking to the database and changing its structure | Yes |
| **SQLite** | Local database | No, see D1 |
| **Anthropic SDK** | Connecting to Claude | Yes |
| **Google Gen AI SDK** | Connecting to Nano Banana | New, behind the planned `ImageGenerator` port |
| **Pillow** and **python-docx** | Resizing images and reading Word files | New |
| **uv** | Installing everything with one command | Yes |
| **structlog** | Readable logs | Yes |
| **pytest**, **Ruff**, **mypy**, **import-linter** | Automated tests and code checks | Yes |

Not needed yet: Docker, Redis, pgvector, Procrastinate and Langfuse.

### 11.2 Files to create

```
melio-monorepo/
├── .gitignore                         # Keeps keys and local data out of GitHub
├── .github/workflows/backend.yml      # Runs tests and checks on every pull request
├── docs/system architecture/adr/
│   ├── 0003-sqlite-for-local-development.md
│   ├── 0004-in-process-worker-for-mvp.md
│   └── 0005-initial-ai-providers.md
├── specs/001-backend-ai-brand-builder/
│   ├── plan.md                        # Phases and their order
│   └── tasks.md                       # Detailed tasks for each phase
└── backend/
    ├── README.md                      # How to install, run and try it
    ├── pyproject.toml                 # List of tools and check settings
    ├── uv.lock                        # Exact versions (generated)
    ├── .env.example                   # Template for settings and API keys
    ├── alembic.ini                    # Migration settings
    ├── openapi.json                   # API contract for the frontend (generated)
    ├── migrations/                    # Database changes
    ├── src/melio/
    │   ├── main.py                    # Starts the API
    │   ├── worker.py                  # Image jobs and data retention
    │   ├── kernel/                    # Shared basics: money, IDs, time, errors, events
    │   ├── infra/                     # Settings, database, event records, logs, login stand-in
    │   ├── integrations/
    │   │   ├── llm/                   # Claude adapter and test adapter
    │   │   ├── images/                # Nano Banana adapter and test adapter
    │   │   └── storage/               # Local file storage
    │   └── modules/
    │       ├── partners/
    │       ├── brands/
    │       ├── ai/
    │       ├── files/
    │       └── analytics/
    ├── evals/                         # Sample ideas and quality checks
    └── tests/
        ├── unit/                      # Business rules
        └── integration/               # Full flows, one per acceptance scenario
```

Each module has the same internal structure, taken from section 6.1 of the architecture:

| File or folder | What it contains |
|---|---|
| `__init__.py` | The only functions other modules may use |
| `api/` | Its API requests, with `studio.py` and `hq.py` kept separate |
| `application/` | The steps of each use case, such as `confirm_brand` |
| `domain/` | Business rules |
| `infrastructure/` | Reading and writing its database tables |
| `ports.py` | Sockets for external services, if it needs any |
| `ai_tools.py` | Actions offered to the agent (only in `brands` and `ai`) |

`ai` also has `prompts/` for the agent instructions and `agent.py` for the conversation loop. `files` and `analytics` are simple, so they can skip layers they do not need, as the architecture allows.

Use cases are written as functions, for example `confirm_brand`. The architecture asks us to choose one style per repository.

---

## 12. Rollout plan and manual fallback

> *In plain words:* we build in small steps. Each one ends with something you can run and check yourself.

| Phase | What we build | How you will check it |
|---|---|---|
| 0 | A small trial of Claude and Nano Banana with the founder's personal accounts | You see replies, a logo and a dish image |
| 1 | Project base and creator profiles | You create a creator from `/docs` |
| 2 | Conversation that identifies and saves the concept, and a basic HQ list | You type an idea and see its cuisine in HQ |
| 3 | Complete brand: menu, prices, desired earnings and versions | You change a dish and see both versions |
| 4 | Files and recipes | You upload a PDF recipe and find it in the menu |
| 5 | Logos and images | You accept a concept and receive images |
| 6 | Confirmation, HQ filters, exports and metrics | You confirm a brand, then find and export it in HQ |
| 7 | Data deletion, safety check and readiness | You complete all 10 acceptance scenarios |

The phases, their order and their dependencies are explained in [plan.md](plan.md). The detailed tasks will go in `tasks.md`.

**Release stages**
1. **Local:** internal testing by the Melio team. This design covers this stage.
2. **Invited creators:** requires company AI accounts, authentication, a frontend, hosting, PostgreSQL, cloud file storage, monitoring, the legal review and the spec on fine-tuning the agent.

**Manual fallback**
- If image generation is down, the creator can upload a logo and confirm without the other images.
- If Claude is down, the creator's message is kept and can be retried.
- If a profile is wrong or missing, HQ can create it by hand.

---

## 13. Risks and resolved questions

### 13.1 Risks

| Risk | How we reduce it |
|---|---|
| Nano Banana 3 may not produce good editable logos, or may have restrictions in Spain. Google's documentation did not settle either point. | Test it first, in phase 0. PNG logos are the fallback, and the provider can be replaced. |
| The agent assigns the wrong cuisine, which would mislead HQ | The creator sees and can correct it, the original words are kept, and it is part of the quality checks |
| Suggested prices are unrealistic because kitchen costs are unknown | They are labeled as indicative and marked as estimates |
| Costs rise with long conversations | Cost is recorded per conversation, and spending limits are set with each provider |
| Data is deleted after 12 months without activity, so a later automatic analysis could miss the earliest concepts | Export or analyze results regularly, and ask in the legal review whether anonymous totals can be kept |
| SQLite and PostgreSQL behave differently | We avoid database-specific features and test on PostgreSQL before deployment |

### 13.2 Resolved questions

| Question | Decision |
|---|---|
| Which AI accounts do we use? | The founder's personal accounts for the trial and internal testing, with API access and billing enabled. Suggested monthly limits are $50 for Anthropic and $20 for Google. We move to company accounts before inviting creators, which only requires replacing the API keys. |
| Which follower ranges do we offer? | Under 1K, 1K to 5K, 5K to 10K, 10K to 50K, 50K to 100K, 100K to 500K, over 500K |
| How do we record where the audience is? | The specific city the creator gives, wherever it is, or "not sure" |
| Which kitchen equipment can the agent choose from? | The list in section 6 of the spec. A person with kitchen experience should review it before we contact restaurants. |
| Can HQ filter by equipment and price? | Yes, by equipment and by average dish price |
