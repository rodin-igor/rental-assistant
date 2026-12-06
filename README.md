# Rental Assistant APP

- [App on Cloud Run](https://rental-assistant-433614164592.us-west1.run.app/)

- [App demo](https://www.youtube.com/watch?v=Rsc5V0zzQYQ)

- **Task**: Help renters find apartments by turning plain-English requests into editable
search filters.

- **Users**: Renters looking for apartments that fit their location, budget, and other needs.

- **Agent role**: Extract filter changes from messages, ask for clarification when needed, and
flag requests unrelated to rentals.

- **Tools**: The agent uses one structured output tool, `FilterInterpretation`,
  to return proposed filter changes, a reply, and any clarification question.
  FastAPI uses the validated filters to search Neon PostgreSQL.

  Example output for “Find a two-bedroom in Honolulu, HI.”

  ```json
  {
    "message": "I’ll look for two-bedroom apartments in Honolulu, HI.",
    "changes": {
      "city": "Honolulu",
      "state": "HI",
      "bedrooms": [2]
    },
    "relevant": true,
    "clarification_question": null,
    "filter_evidence": [{"field": "bedrooms", "phrase": "two-bedroom"}]
  }
  ```

  An omitted field in `changes` keeps its current value. An explicit `null`
  clears that filter. [Full output schema](app/agent.py#L136)

- **Data the agent reads and writes**: The agent reads the renter's message, conversation history, current filters, and any pending draft. It returns a structured reply with proposed filter
changes. FastAPI handles database reads and saves workspace data and likes.

- **What users see**: Renters see the conversation, editable filters, and matching listings. They
can open a listing to see its details and similar apartments, or save it to
their Liked listings.

- **Embeddings**: We turn listing descriptions and amenities into vectors and
  store them in Neon. When a renter opens a listing, the app compares its
  stored vector with listings in the same city and state to show similar
  apartments.

## Architecture

### Main components

This diagram shows how the main components connect and what runs on Cloud Run.

```mermaid
flowchart LR
    Browser["Browser"] <-->|"Requests and results"| API
    subgraph CloudRun["Google Cloud Run"]
        API["FastAPI"] <-->|"Chat context and proposed filters"| Agent["Pydantic AI agent"]
    end
    Agent <-->|"Model request and reply"| LLM["LLM gateway"]
    API <-->|"Listings and saved data"| DB["Neon PostgreSQL"]
```

### How a chat search works

The renter sends a message from the browser to FastAPI. The Pydantic AI agent
packages the message, conversation history, and current filters for the model.
The agent structures the model's reply for FastAPI. The reply can propose
filter changes, ask for clarification, or flag the message as unrelated to
rentals.

FastAPI applies and validates the proposed changes. When the search is ready,
it queries Neon for matching listings and sends the results to the browser,
which displays them as cards. If the search needs clarification, the browser
shows a follow-up question.

```mermaid
sequenceDiagram
    participant B as Browser
    participant API as FastAPI on Cloud Run
    participant A as Pydantic AI agent
    participant L as Model via LLM gateway
    participant D as Neon PostgreSQL
    B->>API: Send rental message
    API->>A: Pass message, history, and filters
    A->>L: Ask for filter changes
    L-->>A: Model reply
    A-->>API: Structured reply
    alt Search is ready
        API->>D: Query with validated filters
        D-->>API: Matching listings
        API-->>B: Show filters and listing cards
    else Clarification is needed
        API-->>B: Show follow-up question
    else Message is unrelated
        API-->>B: Show reply
    end
```


## Run locally

Install the locked dependencies:

```sh
uv sync --locked --dev
```

If you do not already have a `.env`, copy `.env.example` to `.env` and fill in your
course gateway token there. Keep an existing `.env` and its token intact.

- `LLM_API_GATEWAY`: `https://128.171.10.83:9443/v1`
- `LLM_API_TOKEN`: your course token
- `LLM_MODEL`: optional; defaults to `claude-haiku-5.5`
- `LOGFIRE_TOKEN`: optional for app traces
- `DATABASE_URL`: Neon connection string for listing search and detail pages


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

Initial dataset contain 100,000 listings. The app serves **79,548 listings**, each with a stored embedding.
After Neon reported its 1 GB storage limit, we backed up the full database and
removed 20,000 listings and their embeddings. Saved searches and likes were
preserved.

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

## Known limitations

- **Listing freshness and coverage.** The app uses a historical dataset without
  property photos or links. After reaching Neon's storage limit, we removed
  20,000 listings across 21 city and state pairs. [Catalog coverage](#data)
- **Location search.** Search uses city and state. Requests like “Downtown” or
  “near campus” may need clarification because neighborhood and distance filters
  are unavailable.
- **Similar apartments.** Recommendations require stored embeddings for the
  selected listing and at least one other listing in the same city and state.
- **Chat availability.** The LLM gateway returned HTTP 429 during evaluation.
  If chat is unavailable, renters can still apply filters manually.
  [Evaluation results](docs/EVALUATIONS.md)

## Cloud Run database access

Cloud Run reads `DATABASE_URL`. Set it to reference the Secret Manager secret
containing the connection string for the `rental_app_runtime` Neon role.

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

Pydantic Evals compares models on the same 17 rental requests. Python checks
the exact filter changes, request relevance, and whether clarification was
needed. A separate judge model grades the renter-facing reply and any
follow-up question using a rubric.

Set `LLM_JUDGE_MODEL` in your local `.env` with the course gateway settings.
Set `LOGFIRE_TOKEN` to inspect the runs in Logfire. Choose a new output
directory each time.

```sh
uv run --locked python -m evals.rental_filters --output-dir eval-results/my-comparison
```

[Results from the baseline and candidate evaluation](docs/EVALUATIONS.md)
