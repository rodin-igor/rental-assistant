# Rental Assistant

A FastAPI page that turns rental requests into editable search filters using a
Pydantic AI agent. Chat includes the conversation history, applied filters, and
any draft awaiting clarification.

## Run locally

Install the locked dependencies:

```sh
uv sync --locked --dev
```

If you do not already have a `.env`, copy `.env.example` to `.env` and fill in your
course gateway token there. Keep an existing `.env` and its token intact.

- `LLM_API_GATEWAY`: `https://128.171.10.83:9443/v1`
- `LLM_API_TOKEN`: your course token, kept on the server only
- `LLM_MODEL`: optional; defaults to `claude-haiku-5.5`
- `LOGFIRE_TOKEN`: optional for app traces. On Cloud Run, inject it from Secret Manager.
- `DATABASE_URL`: Neon connection string for listing search and detail pages

Existing process environment variables take precedence over `.env`. The gateway
uses OpenAI-compatible Chat Completions for this model. Read the
[gateway documentation](https://128.171.10.83:9443/llms.txt) for model availability
and account access. The app does not use the Responses API or retry failed
authentication/budget requests.

```sh
uv run fastapi dev app/main.py
```

Open the local URL printed by FastAPI. Manual filter Apply uses Neon and works
without model credentials. Chat uses the configured gateway to interpret the
request, then queries Neon with the resulting filters.

## Apply and Send

- **Apply filters** submits exactly the visible edits without a model call and
  clears the unsent chat message after a successful submission.
- **Send** ignores unapplied manual edits, supplies the current state and full
  conversation history to the model, and automatically applies relevant changes.
  Requirements not mentioned in the new message stay unchanged. The model can
  remove a requirement when explicitly asked. Press **Ctrl+Enter** in the
  message box to send.
- A missing city/state or an ambiguous requirement remains a clarification draft.
  Earlier complete filters are preserved until the draft is complete. Direct
  Apply can supersede a chat draft; a later message can finish an incomplete
  manually applied draft.
- Failed requests preserve the conversation, applied state, edits, and unsent
  message so you can retry. Both submission paths are disabled while waiting.

Both paths show listings cheapest first, with 10 per page by default. Choose
10, 20, 50, or 100 and use **Previous** or **Next** to browse. Click a result
to see its source description, amenities, price, pet policy, and other available
fields. The listings come from a historical dataset.

Filters are above the chat and result cards. Move the two bedroom handles to
set the minimum and maximum. The full range, from Studio to 9, means **Any
bedrooms**. Chat can still specify separate counts such as 2 or 4. The 27
amenity options and the keyword field stay visible above the pet controls.
The app saves the conversation, filters, and current result page to Neon.
A browser cookie restores them when you return from a listing or reopen the
app in the same browser.

**Similar apartments** appears on listing detail pages. It uses stored
embeddings to rank up to six alternatives in the same city and state, and
shows differences from the active search when available. A plot compares
cosine similarity with monthly rent by default. Use the **i** control to switch
the vertical axis to bedrooms, square footage, or bathrooms.

Use **Like** on a result card or its detail page to save that listing in the
current browser workspace. **Liked listings** shows saved cards with a
**View details** link. Press the selected **Like** button again to remove a
listing from the list.

- **Clear chat** clears the conversation, unsent message, and pending
  clarification. The applied filters and results stay on the page.
- **Clear filters** clears the search, pending draft, and results. The previous
  chat stays visible, and new messages start with fresh search context.
  Both buttons save the updated workspace.
[Project proposal](docs/proposal.md)

## Data

The app serves **79,548 historical listings**, each with a stored embedding.
After Neon reported its 1 GB storage limit, we backed up the full database and
removed 20,000 listings and their embeddings. Saved searches and likes were
preserved. Neon reported the same allocated storage immediately after the
deletion.

These city/state pairs are outside the current catalog. Counts are the number
of listings removed.

| State | Excluded cities |
| --- | --- |
| AZ | Tucson (588) |
| CA | Los Angeles (2,435) |
| CO | Colorado Springs (727) |
| FL | Tampa (793) |
| GA | Atlanta (1,511) |
| IL | Chicago (634) |
| MA | Boston (599) |
| NC | Charlotte (1,121), Raleigh (865) |
| OH | Cincinnati (798), Cleveland (607), Columbus (648) |
| TX | Arlington (622), Dallas (2,834), Houston (741), San Antonio (873) |
| VA | Alexandria (889), Arlington (897), Henrico (283), Norfolk (614), Richmond (921) |

## Known issues

- New or refreshed listings require a manual import into Neon.
- Embeddings are generated in a separate manual step after import. Similar
  apartments requires a stored
  embedding for the selected listing and for at least one other listing in the
  same city and state. See [database setup](#set-up-the-database-schema) for
  commands to generate missing embeddings.

## Cloud Run database access

Cloud Run reads `DATABASE_URL`. Set it to reference the Secret Manager secret
containing the connection string for the `rental_app_runtime` Neon role. If you
saved that connection string locally as `APP_DATABASE_URL`, copy its value into
Secret Manager and use `DATABASE_URL` as the Cloud Run environment variable name.

The screenshot shows table-level grants. The [runtime grants](db/roles/rental_app_runtime.sql)
also specify the column-level permissions for saving workspace data and likes.

![Neon table-level permissions for rental_app_runtime](docs/proposal_assets/db_role.png)

## Set up the database schema

Set `DATABASE_URL` in `.env` or the process environment to a Neon connection
string with privileges to create tables and enable pgvector. From the
repository root, run:

```sh
uv run python -m scripts.migrate_database
```

The command applies pending migrations from `db/migrations/`. This creates the
schema for listings, embeddings, and saved work. Loading the rental CSV is a
separate step.

Generate missing embeddings for all imported listings or for one city:

```sh
uv run python -m scripts.embed_listings --all
uv run python -m scripts.embed_listings --city Austin --state TX
```

The loader uses the configured course gateway and commits embeddings in
batches. Rerun the same command after an interruption to resume. On a bulk load,
`--batch-size` and `--workers` control request size and parallelism. The web app
reads stored vectors when opening a listing.

## Checks

```sh
uv run ruff check
uv run mypy
uv run pytest
```

Pytest uses Pydantic AI `TestModel` to check the app's behavior, including how
it applies filter changes and preserves search state. Tests block live model
requests.

## Local model evaluations

Pydantic Evals runs the same 17 renter requests through `gpt-oss-120b` and
`claude-haiku-5.5`. Python checks the exact filter changes, request relevance,
and whether clarification was needed. A separate model, `gemini-3.5-flash`,
uses a rubric to grade the renter-facing reply and any follow-up question.

Set `LLM_JUDGE_MODEL` in your local `.env` with the course gateway settings.
Set `LOGFIRE_TOKEN` to inspect the runs in Logfire. Choose a new output
directory each time.

```sh
uv run --locked python -m evals.rental_filters --output-dir eval-results/my-comparison
```

For human review, open `human-review.json` in the output directory. Read each
request, reference, and reply. Apply the rubric at the top and fill in
`human_pass` and `human_reason`. After grading, use `review-key.json` to compare
your verdicts with the judge's.

**Results.** The first comparison on December 5, 2026, began at 11:55 a.m.
HST and returned **32 replies from 34 requests**. The judge passed 12/15
baseline replies and 17/17 candidate replies. A separate retry recovered the
two missing baseline replies, and both failed the judge's rubric, bringing
the baseline to **12/17** across the original run and retry. The human reviewer
and judge agreed on all 10 replies sampled from the original comparison.

The next three full baseline attempts had 2, 7, and 3 HTTP 429 errors. We
used the first comparison and the two-case retry for the reported results.

[Original reports, retry, and human review](eval-results/comparison-01/) ·
[Later run reports](eval-results/comparison-02/) ·
[Write-up and chart](docs/EVALUATIONS.md)

## Browser walkthrough

1. In Filters, set Honolulu, HI, both bedroom handles to 2, a $2,500 budget, and dogs
   allowed. Type an unsent chat message and click **Apply filters**. The message
   clears, the filters are applied, and no model request is needed.
2. Edit the budget to $2,300 and bedrooms to 9 without applying. Send "Lower my
   budget to $2,200." The returned filters should use $2,200 and keep 2 bedrooms.
3. Clear city and state, set 3 bedrooms, and Apply. The app asks for
   city/state while preserving the prior complete state. Edit bedrooms to 9 but
   do not apply; send "Honolulu, HI." The completed draft should keep 3 bedrooms.
4. Send a request that references an earlier message, such as "Use the budget I
   originally mentioned." Review the extracted values; this exercises live model
   interpretation of the supplied history.
5. Send an unrelated question. Existing filters and any pending clarification
   should stay unchanged.
6. While a response is pending, verify Send, Apply, the message, and filter inputs
   are disabled. Use the browser's offline mode for a subsequent submission and
   confirm an error leaves the edits and message intact.
7. Apply a complete search, click a matching listing, and check its detail page.

The implementation was also exercised in a real headless Chromium browser against
a local deterministic TestModel server for input priority, clarification, failure
preservation, busy controls, and rendering message content as literal text.
