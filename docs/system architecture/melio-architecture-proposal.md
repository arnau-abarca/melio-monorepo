# Melio System Architecture — Proposal

Status: Proposal · Version 0.2 · Last updated: 2026-12-21
Scope: Foundational architecture shared by Melio Studio, Melio Kitchen and Melio HQ.
Audience: Founders (non-technical), engineers, and AI coding agents working in this repository.
Location: `docs/system architecture/melio-architecture-proposal.md`

> **How to read this document.** Each section has a short *"In plain words"* note for non-technical readers. Technical details follow for engineers and coding agents.

**Changelog**
- v0.2: Backend language changed from TypeScript to **Python (FastAPI)** to match team skills. Front-ends stay in TypeScript (Next.js). The OpenAPI contract is the boundary between them (see ADR-0002).
- v0.1: Initial proposal.

---

## 1. Context & Objectives

### 1.1 Business context

Melio connects three sides of a network:

| Side | Product | Role | MVP validation metric |
|---|---|---|---|
| Creators & influencers | **Melio Studio** | Demand generation | Monthly orders per creator |
| Restaurants | **Melio Kitchen** | Supply & production | Monthly incremental contribution margin per restaurant |
| Melio internal team | **Melio HQ** | Orchestration & intelligence | Melio contribution margin per order |

Distribution happens through **third-party delivery marketplaces** and integrators such as Deliverect. Melio does not run its own logistics.

### 1.2 Facts from the product briefs that shape the architecture

1. **The three products share one domain.** A *brand* is created in Studio, managed and matched in HQ, and accepted and produced in Kitchen. An *order* comes from a marketplace, shows up in the Kitchen dashboard, adds to creator earnings in Studio, and feeds unit economics in HQ. The products are three views of the same data, not three separate systems.
2. **Rollout is progressive and manual-first.** HQ comes first, with acquisition, CRM and operations. Studio starts with the AI Brand Builder. Kitchen needs no dedicated app during the MVP. Many processes start manual and get automated later.
3. **AI is both a product feature and an internal capability.** Examples: conversational brand building, lead enrichment and qualification, matching, forecasting and pricing.
4. **Data is a strategic asset.** The goal is to optimize *what to produce, where, for whom and at what price*. That requires one consistent, connected data model from day one.
5. **There are many external dependencies, and they will change.** Examples: LLM providers, Deliverect and marketplaces, POS systems, payments and payouts, email and messaging, social platforms, and data-enrichment providers.
6. **The team is small, trained in Python/FastAPI (backend) and TypeScript/React/Next.js/Tailwind (front-end), and works AI-assisted.** The architecture must be easy for both humans and AI coding agents to understand, navigate and extend safely.

### 1.3 Objectives

| # | Objective | Why it matters for Melio |
|---|---|---|
| O1 | **Speed of experimentation** | Each MVP has to validate a hypothesis fast and cheaply. |
| O2 | **One shared domain and data foundation** | Unit economics only work if orders, costs, brands and partners are connected. |
| O3 | **Swappable external providers** | Avoid lock-in to any single LLM, marketplace or integrator, and negotiate from strength. |
| O4 | **AI-native by design** | AI agents work on business data safely, with auditability and human approval. |
| O5 | **Low operational overhead** | No dedicated DevOps team. Infrastructure must be simple and cheap. |
| O6 | **Evolvability** | We can split out services later *if* scale demands it, without a rewrite. |
| O7 | **Agent-friendly codebase** | Predictable structure and conventions so AI coding agents produce consistent code. |
| O8 | **Build on team skills** | Use technologies the team already knows (Python/FastAPI for the backend and TypeScript/React/Next.js/Tailwind for the front-end) to move fast and keep quality high. |

### 1.4 Non-goals (for now)

- Microservices, Kubernetes, or multi-region deployments.
- Building our own delivery logistics or consumer ordering app.
- Real-time, high-volume order processing. Pilot volumes are small.

---

## 2. Architectural Principles

> *In plain words:* these are the "house rules" every feature must follow, whichever product it belongs to.

| # | Principle | What it means in practice |
|---|---|---|
| P1 | **Organize by business capability, not by product** | Code is grouped into modules such as `brands`, `partners` and `orders`. Studio, Kitchen and HQ are *front doors* that use those shared modules. |
| P2 | **Modules own their data** | Only the `orders` module reads or writes order tables. Other modules call its public interface or listen to its events. |
| P3 | **Business logic is independent of frameworks and vendors** | Pricing rules, margin calculations and matching logic don't know about HTTP, FastAPI, Postgres, OpenAI or Deliverect. |
| P4 | **Ports & adapters at the edges** | Every external provider sits behind an interface we own (for example `LlmProvider` or `OrderChannel`). Switching provider means writing a new adapter, not changing business code. |
| P5 | **AI agents are first-class clients, not backdoors** | Agents act through the same use cases, permissions and validations as humans. Every AI action is logged. Consequential actions need human approval. |
| P6 | **Manual first, automate progressively** | Every workflow can run manually (an HQ operator does it) before it's automated. Automation replaces the actor, not the workflow. |
| P7 | **Events record what happened** | Important business facts are published as domain events, for example `BrandApproved` or `OrderReceived`. Analytics, automation and AI react to them. |
| P8 | **Money, time and identity are handled rigorously** | Amounts are stored as integers in minor units with a currency. Timestamps are UTC. IDs are stable. Every change is auditable. |
| P9 | **Secure and private by default** | Least privilege, tenant isolation (a creator only sees their own brands), secrets in a vault, PII minimized, OWASP Top 10 covered. |
| P10 | **Boring technology, clear language boundary** | Python (FastAPI) for the backend, AI and data. TypeScript (Next.js) for front-ends. The OpenAPI contract is the single source of truth between them. |
| P11 | **Spec-driven development** | Every feature starts with a spec and a solution design that inherits this document. Significant decisions are recorded as ADRs (Architecture Decision Records). |
| P12 | **Measure what validates the hypothesis** | Every module emits the data needed for the validation metrics. |

