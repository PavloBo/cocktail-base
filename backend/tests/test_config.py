import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings


def make_settings(**overrides: object) -> Settings:
    return Settings(_env_file=None, **overrides)


def test_tests_use_separate_database(settings: Settings) -> None:
    assert settings.environment == "test"
    assert settings.database_url.endswith("/drink_test")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('["http://localhost:5173"]', ["http://localhost:5173"]),
        ("http://localhost:5173", ["http://localhost:5173"]),
        (
            "http://localhost:5173, http://127.0.0.1:5173",
            ["http://localhost:5173", "http://127.0.0.1:5173"],
        ),
        ("", []),
    ],
)
def test_cors_origins_parsing_from_env(
    monkeypatch: pytest.MonkeyPatch, raw: str, expected: list[str]
) -> None:
    monkeypatch.setenv("CORS_ORIGINS", raw)
    assert make_settings().cors_origins == expected


@pytest.mark.parametrize(
    "bad",
    [["*"], ["https://*.example.com"], ["localhost:5173"], ["http://localhost:5173/"]],
)
def test_cors_origins_rejects_unsafe_values(bad: list[str]) -> None:
    with pytest.raises(ValidationError):
        make_settings(cors_origins=bad)


def test_cors_allows_only_configured_origin(client: TestClient) -> None:
    allowed = client.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert allowed.headers["access-control-allow-credentials"] == "true"

    foreign = client.get("/api/v1/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in foreign.headers


def test_environment_is_restricted() -> None:
    with pytest.raises(ValidationError):
        make_settings(environment="staging")


def test_jwt_secret_required_in_production() -> None:
    for weak in ("", "change-me", "short"):
        with pytest.raises(ValidationError):
            make_settings(environment="production", jwt_secret=weak)
    strong = "x" * 40
    assert make_settings(environment="production", jwt_secret=strong).jwt_secret.get_secret_value()


def test_weak_jwt_secret_replaced_locally() -> None:
    settings = make_settings(environment="local", jwt_secret="change-me")
    secret = settings.jwt_secret.get_secret_value()
    assert secret != "change-me" and len(secret) >= 32
    # В production cookie — только Secure.
    assert make_settings(environment="production", jwt_secret="y" * 40).secure_cookies is True
    assert settings.secure_cookies is False
