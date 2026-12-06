import logfire
import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_lifespan_configures_logfire_without_renter_content(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configured = []
    instrumented = []
    monkeypatch.setenv("LOGFIRE_TOKEN", "test-token")
    monkeypatch.setattr(logfire, "configure", lambda **kwargs: configured.append(kwargs))
    monkeypatch.setattr(
        logfire, "instrument_pydantic_ai", lambda **kwargs: instrumented.append(kwargs)
    )

    with TestClient(app):
        assert configured == [
            {
                "service_name": "rental-assistant",
                "send_to_logfire": True,
                "token": "test-token",
                "console": False,
            }
        ]
        assert instrumented == [{"include_content": False}]
