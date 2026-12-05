"""Verify the input and vector contract without sending a model request."""

import pytest

from app.listings import EMBEDDING_DIMENSIONS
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