---

## 3. Architecture Patterns & Rationale

> *In plain words:* there are several well-known ways to organize software. We compared five options and chose a combination that fits a small, fast-moving, AI-heavy company with three products on one shared business.

### 3.1 Patterns considered

**MVC (Model–View–Controller)**
A web-framework pattern (Rails, Django, Laravel) that splits code into data models, views (screens) and controllers (request handlers).
*Analogy:* a small restaurant where the waiter takes the order, cooks it and serves it.
- ✅ Very fast to start. Lots of documentation.
- ❌ Business logic leaks into controllers and models. It gets tangled as the app grows. It says nothing about how to split a large domain or isolate vendors.
- **Verdict:** fine *inside* the presentation layer of a web app, not enough as the system architecture.

**Layered (N-tier) architecture**
Code is split into horizontal layers: Presentation → Application (use cases) → Domain (business rules) → Infrastructure (database, external APIs). Each layer only depends on the ones below it.
*Analogy:* front-of-house, the pass, the kitchen line and the storeroom each have a clear job.
- ✅ Easy to understand, clear separation of concerns, very familiar to AI coding agents.
- ❌ On its own it doesn't stop one giant layer covering every business area (the "big ball of mud" sliced horizontally). Business logic can still depend on infrastructure.
- **Verdict:** a good *internal* structure for each module.

**Hexagonal architecture (Ports & Adapters)**
Business logic sits in the center and talks to the outside world only through *ports* (interfaces we define). *Adapters* plug specific technologies into those ports, such as OpenAI, Anthropic, Deliverect or Stripe.
*Analogy:* a universal travel plug. The appliance (our business) stays the same and only the adapter changes per country (vendor).
- ✅ Vendors are interchangeable. Business rules are easy to test with fake adapters.
- ❌ More files and indirection. Applied everywhere, it slows a small team down.
- **Verdict:** use it *selectively* where a dependency is external, volatile or strategic.

**Serverless architecture**
Code runs as individual cloud functions (AWS Lambda, Vercel Functions, Cloud Run jobs) triggered by requests or events, with no servers to manage.
*Analogy:* hiring on-call staff by the minute instead of keeping a full team on shift.
- ✅ Near-zero ops, scales to zero (cheap at low volume), good for spiky or event-driven work such as webhooks or scheduled jobs.
- ❌ Logic gets scattered across many functions, local development and debugging are harder, cold starts and execution time limits are a problem for long AI agent runs, and vendor lock-in is high. A shared domain model fragments easily.
- **Verdict:** use it for the *deployment* of specific workloads (front-ends, webhooks, cron), not as the way to organize business logic.

**Microservices** *(added for completeness)*
Each business capability is a separately deployed service with its own database.
- ✅ Independent scaling and deployment for large teams.
- ❌ Heavy operational overhead (networking, distributed data, observability) and slow change across services. Premature for a pilot run by founders.
- **Verdict:** not now. A modular monolith keeps this option open.

**Modular monolith**
One deployable application split internally into strongly isolated modules by business capability. Each module has its own public interface and owns its data.
*Analogy:* one restaurant building with clearly separated kitchen stations (grill, pastry, cold). One kitchen to run, but each station has its own tools and staff and works through a defined hand-off.
- ✅ The simplicity of one app, the shared domain and data needed for unit economics, and clean boundaries that make a later split into services possible.
- ❌ Boundaries need discipline (enforced with tooling). Everything scales together, which is fine at Melio's volumes.

### 3.2 Comparison

Scale: ●●● strong · ●● adequate · ● weak

| Criterion | MVC | Layered | Hexagonal | Serverless | Microservices | **Modular monolith + layers + selective hexagonal** |
|---|---|---|---|---|---|---|
| Speed to first MVP | ●●● | ●●● | ●● | ●● | ● | ●●● |
| Shared domain across 3 products | ● | ●● | ●● | ● | ● | ●●● |
| Swappable vendors (LLM, marketplaces) | ● | ● | ●●● | ●● | ●●● | ●●● |
| Testability of business rules | ● | ●● | ●●● | ●● | ●● | ●●● |
| Ops cost / simplicity | ●●● | ●●● | ●●● | ●●● | ● | ●●● |
| Scalability path | ● | ● | ●● | ●●● | ●●● | ●● → ●●● (extract modules) |
| AI coding-agent friendliness | ●● | ●●● | ●● | ● | ● | ●●● |
| Long-running AI workflows | ●● | ●● | ●● | ● | ●● | ●●● (with worker) |

### 3.3 Assessment of the hypothesis

> *"A modular monolith with a layered architecture, selectively applying hexagonal principles where external dependencies need to be interchangeable."*

