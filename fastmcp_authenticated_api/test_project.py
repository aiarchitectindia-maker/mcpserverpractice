import asyncio
import json
from pathlib import Path

import pytest

from server import load_auth_config
from token_store import AtomicFileTokenStore


def test_atomic_store_round_trip(tmp_path: Path) -> None:
    store = AtomicFileTokenStore(tmp_path / ".state" / "refresh-token.json")

    asyncio.run(store.save_refresh_token("rotated-refresh-token"))

    assert asyncio.run(store.load_refresh_token("bootstrap-token")) == "rotated-refresh-token"


def test_atomic_store_ignores_corrupt_state(tmp_path: Path) -> None:
    path = tmp_path / "refresh-token.json"
    path.write_text("{not valid json", encoding="utf-8")
    store = AtomicFileTokenStore(path)

    assert asyncio.run(store.load_refresh_token("bootstrap-token")) == "bootstrap-token"


def test_load_auth_config_allows_public_api_without_oauth(monkeypatch) -> None:
    monkeypatch.setenv("API_BASE_URL", "https://jsonplaceholder.typicode.com")
    for name in ("API_TOKEN_URL", "API_ACCESS_TOKEN", "API_REFRESH_TOKEN"):
        monkeypatch.delenv(name, raising=False)

    config = load_auth_config()

    assert config.base_url == "https://jsonplaceholder.typicode.com"
    assert config.token_url is None
    assert config.access_token is None
    assert config.bootstrap_refresh_token is None


def test_load_auth_config_rejects_partial_oauth_config(monkeypatch) -> None:
    monkeypatch.setenv("API_BASE_URL", "https://jsonplaceholder.typicode.com")
    monkeypatch.setenv("API_ACCESS_TOKEN", "access-token")
    monkeypatch.delenv("API_TOKEN_URL", raising=False)
    monkeypatch.delenv("API_REFRESH_TOKEN", raising=False)

    with pytest.raises(RuntimeError, match="API_TOKEN_URL, API_REFRESH_TOKEN"):
        load_auth_config()


def test_load_auth_config_accepts_complete_oauth_config(monkeypatch) -> None:
    monkeypatch.setenv("API_BASE_URL", "https://api.example.com")
    monkeypatch.setenv("API_TOKEN_URL", "https://auth.example.com/token")
    monkeypatch.setenv("API_ACCESS_TOKEN", "access-token")
    monkeypatch.setenv("API_REFRESH_TOKEN", "refresh-token")

    config = load_auth_config()

    assert config.token_url == "https://auth.example.com/token"
    assert config.access_token == "access-token"
    assert config.bootstrap_refresh_token == "refresh-token"
