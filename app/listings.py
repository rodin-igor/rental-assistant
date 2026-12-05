"""Read listing records from PostgreSQL without involving the chat model."""

import os
from collections.abc import Mapping
from decimal import Decimal
from typing import LiteralString

import psycopg
from psycopg.rows import dict_row

from app.agent import Listing, PageSize, SearchFilters

EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536
SIMILAR_LIMIT = 5

LISTING_FIELDS = """
    SELECT id, title, description, city, state, monthly_rent, bedrooms,
           bathrooms, square_feet, address, source, dogs_allowed, cats_allowed,
           amenities, latitude, longitude
    FROM public.listings
"""
SEARCH_SQL = LISTING_FIELDS + """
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
"""


class ListingsUnavailableError(RuntimeError):
    """A safe error for database configuration and connection failures."""


def _read(query: LiteralString, params: Mapping[str, object]) -> list[Listing]:
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise ListingsUnavailableError("Listing search is not configured.")
    try:
        with psycopg.connect(
            database_url, connect_timeout=5, row_factory=dict_row
        ) as connection:
            connection.execute("SET LOCAL statement_timeout = '10s'")
            cursor = connection.execute(query, params)
            return [Listing.model_validate(row) for row in cursor]
    except psycopg.Error:
        raise ListingsUnavailableError("Listings are temporarily unavailable. Please try again.") from None


def find_listings(filters: SearchFilters, page: int, page_size: PageSize) -> list[Listing]:
    budget = filters.max_monthly_rent
    return _read(SEARCH_SQL, {
        "city": (filters.city or "").strip(),
        "state": (filters.state or "").strip().upper(),
        "bedrooms": filters.bedrooms,
        "max_rent": Decimal(str(budget)) if budget is not None else None,
        "dogs": filters.dogs_allowed,
        "cats": filters.cats_allowed,
        "amenities": [term.strip() for term in filters.amenities if term.strip()],
        "limit": page_size + 1,
        "offset": (page - 1) * page_size,
    })


def get_listing(listing_id: str) -> Listing | None:
    matches = _read(LISTING_FIELDS + " WHERE id = %(id)s", {"id": listing_id})
    return next(iter(matches), None)


def similar_listings(selected: Listing) -> list[Listing]:
    return _read(
        LISTING_FIELDS + """
        JOIN public.listing_embeddings AS candidate ON candidate.listing_id = listings.id
        CROSS JOIN (
            SELECT embedding
            FROM public.listing_embeddings
            WHERE listing_id = %(id)s AND embedding_model = %(model)s
              AND vector_dims(embedding) = %(dimensions)s
        ) AS anchor
        WHERE listings.id <> %(id)s
          AND listings.state = %(state)s AND lower(listings.city) = lower(%(city)s)
          AND candidate.embedding_model = %(model)s
          AND vector_dims(candidate.embedding) = %(dimensions)s
        ORDER BY candidate.embedding <=> anchor.embedding, listings.id
        LIMIT %(limit)s
        """,
        {
            "id": selected.id,
            "state": selected.state,
            "city": selected.city,
            "model": EMBEDDING_MODEL,
            "dimensions": EMBEDDING_DIMENSIONS,
            "limit": SIMILAR_LIMIT,
        },
    )
