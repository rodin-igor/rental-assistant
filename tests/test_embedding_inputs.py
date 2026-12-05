"""Verify the input and vector contract without sending a model request."""

from unittest.mock import MagicMock

import pytest

from app.listings import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL
from scripts import embed_listings
from scripts.embed_listings import embedding_text, vector_literal


def test_embedding_uses_description_and_deduplicated_amenities() -> None:
    assert embedding_text(" Private\nbalcony.  ", ["Parking", " Gym ", "Parking"]) == (
        "Description: Private balcony.\nAmenities: Gym, Parking"
    )
    assert embedding_text(None, ["Parking"]) == "Amenities: Parking"
    assert embedding_text(None, [" "]) == ""


@pytest.mark.parametrize("vector", [[1.0], [0.0] * EMBEDDING_DIMENSIONS, [float("nan")] * EMBEDDING_DIMENSIONS])
def test_invalid_vectors_are_rejected_before_upload(vector: list[float]) -> None:
    with pytest.raises(ValueError, match="embedding"):
        vector_literal(vector)


def test_backfill_saves_successful_batches_after_a_peer_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = MagicMock()
    rows.rowcount = 2
    rows.__iter__.return_value = iter([("1", "First listing", []), ("2", "Second listing", [])])
    database = MagicMock()
    connection = database.__enter__.return_value
    connection.execute.side_effect = [rows, None]

    def embed_batch(client: object, batch: tuple[tuple[str, str], ...]) -> tuple[list[str], list[str]]:
        if batch[0][0] == "1":
            raise ValueError("Test gateway response failed validation.")
        return ["2"], ["[1]"]

    monkeypatch.setenv("LLM_API_GATEWAY", "https://example.invalid")
    monkeypatch.setenv("LLM_API_TOKEN", "test-token")
    monkeypatch.setattr(embed_listings.psycopg, "connect", lambda *args, **kwargs: database)
    monkeypatch.setattr(embed_listings, "OpenAI", MagicMock())
    monkeypatch.setattr(embed_listings, "_embed_batch", embed_batch)

    with pytest.raises(ValueError, match="failed validation"):
        embed_listings.embed_listings("mock-db", None, None, batch_size=1, workers=2)

    assert connection.execute.call_count == 2
    assert connection.execute.call_args.args[1] == (EMBEDDING_MODEL, ["2"], ["[1]"])
