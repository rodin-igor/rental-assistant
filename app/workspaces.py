"""Store browser search snapshots and their ordered results in PostgreSQL."""

import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from secrets import token_urlsafe
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, field_validator

from app.agent import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    ConversationEntry,
    Listing,
    PageInfo,
    SearchFilters,
    SearchQuery,
)
from app.listings import LISTING_FIELDS, search_query

COOKIE_NAME = "rental_workspace"
COOKIE_MAX_AGE = 30 * 24 * 60 * 60
LATEST_WORKSPACE_SEARCH = """
    FROM public.workspaces AS workspace
    JOIN public.saved_searches AS searches ON searches.workspace_id = workspace.id
    WHERE workspace.token_hash = %s
    ORDER BY searches.id DESC
    LIMIT 1
"""


class WorkspaceSnapshot(BaseModel):
    applied_filters: SearchFilters
    draft_filters: SearchFilters | None = None
    clarification_question: str | None = None
    history: list[ConversationEntry] = Field(default_factory=list)
    listing_ids: list[str] | None = Field(default=None, max_length=MAX_PAGE_SIZE)
    page: PageInfo | None = None

    @field_validator("listing_ids")
    @classmethod
    def unique_listing_ids(cls, ids: list[str] | None) -> list[str] | None:
        if ids is not None and len(ids) != len(set(ids)):
            raise ValueError("Listing IDs must be unique.")
        return ids


class RestoredWorkspace(WorkspaceSnapshot):
    listings: list[Listing] = Field(default_factory=list)
    search_query: SearchQuery | None = None


class WorkspaceUnavailableError(RuntimeError):
    """A user-facing error for workspace storage failures."""


@contextmanager
def _connection() -> Iterator[psycopg.Connection[dict[str, Any]]]:
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise WorkspaceUnavailableError("Saved search storage is not configured.")
    try:
        with psycopg.connect(
            database_url, connect_timeout=5, row_factory=dict_row
        ) as connection:
            connection.execute("SET LOCAL statement_timeout = '10s'")
            yield connection
    except psycopg.Error:
        raise WorkspaceUnavailableError("Saved searches are temporarily unavailable.") from None


def _token_hash(token: str | None) -> bytes | None:
    if token is None or re.fullmatch(r"[A-Za-z0-9_-]{43}", token) is None:
        return None
    return sha256(token.encode("ascii")).digest()


def load_workspace(token: str | None) -> RestoredWorkspace | None:
    token_hash = _token_hash(token)
    if token_hash is None:
        return None
    with _connection() as connection:
        search = connection.execute(
            "SELECT searches.id, searches.filters, searches.conversation " + LATEST_WORKSPACE_SEARCH,
            (token_hash,),
        ).fetchone()
        if search is None:
            return None
        state = dict(search["filters"])
        performed = state.pop("search_performed", False)
        rows = connection.execute(
            LISTING_FIELDS + """
            JOIN public.saved_search_results AS saved ON saved.listing_id = listings.id
            WHERE saved.search_id = %s
            ORDER BY saved.position
            """,
            (search["id"],),
        )
        restored = [Listing.model_validate(row) for row in rows]
        if performed and state.get("page") is None:
            state["page"] = PageInfo(
                page=1, page_size=DEFAULT_PAGE_SIZE, has_next=len(restored) > DEFAULT_PAGE_SIZE
            )
            restored = restored[:DEFAULT_PAGE_SIZE]
        snapshot = RestoredWorkspace.model_validate({
            **state, "history": search["conversation"], "listings": restored,
            "listing_ids": [listing.id for listing in restored] if performed else None,
        })
        if snapshot.page is not None:
            snapshot.search_query = search_query(snapshot.applied_filters, snapshot.page)
        return snapshot


def load_applied_filters(token: str | None) -> SearchFilters | None:
    token_hash = _token_hash(token)
    if token_hash is None:
        return None
    with _connection() as connection:
        row = connection.execute(
            "SELECT searches.filters -> 'applied_filters' AS applied_filters " + LATEST_WORKSPACE_SEARCH,
            (token_hash,),
        ).fetchone()
    if row is None or row["applied_filters"] is None:
        return None
    return SearchFilters.model_validate(row["applied_filters"])


def save_workspace(token: str | None, snapshot: WorkspaceSnapshot) -> str:
    """Write a snapshot and the ordered listing references in one transaction."""
    with _connection() as connection:
        workspace = connection.execute(
            "SELECT id FROM public.workspaces WHERE token_hash = %s FOR UPDATE",
            (_token_hash(token),),
        ).fetchone()
        if workspace is None:
            token = token_urlsafe(32)
            workspace = connection.execute(
                "INSERT INTO public.workspaces (token_hash) VALUES (%s) RETURNING id",
                (_token_hash(token),),
            ).fetchone()
        assert workspace is not None and token is not None
        state = snapshot.model_dump(mode="json", exclude={"history", "listing_ids"})
        state["search_performed"] = snapshot.listing_ids is not None
        conversation = [entry.model_dump(mode="json") for entry in snapshot.history]
        prompt = next(
            (entry.content for entry in reversed(snapshot.history) if entry.role == "user"), None
        )
        search = connection.execute(
            """
            INSERT INTO public.saved_searches (workspace_id, original_prompt, filters, conversation)
            VALUES (%s, %s, %s, %s)
            RETURNING id
            """,
            (workspace["id"], prompt, Jsonb(state), Jsonb(conversation)),
        ).fetchone()
        assert search is not None
        if snapshot.listing_ids:
            connection.execute(
                """
                INSERT INTO public.saved_search_results (search_id, listing_id, position)
                SELECT %s, ids.listing_id, ids.position
                FROM unnest(%s::text[]) WITH ORDINALITY AS ids(listing_id, position)
                """,
                (search["id"], snapshot.listing_ids),
            )
        return token
