# Active Context

Last updated: 2026-12-21

## Current focus
Defining Melio's foundational system architecture for Melio Studio, Melio Kitchen and Melio HQ.

## Current state
- The architecture proposal is at `docs/system architecture/melio-architecture-proposal.md`.
- The proposal is version 0.2 and describes a modular monolith organized by business capability.
- The backend stack is Python/FastAPI; the product frontends are TypeScript, React, Next.js and Tailwind.
- Recent edits made the team's frontend training explicit in section 1.2 and objective O8, and listed React explicitly in section 5.2.
- Check the working tree before further changes; these edits may be uncommitted.

## Next steps
- Review the proposal for consistency and resolve remaining open questions through feature-specific solution designs or ADRs.
- For each Studio, Kitchen or HQ feature, create a feature spec and a solution design that inherits the foundational architecture.
- Distinguish architecture recommendations from confirmed implementation choices; validate provider and hosting selections before implementation.
