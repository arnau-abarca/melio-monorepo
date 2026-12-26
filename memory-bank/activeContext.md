# Active Context

Last updated: 2026-12-26

## Current focus
Building the first MVP feature: the backend of the Studio AI Brand Builder (`specs/001-backend-ai-brand-builder/`). Phase 0 (AI provider trial) is complete and merged. Phase 1 (foundations and creator profiles, tasks 1.1 to 1.28) is complete and merged: project base, shared `kernel`, database, migrations, API, login stand-in, events, module boundaries, GitHub checks and the `partners` module. The founder tried it on `/docs`. It was merged into `main` through pull request #4 on 2026-12-24. Phase 2 (conversation and restaurant concept, tasks 2.1 to 2.26) is complete and merged through pull request #5 on 2026-12-25, which reaches Milestone A (the restaurant concept in the `brands` module, the connection to Claude with its free test version and cost calculation, and the pieces of the agent: conversation tables, instructions v1, allowed actions and what the AI is told; and the working conversation: requests, agent turn, live replies, turns that finish without the creator, language and retry after a failure; and the basic HQ brand list and view with AI cost, the quality checks and the tests of scenarios 2 and 3). A small paid test of the real Claude connection passed on 2026-12-24 (three calls, $0.0125). The five quality samples passed with the real Claude on 2026-12-25 ($0.0669). The founder tried scenarios 2 and 3 with the real Claude on the same day and both work; fine-tuning the tone is left for phase 3 (3.13 and 3.16). Phase 3 (complete brand) is in progress on branch `001-phase-3-complete-brand`: tasks 3.1 to 3.15 (rules for the brand details, dishes, desired earnings and average price, the list of what is still missing, saving it all in the database, brand versions, and the agent actions `save_brand_draft` and `set_desired_earnings` with the list of what is missing, the creator and HQ requests to see a brand and its versions, and the agent instructions v2, which cover the whole written brand, quality samples for complete menus and the rules, and tests of scenario 6 and the stored amounts of scenario 7), 3.18, 3.19 (improvements to instructions v2 after the first brand), 3.20 (visual identity and packaging in the conversation), 3.21 (instructions v3, with the conversation in two flexible stages) and 3.22 (instructions v4, short, to build the brand together with the creator) are done. The founder is reviewing brands made with the real Claude (3.16): two of three are done. Instructions v4 are the current version and have not been tried with the real Claude. Instructions v2 were tried with the real Claude on 2026-12-26 and improved after the first run (details in tasks 3.13 and 3.14); the founder's review is 3.16. There is no pull request for this branch yet.

## Current state
- The feature spec is at `specs/001-backend-ai-brand-builder/spec.md`; it is approved.
- The solution design is at `specs/001-backend-ai-brand-builder/solution-design.md`. It is approved and lists its deviations from the architecture (section 2.2) and the questions already resolved (section 13.2).
- The implementation plan is at `specs/001-backend-ai-brand-builder/plan.md`. It is approved, with eight phases (0 to 7).
- The task list is at `specs/001-backend-ai-brand-builder/tasks.md`. It is approved, with 145 numbered tasks (0.1 to 7.15; 3.18 and 7.15 were added on 2026-12-25, and 3.19 to 3.22 on 2026-12-26), each with its dependencies and a check, and a log for blocked tasks. Its 12 implementation choices (C1 to C12) were reviewed one by one and approved on 2026-12-23. Notable refinements: a dedicated retry endpoint (C7), the agent may set a logo only on the creator's explicit request (C8), the brand name is required to accept a concept (C9), HQ file downloads are recorded (C11), and async database conventions (C12).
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
- Names and ingredients (founder, 2026-12-26): the agent never names similar businesses, only general advice; it points out unexpected ingredients, without saying that a dish suits a diet or an allergy.
- Building together (founder, 2026-12-26): the agent must build the brand with the creator, topic by topic, and never propose it all at once. The instructions must stay short. There is no longer a limit of four questions (task 3.22, spec section 2).
- Order of the conversation (founder, 2026-12-26): first the concept (food, audience, dishes, prices and desired earnings), then the name and the look. Only the two stages are fixed; within them the agent adapts (task 3.21).
- Images (founder, 2026-12-26): the reviews of phase 3 stop when only the logo and the audience answers are missing. The whole flow with images is tried at the end (7.15 and 7.13).
- How the agent behaves (founder, 2026-12-26): the seven situations agreed for instructions v2 are listed in task 3.13.

## When the founder is back
The founder has agreed to this plan (2026-12-26). Only the behavior in general is decided now; tone and details wait for 7.15.
1. Ask for approval of the cost (about $1 to $2) and check the Anthropic balance, which is probably under $1.70 of the $5 prepaid.
2. Blind comparison of instructions v1 to v4 with the real Claude (3.22): the same ideas for all, one clear and one vague, and only the first messages. Give the conversations to the founder without saying which version is which. v1 only covers the restaurant concept, so it only serves to compare the start. `--instructions` in `evals` and `evals.chat` chooses the version.
3. The founder chooses the most natural one and says what it lacks: does it build the brand together, does it listen, is the conversation too long. If there is no clear winner, continue with v4, the current one.
4. The founder makes a whole brand with the chosen version: `cd backend && uv run python -m evals.chat`. This is the third brand of 3.16. It stops when only the logo and the audience answers are missing. Look also at the small points listed in 3.20 and at unexpected ingredients.
5. Ask for the decision left in 3.16, the cost of pauses, after checking Anthropic's current options and prices.
6. Close phase 3 (3.17) and start phase 4.

## Next steps
- Packaging (founder, 2026-12-26): suggested in the conversation since 3.20 and shown in one image from phase 5. Spec FR-16b and FR-23 are updated.
- Finer details of tone can wait for the final round of agent instructions (task 7.15).
- Continue phase 3 from task 3.16 on branch `001-phase-3-complete-brand`, one task at a time, ticking each in `tasks.md` as it is finished.
- Add the Google trial cost to ADR 0005 once Google shows it.
- Create separate specs for the frontend and landing page (with waiting list) and for authentication; all are required before inviting creators.
- Review the architecture proposal for consistency and resolve remaining open questions through feature-specific solution designs or ADRs.
- For each Studio, Kitchen or HQ feature, create a feature spec and a solution design that inherits the foundational architecture.
- Distinguish architecture recommendations from confirmed implementation choices; validate provider and hosting selections before implementation.
