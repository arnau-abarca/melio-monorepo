# Melio backend

The API behind Melio Studio and Melio HQ. It is for **local testing only**: there is no real login yet, so it only accepts connections from the same computer and must not hold real creators' data.

By default it runs with free test versions of the AI providers, so you need no API keys and nothing costs money.

## Install

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), which also installs the right version of Python.

```bash
cd backend
uv sync
```

## Start

```bash
uv run melio
```

This creates or updates the local database and starts the API. Leave the terminal open, and press `Ctrl+C` to stop.

Then open the interactive page, where you can try every request:

- **On your own computer:** <http://127.0.0.1:8000/docs>
- **In a GitHub Codespace:** open the **Ports** tab, find port `8000`, choose **Open in Browser**, and add `/docs` to the end of the address. Keep the port **Private**.

## Say who you are

Until real login exists, two headers say who is acting. On `/docs`, choose **Authorize** (top right) and fill in the one you need:

| Box | Header | Value | Used for |
|---|---|---|---|
| **DevHQ** | `X-Dev-HQ-User` | Any name, such as `marta` | `/v1/hq/...` requests |
| **DevCreator** | `X-Dev-Creator-Id` | A creator's ID | `/v1/studio/...` requests |

To get a creator's ID, create a creator with `POST /v1/hq/creators`, or open a second terminal and run:

```bash
cd backend
uv run melio-sample-creator
```

The boxes are emptied when you reload the page. A `401` error means the header is missing or is not a valid ID.

## Try a conversation

On `/docs`, as a creator (**DevCreator**):

1. `POST /v1/studio/profile/privacy-acceptance` with `{"version": "v1"}`.
2. `POST /v1/studio/conversations`, and copy the `id` at the top of the answer.
3. `POST /v1/studio/conversations/{conversation_id}/messages` with that ID and your idea.

`/docs` may show the reply only once it is complete. To watch it arrive, use a terminal:

```bash
curl -N http://127.0.0.1:8000/v1/studio/conversations/CONVERSATION_ID/messages \
  -H "X-Dev-Creator-Id: CREATOR_ID" -H "Content-Type: application/json" \
  -d '{"text": "Un restaurante griego-mexicano con humor"}'
```

### In the terminal

The easiest way to try the agent. Each time you run it, it starts a new brand with a new test creator:

```bash
uv run python -m evals.chat
```

It always talks to the real Claude, whatever `MELIO_LLM_PROVIDER` says, so it needs your `ANTHROPIC_API_KEY` in `.env` and **costs money**: about $0.40 to $0.60 per complete brand. It shows the cost after each reply. Write `/file` and the path of a file to attach it, such as `/file evals/samples/files/croquetas.pdf` or, to try a damaged one, `/file evals/samples/files/damaged.docx`: the agent sees it with your next message. Write `/brand` to see everything that has been saved, including the original text of the recipes, `/retry` after a failure and `/exit` to finish. The brand stays in your local database, and the conversation is saved in `data/evals/`. Add `--free` to try the command itself with the fixed test reply, or `--instructions brand_builder_v1` to talk with an earlier version of the agent instructions.

### In `/docs`

By default the answer is a fixed test reply, which is free and saves no concept. To talk to Claude, put `MELIO_LLM_PROVIDER=anthropic` and your `ANTHROPIC_API_KEY` in `.env` and start again. **Every message then costs money**, usually one or two cents.

To see the brand of a conversation, copy the `id` inside `brand` and use:

- `GET /v1/studio/brands/{brand_id}`: the brand, its dishes and what is still missing.
- `GET /v1/studio/brands/{brand_id}/versions`: every version, newest first.

## See it as HQ

On `/docs`, as HQ (**DevHQ**):

- `GET /v1/hq/brands` lists every brand, including unfinished ones.
- `GET /v1/hq/brands/{brand_id}` opens one with its dishes, versions, conversation and what the AI has cost.

## Check the quality of the agent

`evals/samples/` has sample ideas, one per file, with what the agent should understand, save and never save. The files that some of them attach are in `evals/samples/files/`. To try the command for free, with prepared replies:

```bash
uv run python -m evals --dry-run
```

Without `--dry-run` it asks the real Claude, using the `ANTHROPIC_API_KEY` in `.env`. **This costs money**, probably about $3.50 for all the samples. The three `long_` ones cost the most. `--instructions` works here too, to compare versions. To run only some, add their names: `uv run python -m evals vague_followers`. It prints each conversation, everything that was saved (also what creators are not told, such as the equipment), what failed and the cost. The checks on what the agent writes, such as promises, only look for certain words, so read the conversations too. It never touches your local data, and the real one never runs on GitHub.

## Settings

The defaults work without any settings. To change one, copy `.env.example` to `.env` and edit it. Never commit `.env`.

## Reset local data

Stop the API, then delete the local data folder. **This removes every creator and file you created locally.**

```bash
rm -r data
```

The next start creates an empty database.

## Check the code

```bash
uv run ruff check
uv run ruff format --check
uv run mypy
uv run lint-imports
uv run pytest
```

| After changing | Run |
|---|---|
| A request or response | `uv run melio-openapi`, and commit `openapi.json` |
| A database table | `uv run alembic revision --autogenerate -m "what changed"`, and review the new file |

GitHub runs the same checks on every pull request.
