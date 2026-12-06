# ICS 603 workshop reference

The Module 11.0 `seminar-web` app brings the Module 9 seminar assistant into
FastAPI. Use these notes alongside the workshop source and the rental app's
[proposal](../proposal.md).

| Lesson | Local folder under `some-workshop-lessons/` |
| --- | --- |
| 11.0 Docker and Cloud Run | `ics603-docker/ics603-docker/seminar-web/` |
| 9.1 RAG in a Database | `ics603-rag-in-a-database-student/seminar-assistant/` |

## Create and call an agent

In Module 11.0, `seminar/assistant.py` defines the gateway model in
`gateway_model()`, creates the agent in `new_agent()`, and adds retrieval
tools in `build_agent()`. It sets `deps_type=RunState` so tools and output
validators can read the same per-run state through `RunContext`.
`answer_with_references()` calls `agent.run_sync(question, deps=state)`, reads
`.output`, and builds references from the passages the tools actually returned.
The FastAPI entry point is `POST /api/ask` in `app/main.py`.

Rental Assistant already creates one typed agent.
`interpret()` awaits `rental_agent.run(...)` with the selected chat model and
message history, then reads the typed `FilterInterpretation`. The service layer
applies the changes and handles
clarifications. Carry this separation forward when adding listing lookup.
Build result cards from the retrieved rows and expose the source fields a
renter can inspect. The workshop's output validator is also a reference if a
future agent feature needs to constrain citations to retrieved records.
[Rental agent](../../app/agent.py) · [Search service](../../app/service.py)

The workshop uses `LLM_BASE_URL` and `LLM_API_KEY`. Rental Assistant's existing
gateway variables are `LLM_API_GATEWAY` and `LLM_API_TOKEN`.

## Connect to PostgreSQL and use pgvector

- **Connection lifecycle.** Module 11.0's `app/library.py` keeps
  `DATABASE_URL` in a shared `Library` and opens a psycopg connection
  in `Library.connect()`. The `/api/ask` route uses
  `with lib.connect() as conn` so each request gets and closes its own
  connection. A future import can follow the separate command pattern in
  `seminar/load.py`, which uses its own connection and transaction.
- **SQL.** In `seminar/store.py`, `document_chunks()` and `stored_rows()`
  pass values to psycopg parameters. Use that pattern for app-owned listing
  queries over validated filters. The course's `query_tables` tool illustrates
  a separate design in which its agent writes a SELECT.
- **Embeddings.** `seminar/embeddings.py` batches text for the gateway's
  embeddings endpoint and counts tokens. In `seminar/store.py`,
  `load()` hashes source text together with the model, embeds changed
  chunks, checks dimensions, and writes vectors in a batch. `search_db()`
  uses pgvector's `<=>` cosine distance to find similar stored vectors.
  Rental Assistant will use this pattern on the listing detail page.
  Generate embeddings from listing descriptions and amenities in advance,
  filter candidates to the selected listing's city and state in SQL, and
  rank those candidates by cosine distance. [Project proposal](../proposal.md#searchable-text)

## Run evaluations

See `workshop/eval_tables.py` in the Module 9.1 folder. The workshop declares
named `Case` records in a Pydantic Evals `Dataset`. It checks for expected
values with `Contains` and for a required tool call with `ToolCorrectness`.
Its adapter calls the agent with a fresh `RunState` for each case. The
`dataset.evaluate_sync(...)` call labels the run, repeats each case three
times, and serializes calls because the agent shares a connection across runs.

For the rental app, use the course rubric. Start with
proposal cases that still fit and add cases for a versioned set of at least
15. Score structured output directly, such as expected changed filters and
whether clarification is required. Add an LLM judge rubric and compare its
decisions with human judgments. Run the same cases before and after changing
one factor. The results and screenshots or charts belong in
`docs/EVALUATIONS.md`. [Final Project Requirements](../12.0-Final-Project-Requirements.pdf)

Keep these live runs separate from pytest. The workshop's `FunctionModel`
tests illustrate how to exercise tool wiring using a simulated model.
Rental Assistant already uses `TestModel` and
`override_allow_model_requests(False)`. [Test setup](../../tests/conftest.py)

## Trace agent calls with Logfire

Module 11.0's `app/main.py` configures Logfire in the FastAPI lifespan via
`logfire.configure(service_name="seminar-web", send_to_logfire="if-token-present")`
and calls `logfire.instrument_pydantic_ai()`. This uses `LOGFIRE_TOKEN` when
present. In `seminar/assistant.py`, the workshop adds spans for retrieval and
SQL and records details such as hit IDs and similarity scores. The Module 9.1
eval runner uses the same instrumentation and names runs for the Logfire Evals
view.

Use the lifespan as the setup location when we wire up tracing. For a public
rental app, start with operational attributes such as result counts, latency,
and error categories. Review which prompt and result fields instrumentation
captures before enabling traces for real renter conversations.
