# Active Context

Last updated: 2026-12-26

## Current focus
Building the first MVP feature: the backend of the Studio AI Brand Builder (`specs/001-backend-ai-brand-builder/`). Phase 0 (AI provider trial) is complete and merged. Phase 1 (foundations and creator profiles, tasks 1.1 to 1.28) is complete and merged: project base, shared `kernel`, database, migrations, API, login stand-in, events, module boundaries, GitHub checks and the `partners` module. The founder tried it on `/docs`. It was merged into `main` through pull request #4 on 2026-12-24. Phase 2 (conversation and restaurant concept, tasks 2.1 to 2.26) is complete and merged through pull request #5 on 2026-12-25, which reaches Milestone A (the restaurant concept in the `brands` module, the connection to Claude with its free test version and cost calculation, and the pieces of the agent: conversation tables, instructions v1, allowed actions and what the AI is told; and the working conversation: requests, agent turn, live replies, turns that finish without the creator, language and retry after a failure; and the basic HQ brand list and view with AI cost, the quality checks and the tests of scenarios 2 and 3). A small paid test of the real Claude connection passed on 2026-12-24 (three calls, $0.0125). The five quality samples passed with the real Claude on 2026-12-25 ($0.0669). The founder tried scenarios 2 and 3 with the real Claude on the same day and both work; fine-tuning the tone is left for phase 3 (3.13 and 3.16). Phase 3 (complete brand) is in progress on branch `001-phase-3-complete-brand`: tasks 3.1 to 3.15 (rules for the brand details, dishes, desired earnings and average price, the list of what is still missing, saving it all in the database, brand versions, and the agent actions `save_brand_draft` and `set_desired_earnings` with the list of what is missing, the creator and HQ requests to see a brand and its versions, and the agent instructions v2, which cover the whole written brand, quality samples for complete menus and the rules, and tests of scenario 6 and the stored amounts of scenario 7), 3.18 and 3.19 (improvements to instructions v2 after the first brand) are done. The founder is reviewing brands made with the real Claude (3.16): one of three is done. Instructions v2 were tried with the real Claude on 2026-12-26 and improved after the first run (details in tasks 3.13 and 3.14); the founder's review is 3.16. There is no pull request for this branch yet.

## Current state
- The feature spec is at `specs/001-backend-ai-brand-builder/spec.md`; it is approved.
- The solution design is at `specs/001-backend-ai-brand-builder/solution-design.md`. It is approved and lists its deviations from the architecture (section 2.2) and the questions already resolved (section 13.2).
- The implementation plan is at `specs/001-backend-ai-brand-builder/plan.md`. It is approved, with eight phases (0 to 7).
- The task list is at `specs/001-backend-ai-brand-builder/tasks.md`. It is approved, with 143 numbered tasks (0.1 to 7.15; 3.18 and 7.15 were added on 2026-12-25, and 3.19 and 3.20 on 2026-12-26), each with its dependencies and a check, and a log for blocked tasks. Its 12 implementation choices (C1 to C12) were reviewed one by one and approved on 2026-12-23. Notable refinements: a dedicated retry endpoint (C7), the agent may set a logo only on the creator's explicit request (C8), the brand name is required to accept a concept (C9), HQ file downloads are recorded (C11), and async database conventions (C12).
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

- Menu and earnings (founder, 2026-12-25): a dish with its own desired earnings keeps them when the menu amount changes, and the agent asks if that is not clear; €0 is a valid answer; earnings above the dish price are accepted, and the agent clearly points it out; prices and earnings are at most €200; dish names do not repeat within a menu; a brand has up to 6 colors; "not sure" about a single dish means that the amount for the menu applies to it. What the agent must do is listed in task 3.13.
- Brand versions (founder, 2026-12-25): a new version is only created when something visible changes. New words from the creator are saved in the brand without one.
- Audience questions (founder, 2026-12-25): the agent never asks them in the chat. It only mentions, when the brand is nearly ready, that they must be answered before confirming (task 3.13).
- How the agent behaves (founder, 2026-12-26): the seven situations agreed for instructions v2 are listed in task 3.13.

## When the founder is back
1. The founder tries two more brands, with other concepts: `cd backend && uv run python -m evals.chat` (about $0.25 to $0.40 each, and `/exit` saves the transcript in `backend/data/evals/`). This is 3.16, and the first real try of the four changes of 3.19.
2. Read both conversations and check those four changes: the message before the long wait, no exaggeration about the creator, a menu that matches the idea, and remembering the follower count.
3. Ask the founder for the three decisions listed in 3.16: similar businesses, unexpected ingredients and the cost of pauses.
4. Then do 3.20 (visual identity and packaging in the conversation), and close phase 3 (3.17).

## Next steps
- Packaging (founder, 2026-12-26): suggested in the conversation from 3.20 and shown in one image from phase 5. Spec FR-16b and FR-23 are updated.
- Finer details of tone can wait for the final round of agent instructions, v5 (task 7.15).
- Continue phase 3 from task 3.16 on branch `001-phase-3-complete-brand`, one task at a time, ticking each in `tasks.md` as it is finished.
- Add the Google trial cost to ADR 0005 once Google shows it.
- Create separate specs for the frontend and landing page (with waiting list) and for authentication; all are required before inviting creators.
- Review the architecture proposal for consistency and resolve remaining open questions through feature-specific solution designs or ADRs.
- For each Studio, Kitchen or HQ feature, create a feature spec and a solution design that inherits the foundational architecture.
- Distinguish architecture recommendations from confirmed implementation choices; validate provider and hosting selections before implementation.
