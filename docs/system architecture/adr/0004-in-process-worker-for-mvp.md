# ADR 0004: Background worker inside the application for the MVP

**Status:** Accepted. The worker itself is built in phase 5.
**Date:** 2026-12-24
**Feature:** [001: AI Brand Builder (Backend)](../../../specs/001-backend-ai-brand-builder/solution-design.md), deviation D2
**Related:** [Architecture proposal](../melio-architecture-proposal.md) §4.5 (outbox), §4.8 (worker) and §7.1 Q10 (job runner); [ADR 0003](0003-sqlite-for-local-development.md); [ADR 0005](0005-initial-ai-providers.md)

> *In plain words:* some work is slow, such as creating images, so a "kitchen assistant" does it in the background while the creator keeps chatting. The architecture plans to run that assistant as a separate program. For now it starts together with the API, so one command starts everything.

## Context

An image takes 10 to 25 seconds (ADR 0005), too long to keep a creator waiting. Data without activity for 12 months must also be deleted regularly (FR-34). Both need work that runs outside a request.

The architecture proposes a separate worker process, a job library (Procrastinate or Celery) and an event outbox. Procrastinate needs PostgreSQL, which we do not use locally (ADR 0003), and Celery needs Redis.

## Decision

1. **The worker starts and stops with the API**, in the same process.
2. **Pending jobs are stored in our own database**, not only in memory. After a restart, the worker reads them back and continues.
3. **Events are saved in the same transaction as the change that caused them.** Subscribers inside the application run in that transaction too, so there is no separate outbox yet.
4. The worker's code lives in its own file, `worker.py`, and does not depend on the API, so it can later run by itself.

## Consequences

- One command starts everything, with no extra services.
- A restart never loses an image job. A job that was interrupted may run again, so jobs must be safe to repeat, and an image may occasionally be paid for twice.
- Only one copy of the application can run at a time. Two copies would both pick up the same jobs.
- Heavy work in the worker could slow down the API. Image jobs mostly wait for the provider, so the risk is low.
- A subscriber that fails also undoes the change that caused the event. Subscribers must therefore be quick and must not call external services; slow work becomes a job.

## When we align with the architecture

**At deployment**, once we use PostgreSQL:

1. Run `worker.py` as a separate process.
2. Choose the job library in its own ADR (question Q10).
3. Add the outbox when a subscriber has to run outside the original transaction.

We would do this sooner if the API needs more than one copy, or if background work slows it down.

## Alternatives considered

- **A separate worker from the start:** closest to the architecture, but means a second program to start, plus PostgreSQL or Redis.
- **FastAPI's built-in background tasks:** very simple, but pending work is lost on restart.
- **Creating images during the request:** no worker needed, but the creator waits, and closing the page could lose the result.