**Conclusion: confirmed, with four refinements.**

1. **Split modules by business capability, not by product.** A `studio` / `kitchen` / `hq` backend split would duplicate brands, partners and orders three times and break the shared data foundation. The products become thin *experience layers* (apps and APIs) on top of shared domain modules.
2. **Treat AI as a platform module with its own ports.** It covers the model gateway, prompt registry, tool catalog, evaluations, cost tracking and audit. Agents call application use cases as "tools". They never write to the database directly.
3. **Add an asynchronous backbone.** Use an in-process event bus with a transactional outbox, plus a background worker (same codebase, separate process) for AI runs, marketplace syncs, enrichment and scheduled jobs.
4. **Use serverless tactically, not structurally.** It's fine for the web front-ends, inbound webhooks and cron triggers. Core business logic stays in the monolith.

**Result: a hybrid.** A modular monolith (system level), layered modules (module level), ports & adapters at external boundaries (integration level), event-driven async processing (workflow level), and serverless deployment where it fits (infrastructure level).

---

## 4. Proposed Architecture

> *In plain words:* there is one central "Melio Core" holding the business logic and data for the whole network. Studio, Kitchen and HQ are different doors into the same building, each designed for a different person. External services (AI models, delivery marketplaces, payments) plug in through standard sockets so we can swap them. Slow or background tasks are handed to a separate "back-office worker" so nobody waits.

### 4.1 System context

```mermaid
flowchart LR
    subgraph Users
        C[Creators]
        R[Restaurant operators & staff]
        T[Melio internal team]
    end

    subgraph Experiences["Experience layer (Next.js apps)"]
        S[Melio Studio web]
        K[Melio Kitchen web<br/>post-MVP]
        H[Melio HQ web]
    end

    subgraph Core["Melio Core (Python modular monolith)"]
        API[FastAPI host]
        W[Background worker]
        DB[(PostgreSQL<br/>+ pgvector)]
    end

    subgraph External["External providers (via adapters)"]
        LLM[LLM providers]
        DLV[Deliverect / marketplaces / POS]
        PAY[Payments & payouts]
        MSG[Email / WhatsApp / notifications]
        ENR[Data enrichment & social APIs]
        OBJ[Object storage / media gen]
    end

    C --> S --> API
    R --> K --> API
    T --> H --> API
    API <--> DB
    W <--> DB
    API -. events/jobs .-> W
    W <--> LLM & DLV & PAY & MSG & ENR & OBJ
    API <--> LLM
    DLV -- webhooks --> API
```

### 4.2 Domain modules (bounded contexts)

These are the shared building blocks. Every product feature is built by composing them.

| Module | Responsibility | Main users (via product) | Key domain events |
|---|---|---|---|
| `identity` | Users, organizations (tenants), roles, permissions, API/agent identities | All | `UserInvited`, `RoleGranted` |
| `acquisition` | Prospects, pipelines, outreach, qualification, enrichment, CRM activities | HQ | `ProspectQualified`, `ProspectConverted` |
| `partners` | Onboarded creators (audience, channels, geography) and restaurants (locations, equipment, capacity, coverage, agreements) | HQ, Studio, Kitchen | `CreatorOnboarded`, `RestaurantOnboarded`, `CapacityUpdated` |
| `brands` | Brand concept, identity, positioning, menu, products, pricing, recipes, packaging, lifecycle status | Studio, HQ, Kitchen | `BrandDrafted`, `BrandApproved`, `MenuPublished` |
| `matching` | Brand ↔ restaurant compatibility, scoring, proposals, acceptance, deployment readiness checklist | HQ, Kitchen | `MatchProposed`, `MatchAccepted`, `BrandDeployed` |
| `channels` | Marketplace/integrator listings, menu sync, store status, ordering links | HQ, Studio | `ListingActivated`, `MenuSynced` |
| `orders` | Order ingestion and normalization from all channels, line items, refunds, discounts, attribution | All (read), HQ | `OrderReceived`, `OrderRefunded` |
| `finance` | Cost models (ingredients, packaging, labor), commissions, fees, creator earnings, restaurant margins, settlements, unit economics | All | `SettlementCalculated`, `PayoutIssued` |
| `marketing` | Promotional assets, campaigns, tracking links, attribution sources | Studio, HQ | `CampaignLaunched`, `AssetGenerated` |
| `analytics` | Read models, KPIs, dashboards, metric definitions (validation metrics) | All | — (consumes events) |
| `ai` *(platform)* | Model gateway, prompts, agents, tools registry, conversations, memory, evals, cost tracking, approvals | All | `AgentRunCompleted`, `ApprovalRequested` |
| `notifications` *(platform)* | Email, in-app, messaging templates and delivery | All | `NotificationSent` |
| `files` *(platform)* | Uploads, generated images, documents, signed URLs | All | `FileStored` |

> Mapping to the product briefs: HQ modules 1–6 correspond to `acquisition`, `partners` + `brands`, `partners` (restaurants), `matching` + `channels`, `orders`, and `finance` + `analytics`. Studio's Brand Builder uses `ai` + `brands`, Demand Activation uses `marketing` + `channels`, and the Dashboard uses `analytics`. Kitchen uses `partners`, `matching`, `brands` (recipes), `orders` and `finance`.

Modules start small. A module can be a few files until it needs more.

