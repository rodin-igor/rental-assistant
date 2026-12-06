"""Browser workspace route contracts."""

from contextlib import nullcontext
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from psycopg.errors import ForeignKeyViolation
from psycopg.pq import DiagnosticField
from pydantic_ai.models.test import TestModel

from app import listings, workspaces
from app.agent import Listing, PageSize, SearchFilters


def test_new_browser_has_no_saved_search(client: TestClient) -> None:
    response = client.get("/workspace")
    assert response.status_code == 200
    assert response.json() is None


@pytest.fixture
def workspace_storage(monkeypatch: pytest.MonkeyPatch) -> str:
    saved: dict[str, workspaces.WorkspaceSnapshot] = {}
    expected_token = "a" * 43

    def save(token: str | None, snapshot: workspaces.WorkspaceSnapshot) -> str:
        assert token in (None, expected_token)
        saved[expected_token] = snapshot
        return expected_token

    def load(token: str | None) -> workspaces.RestoredWorkspace | None:
        if token is None or token not in saved:
            return None
        return workspaces.RestoredWorkspace.model_validate(saved[token].model_dump())

    monkeypatch.setattr(workspaces, "save_workspace", save)
    monkeypatch.setattr(workspaces, "load_workspace", load)
    return expected_token


def test_save_and_restore_uses_browser_cookie(client: TestClient, workspace_storage: str) -> None:
    snapshot = {
        "applied_filters": {"city": "Austin", "state": "TX"},
        "draft_filters": {"city": "Honolulu", "bedrooms": 2},
        "clarification_question": "Which state?",
        "history": [{"role": "user", "content": "Two bedrooms in Honolulu"}],
        "listing_ids": [],
        "page": {"page": 2, "page_size": 20, "has_next": False},
    }
    write = client.put("/workspace", json=snapshot)
    assert write.status_code == 204
    assert "HttpOnly" in write.headers["set-cookie"]
    assert "SameSite=lax" in write.headers["set-cookie"]
    assert client.cookies[workspaces.COOKIE_NAME] == workspace_storage

    restored = client.get("/workspace")
    assert restored.headers["cache-control"] == "no-store"
    assert restored.json()["applied_filters"]["city"] == "Austin"
    assert restored.json()["draft_filters"]["bedrooms"] == [2]
    assert restored.json()["clarification_question"] == "Which state?"
    assert restored.json()["history"][0]["content"] == "Two bedrooms in Honolulu"
    assert restored.json()["listing_ids"] == []
    assert restored.json()["page"] == snapshot["page"]
    client.cookies.clear()
    assert client.get("/workspace").json() is None


