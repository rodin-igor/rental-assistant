"""Generate missing listing embeddings through the course gateway."""

import argparse
import math
import os
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import partial
from itertools import batched

import psycopg
from dotenv import load_dotenv
from openai import APIError, OpenAI

from app.listings import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL
from app.rules import normalize_state

BATCH_SIZE = 32


def embedding_text(description: str | None, amenities: Sequence[str]) -> str:
    body = " ".join((description or "").split())[:6000].strip()
    tags = sorted({tag.strip() for tag in amenities if tag.strip()}, key=str.casefold)
    parts = [f"Description: {body}"] if body else []
    if tags:
        parts.append(f"Amenities: {', '.join(tags)}")
    return "\n".join(parts)


def vector_literal(vector: list[float]) -> str:
    if len(vector) != EMBEDDING_DIMENSIONS or not any(vector):
        raise ValueError("The gateway returned an empty or wrong-sized embedding.")
    if not all(math.isfinite(value) for value in vector):
        raise ValueError("The gateway returned an embedding with nonfinite values.")
    return "[" + ",".join(format(value, ".9g") for value in vector) + "]"


def _embed_batch(
    client: OpenAI, batch: tuple[tuple[str, str], ...]
) -> tuple[list[str], list[str]]:
    response = client.embeddings.create(model=EMBEDDING_MODEL, input=[text for _, text in batch])
    ordered = sorted(response.data, key=lambda item: item.index)
    if [item.index for item in ordered] != list(range(len(batch))):
        raise ValueError("The gateway returned an unexpected set of embedding indexes.")
    return [listing_id for listing_id, _ in batch], [vector_literal(item.embedding) for item in ordered]


def embed_listings(
    database_url: str, city: str | None, state: str | None, *, batch_size: int, workers: int
) -> None:
    with psycopg.connect(database_url, connect_timeout=10, autocommit=True) as connection:
        rows = connection.execute(
            """
            SELECT listings.id, listings.description, listings.amenities
            FROM public.listings
            LEFT JOIN public.listing_embeddings AS stored
              ON stored.listing_id = listings.id
              AND stored.embedding_model = %(model)s
              AND vector_dims(stored.embedding) = %(dimensions)s
            WHERE (%(state)s::text IS NULL OR listings.state = %(state)s)
              AND (%(city)s::text IS NULL OR lower(listings.city) = lower(%(city)s))
              AND stored.listing_id IS NULL
            ORDER BY listings.state, lower(listings.city), listings.id
            """,
            {
                "city": city, "state": state, "model": EMBEDDING_MODEL,
                "dimensions": EMBEDDING_DIMENSIONS,
            },
        )
        items = [
            (listing_id, text)
            for listing_id, description, amenities in rows
            if (text := embedding_text(description, amenities))
        ]
        skipped = rows.rowcount - len(items)
        scope = f"{city}, {state}" if city is not None else "All listings"
        print(f"{scope}: {len(items)} need embeddings, {skipped} have no usable text.", flush=True)
        if not items:
            return

        gateway = os.getenv("LLM_API_GATEWAY", "").strip()
        token = os.getenv("LLM_API_TOKEN", "").strip()
        if not gateway or not token:
            raise ValueError("Set LLM_API_GATEWAY and LLM_API_TOKEN before generating vectors.")
        with (
            OpenAI(api_key=token, base_url=gateway, max_retries=2, timeout=60) as client,
            ThreadPoolExecutor(max_workers=workers) as pool,
        ):
            generate = partial(_embed_batch, client)
            processed = 0
            for group in batched(batched(items, batch_size), workers):
                failure = None
                for future in as_completed(pool.submit(generate, batch) for batch in group):
                    try:
                        ids, vectors = future.result()
                    except (APIError, ValueError) as error:
                        failure = failure or error
                        continue
                    connection.execute(
                        """
                        INSERT INTO public.listing_embeddings (listing_id, embedding_model, embedding)
                        SELECT id, %s, value::vector
                        FROM unnest(%s::text[], %s::text[]) AS batch(id, value)
                        ON CONFLICT (listing_id) DO UPDATE
                        SET embedding_model = EXCLUDED.embedding_model, embedding = EXCLUDED.embedding
                        WHERE listing_embeddings.embedding_model <> EXCLUDED.embedding_model
                           OR vector_dims(listing_embeddings.embedding) <> vector_dims(EXCLUDED.embedding)
                        """,
                        (EMBEDDING_MODEL, ids, vectors),
                    )
                    processed += len(ids)
                    print(f"Processed {processed}/{len(items)}.", flush=True)
                if failure is not None:
                    raise failure


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="Generate missing vectors across all cities.")
    parser.add_argument("--city")
    parser.add_argument("--state")
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    if (args.all and (args.city or args.state)) or (not args.all and not (args.city and args.state)):
        parser.error("Choose either --all or both --city and --state.")
    if args.batch_size < 1 or args.workers < 1:
        parser.error("--batch-size and --workers must be positive.")
    load_dotenv()
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        parser.error("Set DATABASE_URL before generating listing embeddings.")
    try:
        city = args.city.strip() if args.city else None
        state = normalize_state(args.state) if args.state else None
        embed_listings(database_url, city, state, batch_size=args.batch_size, workers=args.workers)
    except APIError as error:
        raise SystemExit(f"Embedding gateway failed ({type(error).__name__}).") from None
    except psycopg.Error as error:
        raise SystemExit(f"Embedding load failed ({error.sqlstate or type(error).__name__}).") from None
    except ValueError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
