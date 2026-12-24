# ADR 0003: SQLite for local development

**Status:** Accepted
**Date:** 2026-12-24
**Feature:** [001: AI Brand Builder (Backend)](../../../specs/001-backend-ai-brand-builder/solution-design.md), deviation D1
**Related:** [Architecture proposal](../melio-architecture-proposal.md) §4.5 (one schema per module) and §5.1 (PostgreSQL)

> *In plain words:* the architecture plans a professional database server, PostgreSQL. While only the team uses the service, we keep the data in a single local file instead, so there is nothing to install. We move to PostgreSQL before the service goes online.

## Context

The architecture proposes PostgreSQL with one schema per module. That needs a database server on every computer, usually through Docker. The first release stage is internal testing by a very small team, and the project should start with one command from any terminal.

SQLite needs no server, but it differs from PostgreSQL: it has no schemas, it allows one writer at a time, it does not keep time zones, and it changes a table by rebuilding it.

## Decision

1. Use **SQLite locally and in automated tests**, through async SQLAlchemy 2 and `aiosqlite`. The file is `backend/data/melio.db`, which never goes to GitHub.
2. **PostgreSQL remains the database for any deployed environment.** This is a temporary deviation, not a change of direction.
3. Keep the move small with these rules:

| Difference | Rule |
|---|---|
| No schemas | Table names start with their module name, such as `partners_creators`. The shared `events` table is the exception. |
| No time zones | One column type stores every date in UTC and refuses dates without a time zone |
| Links between tables are not checked by default | Checking is switched on for every connection |
| One writer at a time | Each transaction takes its turn from the start (`BEGIN IMMEDIATE`), so simultaneous changes wait instead of failing. Transactions stay short and never wait for an AI provider. |
| Tables are rebuilt when changed | Migrations use Alembic's batch mode, run with link checking off, and check all links before saving |
| Different features | No SQL that only one of them supports. IDs, JSON and fixed lists use SQLAlchemy's portable types. |

## Consequences

- Anyone can start the project with `uv run melio`, and the tests run in seconds with a new database for each one.
- Resetting local data means deleting one folder.
- Passing tests do not yet prove that everything works on PostgreSQL. Problems could appear when we switch.
- Writes happen one at a time. That is fine for a few testers, but not for real traffic.
- pgvector is not available. This feature does not need it.

## When we align with the architecture

**Before the first deployment**, and so before inviting creators:

1. Run the full test suite and all migrations on PostgreSQL, and add that to the GitHub checks.
2. Decide whether to move the module prefixes to one schema per module.
3. Choose the PostgreSQL provider in its own ADR.

Local test data is not moved.

## Alternatives considered

- **PostgreSQL in Docker from the start:** closest to production, but adds a tool to install and run before the first feature could be tried.
- **A managed PostgreSQL for development:** needs an account and an internet connection, and puts test data outside our computers.
