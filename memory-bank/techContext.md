# Technical Context

Last updated: 2026-12-21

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
- Record significant architectural decisions as ADRs.