### 4.3 Inside a module: layers

```mermaid
flowchart TB
    subgraph Module["e.g. brands module"]
        direction TB
        I["Interface layer<br/>FastAPI routers, event subscribers, AI tool definitions"]
        A["Application layer<br/>Use cases (commands & queries), authorization, transactions"]
        D["Domain layer<br/>Entities, value objects, business rules, domain events"]
        P["Ports<br/>(Python Protocols owned by the module)"]
        INF["Infrastructure layer<br/>SQLAlchemy repositories, adapters to external providers"]
    end
    I --> A --> D
    A --> P
    INF -. implements .-> P
```

| Layer | Contains | May depend on | Must NOT depend on |
|---|---|---|---|
| **Interface** | FastAPI routers, Pydantic request/response schemas, event listeners, AI tool wrappers | Application | Domain internals, infrastructure |
| **Application** | Use cases such as `ApproveBrand` or `CalculateOrderMargin`, permission checks, orchestration, publishing events | Domain, ports, other modules' **public API** | Concrete adapters, frameworks |
| **Domain** | Pure business logic: entities (`Brand`, `Order`), value objects (`Money`, `Address`), invariants | Shared kernel only | FastAPI, SQLAlchemy, vendor SDKs |
| **Infrastructure** | SQLAlchemy models, repositories, vendor adapters | Ports, domain, libraries | Interface layer |

**Pragmatism rule:** simple CRUD-style modules, such as parts of `acquisition` or `files`, may use a thin domain layer. Rich business rules, such as `finance`, `matching` and `brands` lifecycle, must have an explicit domain layer.

### 4.4 Selective hexagonal: where ports & adapters apply

Use a port + adapter when a dependency is **external, volatile, strategic or expensive to test against**. In Python, ports are defined as `typing.Protocol` classes.

| Port (we own it) | Example adapters | Why interchangeable |
|---|---|---|
| `LlmProvider` / `EmbeddingProvider` | OpenAI, Anthropic, Google, open-weights via gateway | Fast-moving market. Cost and quality vary by task. |
| `ImageGenerator` | Various image models | Brand visuals and assets. Vendors change frequently. |
| `OrderChannel` / `MenuChannel` | Deliverect, direct marketplace APIs, CSV import (manual MVP) | Integrator strategy will evolve. The manual adapter makes "manual-first" possible. |
| `PaymentProvider` / `PayoutProvider` | Stripe (Connect), bank transfer, manual | Creator fees, payouts, settlements. |
| `MessagingProvider` | Email (Resend/Postmark), WhatsApp, SMS | Partner outreach and notifications. |
| `EnrichmentProvider` / `SocialAudienceProvider` | Social APIs, data enrichment vendors | Lead discovery and audience analysis. Vendors are volatile. |
| `FileStorage` | S3-compatible storage | Standard swap. |
| `DemandForecaster` / `MatchingOptimizer` *(future)* | Heuristics → statistical/ML models | Start with simple rules and upgrade to data science models without changing callers. |
| `Clock`, `IdGenerator` | System, deterministic (tests) | Testable time-based business rules. |

Example:

```python
class OrderChannel(Protocol):
    async def fetch_orders(self, since: datetime) -> list[ExternalOrder]: ...
```

`DeliverectOrderChannel` and `ManualCsvOrderChannel` both implement this `Protocol`. The `orders` and `finance` modules never know which one is active.

**Not hexagonal:** the primary database (we commit to PostgreSQL and access it through repositories, without trying to abstract the database engine away), web framework internals and logging. Abstracting these costs more than it saves.

**Manual adapters are a feature.** For example, `ManualCsvOrderChannel` lets HQ import marketplace exports during the MVP. Later, `DeliverectOrderChannel` replaces it with no change to `orders` or `finance`.

### 4.5 Module communication rules

1. **Synchronous:** module A calls module B only through B's **public API**, the names exported from `modules/b/__init__.py` (use cases, queries, DTOs). No importing B's internals or tables.
2. **Asynchronous:** modules publish **domain events**. Others subscribe, for example `orders` → `OrderReceived` → `finance` computes the margin and `analytics` updates the KPIs.
3. **Transactional outbox:** events are written to an `outbox` table in the same DB transaction as the state change, then dispatched by the worker. No lost events.
4. **Data ownership:** each module uses its own Postgres schema (`brands.*`, `orders.*` and so on). Cross-module reads for reporting go through `analytics` read models.
5. **Boundaries are enforced by tooling:** **import-linter** contracts run in CI, not only by convention.

### 4.6 Frontend ↔ backend contract

> *In plain words:* the backend publishes an exact "menu" of what it offers (the API contract). The front-ends generate their code from that menu automatically, so both sides always agree.

```mermaid
flowchart LR
    FA[FastAPI + Pydantic] -- auto-generates --> OA[openapi.json]
    OA -- generates typed client --> TS[Studio / HQ / Kitchen<br/>Next.js]
```

- Pydantic schemas are the single source of truth for API shapes.
- CI regenerates the TypeScript client (`packages/api-client`) and fails if it is out of date.
- Breaking API changes require versioning (`/v1`, `/v2`) for anything exposed outside Melio's own apps.

### 4.7 AI-native architecture

> *In plain words:* the AI is like a very capable new team member. It has a login, a role, and a list of tasks it's allowed to do. It uses the same tools as the team, everything it does is recorded, and important decisions need a human sign-off.

