"""Read listing records from PostgreSQL without involving the chat model."""

import os
from collections.abc import Mapping
from textwrap import dedent
from typing import Any, LiteralString

import psycopg
from psycopg.rows import dict_row
from pydantic import BaseModel

from app.agent import Listing, PageInfo, PageSize, SearchFilters, SearchQuery

EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536
SIMILAR_LIMIT = 6
SIMILARITY_PLOT_LIMIT = 600

LISTING_FIELDS = """
    SELECT id, title, description, city, state, monthly_rent, bedrooms,
           bathrooms, square_feet, address, source, dogs_allowed, cats_allowed,
           amenities, latitude, longitude
    FROM public.listings
"""
SEARCH_SQL = dedent(LISTING_FIELDS + """
    WHERE state = %(state)s AND lower(city) = lower(%(city)s)
      AND (cardinality(%(bedrooms)s::integer[]) = 0 OR bedrooms = ANY(%(bedrooms)s::integer[]))
      AND (%(max_rent)s::numeric IS NULL OR monthly_rent <= %(max_rent)s)
      AND (%(dogs)s::boolean IS NULL OR dogs_allowed = %(dogs)s)
      AND (%(cats)s::boolean IS NULL OR cats_allowed = %(cats)s)
      AND NOT EXISTS (
          SELECT 1 FROM unnest(%(amenities)s::text[]) AS requested(term)
          WHERE strpos(lower(coalesce(description, '')), lower(requested.term)) = 0
            AND NOT EXISTS (
                SELECT 1 FROM unnest(listings.amenities) AS stored(amenity)
                WHERE strpos(lower(stored.amenity), lower(requested.term)) > 0
            )
      )
    ORDER BY monthly_rent, id
    LIMIT %(limit)s OFFSET %(offset)s
""").strip()


class SimilarityPoint(BaseModel):
    id: str
    monthly_rent: float
    score: float
    bedrooms: int | None = None
    bathrooms: float | None = None
    square_feet: int | None = None


class SimilarityResults(BaseModel):
    matches: list[Listing]
    points: list[SimilarityPoint]


class ListingsUnavailableError(RuntimeError):
    """A safe error for database configuration and connection failures."""


def _read(query: LiteralString, params: Mapping[str, object]) -> list[dict[str, Any]]:
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise ListingsUnavailableError("Listing search is not configured.")
    try:
        with psycopg.connect(
            database_url, connect_timeout=5, row_factory=dict_row
        ) as connection:
            connection.execute("SET LOCAL statement_timeout = '10s'")
            cursor = connection.execute(query, params)
            return cursor.fetchall()
    except psycopg.Error:
        raise ListingsUnavailableError("Listings are temporarily unavailable. Please try again.") from None


def search_query(filters: SearchFilters, page: PageInfo) -> SearchQuery:
    """Reconstruct the query for a completed search, including a restored page."""
    return SearchQuery(
        sql=SEARCH_SQL,
        parameters=dict(_search_parameters(filters, page.page, page.page_size)),
    )


def _search_parameters(
    filters: SearchFilters, page: int, page_size: PageSize
) -> dict[str, str | list[int] | list[str] | bool | int | None]:
    budget = filters.max_monthly_rent
    return {
        "city": (filters.city or "").strip(),
        "state": (filters.state or "").strip().upper(),
        "bedrooms": filters.bedrooms,
        "max_rent": str(budget) if budget is not None else None,
        "dogs": filters.dogs_allowed,
        "cats": filters.cats_allowed,
        "amenities": [term.strip() for term in filters.amenities if term.strip()],
        "limit": page_size + 1,
        "offset": (page - 1) * page_size,
    }


def find_listings(filters: SearchFilters, page: int, page_size: PageSize) -> list[Listing]:
    rows = _read(SEARCH_SQL, _search_parameters(filters, page, page_size))
    return [Listing.model_validate(row) for row in rows]


def get_listing(listing_id: str) -> Listing | None:
    matches = _read(LISTING_FIELDS + " WHERE id = %(id)s", {"id": listing_id})
    return Listing.model_validate(matches[0]) if matches else None


def similar_listings(selected: Listing) -> SimilarityResults:
    rows = _read(
        """
        WITH anchor AS (
            SELECT embedding FROM public.listing_embeddings
            WHERE listing_id = %(id)s AND embedding_model = %(model)s
              AND vector_dims(embedding) = %(dimensions)s
        ), closest AS (
            SELECT listing.id, listing.monthly_rent, listing.bedrooms, listing.bathrooms,
                   listing.square_feet, candidate.embedding <=> anchor.embedding AS distance
            FROM public.listings AS listing
            JOIN public.listing_embeddings AS candidate ON candidate.listing_id = listing.id
            CROSS JOIN anchor
            WHERE listing.id <> %(id)s
              AND listing.state = %(state)s AND lower(listing.city) = lower(%(city)s)
              AND candidate.embedding_model = %(model)s
              AND vector_dims(candidate.embedding) = %(dimensions)s
            ORDER BY distance, listing.id
            LIMIT %(plot_limit)s
        ), ranked AS (
            SELECT *, row_number() OVER (ORDER BY distance, id) AS rank
            FROM closest
        )
        SELECT ranked.id, ranked.monthly_rent, ranked.bedrooms, ranked.bathrooms,
               ranked.square_feet, 1 - ranked.distance AS score,
               to_jsonb(listing) AS listing
        FROM ranked
        LEFT JOIN public.listings AS listing ON listing.id = ranked.id AND ranked.rank <= %(limit)s
        ORDER BY ranked.rank
        """,
        {
            "id": selected.id,
            "state": selected.state,
            "city": selected.city,
            "model": EMBEDDING_MODEL,
            "dimensions": EMBEDDING_DIMENSIONS,
            "limit": SIMILAR_LIMIT,
            "plot_limit": SIMILARITY_PLOT_LIMIT,
        },
    )
    return SimilarityResults(
        matches=[Listing.model_validate(row["listing"]) for row in rows if row["listing"] is not None],
        points=[SimilarityPoint.model_validate(row) for row in rows],
    )
