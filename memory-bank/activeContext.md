# Active Context

Last updated: 2026-12-25

## Current focus
Building the first MVP feature: the backend of the Studio AI Brand Builder (`specs/001-backend-ai-brand-builder/`). Phase 0 (AI provider trial) is complete and merged. Phase 1 (foundations and creator profiles, tasks 1.1 to 1.28) is complete and merged: project base, shared `kernel`, database, migrations, API, login stand-in, events, module boundaries, GitHub checks and the `partners` module. The founder tried it on `/docs`. It was merged into `main` through pull request #4 on 2026-12-24. Phase 2 (conversation and restaurant concept, tasks 2.1 to 2.26) is complete and merged through pull request #5 on 2026-12-25, which reaches Milestone A (the restaurant concept in the `brands` module, the connection to Claude with its free test version and cost calculation, and the pieces of the agent: conversation tables, instructions v1, allowed actions and what the AI is told; and the working conversation: requests, agent turn, live replies, turns that finish without the creator, language and retry after a failure; and the basic HQ brand list and view with AI cost, the quality checks and the tests of scenarios 2 and 3). A small paid test of the real Claude connection passed on 2026-12-24 (three calls, $0.0125). The five quality samples passed with the real Claude on 2026-12-25 ($0.0669). The founder tried scenarios 2 and 3 with the real Claude on the same day and both work; fine-tuning the tone is left for phase 3 (3.13 and 3.16). Phase 3 (complete brand) comes next, on branch `001-phase-3-complete-brand`, starting with task 3.1.

## Current state
- The feature spec is at `specs/001-backend-ai-brand-builder/spec.md`; it is approved.
- The solution design is at `specs/001-backend-ai-brand-builder/solution-design.md`. It is approved and lists its deviations from the architecture (section 2.2) and the questions already resolved (section 13.2).
- The implementation plan is at `specs/001-backend-ai-brand-builder/plan.md`. It is approved, with eight phases (0 to 7).
- The task list is at `specs/001-backend-ai-brand-builder/tasks.md`. It is approved, with 140 numbered tasks (0.1 to 7.14; 3.18 was added on 2026-12-25), each with its dependencies and a check, and a log for blocked tasks. Its 12 implementation choices (C1 to C12) were reviewed one by one and approved on 2026-12-23. Notable refinements: a dedicated retry endpoint (C7), the agent may set a logo only on the creator's explicit request (C8), the brand name is required to accept a concept (C9), HQ file downloads are recorded (C11), and async database conventions (C12).
- Phase 0 result: ADR 0005 at `docs/system architecture/adr/0005-initial-ai-providers.md`. Claude Opus 5.5 and Nano Banana 3 are kept; logos are PNG for now. The Google cost of the trial is still pending in the ADR.
- The architecture proposal is at `docs/system architecture/melio-architecture-proposal.md`.
- The architecture proposal is version 0.2 and describes a modular monolith organized by business capability.
- The backend stack is Python/FastAPI; the product frontends are TypeScript, React, Next.js and Tailwind.

## Key decisions for spec 001
- Audience: invited creators. Barcelona is the primary market and Madrid the secondary; any other city is accepted and its specific name is always recorded; the market (`barcelona`, `madrid` or `other`) is only an extra label.
- The restaurant concept (cuisine and food format) is captured first and saved even if the creator never finishes, because HQ uses it to decide which restaurants to contact.
- Creators give their desired earnings per dish sold. The agent records the equipment each concept needs without asking them.
- Creators own the brand, logo and recipes. Ownership, Melio's permission to use them, data retention and the privacy notice still need legal review.
- Accepting the privacy notice requires the version the creator saw. An outdated version is refused.
- Only the creator can accept a concept or confirm a brand; the agent cannot.
- Success metric: percentage of started conversations that end in a confirmed brand within 14 days.
- HQ analyzes results by hand for now. Automatic analysis may become a separate internal spec later.

## Next steps
- Start phase 3 from task 3.1 on branch `001-phase-3-complete-brand`, one task at a time, ticking each in `tasks.md` as it is finished. It includes 3.18, a small fix left from the phase 2 review: a retry offered after a complete reply.
- Add the Google trial cost to ADR 0005 once Google shows it.
- Create separate specs for the frontend and landing page (with waiting list) and for authentication; all are required before inviting creators.
- Review the architecture proposal for consistency and resolve remaining open questions through feature-specific solution designs or ADRs.
- For each Studio, Kitchen or HQ feature, create a feature spec and a solution design that inherits the foundational architecture.
- Distinguish architecture recommendations from confirmed implementation choices; validate provider and hosting selections before implementation.
