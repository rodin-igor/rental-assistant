"""Browser workspace route contracts."""

import pytest
from fastapi.testclient import TestClient

from app import workspaces
from app.agent import Listing


def test_new_browser_has_no_saved_search(client: TestClient) -> None:
    response = client.get("/workspace")
    assert response.status_code == 200
    assert response.json() is None


def test_save_and_restore_uses_browser_cookie(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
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
    assert client.cookies[workspaces.COOKIE_NAME] == expected_token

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