def test_likes_follow_the_workspace_cookie(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    listing = Listing(
        id="1", title="Apartment", description=None, city="Honolulu", state="HI",
        monthly_rent=2000, bedrooms=1,
    )
    token = "L" * 43
    saved: set[str] = set()

    def set_like(current: str | None, listing_id: str, liked: bool) -> str | None:
        assert current is None or current == token
        if liked:
            saved.add(listing_id)
        else:
            saved.discard(listing_id)
        return token

    def load(current: str | None) -> list[Listing]:
        return [listing] if current == token and listing.id in saved else []

    monkeypatch.setattr(workspaces, "set_liked_listing", set_like)
    monkeypatch.setattr(workspaces, "load_liked_listings", load)

    assert 'href="/liked-listings"' in client.get("/").text
    assert client.get("/liked-listings").status_code == 200
    assert client.get("/likes").json() == []
    write = client.put("/likes/1", json={"liked": True})
    assert write.status_code == 204
    assert client.cookies[workspaces.COOKIE_NAME] == token
    assert "HttpOnly" in write.headers["set-cookie"]
    assert "SameSite=lax" in write.headers["set-cookie"]
    assert [row["id"] for row in client.get("/likes").json()] == ["1"]
    assert client.put("/likes/1", json={"liked": False}).status_code == 204
    assert client.get("/likes").json() == []


def test_anonymous_likes_are_empty_without_a_workspace(client: TestClient) -> None:
    response = client.get("/likes")
    assert response.status_code == 200
    assert response.json() == []
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("listing_exists", [True, False])
def test_like_uses_listing_foreign_key(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, listing_exists: bool
) -> None:
    connection = Mock()
    token = "L" * 43

    def execute(query: str, params: tuple[int, str]) -> None:
        assert query.lstrip().startswith("INSERT INTO public.liked_listings")
        assert params == (1, "listing-1")
        if not listing_exists:
            raise ForeignKeyViolation(
                info={DiagnosticField.CONSTRAINT_NAME: b"liked_listings_listing_id_fkey"}
            )

    connection.execute.side_effect = execute
    monkeypatch.setattr(workspaces, "_connection", lambda: nullcontext(connection))
    monkeypatch.setattr(workspaces, "_workspace_for_update", Mock(return_value=(1, token)))

    response = client.put("/likes/listing-1", json={"liked": True})

    assert response.status_code == (204 if listing_exists else 404)
    assert client.cookies.get(workspaces.COOKIE_NAME) == (token if listing_exists else None)


def test_missing_location_preserves_saved_search_until_clarified(
    client: TestClient,
    test_model: TestModel,
    monkeypatch: pytest.MonkeyPatch,
    workspace_storage: str,
) -> None:
    previous = Listing(
        id="austin-1", title="Austin apartment", description=None,
        city="Austin", state="TX", monthly_rent=2000, bedrooms=1,
    )
    matching = Listing(
        id="honolulu-2", title="Honolulu apartment", description=None,
        city="Honolulu", state="HI", monthly_rent=2300, bedrooms=2, dogs_allowed=True,
    )
    searches: list[SearchFilters] = []

    def find(filters: SearchFilters, page: int, page_size: PageSize) -> list[Listing]:
        searches.append(filters)
        return [previous] if filters.city == "Austin" else [matching]

    monkeypatch.setattr(listings, "find_listings", find)
    applied = client.post("/filters/apply", json={
        "filters": {"city": "Austin", "state": "TX", "bedrooms": [1]},
    }).json()
    saved = {
        "applied_filters": applied["filters"],
        "listing_ids": [item["id"] for item in applied["listings"]],
        "page": applied["page"],
    }
    assert client.put("/workspace", json=saved).status_code == 204
    assert client.cookies[workspaces.COOKIE_NAME] == workspace_storage

    test_model.custom_output_args = {
        "message": "Downtown is a neighborhood.",
        "changes": {"city": None, "state": None, "bedrooms": [2], "dogs_allowed": True},
    }
    draft_response = client.post("/search", json={
        "message": "Find a two-bedroom in Downtown that allows dogs.",
        "filters": saved["applied_filters"],
    })
    assert draft_response.status_code == 200
    draft = draft_response.json()
    assert draft["clarification_question"] == "Please provide the city and state for your rental search."
    assert draft["search_performed"] is False
    assert draft["listings"] == []
    assert [filters.city for filters in searches] == ["Austin"]
    restored = client.get("/workspace").json()
    assert restored["applied_filters"] == saved["applied_filters"]
    assert restored["listing_ids"] == ["austin-1"]

    test_model.custom_output_args = {
        "message": "I updated the location.",
        "changes": {"city": "Honolulu", "state": "HI"},
    }
    completed = client.post("/search", json={
        "message": "Honolulu, HI.",
        "filters": restored["applied_filters"],
        "draft_filters": draft["filters"],
        "clarification_question": draft["clarification_question"],
    })
    assert completed.status_code == 200
    result = completed.json()
    assert result["clarification_question"] is None
    assert result["search_performed"] is True
    assert [row["id"] for row in result["listings"]] == ["honolulu-2"]
    assert searches[-1] == SearchFilters(city="Honolulu", state="HI", bedrooms=[2], dogs_allowed=True)
    assert [filters.city for filters in searches] == ["Austin", "Honolulu"]
