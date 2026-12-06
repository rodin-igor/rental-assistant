"""Request-level behavior through real routes, rules, and a TestModel agent."""

from collections.abc import Mapping

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.models.test import TestModel

from app import listings
from app.agent import Listing, model_dependency
from app.main import app


@pytest.fixture
def listing_catalog_client(model_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Keep the real listing-query builder and supply a small catalog at its I/O boundary."""
    matching = Listing(
        id="at-lower-cap", title="Honolulu apartment", description=None,
        city="Honolulu", state="HI", bedrooms=2, monthly_rent=2200,
        dogs_allowed=True, amenities=["parking"],
    )
    catalog = [
        matching,
        matching.model_copy(update={"id": "at-original-cap", "monthly_rent": 2500}),
        matching.model_copy(update={"id": "over-budget", "monthly_rent": 2501}),
        matching.model_copy(update={"id": "unknown-dogs", "dogs_allowed": None}),
        matching.model_copy(update={"id": "no-dogs", "dogs_allowed": False}),
        matching.model_copy(update={"id": "different-bedrooms", "bedrooms": 1}),
        matching.model_copy(update={"id": "different-city", "city": "Pearl City"}),
    ]

    def read(query: str, params: Mapping[str, object]) -> list[dict[str, object]]:
        for predicate in (
            "state = %(state)s",
            "lower(city) = lower(%(city)s)",
            "bedrooms = ANY(%(bedrooms)s::integer[])",
            "monthly_rent <= %(max_rent)s",
            "dogs_allowed = %(dogs)s",
        ):
            assert predicate in query
        budget, bedrooms = params["max_rent"], params["bedrooms"]
        assert isinstance(budget, str)
        assert isinstance(bedrooms, list)
        return [
            row.model_dump() for row in catalog
            if row.city == params["city"] and row.state == params["state"]
            and row.bedrooms in bedrooms and row.monthly_rent <= float(budget)
            and row.dogs_allowed is params["dogs"]
        ]

    monkeypatch.setattr(listings, "_read", read)
    return model_client


def test_budget_follow_up_preserves_other_requirements(
    listing_catalog_client: TestClient, test_model: TestModel,
) -> None:
    test_model.custom_output_args = {
        "message": "Budget updated.", "changes": {"max_monthly_rent": 2200},
        "filter_evidence": [
            {"field": "max_monthly_rent", "phrase": "$2,200"},
            {"field": "max_monthly_rent", "phrase": "$2,500"},
            {"field": "city", "phrase": "Lower"},
        ],
    }

    original_filters = {
        "city": "Honolulu", "state": "HI", "bedrooms": [2],
        "max_monthly_rent": 2500, "dogs_allowed": True, "amenities": ["parking"],
    }
    initial = listing_catalog_client.post("/filters/apply", json={"filters": original_filters})
    assert initial.status_code == 200
    assert [row["id"] for row in initial.json()["listings"]] == ["at-lower-cap", "at-original-cap"]

    response = listing_catalog_client.post("/search", json={
        "message": "Lower my budget to $2,200.",
        "filters": initial.json()["filters"],
    })

    assert response.status_code == 200
    body = response.json()
    assert body["filters"] == {
        "city": "Honolulu", "state": "HI", "bedrooms": [2],
        "max_monthly_rent": 2200, "dogs_allowed": True,
        "cats_allowed": None, "amenities": ["parking"],
    }
    assert body["clarification_question"] is None
    assert [row["id"] for row in body["listings"]] == ["at-lower-cap"]
    assert body.get("search_performed") is True
    assert body["filter_evidence"] == [{"field": "max_monthly_rent", "phrase": "$2,200"}]


def test_honolulu_search_returns_only_matching_listings(
    listing_catalog_client: TestClient, test_model: TestModel,
) -> None:
    criteria = {
        "city": "Honolulu", "state": "HI", "bedrooms": [2],
        "max_monthly_rent": 2500, "dogs_allowed": True,
    }
    test_model.custom_output_args = {"message": "Filters updated.", "changes": criteria}

    response = listing_catalog_client.post("/search", json={
        "message": "Find a two-bedroom apartment in Honolulu, HI, at or below $2,500 that allows dogs.",
    })

    assert response.status_code == 200
    result = response.json()
    assert result["filters"] == {**criteria, "cats_allowed": None, "amenities": []}
    assert result["search_performed"] is True
    assert [row["id"] for row in result["listings"]] == ["at-lower-cap", "at-original-cap"]


def test_explicit_budget_removal_is_applied(client: TestClient, test_model: TestModel) -> None:
    test_model.custom_output_args = {
        "message": "Budget removed.", "changes": {"max_monthly_rent": None}
    }

    response = client.post("/search", json={
        "message": "Remove my budget limit.",
        "filters": {"city": "Honolulu", "state": "HI", "max_monthly_rent": 2500},
    })

    assert response.status_code == 200
    assert response.json()["filters"]["max_monthly_rent"] is None


def test_greeting_does_not_apply_filters_or_run_search(
    client: TestClient, test_model: TestModel
) -> None:
    test_model.custom_output_args = {"message": "Hi! How can I help?", "changes": {}}
    response = client.post("/search", json={
        "message": "Hi",
        "filters": {"city": "Austin", "state": "TX"},
    })
    assert response.status_code == 200
    assert response.json()["message"] == "Hi! How can I help?"
    assert response.json()["filters"]["city"] == "Austin"
    assert response.json()["search_performed"] is False
    assert response.json().get("filters_updated") is False


def test_manual_filters_reject_unsupported_neighborhood(client: TestClient) -> None:
    response = client.post(
        "/filters/apply",
        json={"filters": {"city": "Honolulu", "state": "HI", "neighborhood": "Downtown"}},
    )
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "filters", "neighborhood"]


def test_manual_search_accepts_multiple_bedroom_choices(client: TestClient) -> None:
    response = client.post("/filters/apply", json={
        "filters": {"city": "Austin", "state": "TX", "bedrooms": [2, 3, 4]},
    })
    assert response.status_code == 200
    assert response.json()["filters"]["bedrooms"] == [2, 3, 4]
    assert response.json()["search_performed"] is True


@pytest.mark.parametrize(
    ("state", "code"),
    [("Hawaii", "HI"), ("Hawaiʻi", "HI"), (" hi ", "HI"), ("new   york", "NY")],
)
def test_apply_normalizes_state_names_and_abbreviations(
    client: TestClient, state: str, code: str
) -> None:
    response = client.post("/filters/apply", json={"filters": {"city": "Example City", "state": state}})
    assert response.status_code == 200
    assert response.json()["filters"]["state"] == code


def test_neighborhood_request_keeps_draft_until_location_is_supplied(
    client: TestClient, test_model: TestModel
) -> None:
    test_model.custom_output_args = {
        "message": "I need a location.",
        "changes": {"bedrooms": [2], "dogs_allowed": True},
    }

    first = client.post("/search", json={"message": "Two bedrooms in Downtown, dogs allowed."})

    assert first.status_code == 200
    draft = first.json()
    assert draft["clarification_question"]
    assert draft.get("search_performed") is False
    assert draft["filters"]["city"] is None
    test_model.custom_output_args = {
        "message": "Location completed.", "changes": {"city": "Honolulu", "state": "HI"}
    }
    second = client.post("/search", json={
        "message": "Honolulu, HI.",
        "draft_filters": draft["filters"],
        "clarification_question": draft["clarification_question"],
    })

    assert second.status_code == 200
    body = second.json()
    assert body["clarification_question"] is None
    assert body["filters"]["bedrooms"] == [2]
    assert "neighborhood" not in body["filters"]
    assert body["filters"]["dogs_allowed"] is True


def test_unrelated_message_cannot_change_filters_or_clear_a_pending_question(
    client: TestClient, test_model: TestModel
) -> None:
    test_model.custom_output_args = {
        "message": "This app helps with rentals.",
        "relevant": False, "changes": {"city": "Seattle", "max_monthly_rent": None},
    }

    response = client.post("/search", json={
        "message": "What is the capital of France?",
        "filters": {"city": "Honolulu", "state": "HI", "max_monthly_rent": 2500},
        "draft_filters": {"city": "Honolulu", "state": "HI", "bedrooms": 2},
        "clarification_question": "What budget do you mean by cheap?",
    })

    assert response.status_code == 200
    assert response.json()["filters"]["city"] == "Honolulu"
    assert response.json()["filters"]["bedrooms"] == [2]
    assert response.json()["clarification_question"] == "What budget do you mean by cheap?"
    assert response.json().get("search_performed") is False


def test_model_ambiguity_stages_a_complete_location(client: TestClient, test_model: TestModel) -> None:
    test_model.custom_output_args = {
        "message": "Please clarify cheap.", "changes": {"amenities": ["parking"]},
        "clarification_question": "What maximum monthly rent do you mean?",
    }

    response = client.post("/search", json={
        "message": "Somewhere cheap with parking.",
        "filters": {"city": "Honolulu", "state": "HI"},
    })

    assert response.status_code == 200
    assert response.json()["clarification_question"]
    assert response.json()["filters"]["amenities"] == ["parking"]


@pytest.mark.parametrize("complete", [True, False])
def test_manual_apply_works_without_gateway_configuration_or_a_model(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, complete: bool
) -> None:
    app.dependency_overrides.pop(model_dependency, None)
    monkeypatch.delenv("LLM_API_GATEWAY", raising=False)
    monkeypatch.delenv("LLM_API_TOKEN", raising=False)
    filters = {"bedrooms": 2}
    if complete:
        filters.update(city="Honolulu", state="HI")

    response = client.post("/filters/apply", json={"filters": filters})

    assert response.status_code == 200
    assert response.json()["filters"]["bedrooms"] == [2]
    assert bool(response.json()["clarification_question"]) is not complete
    assert response.json()["listings"] == []
    assert response.json().get("search_performed") is complete


def test_empty_chat_does_not_reach_the_model(client: TestClient, test_model: TestModel) -> None:
    response = client.post("/search", json={"message": "  "})

    assert response.status_code == 422
    assert test_model.last_model_request_parameters is None


@pytest.mark.parametrize("status", [401, 429, 503])
def test_upstream_failure_is_safe_and_not_retried(client: TestClient, status: int) -> None:
    class FailingModel(TestModel):
        attempts = 0

        async def request(self, messages, model_settings, model_request_parameters):
            self.attempts += 1
            raise ModelHTTPError(status, "test", body={"private": "provider-secret"})

    failing = FailingModel()
    app.dependency_overrides[model_dependency] = lambda: failing

    response = client.post("/search", json={"message": "Find an apartment."})

    assert response.status_code == 503
    assert "provider-secret" not in response.text
    assert failing.attempts == 1


def test_invalid_model_output_returns_safe_error(client: TestClient, test_model: TestModel) -> None:
    test_model.custom_output_args = {
        "message": "Bad output.", "changes": {"bedrooms": "not-a-number"}
    }

    response = client.post("/search", json={"message": "Find an apartment."})

    assert response.status_code == 503
    assert "not-a-number" not in response.text


def test_missing_configuration_does_not_break_home_or_expose_settings(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.dependency_overrides.clear()
    monkeypatch.delenv("LLM_API_TOKEN", raising=False)

    assert client.get("/").status_code == 200
    response = client.post("/search", json={"message": "Find an apartment."})
    assert response.status_code == 503
