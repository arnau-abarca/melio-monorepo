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

It always talks to the real Claude and makes real images, whatever `MELIO_LLM_PROVIDER` and `MELIO_IMAGE_PROVIDER` say, so it needs your `ANTHROPIC_API_KEY` and `GEMINI_API_KEY` in `.env` and **costs money**: about $0.40 to $0.60 for the conversation of a complete brand, and about $0.05 for each image. It shows the cost after each reply. Stop `uv run melio` (or `uv run melio-worker`, if you use it on its own) first, because both would make the images.

| Write | To |
|---|---|
| `/file` and a path | Attach a file, such as `/file evals/samples/files/croquetas.pdf` or, to try a damaged one, `/file evals/samples/files/damaged.docx`. The agent sees it with your next message |
| `/brand` | See everything that has been saved, including the original text of the recipes |
| `/accept` | Accept the written concept. Its 8 to 13 images start, about $0.40 to $0.65 (three fewer if you have chosen your own logo) |
| `/images` | See how the images are and where to open them. The new ones also appear when you press Enter |
| `/logo 2` or `/logo file 1` | Choose the logo number 2 made by Melio, or your attached file number 1. You can also ask the agent |
| `/followers 10k_to_50k` | Answer how many followers you have. Write `/followers` alone to see the ranges |
| `/audience Madrid` or `/audience not sure` | Answer in which city most of your audience is |
| `/confirm` | Confirm the brand, or see what is still missing. A confirmed brand cannot be changed |
| `/retry` or `/retry 4` | Answer again after a failure, or make again the image number 4 of the list if it failed |
| `/exit` | Finish. It waits for the images that are being made |

The brand stays in your local database, and the conversation and the images are saved in `data/evals/`. Add `--free-images` to use the real Claude with free test images, `--free` to try the command itself with fixed test replies and no cost, or `--instructions brand_builder_v1` to talk with an earlier version of the agent instructions.

### In `/docs`

By default the answer is a fixed test reply, which is free and saves no concept. To talk to Claude, put `MELIO_LLM_PROVIDER=anthropic` and your `ANTHROPIC_API_KEY` in `.env` and start again. **Every message then costs money**, usually one or two cents.

To see the brand of a conversation, copy the `id` inside `brand` and use:

- `GET /v1/studio/brands/{brand_id}`: the brand, its dishes and what is still missing.
- `GET /v1/studio/brands/{brand_id}/versions`: every version, newest first.

## See it as HQ

On `/docs`, as HQ (**DevHQ**):

- `GET /v1/hq/creators` lists every creator with their number of brands, and `GET /v1/hq/creators/export` downloads them as a CSV file for a spreadsheet.
- `DELETE /v1/hq/creators/{creator_id}` deletes everything about a creator: profile, brands, conversations and files. **It cannot be undone**, so check the ID first.
- `GET /v1/hq/brands` lists every brand, including unfinished ones. You can filter by city, cuisine, food format, equipment, average dish price, desired earnings, complexity, status and date. Prices are in cents: write `1250` for €12.50.
- `GET /v1/hq/brands/export` downloads them as a CSV file for a spreadsheet, with the same filters: one row per brand or, with `level=dish`, one row per dish.
- `GET /v1/hq/brands/{brand_id}` opens one with its dishes, versions, conversation, files, images, what the AI has cost and everything that has happened to it.
- `GET /v1/hq/files/{file_id}` downloads one of those files or images.
- `GET /v1/hq/concepts/summary` counts the concepts by cuisine and city, and by food format, including unfinished ones.
- `GET /v1/hq/metrics/brand-confirmation-rate` shows how many conversations end in a confirmed brand within 14 days, where creators stop and what the AI costs. Internal testers are left out, so your own tests with them do not appear here.

The CSV files are for Excel in Spanish or Catalan. Do not open them in a program that separates columns with commas, such as Excel in English: the columns come out wrong, and a text that a creator wrote could run as a formula.

Melio also deletes by itself the creators with no activity for 12 months. It looks each time it starts and once a day.

Melio records who opens a brand, downloads a file, exports data or deletes a creator, and when.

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
