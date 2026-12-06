import json
from pathlib import Path

from pydantic_ai.models.test import TestModel

from app.agent import FilterChanges, FilterInterpretation, SearchRequest, interpret
from evals.rental_filters import (
    CHECK_CHANGES,
    EvalOutput,
    load_dataset,
    observe,
    write_review,
)


def test_dataset_has_named_and_typed_expected_cases() -> None:
    dataset = load_dataset()
    names = {case.name for case in dataset.cases}

    assert len(dataset.cases) >= 15
    assert len(names) == len(dataset.cases)
    for case in dataset.cases:
        assert case.name and case.inputs.message and case.expected_output is not None
        assert case.expected_output.message
        FilterChanges.model_validate(case.expected_output.changes)


def test_dataset_distinguishes_omitting_and_clearing_a_budget() -> None:
    dataset = load_dataset()
    dataset.cases = [case for case in dataset.cases if case.name == "remove-budget"]
    assert len(dataset.cases) == 1

    model = TestModel(custom_output_args={"message": "Okay.", "changes": {}})

    async def task(request: SearchRequest) -> EvalOutput:
        return observe(await interpret(request, model))

    report = dataset.evaluate_sync(task, progress=False)
    assert report.cases[0].assertions[CHECK_CHANGES].value is False

    model.custom_output_args = {
        "message": "I removed the rent limit.",
        "changes": {"max_monthly_rent": None},
    }
    report = dataset.evaluate_sync(task, progress=False)
    assert report.cases[0].assertions[CHECK_CHANGES].value is True


def test_observe_detects_clarification_and_keeps_reply() -> None:
    output = observe(
        FilterInterpretation(
            message="Where would you like to look?",
            clarification_question="Which city and state?",
            relevant=True,
        )
    )
    assert output.clarification_question == "Which city and state?"
    assert output.message == "Where would you like to look?"


def test_review_uses_a_matched_attempt_and_hides_the_judge(tmp_path: Path) -> None:
    judge = TestModel(custom_output_args={"reason": "Correct", "pass": True, "score": 1.0})
    dataset = load_dataset(judge)
    dataset.cases = [case for case in dataset.cases if case.name == "remove-budget"]
    output = EvalOutput(changes={"max_monthly_rent": None}, message="I removed the rent limit.")
    first = dataset.evaluate_sync(lambda _: output, name="baseline", repeat=2, progress=False)
    second = dataset.evaluate_sync(lambda _: output, name="candidate", repeat=2, progress=False)
    second.cases = second.cases[1:]

    write_review(tmp_path, first, second)

    review = json.loads((tmp_path / "human-review.json").read_text(encoding="utf-8"))
    key = json.loads((tmp_path / "review-key.json").read_text(encoding="utf-8"))
    assert len(review["reviews"]) == 2
    assert all(row["output"]["message"] == output.message for row in review["reviews"])
    assert all(row["human_pass"] is None for row in review["reviews"])
    assert {row["run"] for row in key.values()} == {"baseline", "candidate"}
    assert {row["case"] for row in key.values()} == {"remove-budget [2/2]"}
    assert all(row["judge_pass"] is True for row in key.values())
