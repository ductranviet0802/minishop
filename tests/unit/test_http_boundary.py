from asyncio import run
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import OperationalError

from app import services
from app.database import get_session
from app.main import app


@pytest.fixture
def send(monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, get_session, lambda: None)

    async def request(method, path, **kwargs):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            return await client.request(method, path, **kwargs)

    return lambda *args, **kwargs: run(request(*args, **kwargs))


def test_unexpected_error_returns_request_id_without_logging_inputs(send, monkeypatch, caplog):
    def fail(_session, _sku):
        raise RuntimeError("private SQL parameters")

    monkeypatch.setattr(services, "list_products", fail)
    response = send("GET", "/api/v1/products", params={"sku": "private-input"})

    assert response.status_code == 500
    request_id = str(UUID(response.headers["X-Request-ID"]))
    assert response.json() == {
        "error": {"code": "INTERNAL_ERROR", "message": "An unexpected error occurred", "details": []}
    }
    assert request_id in caplog.text
    assert "private SQL parameters" not in caplog.text
    assert "private-input" not in caplog.text


def test_readiness_fails_when_postgres_is_unavailable(send, monkeypatch):
    class UnavailableEngine:
        def connect(self):
            raise OperationalError(None, None, RuntimeError("database offline"))

    monkeypatch.setattr(app.state, "engine", UnavailableEngine(), raising=False)

    assert send("GET", "/health/live").status_code == 200
    assert send("GET", "/health/ready").status_code == 503


@pytest.mark.parametrize("sku", ["ß" * 21, "\x00"])
def test_rejects_normalized_sku_that_cannot_be_queried(send, sku):
    response = send("GET", "/api/v1/products", params={"sku": sku})
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["location"] == ["query", "sku"]


def test_rejects_null_character_in_customer_name(send):
    response = send(
        "POST", "/api/v1/customers", json={"name": "Minh\x00 Le", "email": "minh@example.com"}
    )
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["location"] == ["body", "name"]


def test_rejects_invalid_json_encoding_as_validation_error(send):
    response = send(
        "POST",
        "/api/v1/customers",
        content=b'{"name":"\xff","email":"minh@example.com"}',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["location"] == ["body"]
