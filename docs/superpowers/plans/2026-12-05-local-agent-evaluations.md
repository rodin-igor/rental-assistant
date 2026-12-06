# Local Agent Evaluations Implementation Plan

> Use the executing-plans skill for implementation. Leave the result on a local branch for review before opening a pull request.

**Goal**

Measure rental filter interpretation reproducibly and trace it in Logfire.

**Architecture**

Use a local Pydantic Evals command with the app's `interpret()` entry point and a versioned synthetic dataset. The deployed app configures Logfire at FastAPI startup with model content excluded.


**Spec**

[Final Project Requirements](../../12.0-Final-Project-Requirements.pdf) and [LLM role and open questions](../../proposal.md).

## Dataset and criteria

- [ ] Test that the dataset has at least 15 unique cases, each with a typed request and an expected result. Test that omitting a field and clearing it with `null` produce different verdicts.
- [ ] Add `evals/rental_filters_v1.json` and its loader in `evals/rental_filters.py`. Compare changes, relevance, and the need for clarification. Provide reference guidance for the judge.
- [ ] Run the deterministic evaluator against `TestModel` through the real interpretation entry point.

## Local comparison

- [ ] Use the existing gateway client factory with an explicit model override. Load the fixed judge from `LLM_JUDGE_MODEL`.
- [ ] Implement `uv run python -m evals.rental_filters --output-dir <new-directory>`. Run the same dataset and rubric with `gpt-oss-120b` and `claude-haiku-5.5`; support equal repetitions and explicit model overrides.
- [ ] Save structured per-case results, including evaluator failures, and prepare a review worksheet with model names and judge verdicts hidden.

## Application tracing

- [ ] Test that FastAPI lifespan configures instrumentation with `include_content=False` when `LOGFIRE_TOKEN` is present. Keep automated tests disconnected from Logfire and real models.
- [ ] Enable Logfire in the app and local runner. The local runner uses versioned synthetic inputs for case-level inspection.
- [ ] Update locked dependencies, the environment template, and the proposal sections affected by these decisions.

## Evidence and review

- [ ] Run both models locally and record metrics, a case comparison, and images in `docs/EVALUATIONS.md`. Record unavailable evidence as pending.
- [ ] Ask the human reviewer to grade the same outputs and review the synthetic inputs for realism. Calculate agreement after receiving their ratings.
- [ ] Run Ruff, mypy, and pytest. Leave the branch available for user review before any pull request.
