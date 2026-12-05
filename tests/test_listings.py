"""Check listing routes without depending on a live database or model."""

import pytest
from fastapi.testclient import TestClient

from app import listings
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
    assert result.json()["search_performed"] is True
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
    assert client.get("/listings/missing").status_code == 404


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