```mermaid
flowchart LR
    U[User or trigger] --> AG[Agent runtime<br/>ai module]
    AG --> GW[Model gateway<br/>LlmProvider port]
    GW --> M1[Provider A]
    GW --> M2[Provider B]
    AG --> TR[Tool registry]
    TR --> UC1[brands.draft_brand_concept]
    TR --> UC2[acquisition.qualify_prospect]
    TR --> UC3[matching.score_compatibility]
    AG --> AP{Needs approval?}
    AP -- yes --> HQ[Human approval queue]
    AP -- no --> EX[Execute use case]
    AG --> LOG[(Runs, prompts, costs,<br/>tool calls, evals)]
    AG <--> VEC[(pgvector<br/>knowledge & memory)]
```

Core elements:

- **Model gateway:** one internal interface for all LLM calls. Model routing per task (cheap model for classification, strong model for brand creation), retries, fallbacks, token and cost accounting per tenant, feature and run.
- **Agents as clients of use cases:** each AI capability is exposed as a *tool* that wraps an application use case. Agents run with a scoped **agent identity** and inherit permission checks.
- **Human-in-the-loop:** use cases are labelled `auto`, `suggest` or `requires_approval`. Examples: sending outreach, publishing a menu, or changing prices require approval during the MVP.
- **Structured outputs:** LLM responses are parsed and validated with **Pydantic** models before they touch the domain.
- **Prompt & agent registry:** prompts are versioned in code, with version IDs stored on every run for traceability.
- **Knowledge & memory:** pgvector in the same Postgres for embeddings (brand guidelines, recipes, conversation memory, prospect notes). A separate vector database is only added if needed.
- **Evals & observability:** every run is traced (inputs, outputs, tool calls, latency, cost). There are offline eval sets for critical flows such as Brand Builder quality and lead qualification accuracy.
- **Long-running runs go to the worker:** conversational turns stream from the API (Server-Sent Events), while multi-step jobs (enrich 200 leads, generate a brand kit) run as durable background jobs.
- **Safety:** prompt-injection defenses (untrusted content is never given tool authority), PII minimization in prompts, and allow-listed tools per agent.

### 4.8 Runtime & deployment view

| Component | What it is | Deployment |
|---|---|---|
| `studio-web`, `hq-web` (`kitchen-web` later) | Next.js front-ends per product | Serverless/edge hosting (Vercel) |
| `api` | FastAPI modular monolith (all modules), served by Uvicorn | Container (one service, horizontally scalable) |
| `worker` | Same Python codebase, different entrypoint: outbox dispatch, jobs, AI runs, syncs, schedules | Container (one or more replicas) |
| PostgreSQL | System of record, schemas per module, pgvector, job queue tables | Managed Postgres |
| Redis *(only if Celery is chosen)* | Job broker | Managed Redis |
| Object storage | Assets, generated images, documents | Managed S3-compatible |
| Webhook / cron triggers | Thin entry points that enqueue jobs | FastAPI routes or scheduler in the worker |

Environments: `local` (Docker Compose) → `preview` (per pull request) → `staging` → `production`.

### 4.9 Cross-cutting concerns

- **Multi-tenancy:** every partner-owned record carries an `organization_id`. Authorization lives in the application layer, with Postgres row-level security as defense in depth. Internal HQ roles can see across tenants, with every access audited.
- **Authentication:** a managed identity provider issues tokens. FastAPI verifies them (JWKS) through a dependency and resolves user, organization and roles.
- **Audit log:** append-only log of who/what (user or agent) changed what, when and why.
- **Money:** `amount_minor` (integer) + `currency` (ISO 4217). Never floats. In Python, use a `Money` value object in the shared kernel.
- **Observability:** structured logs (structlog), traces (OpenTelemetry), error tracking (Sentry), product analytics events.
- **Security:** OWASP Top 10 coverage, Pydantic validation at every boundary, parameterized queries (SQLAlchemy), secrets manager, least-privilege service accounts, signed and verified webhooks, rate limiting, CORS restricted to Melio front-ends, dependency scanning.
- **Privacy & compliance:** a PII inventory per module, a data-retention policy, consent for creator audience data, GDPR readiness (to be confirmed by market).
- **Feature flags:** to roll out progressively and switch between manual and automated adapters.

### 4.10 How product solution designs inherit this architecture

Each spec (for example `specs/001-backend-ai-brand-builder/`) must include a **Solution Design** that:

1. References this document and lists any **deviations**, each justified by an ADR.
2. States which **modules** it touches, creates or extends.
3. Defines new **use cases**, **domain entities and events**, and **API contracts** (Pydantic schemas).
4. Defines new **ports and adapters** if external providers are involved.
5. Defines **AI capabilities**: agent, tools, approval level, eval plan.
6. Defines the **data model changes** (Alembic migrations) and **analytics/metrics** emitted, linked to the product's validation metric.
7. Covers **security, privacy and rollout** (flags, manual fallback).

Solution Design template (minimum):

```
# <Spec ID> — Solution Design
1. Summary & link to spec
2. Inherited architecture & deviations (ADRs)
3. Modules impacted (new / extended)
4. Use cases & API contracts
5. Domain model & events
6. Integrations (ports/adapters)
7. AI design (agents, tools, approvals, evals)
8. Data & migrations
9. Metrics & analytics
10. Security, privacy, tenancy
11. Rollout plan & manual fallback
12. Risks & open questions
```

