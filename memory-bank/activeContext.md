# Active Context

Last updated: 2026-12-28

## Current focus
Building the first MVP feature: the backend of the Studio AI Brand Builder (`specs/001-backend-ai-brand-builder/`). Phase 0 (AI provider trial) is complete and merged. Phase 1 (foundations and creator profiles, tasks 1.1 to 1.28) is complete and merged: project base, shared `kernel`, database, migrations, API, login stand-in, events, module boundaries, GitHub checks and the `partners` module. The founder tried it on `/docs`. It was merged into `main` through pull request #4 on 2026-12-24. Phase 2 (conversation and restaurant concept, tasks 2.1 to 2.26) is complete and merged through pull request #5 on 2026-12-25, which reaches Milestone A (the restaurant concept in the `brands` module, the connection to Claude with its free test version and cost calculation, and the pieces of the agent: conversation tables, instructions v1, allowed actions and what the AI is told; and the working conversation: requests, agent turn, live replies, turns that finish without the creator, language and retry after a failure; and the basic HQ brand list and view with AI cost, the quality checks and the tests of scenarios 2 and 3). A small paid test of the real Claude connection passed on 2026-12-24 (three calls, $0.0125). The five quality samples passed with the real Claude on 2026-12-25 ($0.0669). The founder tried scenarios 2 and 3 with the real Claude on the same day and both work; fine-tuning the tone is left for phase 3 (3.13 and 3.16). Phase 3 (complete brand) is complete and merged through pull request #6 on 2026-12-27: tasks 3.1 to 3.15 (rules for the brand details, dishes, desired earnings and average price, the list of what is still missing, saving it all in the database, brand versions, and the agent actions `save_brand_draft` and `set_desired_earnings` with the list of what is missing, the creator and HQ requests to see a brand and its versions, and the agent instructions v2, which cover the whole written brand, quality samples for complete menus and the rules, and tests of scenario 6 and the stored amounts of scenario 7), 3.18, 3.19 and the saved logo and packaging ideas of 3.20 are done. On 2026-12-27 the founder went back to the original instructions v2 (the text of commit 39bdee5) and deleted v3, v4 and a trial v5, so as not to hold up the feature. v2 is the current version, but the founder has not approved how the agent talks: that review (3.16) is postponed to 5.17, after the images work. Phase 4 (files and recipes, tasks 4.1 to 4.15) is complete and merged through pull request #7 on 2026-12-28: creators attach files, and the agent saves their recipes word for word and links them to dishes. The founder tried a PDF recipe and a damaged file with the real Claude. The sample with instructions hidden in a file, and the fixes of the code review, have not been run with the real Claude. Phase 5 (logos and images, tasks 5.1 to 5.17) is in progress on branch `001-phase-5-logos-and-images`: tasks 5.1 to 5.4 are done (5.3 was not needed). One real logo and one real dish photo came out well, at about $0.05 each. That is about $0.59 for 12 images and $1.96 for 40, more than the $0.40 and $1.35 in the solution design (7.6), because the model also charges for its thinking. The current instructions are `brand_builder_v6`: the text of v2 plus the rules for files and recipes. The way the agent talks has not changed.

## Current state
- The feature spec is at `specs/001-backend-ai-brand-builder/spec.md`; it is approved.
- The solution design is at `specs/001-backend-ai-brand-builder/solution-design.md`. It is approved and lists its deviations from the architecture (section 2.2) and the questions already resolved (section 13.2).
- The implementation plan is at `specs/001-backend-ai-brand-builder/plan.md`. It is approved, with eight phases (0 to 7).
- The task list is at `specs/001-backend-ai-brand-builder/tasks.md`. It is approved, with 146 numbered tasks (0.1 to 7.15; 3.18 and 7.15 were added on 2026-12-25, 3.19 to 3.22 on 2026-12-26, and 5.17 on 2026-12-27; 3.21 and 3.22 were withdrawn), each with its dependencies and a check, and a log for blocked tasks. Its 12 implementation choices (C1 to C12) were reviewed one by one and approved on 2026-12-23. Notable refinements: a dedicated retry endpoint (C7), the agent may set a logo only on the creator's explicit request (C8), the brand name is required to accept a concept (C9), HQ file downloads are recorded (C11), and async database conventions (C12).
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
- Names and ingredients (founder, 2026-12-26): the agent never names similar businesses, only general advice; it points out unexpected ingredients, without saying that a dish suits a diet or an allergy. These two rules are in the spec, but not in instructions v2 (5.17).
- How the agent talks (founder, 2026-12-27): instructions v2 stay as they are until 5.17, which has the founder's feedback. This replaces the decisions of 2026-12-26 on building together and on the order of the conversation.
- Images (founder, 2026-12-26): the reviews of phase 3 stop when only the logo and the audience answers are missing. The whole flow with images is tried at the end (7.15 and 7.13).
- Files (phase 4 choices, not yet reviewed by the founder): the agent sees attached files with the next written message. To limit the cost, the agent reads at most 50,000 characters of text per file, and sees a PDF whole only up to 20 pages, and up to 12 MB for all the PDFs of a conversation; the others are read as text.
- How the agent behaves (founder, 2026-12-26): the seven situations agreed for instructions v2 are listed in task 3.13.

## Next steps
- Packaging: an idea can be saved in the brand, and it is shown in one image from phase 5. The agent does not present it in the conversation for now (5.17).
- Finer details of tone can wait for the final round of agent instructions (task 7.15).
- Continue phase 5 with task 5.5, one task at a time.
- Before inviting creators: limit the size of uploads in the hosting, because the application only checks it once the whole file has arrived.
- Add the Google trial cost to ADR 0005 once Google shows it.
- Create separate specs for the frontend and landing page (with waiting list) and for authentication; all are required before inviting creators.
- Review the architecture proposal for consistency and resolve remaining open questions through feature-specific solution designs or ADRs.
- For each Studio, Kitchen or HQ feature, create a feature spec and a solution design that inherits the foundational architecture.
- Distinguish architecture recommendations from confirmed implementation choices; validate provider and hosting selections before implementation.
