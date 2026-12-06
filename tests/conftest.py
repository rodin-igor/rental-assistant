"""Keep every automated test disconnected from real models."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.models import override_allow_model_requests
from pydantic_ai.models.test import TestModel

from app import listings
from app.agent import Listing, PageSize, SearchFilters, model_dependency
from app.main import app


@pytest.fixture(autouse=True)
def deny_real_model_requests(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("LOGFIRE_TOKEN", "")
    with override_allow_model_requests(False):
        yield


@pytest.fixture
def no_listing_matches(monkeypatch: pytest.MonkeyPatch) -> None:
    def find(filters: SearchFilters, page: int, page_size: PageSize) -> list[Listing]:
        return []

    def get(listing_id: str) -> Listing | None:
        return None

    def similar(selected: Listing) -> listings.SimilarityResults:
        return listings.SimilarityResults(matches=[], points=[])

    monkeypatch.setattr(listings, "find_listings", find)
    monkeypatch.setattr(listings, "get_listing", get)
    monkeypatch.setattr(listings, "similar_listings", similar)


@pytest.fixture
def test_model() -> TestModel:
    return TestModel(custom_output_args={"message": "Filters updated.", "changes": {}})


@pytest.fixture
def model_client(test_model: TestModel) -> Iterator[TestClient]:
    app.dependency_overrides[model_dependency] = lambda: test_model
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def client(model_client: TestClient, no_listing_matches: None) -> TestClient:
    return model_client