---

## 5. Technology Stack

> *In plain words:* the backend (the "engine" that stores data, applies business rules, talks to AI models and external services) is built in **Python with FastAPI**, which the team already knows and which has the best ecosystem for AI and data. The screens people use (Studio, HQ, Kitchen) are built in **TypeScript with Next.js**, the standard for modern web apps. The backend publishes an automatic contract so both sides always stay in sync. Everything runs on managed cloud services, so nobody has to maintain servers by hand.

### 5.1 Backend (Python)

| Area | Recommendation | Rationale | Alternatives |
|---|---|---|---|
| Language | **Python 3.12+** with type hints | Team skills, best AI/data ecosystem | TypeScript (Node.js) |
| API framework | **FastAPI** (served by Uvicorn) | Async, automatic OpenAPI docs, dependency injection, widely documented | Django REST Framework, Litestar |
| Validation & DTOs | **Pydantic v2** (+ `pydantic-settings` for config) | Validation at every boundary, structured LLM outputs | — |
| ORM / migrations | **SQLAlchemy 2.0** (async) + **Alembic** | Mature, supports per-module Postgres schemas | SQLModel (simpler, built on SQLAlchemy) |
| Database | **PostgreSQL** (managed: Neon, Supabase or Cloud SQL) + **pgvector** | Relational integrity for money and orders, JSONB for flexible data, vectors for AI in one system | Separate vector DB later if needed |
| HTTP client for integrations | **httpx** (async) + **tenacity** (retries) | Calls to Deliverect and other REST APIs with timeouts and retries | requests |
| Background jobs | **Procrastinate** (Postgres-based, no extra infra) or **Celery + Redis** (most documented) | Worker for AI runs, syncs, outbox, schedules | Dramatiq, arq, Temporal (later) |
| AI SDKs | Official **OpenAI / Anthropic** SDKs, or **LiteLLM** / **PydanticAI**, behind the `LlmProvider` port | Multi-provider, streaming, tool calling, structured outputs | LangChain (heavier) |
| AI observability & evals | **Langfuse** (open-source, self-host option) | Traces, prompt versions, cost, evals | LangSmith, Braintrust |
| Data & ML *(future)* | **pandas / Polars**, **scikit-learn**, **statsmodels**, **OR-Tools** behind ports | Forecasting, matching optimization, pricing | — |
| Package / env manager | **uv** | Fast, reproducible dependencies and workspaces | Poetry |
| Lint / format / types | **Ruff** + **mypy** (or pyright) | Consistency, catches errors early | — |
| Module boundaries | **import-linter** | Enforces layers and "public API only" between modules | — |
| Testing | **pytest** + **pytest-asyncio** + **testcontainers** (real Postgres) | Fast unit tests, realistic integration tests | — |

### 5.2 Front-end (TypeScript)

| Area | Recommendation | Rationale | Alternatives |
|---|---|---|---|
| Framework | **Next.js** + **React** + **TypeScript** | Team skills, mature, great for dashboards and conversational (streaming) UIs | Remix, Vite + React |
| Styling & design system | **Tailwind** + shared `packages/ui` (Electric Magenta design system) | Consistent brand across Studio, HQ, Kitchen | — |
| API client | Generated from FastAPI's OpenAPI (**hey-api** / **Orval** / **openapi-typescript**) | Type-safe, no duplicated models | Hand-written fetch (not recommended) |
| Monorepo tooling | **pnpm workspaces + Turborepo** | Shared UI and config across apps | Nx |
| E2E testing | **Playwright** | Critical user flows across front-end and API | Cypress |

### 5.3 Platform & services

| Area | Recommendation | Rationale | Alternatives |
|---|---|---|---|
| Auth | **Managed auth** (Clerk, Supabase Auth or WorkOS) with organizations and roles | Avoid building security-critical auth. Supports multi-tenant orgs. | Self-managed (not recommended) |
| Storage | **S3-compatible** (AWS S3, Cloudflare R2, Supabase Storage) | Standard, cheap | — |
| Email / messaging | **Resend** or **Postmark** behind `MessagingProvider` | Simple developer experience | SendGrid |
| Payments / payouts | **Stripe** (Billing for creator fees, Connect for payouts) behind ports | Industry standard | Adyen, manual transfers in MVP |
| Integrations | **Deliverect** behind `OrderChannel` / `MenuChannel`, with a manual CSV adapter first | Matches the Kitchen MVP approach | Direct marketplace APIs, other integrators |
| Hosting | Front-ends on **Vercel**. API + worker as Docker containers on **Railway / Render / Fly.io** or **Google Cloud Run** | Low ops, preview environments | AWS ECS (more ops) |
| Observability | **OpenTelemetry** + **Sentry** + **structlog** | Errors, traces, performance | Datadog (cost) |
| Analytics | Postgres read models + **Metabase** at first. Add a warehouse (BigQuery/Snowflake + dbt) when cross-source analysis demands it. | Start simple, grow into the "intelligence infrastructure" | PostHog for product analytics |
| CI/CD | **GitHub Actions** | Lint, typecheck, boundaries check, tests, migrations, API client regeneration, deploy | — |
| Local development | **Docker Compose** (Postgres, Redis if needed) + dev containers | Same environment for everyone, including AI agents | — |

