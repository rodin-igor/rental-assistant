"""Check listing routes without depending on a live database or model."""

import pytest
from fastapi.testclient import TestClient

from app import listings, workspaces
from app.agent import Listing, PageSize, SearchFilters


@pytest.fixture
def example_listing() -> Listing:
    return Listing(
        id="101", title="<Balcony>", description="Laundry <script>alert(1)</script>",
        city="Austin", state="TX", monthly_rent=2000, bedrooms=2,
        dogs_allowed=True, amenities=["Laundry"], source="Imported records",
    )


def test_apply_returns_listings_and_keeps_drafts_off_database(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, example_listing: Listing
) -> None:
    searches = []

    def find(filters: SearchFilters, page: int, page_size: PageSize) -> list[Listing]:
        searches.append(filters)
        return [example_listing]

    monkeypatch.setattr(listings, "find_listings", find)
    draft = client.post("/filters/apply", json={"filters": {"city": "Austin"}})
    result = client.post(
        "/filters/apply",
        json={"filters": {"city": "Austin", "state": "TX", "max_monthly_rent": 2200}},
    )
    assert draft.json()["search_performed"] is False
    assert draft.json()["search_query"] is None
    assert result.json()["search_performed"] is True
    assert result.json()["search_query"]["parameters"]["max_rent"] == "2200.0"
    assert result.json()["page"] == {"page": 1, "page_size": 10, "has_next": False}
    assert [row["id"] for row in result.json()["listings"]] == ["101"]
    assert [filters.max_monthly_rent for filters in searches] == [2200]


def test_listing_detail_escapes_listing_content_and_handles_missing_record(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, example_listing: Listing
) -> None:
    monkeypatch.setattr(listings, "get_listing", {"101": example_listing}.get)

    detail = client.get("/listings/101")
    assert detail.status_code == 200
    assert "&lt;Balcony&gt;" in detail.text
    assert "&lt;script&gt;" in detail.text
    assert "<script>" not in detail.text
    assert "Imported records" in detail.text
    assert 'data-like-id="101"' in detail.text
    assert "Similar apartments" in detail.text
    assert "No similar apartments are available" in detail.text
    assert client.get("/listings/missing").status_code == 404


def test_detail_links_recommendations_and_explains_filter_differences(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, example_listing: Listing
) -> None:
    match = example_listing.model_copy(update={
        "id": "102", "title": "<Private patio>", "monthly_rent": 2350,
        "bedrooms": 1, "dogs_allowed": None,
    })
    monkeypatch.setattr(listings, "get_listing", {"101": example_listing}.get)
    related = listings.SimilarityResults(
        matches=[match],
        points=[
            listings.SimilarityPoint(id="102", monthly_rent=2350, bedrooms=1, bathrooms=1.25, score=0.925),
            listings.SimilarityPoint(id="103", monthly_rent=2450, score=0.891),
        ],
    )
    monkeypatch.setattr(listings, "similar_listings", lambda listing: related)
    monkeypatch.setattr(workspaces, "load_applied_filters", lambda token: SearchFilters(
        max_monthly_rent=2200, bedrooms=[2], dogs_allowed=True,
    ))
    detail = client.get("/listings/101")
    assert detail.status_code == 200
    assert 'href="/listings/102">&lt;Private patio&gt;' in detail.text
    assert "Both list Laundry" in detail.text
    assert "$150.00 above your budget" in detail.text
    assert "Outside your bedroom choices" in detail.text
    assert "Dogs: unknown" in detail.text
    assert 'class="listing-card"' in detail.text
    assert "Cosine similarity 0.925" in detail.text
    assert 'class="plot-recommendation"' in detail.text
    assert 'class="plot-candidate"' in detail.text
    assert detail.text.count('class="similarity-figure"') == 1
    assert detail.text.count("Vertical axis") == 1
    assert 'data-plot-chart="monthly_rent"' in detail.text
    assert 'data-plot-template="bedrooms"' in detail.text
    assert 'data-plot-template="square_feet"' in detail.text
    assert 'data-plot-template="bathrooms"' in detail.text
    assert ">1.25</text>" in detail.text
    assert "No square footage is available for these listings." in detail.text


def test_similar_listings_requests_six_ranked_cards(
    monkeypatch: pytest.MonkeyPatch, example_listing: Listing
) -> None:
    def read(query: str, params: dict[str, object]) -> list[dict[str, object]]:
        assert params["limit"] == 6
        assert params["id"] == example_listing.id
        return []

    monkeypatch.setattr(listings, "_read", read)
    assert not listings.similar_listings(example_listing).matches


def test_database_unavailable_returns_safe_error(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def find(filters: SearchFilters, page: int, page_size: PageSize) -> list[Listing]:
        raise listings.ListingsUnavailableError("Listings are temporarily unavailable.")

    monkeypatch.setattr(listings, "find_listings", find)
    response = client.post("/filters/apply", json={"filters": {"city": "Austin", "state": "TX"}})
    assert response.status_code == 503
    assert response.json() == {"detail": "Listings are temporarily unavailable."}


def test_page_requests_reject_unsupported_page_sizes(client: TestClient) -> None:
    response = client.post("/listings/page", json={
        "filters": {"city": "Austin", "state": "TX"},
        "page": 2,
        "page_size": 25,
    })
    assert response.status_code == 422


def test_browse_uses_saved_filters_and_reports_next_page(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, example_listing: Listing
) -> None:
    def find(filters: SearchFilters, page: int, page_size: PageSize) -> list[Listing]:
        assert (filters.city, filters.state, filters.dogs_allowed) == ("Austin", "TX", True)
        assert (page, page_size) == (2, 20)
        return [example_listing.model_copy(update={"id": str(i)}) for i in range(21)]

    monkeypatch.setattr(listings, "find_listings", find)
    response = client.post("/listings/page", json={
        "filters": {"city": "Austin", "state": "TX", "dogs_allowed": True},
        "page": 2, "page_size": 20,
    })
    assert response.status_code == 200
    assert len(response.json()["listings"]) == 20
    assert response.json()["page"] == {"page": 2, "page_size": 20, "has_next": True}
    assert response.json()["filters_updated"] is False
    query = response.json()["search_query"]
    assert query["sql"] == listings.SEARCH_SQL.strip()
    assert query["parameters"] == {
        "city": "Austin", "state": "TX", "bedrooms": [], "max_rent": None,
        "dogs": True, "cats": None, "amenities": [], "limit": 21, "offset": 20,
    }
