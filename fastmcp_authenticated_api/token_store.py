import asyncio
import json
import os
from pathlib import Path
from typing import Protocol


class RefreshTokenStore(Protocol):
    async def load_refresh_token(self, fallback_token: str) -> str: ...
    async def save_refresh_token(self, refresh_token: str) -> None: ...


class AtomicFileTokenStore:
    """Persists refresh tokens as 0600 JSON via temp-file + atomic os.replace."""

    def __init__(self, state_path: Path) -> None:
        self._path = state_path

    def _read_sync(self, fallback_token: str) -> str:
        if not self._path.exists():
            return fallback_token
        try:
            raw = self._path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except (OSError, json.JSONDecodeError):
            return fallback_token
        stored = data.get("refresh_token")
        if isinstance(stored, str) and stored.strip():
            return stored.strip()
        return fallback_token

    def _write_sync(self, refresh_token: str) -> None:
        parent = self._path.parent
        parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(parent, 0o700)
        except OSError:
            pass

        tmp_path = parent / f".{self._path.name}.tmp.{os.getpid()}"
        payload = json.dumps({"refresh_token": refresh_token}, indent=2) + "\n"

        fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(tmp_path, 0o600)
            os.replace(tmp_path, self._path)
        except Exception:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise

    async def load_refresh_token(self, fallback_token: str) -> str:
        return await asyncio.to_thread(self._read_sync, fallback_token)

    async def save_refresh_token(self, refresh_token: str) -> None:
        await asyncio.to_thread(self._write_sync, refresh_token)


class KeyringTokenStore:
    """Persists refresh tokens in the OS keyring when available."""

    def __init__(self, service_name: str, username: str) -> None:
        self._service_name = service_name
        self._username = username

    def _get_keyring(self):
        try:
            import keyring  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "Install 'keyring' (`pip install keyring`) to use API_TOKEN_STORE_BACKEND=keyring."
            ) from exc
        return keyring

    async def load_refresh_token(self, fallback_token: str) -> str:
        kr = self._get_keyring()
        stored = await asyncio.to_thread(kr.get_password, self._service_name, self._username)
        if isinstance(stored, str) and stored.strip():
            return stored.strip()
        return fallback_token

    async def save_refresh_token(self, refresh_token: str) -> None:
        kr = self._get_keyring()
        await asyncio.to_thread(
            kr.set_password, self._service_name, self._username, refresh_token
        )


def build_token_store() -> RefreshTokenStore:
    backend = os.environ.get("API_TOKEN_STORE_BACKEND", "file").strip().lower()
    if backend == "keyring":
        service = os.environ.get("API_KEYRING_SERVICE", "fastmcp-upstream-api").strip()
        username = os.environ.get("API_KEYRING_USERNAME", "default").strip()
        return KeyringTokenStore(service_name=service, username=username)

    if backend == "file":
        raw_path = os.environ.get("API_TOKEN_STATE_PATH", "").strip()
        if not raw_path:
            raise RuntimeError(
                "Missing required environment variable for file store: API_TOKEN_STATE_PATH"
            )
        return AtomicFileTokenStore(Path(raw_path).expanduser())

    raise RuntimeError(
        f"Unsupported API_TOKEN_STORE_BACKEND '{backend}'. Use 'file' or 'keyring'."
    )
