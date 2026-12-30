# Melio backend

The API behind Melio Studio and Melio HQ. It is for **local testing only**: there is no real login yet, so it only accepts connections from the same computer and must not hold real creators' data.

By default it runs with free test versions of the AI providers, so you need no API keys and nothing costs money.

**The first time**, follow these in order: [Install](#install), [Start](#start), [Say who you are](#say-who-you-are) and [Try it on `/docs`](#try-it-on-docs). To talk to the real agent, see [Choose test or real AI](#choose-test-or-real-ai).

**Every command here runs from the `backend` folder.** In a new terminal, go there first with `cd backend`.

## Install

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/), which also installs the right version of Python. On macOS, Linux or a GitHub Codespace:

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

   Then open a new terminal, and check that `uv --version` answers.

2. From the main folder of the repository, install everything else:

   ```bash
   cd backend
   uv sync
   ```

## Start

```bash
uv run melio
```

This creates or updates the local database and starts the API. It is ready when it says `Uvicorn running on http://127.0.0.1:8000`. Leave the terminal open, and press `Ctrl+C` to stop.

Then open the interactive page, which explains every request and lets you try it:

- **On your own computer:** <http://127.0.0.1:8000/docs>
- **In a GitHub Codespace:** open the **Ports** tab, find port `8000`, choose **Open in Browser**, and add `/docs` to the end of the address. Keep the port **Private**.

## Say who you are

Until real login exists, two headers say who is acting. On `/docs`, choose **Authorize** (top right) and fill in the one you need:

| Box | Header | Value | Used for |
|---|---|---|---|
| **DevHQ** | `X-Dev-HQ-User` | Any name, such as `marta` | `/v1/hq/...` requests |
| **DevCreator** | `X-Dev-Creator-Id` | A creator's ID | `/v1/studio/...` requests |

To get a creator's ID, create a creator with `POST /v1/hq/creators`, or open a second terminal and run this, which prints the ID of a new one:

```bash
cd backend
uv run melio-sample-creator
```

The boxes are emptied when you reload the page. A `401` error means the header is missing or is not a valid ID.

## Try it on `/docs`

To use a request, open it, choose **Try it out**, fill it in and choose **Execute**. The answer appears below.

As a creator (**DevCreator**):

1. `POST /v1/studio/profile/privacy-acceptance` with `{"version": "v1"}`.
2. `POST /v1/studio/conversations`. In the answer, copy the `id` at the top, which is the conversation, and the `id` inside `brand`.
3. `POST /v1/studio/conversations/{conversation_id}/messages` with the ID of the conversation and your idea, such as `{"text": "Un restaurante griego-mexicano con humor"}`.

