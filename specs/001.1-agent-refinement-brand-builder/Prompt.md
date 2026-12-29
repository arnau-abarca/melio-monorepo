Draft `spec.md` for **001.1 — Brand Builder Agent Refinement**.

Review the parent specification (001), its `solution-design.md`, `plan.md`, `tasks.md`, and the current implementation. Pay particular attention to the founder's feedback, previous instruction iterations, unresolved decisions and deferred tasks documented in `tasks.md`.

The objective is to clearly constrain the agent's expected behaviour so that subsequent development can focus on independently iterating, testing and validating each of the following stages:

- **Discovery** — Understand the creator, content, community, location and restaurant idea.
- **Restaurant Concept** — Define the restaurant's name, target audience, value proposition, positioning, story and culinary direction.
- **Menu & Pricing** — Define and refine the menu, indicative prices and creator earnings expectations. Obtain explicit approval of the written concept.
- **Visual Identity & Brand Assets** — Define the creative direction, colours, typography and logo before generating the final brand assets.
- **Restaurant Briefing (Skill)** — Present the complete restaurant proposal within the conversation using the latest agreed brand data, and guide the creator towards final confirmation.

For each stage, define:

- Purpose and expected outcome.
- Required inputs and outputs.
- Expected agent behaviour and constraints.
- Creator interaction, refinement and approval criteria.
- Completion and transition criteria.
- Acceptance scenarios and quality evaluation criteria.

The experience should balance meaningful co-creation with conversational efficiency, adapting to the information already provided rather than enforcing a rigid questionnaire.

**Progressive Brand Creation & Future Workspace Integration**

The agent must support progressive brand creation by maintaining and exposing a structured, persistent brand state that reflects newly generated, modified and approved brand components throughout the conversation.

This state must enable future client applications, including the Brand Builder Workspace, to progressively display the restaurant's concept, menu, visual identity, brand assets and completion status without relying on the interpretation of conversational messages.

Review whether the existing implementation sufficiently supports incremental persistence, component-level statuses, revisions and state updates. Identify any gaps or necessary changes. The Brand Builder Workspace's frontend design and implementation remain out of scope.

Preserve the existing architecture and business rules unless a change is explicitly justified. Identify conflicting requirements from spec 001, outstanding product decisions, and any necessary changes to agent tools or image generation.

Revisit the existing approval flows and irreversible decisions defined in spec 001, assessing whether creators should be able to revise or undo previously approved decisions.

Include a phase-by-phase validation approach, regression evaluations and a final model comparison based on quality, latency and cost.

Keep the specification concise, focused on what the agent should do, without prematurely defining the technical implementation. Flag unresolved decisions for founder approval.

**Produce only the proposed `spec.md`. Do not implement anything yet.**