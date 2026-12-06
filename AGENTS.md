# Instructions for coding agents

Rental Assistant helps renters turn plain-English requests into editable search
filters. Renters can inspect matching listings, compare similar apartments, and
reopen saved searches and likes from the same browser workspace. The FastAPI app
runs on Cloud Run and stores data in Neon PostgreSQL.

The [proposal](docs/proposal.md) is the project spec. The
[README](README.md#architecture) shows the deployed architecture and search flow.

## Layout

- `app/main.py` defines FastAPI routes and configures Logfire tracing. The
  browser UI lives in `app/static/`.
- `app/agent.py` defines the Pydantic AI agent and its `FilterInterpretation`
  output tool. The agent proposes filter changes and has no database access.
- `app/service.py` validates and applies proposed changes, keeps incomplete
  searches as drafts, and queries listings once the search is ready. Direct
  filter edits go through the service without a model call.
- `app/rules.py` contains plain Python rules. Keep it free of FastAPI and LLM
  client dependencies.
- `app/listings.py` queries listings in Neon and ranks similar apartments in
  the same city and state using stored pgvector embeddings.
- `app/workspaces.py` saves and restores search state and likes in Postgres.
- `db/migrations/` defines the schema. `db/roles/rental_app_runtime.sql`
  defines the permissions for the Cloud Run database login.

## Model evaluations

Run live model comparisons locally with `evals/rental_filters.py`, separately
from the pytest suite. The versioned cases are in `evals/rental_filters_v1.json`.
See [EVALUATIONS.md](docs/EVALUATIONS.md) for the run command, scoring, human
review, and results.

## Commands
```bash
uv run fastapi dev app/main.py   # run the app
uv run ruff check                # lint
uv run mypy                      # check types
uv run pytest                    # run the tests
```
## Spec
- `docs/proposal.md` is the spec. When a decision
  is made in a conversation (a feature added or
  left out, a limit or value chosen, an open
  question answered), edit the section the
  decision belongs to so that it states the
  decision, in the same change, and name that
  section in the pull request Summary. Change
  only what the decision affects. Do not add a
  dated log, approval history, or status notes;
  git and `docs/superpowers/` keep the history.
- A design under `docs/superpowers/specs/` covers
  one change; `docs/proposal.md` covers the whole
  project. If the two disagree, ask before
  building.
## Rules
- Tests never call a real model. Use TestModel with
  override_allow_model_requests(False).
- Read LLM_API_TOKEN and LLM_API_GATEWAY from the
  environment. Never write a key outside .env.
- Run ruff, mypy, and pytest after every change and
  include their output. Never report done while one
  fails.
- Never weaken a check: no raised max-complexity, 
no # noqa or # type: ignore, no skipped tests.
## Changes
- Never commit to main. Make each change on its own
  branch and open a pull request with gh pr create.
  The description has a ## Summary (what changed and
  why, citing docs/proposal.md) and a ## Test plan
  checklist (checked items were run; unchecked items
  are left for the reviewer).
- When preparing, creating, or updating a pull request,
  use `.agents/skills/pr-review-diagrams/SKILL.md`.
  Include its Diagram section before the Test plan
  to explain the changed flow or structure.
- After pushing, run gh pr checks --watch and report
  the result.
-  Never merge a pull request. The person merges
  after reviewing it.
