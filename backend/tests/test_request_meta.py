"""Адрес клиента за доверенным прокси и журнал запросов."""

import json
import logging

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.core.rate_limit import client_ip
from app.core.request_log import JsonFormatter


def request_from(client: TestClient, peer: str, forwarded: str | None = None) -> Request:
    headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded else []
    scope = {"type": "http", "app": client.app, "client": (peer, 1234), "headers": headers}
    return Request(scope)


@pytest.mark.parametrize(
    ("peer", "forwarded", "expected"),
    [
        # Прямое соединение: заголовок подделывается клиентом и не читается.
        ("203.0.113.7", "198.51.100.1", "203.0.113.7"),
        # Через доверенный прокси — адрес клиента, добавленный прокси (правый).
        ("127.0.0.1", "198.51.100.1", "198.51.100.1"),
        ("127.0.0.1", "10.6.6.6, 198.51.100.1", "198.51.100.1"),
        # Цепочка доверенных прокси пропускается.
        ("127.0.0.1", "198.51.100.1, ::1", "198.51.100.1"),
        ("127.0.0.1", None, "127.0.0.1"),
    ],
)
def test_client_ip_behind_trusted_proxy(
    client: TestClient, peer: str, forwarded: str | None, expected: str
) -> None:
    assert client_ip(request_from(client, peer, forwarded)) == expected


def test_trusted_proxies_must_be_addresses(settings) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ValueError):
        settings.model_validate({**settings.model_dump(), "trusted_proxies": "proxy.local"})


def test_request_log(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="app.request"):
        response = client.get("/api/v1/health", params={"email": "anna@example.com"})
    request_id = response.headers["x-request-id"]
    record = next(r for r in caplog.records if r.name == "app.request")
    entry = json.loads(JsonFormatter().format(record))
    assert entry["request_id"] == request_id
    assert entry["method"] == "GET" and entry["path"] == "/api/v1/health"
    assert entry["status"] == response.status_code
    assert "email" not in json.dumps(entry)  # query не пишется