> Final vendor choices (auth, hosting, job runner) should be confirmed through ADRs in the first solution design.

---

## 6. Repository Structure and Conventions

### 6.1 Structure

```
melio-monorepo/
├── AGENTS.md                          # Rules for AI coding agents (points to this doc)
├── README.md
├── docker-compose.yml                 # Local Postgres (+ Redis if Celery)
├── backend/                           # Python (uv project)
│   ├── pyproject.toml
│   ├── src/melio/
│   │   ├── main.py                    # FastAPI app: composes module routers, middleware, auth
│   │   ├── worker.py                  # Background worker entrypoint
│   │   ├── kernel/                    # Money, IDs, Result/errors, DomainEvent, Clock
│   │   ├── infra/                     # DB session, outbox, event bus, settings, logging, auth
│   │   ├── integrations/              # Shared vendor adapters: llm, deliverect, stripe, email, storage
│   │   └── modules/
│   │       ├── identity/
│   │       ├── acquisition/
│   │       ├── partners/
│   │       ├── brands/
│   │       │   ├── __init__.py        # PUBLIC API: the only allowed import for other modules
│   │       │   ├── api/               # FastAPI routers, request/response schemas
│   │       │   ├── application/       # Use cases (commands/queries), DTOs
│   │       │   ├── domain/            # Entities, value objects, rules, events
│   │       │   ├── ports.py           # Protocols this module needs
│   │       │   ├── infrastructure/    # SQLAlchemy models, repositories, adapters
│   │       │   └── ai_tools.py        # Use cases exposed as AI agent tools
│   │       ├── matching/
│   │       ├── channels/
│   │       ├── orders/
│   │       ├── finance/
│   │       ├── marketing/
│   │       ├── analytics/
│   │       ├── ai/                    # Platform: gateway, agents, tool registry, prompts, evals
│   │       ├── notifications/
│   │       └── files/
│   ├── migrations/                    # Alembic
│   └── tests/
│       ├── unit/
│       └── integration/
├── apps/                              # TypeScript front-ends (pnpm + Turborepo)
│   ├── hq-web/
│   ├── studio-web/
│   └── kitchen-web/                   # Post-MVP
├── packages/                          # Shared TypeScript
│   ├── api-client/                    # Generated from backend OpenAPI (do not edit by hand)
│   ├── ui/                            # Electric Magenta design system components
│   └── config/                        # eslint, tsconfig, tailwind presets
├── docs/
│   ├── system architecture/
│   │   ├── melio-architecture-proposal.md   # This document
│   │   └── adr/                              # 0001-modular-monolith.md, 0002-python-backend.md, ...
│   ├── brand/
│   ├── design/
│   └── products/
├── specs/
│   └── <nnn>-<slug>/                  # e.g. 001-backend-ai-brand-builder/
│       ├── spec.md                    # Functional spec
│       ├── solution-design.md         # Inherits this architecture
│       ├── plan.md                    # Implementation phases and their order
│       └── tasks.md                   # Detailed tasks for each phase
└── memory-bank/                       # Context for AI agents (active context, progress, tech context)
```

### 6.2 Conventions

**Dependencies & boundaries**
- `apps/*` talk to the backend **only through the generated `packages/api-client`**.
- Inside the backend, the allowed direction is `modules/*` → `kernel` / `infra` / `integrations`. Never the reverse.
- A module imports another module **only through its `__init__.py`**. import-linter fails CI otherwise.
- `domain/` has no imports from FastAPI, SQLAlchemy, Pydantic settings or vendor SDKs.
- Vendor SDKs are imported **only** inside adapters (`infrastructure/` or `integrations/`).

**Naming**
- Python: `snake_case` for files, functions and variables. `PascalCase` for classes.
- TypeScript: `kebab-case` for files. `camelCase` for variables. `PascalCase` for components.
- Use cases are verbs plus nouns: `draft_brand_concept`, `qualify_prospect`, `calculate_order_contribution` (functions) or `DraftBrandConcept` (classes). Choose one style per repo via ADR.
- Events are past tense: `BrandApproved`, `OrderReceived`.
- Ports are capability nouns: `LlmProvider`, `OrderChannel`.
- Adapters are vendor plus port: `DeliverectOrderChannel`, `AnthropicLlmProvider`.
- Database: `snake_case`, one Postgres schema per module, plural table names.

**Data**
- IDs: UUIDv7 (time-ordered), optionally prefixed in APIs (`brd_…`, `ord_…`).
- Money: `Money(amount_minor: int, currency: str)`. JSON shape is `{ "amount_minor": 1250, "currency": "EUR" }`.
- Time: UTC `timestamptz` and timezone-aware `datetime`. Local time only in presentation.
- Every table has `created_at` and `updated_at`. Tenant-owned tables have `organization_id`.
- Soft delete only where business-justified. Otherwise use status fields.

**API**
- Validate every input and output with Pydantic models.
- Errors use a consistent envelope (`code`, `message`, `details`). Domain errors are mapped to HTTP errors, never leaked as stack traces.
- JSON fields use `snake_case`. The generated TS client keeps the same shape.
- Versioning: `/v1/...` for external or partner-facing APIs.

