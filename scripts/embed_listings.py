"""Generate missing listing embeddings for one city through the course gateway."""

import argparse
import math
import os
from collections.abc import Sequence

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
    return "[" + ",".join(map(str, vector)) + "]"


def embed_city(database_url: str, city: str, state: str) -> None:
    with psycopg.connect(database_url, connect_timeout=10, autocommit=True) as connection:
        rows = connection.execute(
            """
            SELECT listings.id, listings.description, listings.amenities
            FROM public.listings
            LEFT JOIN public.listing_embeddings AS stored
              ON stored.listing_id = listings.id
              AND stored.embedding_model = %(model)s
              AND vector_dims(stored.embedding) = %(dimensions)s
            WHERE listings.state = %(state)s AND lower(listings.city) = lower(%(city)s)
              AND stored.listing_id IS NULL
            ORDER BY listings.id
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
        if not items:
            print("No listings with embeddable text need vectors.")
            return

        gateway = os.getenv("LLM_API_GATEWAY", "").strip()
        token = os.getenv("LLM_API_TOKEN", "").strip()
        if not gateway or not token:
            raise ValueError("Set LLM_API_GATEWAY and LLM_API_TOKEN before generating vectors.")
        print(f"{city}, {state}: generating {len(items)} embeddings.", flush=True)
        with OpenAI(api_key=token, base_url=gateway, max_retries=0, timeout=45) as client:
            for offset in range(0, len(items), BATCH_SIZE):
                batch = items[offset:offset + BATCH_SIZE]
                response = client.embeddings.create(
                    model=EMBEDDING_MODEL, input=[text for _, text in batch],
                    encoding_format="float",
                )
                ordered = sorted(response.data, key=lambda item: item.index)
                if [item.index for item in ordered] != list(range(len(batch))):
                    raise ValueError("The gateway returned an unexpected set of embedding indexes.")
                values = [
                    (listing_id, EMBEDDING_MODEL, vector_literal(item.embedding))
                    for (listing_id, _), item in zip(batch, ordered, strict=True)
                ]
                with connection.transaction(), connection.cursor() as cursor:
                    cursor.executemany(
                        """
                        INSERT INTO public.listing_embeddings (listing_id, embedding_model, embedding)
                        VALUES (%s, %s, %s::vector)
                        ON CONFLICT (listing_id) DO UPDATE
                        SET embedding_model = EXCLUDED.embedding_model, embedding = EXCLUDED.embedding
                        WHERE listing_embeddings.embedding_model <> EXCLUDED.embedding_model
                           OR vector_dims(listing_embeddings.embedding) <> vector_dims(EXCLUDED.embedding)
                        """,
                        values,
                    )
                print(f"Processed {offset + len(batch)}/{len(items)}.", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", required=True)
    parser.add_argument("--state", required=True)
    args = parser.parse_args()
    load_dotenv()
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        parser.error("Set DATABASE_URL before generating listing embeddings.")
    try:
        embed_city(database_url, args.city.strip(), normalize_state(args.state))
    except APIError as error:
        raise SystemExit(f"Embedding gateway failed ({type(error).__name__}).") from None
    except psycopg.Error as error:
        raise SystemExit(f"Embedding load failed ({error.sqlstate or type(error).__name__}).") from None
    except ValueError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