With the test AI, the reply is always the same and nothing is saved about your idea, so the free path ends here. With [the real one](#choose-test-or-real-ai), go on until the brand is confirmed:

4. Keep sending messages until the agent has proposed the whole brand. To attach a file, use `POST /v1/studio/conversations/{conversation_id}/files` with `rights_confirmed` set to `true`: the agent sees it with your next message.
5. `GET /v1/studio/brands/{brand_id}` shows everything that has been saved. `missing` says what it still needs.
6. `POST /v1/studio/brands/{brand_id}/accept-concept` accepts the written concept. Its 8 to 13 images start.
7. Repeat step 5 until no image is `pending`. To see one, use `GET /v1/studio/files/{file_id}` with its `file_id`. If one failed, use `POST /v1/studio/brands/{brand_id}/images/{image_id}/retry`.
8. `POST /v1/studio/brands/{brand_id}/logo` with `{"file_id": "..."}` chooses the logo.
9. `PATCH /v1/studio/profile` with `{"follower_range": "10k_to_50k", "main_audience": {"city": "Madrid"}}` answers the two audience questions.
10. `POST /v1/studio/brands/{brand_id}/confirm` confirms the brand. It cannot be changed afterwards. `GET /v1/studio/brands/{brand_id}/versions` shows how it got there.

`/docs` may show a reply only once it is complete. To watch it arrive, use a second terminal:

```bash
curl -N http://127.0.0.1:8000/v1/studio/conversations/CONVERSATION_ID/messages \
  -H "X-Dev-Creator-Id: CREATOR_ID" -H "Content-Type: application/json" \
  -d '{"text": "Un restaurante griego-mexicano con humor"}'
```

## Choose test or real AI

| | Test (default) | Real |
|---|---|---|
| **Conversation** | A fixed reply. Nothing is saved about the idea | Claude. Usually one or two cents per message |
| **Images** | Simple test images | Nano Banana. About $0.05 per image, and 8 to 13 for each brand |
| **Needs** | Nothing | An API key for each |

You can use the real one for only one of them, such as the real Claude with test images.

1. Get the keys. Both accounts need billing. Set a spending limit in each, or prepay a small amount:
   - **Claude:** <https://platform.claude.com/settings/keys>
   - **Nano Banana:** <https://aistudio.google.com/apikey>
2. Create your settings file. This does not replace one that you already have:

   ```bash
   [ -f .env ] || cp .env.example .env
   ```

3. Open `.env` in the editor, and fill in these lines:

   ```bash
   MELIO_LLM_PROVIDER=anthropic
   MELIO_IMAGE_PROVIDER=gemini
   ANTHROPIC_API_KEY=your key
   GEMINI_API_KEY=your key
   ```

4. Stop the API with `Ctrl+C` and start it again.

To go back to the free version, change both providers to `fake` and start again. The keys can stay.

**The keys are secret**, because whoever has them can spend your money. Keep them only in `.env`, which Git ignores: never in a chat, an email or a commit. If one gets out, delete it on the page where you created it.

## Talk to the agent in the terminal

The easiest way to try the agent. Each time you run it, it starts a new brand with a new test creator:

```bash
uv run python -m evals.chat
```

It always talks to the real Claude and makes real images, whatever `MELIO_LLM_PROVIDER` and `MELIO_IMAGE_PROVIDER` say, so it needs [both keys](#choose-test-or-real-ai) and **costs money**: about $0.40 to $0.60 for the conversation of a complete brand, and about $0.05 for each image. It shows the cost after each reply. Stop `uv run melio` (or `uv run melio-worker`, if you use it on its own) first, because both would make the images.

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

## Reset local data

Stop the API first. **This removes every creator, brand and file that you created locally, and it cannot be undone:**

```bash
rm -rf data/melio.db* data/files
```

The next start creates an empty database. Your conversations from the terminal stay in `data/evals/`, with their images.

## Other settings

They go in `.env` too, and `.env.example` explains each one. The defaults work.

The images are made by a worker that starts with the API. To run it on its own, set `MELIO_WORKER_IN_API=false` and start `uv run melio-worker` in a second terminal.

## If something fails

| What you see | What to do |
|---|---|
| `uv: command not found` | Open a new terminal. If it goes on, [install uv](#install) again |
| `No module named 'evals'` or `Failed to spawn: melio` | You are not in the `backend` folder: `cd backend` |
| `address already in use` | The API is already running in another terminal. Stop it there with `Ctrl+C` |
| `MELIO_LLM_PROVIDER=anthropic needs ANTHROPIC_API_KEY`, or the same with Gemini | The key is missing in `.env`, or `.env` is not in the `backend` folder |
| `401` | The creator's ID or the HQ name is missing: use **Authorize** again |
| `403` with `privacy_notice_not_accepted` | Accept the privacy notice first: step 1 of [Try it on `/docs`](#try-it-on-docs) |
| `404` with an ID that exists | It belongs to another creator. Check who you are in **Authorize** |
| `409` with `concept_incomplete` or `brand_incomplete` | `details.missing` in the answer says what the brand still needs |
| `ai_misconfigured` or `image_misconfigured` | The provider does not accept the key or the model. Check the key and the credit of your account |

## Check the quality of the agent

`evals/samples/` has sample ideas, one per file, with what the agent should understand, save and never save. The files that some of them attach are in `evals/samples/files/`. To try the command for free, with prepared replies:

```bash
uv run python -m evals --dry-run
```

Without `--dry-run` it asks the real Claude, using the `ANTHROPIC_API_KEY` in `.env`. **This costs money**, probably about $3.50 for all the samples. The three `long_` ones cost the most. `--instructions` works here too, to compare versions. To run only some, add their names: `uv run python -m evals vague_followers`. It prints each conversation, everything that was saved (also what creators are not told, such as the equipment), what failed and the cost. The checks on what the agent writes, such as promises, only look for certain words, so read the conversations too. It never touches your local data, and the real one never runs on GitHub.

## Check the code

```bash
uv run ruff check           # common mistakes
uv run ruff format --check  # the layout of the code
uv run mypy                 # types
uv run lint-imports         # that each module only uses what it may
uv run pytest               # the tests: free, and apart from your local data
```

| After changing | Run |
|---|---|
| A request or response | `uv run melio-openapi`, and commit `openapi.json` |
| A database table | `uv run alembic revision --autogenerate -m "what changed"`, and review the new file |

GitHub runs the same checks on every pull request, and also that the database tables match the code.