**AI**
- Prompts live in code (`modules/ai/prompts/` or the owning module), are versioned, and come with eval fixtures.
- Every agent tool maps to one application use case and declares its approval level.
- Never pass secrets or unnecessary PII into prompts.

**Quality**
- Backend: Ruff (lint + format), mypy (strict on `domain/` and `application/`), import-linter, pytest.
- Front-end: ESLint, Prettier, strict TypeScript.
- Tests: domain unit tests (required for `finance`, `matching`, `brands`), use-case integration tests against real Postgres, minimal E2E per critical flow.
- Every PR: lint, typecheck, boundaries check, tests, Alembic migration check, API client regeneration check, preview deploy.

**Documentation & decisions**
- Significant decisions → ADR in `docs/system architecture/adr/` (context, decision, consequences).
- Every feature → `specs/<id>/spec.md` + `solution-design.md` before implementation.
- `AGENTS.md` and `memory-bank/` are kept current so AI coding agents follow these conventions.

---

## 7. Open Questions and Future Considerations

### 7.1 Open questions (to be resolved via ADRs)

| # | Question | Impact |
|---|---|---|
| Q1 | Which **geography / jurisdiction** is the pilot in (EU/GDPR, data residency)? | Hosting region, privacy design, consent flows |
| Q2 | **Auth provider** choice and whether creators and restaurants share one identity system | Identity module, onboarding UX |
| Q3 | **Deliverect API access** and terms during the MVP, or manual CSV only? | `channels`/`orders` adapters, timeline |
| Q4 | How are **consumer ordering links** implemented (marketplace deep links vs. a Melio-hosted ordering page)? | Possible future consumer-facing surface, attribution |
| Q5 | **Settlement model**: who collects money, how creator earnings and restaurant shares are paid, invoicing obligations | `finance` design, payment provider, compliance |
| Q6 | **Approval policies** for AI actions (outreach, pricing, menu publication) | AI governance configuration |
| Q7 | **LLM provider strategy and budget** (single primary + fallback?) | Gateway routing, cost controls |
| Q8 | **Hosting choice** (Vercel + Railway/Render vs. Google Cloud) | Ops, cost, region |
| Q9 | **Social audience data**: which platforms, what API access and consent is possible | `partners`/`acquisition` adapters, legal |
| Q10 | **Job runner**: Procrastinate (Postgres-only) vs. Celery + Redis | Infra footprint, team familiarity |
| Q11 | **Front-end skills**: who builds the Next.js apps, and is a lighter option needed for internal HQ screens early on (e.g. an admin panel generated from the API)? | Speed of the HQ MVP |
| Q12 | **Team composition**: founders + AI agents only, or contracted engineers? | How strict to make tooling, onboarding docs |

### 7.2 Future considerations

- **Extracting services:** if a module has very different scaling or ownership needs (for example high-volume `orders` ingestion or `ai` workloads), it can be extracted along its existing boundary. Its public API becomes a network API and its events move to a broker (for example Pub/Sub or SQS).
- **Data & intelligence platform:** when cross-source analysis outgrows Postgres, add a warehouse + dbt fed by domain events and CDC. Python makes the step to forecasting, pricing optimization and matching models direct: they plug in behind existing ports (`DemandForecaster`, `MatchingOptimizer`).
- **Durable workflow engine:** move to Temporal (Python SDK) when multi-step, long-running agent workflows become central.
- **Kitchen operational app:** real-time order views, recipe guidance, availability toggles. These may need WebSockets or push, and offline-tolerant tablets.
- **Consumer-facing surface:** direct ordering or brand microsites would add a new experience app plus checkout, reusing `brands`, `orders` and `finance`.
- **Vertical integration:** proprietary kitchens and centralized procurement would add `procurement`/`inventory` modules on the same foundation.
- **Multi-city / multi-country:** currency, tax, localization and regional data residency.
- **AI autonomy maturity:** progressively move use cases from `requires_approval` → `suggest` → `auto` based on eval results and business impact.

---

## Appendix A — Initial Architecture Decision Records

**ADR-0001: Modular monolith with layered modules and selective hexagonal boundaries**
- **Context:** three products share one domain. The team is small, the business is AI-heavy and depends on volatile external providers.
- **Decision:** a modular monolith organized by business capability. Each module uses a layered internal structure. Ports & adapters are applied at external, volatile boundaries (AI providers, marketplaces/integrators, payments, messaging, enrichment, storage). There is an event-driven async backbone (outbox + worker), and serverless deployment is used tactically for front-ends and triggers.
- **Consequences:** fast MVPs, one shared data foundation, swappable vendors, safe AI agents and low ops. Requires boundary discipline enforced by tooling. A later split into services is possible without a rewrite.

**ADR-0002: Python (FastAPI) backend, TypeScript (Next.js) front-ends**
- **Context:** the team is trained in FastAPI, and the roadmap is AI- and data-heavy (agents, forecasting, matching, pricing).
- **Decision:** the backend (API + worker) is written in Python with FastAPI, Pydantic and SQLAlchemy. Front-ends are written in TypeScript with Next.js. The FastAPI-generated OpenAPI contract is the single source of truth, and the TypeScript client is generated from it.
- **Consequences:** the team works in a familiar stack and has a direct path to data science and ML. Two toolchains (uv/Ruff/pytest and pnpm/ESLint) must be maintained, and contract drift is prevented by regenerating the API client in CI.