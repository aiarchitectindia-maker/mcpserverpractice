import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
import json
import logging
import os
import time
from typing import Any

from dotenv import load_dotenv
import httpx
from fastmcp import Context, FastMCP
from fastmcp.exceptions import ResourceError, ToolError

from token_store import RefreshTokenStore, build_token_store

# Load .env file if present (does not override already-exported environment variables)
load_dotenv()

# Always log to stderr so stdout remains clean for stdio JSON-RPC messages
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


@dataclass
class AuthConfig:
    base_url: str
    token_url: str | None = None
    access_token: str | None = None
    bootstrap_refresh_token: str | None = None
    client_id: str | None = None
    client_secret: str | None = None
    refresh_margin_seconds: float = 15.0


def load_auth_config() -> AuthConfig:
    base_url = os.environ.get("API_BASE_URL", "").strip().rstrip("/")
    token_url = os.environ.get("API_TOKEN_URL", "").strip()
    access_token = os.environ.get("API_ACCESS_TOKEN", "").strip()
    bootstrap_refresh_token = os.environ.get("API_REFRESH_TOKEN", "").strip()
    client_id = os.environ.get("API_CLIENT_ID", "").strip() or None
    client_secret = os.environ.get("API_CLIENT_SECRET", "").strip() or None

    if not base_url:
        raise RuntimeError("Missing required environment variable: API_BASE_URL")

    auth_values = {
        "API_TOKEN_URL": token_url,
        "API_ACCESS_TOKEN": access_token,
        "API_REFRESH_TOKEN": bootstrap_refresh_token,
    }
    configured_auth = [name for name, value in auth_values.items() if value]
    if configured_auth and len(configured_auth) != len(auth_values):
        missing = [name for name, value in auth_values.items() if not value]
        raise RuntimeError(
            f"Incomplete authentication configuration; set all or none of: "
            f"{', '.join(missing)}"
        )

    return AuthConfig(
        base_url=base_url,
        token_url=token_url or None,
        access_token=access_token or None,
        bootstrap_refresh_token=bootstrap_refresh_token or None,
        client_id=client_id,
        client_secret=client_secret,
    )


class RefreshingBearerAuth(httpx.Auth):
    """Async httpx.Auth flow that refreshes expiring bearer tokens and persists rotations."""

    requires_response_body = True

    def __init__(
        self,
        token_url: str,
        access_token: str,
        bootstrap_refresh_token: str,
        token_store: RefreshTokenStore,
        client_id: str | None = None,
        client_secret: str | None = None,
        refresh_margin_seconds: float = 15.0,
        timeout: float = 10.0,
    ) -> None:
        self._token_url = token_url
        self._access_token = access_token
        self._bootstrap_refresh_token = bootstrap_refresh_token
        self._refresh_token: str | None = None
        self._token_store = token_store
        self._client_id = client_id
        self._client_secret = client_secret
        self._refresh_margin_seconds = refresh_margin_seconds
        self._timeout = timeout
        self._expires_at: float | None = None
        self._lock = asyncio.Lock()

    async def initialize(self) -> None:
        async with self._lock:
            self._refresh_token = await self._token_store.load_refresh_token(
                fallback_token=self._bootstrap_refresh_token
            )

    def _is_near_expiry(self) -> bool:
        if self._expires_at is None:
            return False
        return time.monotonic() >= (self._expires_at - self._refresh_margin_seconds)

    async def _refresh_access_token(self, failed_token: str | None = None) -> str:
        async with self._lock:
            if self._refresh_token is None:
                self._refresh_token = await self._token_store.load_refresh_token(
                    fallback_token=self._bootstrap_refresh_token
                )

            if failed_token is not None and self._access_token != failed_token:
                return self._access_token
            if failed_token is None and not self._is_near_expiry():
                return self._access_token

            form_data: dict[str, str] = {
                "grant_type": "refresh_token",
                "refresh_token": self._refresh_token,
            }
            if self._client_id:
                form_data["client_id"] = self._client_id
            if self._client_secret:
                form_data["client_secret"] = self._client_secret

            async with httpx.AsyncClient(timeout=self._timeout) as refresh_client:
                resp = await refresh_client.post(
                    self._token_url,
                    data=form_data,
                    headers={"Accept": "application/json"},
                )
                resp.raise_for_status()
                data = resp.json()

            new_access_token = data.get("access_token")
            if not new_access_token or not isinstance(new_access_token, str):
                raise RuntimeError("Token refresh response did not include a valid access_token.")

            self._access_token = new_access_token

            rotated = data.get("refresh_token")
            if isinstance(rotated, str) and rotated.strip():
                rotated_clean = rotated.strip()
                if rotated_clean != self._refresh_token:
                    await self._token_store.save_refresh_token(rotated_clean)
                    self._refresh_token = rotated_clean

            expires_in = data.get("expires_in")
            if isinstance(expires_in, (int, float)) and expires_in > 0:
                self._expires_at = time.monotonic() + float(expires_in)
            else:
                self._expires_at = None

            logger.info("Refreshed upstream API bearer token.")
            return self._access_token

    def auth_flow(self, request: httpx.Request):
        raise RuntimeError("RefreshingBearerAuth requires an async httpx.AsyncClient.")

    async def async_auth_flow(self, request: httpx.Request):
        token = (
            await self._refresh_access_token()
            if self._is_near_expiry()
            else self._access_token
        )
        request.headers["Authorization"] = f"Bearer {token}"
        response = yield request

        if response.status_code == 401:
            await response.aread()
            token = await self._refresh_access_token(failed_token=token)
            request.headers["Authorization"] = f"Bearer {token}"
            yield request


@asynccontextmanager
async def lifespan(server: FastMCP):
    cfg = load_auth_config()
    auth: RefreshingBearerAuth | None = None
    if cfg.token_url and cfg.access_token and cfg.bootstrap_refresh_token:
        auth = RefreshingBearerAuth(
            token_url=cfg.token_url,
            access_token=cfg.access_token,
            bootstrap_refresh_token=cfg.bootstrap_refresh_token,
            token_store=build_token_store(),
            client_id=cfg.client_id,
            client_secret=cfg.client_secret,
        )
        await auth.initialize()
    async with httpx.AsyncClient(
        base_url=cfg.base_url,
        auth=auth,
        headers={"Accept": "application/json"},
        timeout=10.0,
    ) as client:
        yield {"http": client}


mcp = FastMCP("Authenticated API", lifespan=lifespan)


async def _fetch_json(
    ctx: Context,
    method: str,
    path: str,
    error_cls: type[ToolError] | type[ResourceError],
    **kwargs: Any,
) -> Any:
    client: httpx.AsyncClient = ctx.request_context.lifespan_context["http"]
    try:
        response = await client.request(method, path, **kwargs)
        response.raise_for_status()
        try:
            return response.json()
        except json.JSONDecodeError as exc:
            raise error_cls(f"Upstream API returned invalid JSON for {path}.") from exc
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        if status in (401, 403):
            raise error_cls(
                f"Authentication/permission error ({status}) calling {path} after token refresh."
            ) from exc
        if status == 404:
            raise error_cls(f"Resource not found at {path}.") from exc
        if status == 429:
            raise error_cls("Rate limit hit on upstream API. Retry shortly.") from exc
        raise error_cls(f"Upstream API error ({status}) on {path}.") from exc
    except httpx.RequestError as exc:
        raise error_cls(f"Network error calling {path}: {exc}") from exc


# --- Tools ---


@mcp.tool
async def get_posts(
    ctx: Context, user_id: int | None = None, limit: int = 10
) -> list[dict[str, Any]]:
    """Fetch posts from the authenticated API, optionally filtered by user_id."""
    safe_limit = max(1, min(limit, 50))
    params: dict[str, Any] = {}
    if user_id is not None:
        params["userId"] = user_id

    posts = await _fetch_json(ctx, "GET", "/posts", ToolError, params=params)
    return [
        {
            "id": p["id"],
            "userId": p["userId"],
            "title": p["title"],
            "body": p["body"],
        }
        for p in posts[:safe_limit]
    ]


@mcp.tool
async def get_post_by_id(ctx: Context, post_id: int) -> dict[str, Any]:
    """Fetch a single post by ID from the authenticated API."""
    return await _fetch_json(ctx, "GET", f"/posts/{post_id}", ToolError)


@mcp.tool
async def create_post(
    ctx: Context, title: str, body: str, user_id: int = 1
) -> dict[str, Any]:
    """Create a post on the authenticated API."""
    payload = {"title": title, "body": body, "userId": user_id}
    return await _fetch_json(ctx, "POST", "/posts", ToolError, json=payload)


@mcp.tool
async def get_user(ctx: Context, user_id: int) -> dict[str, Any]:
    """Fetch basic profile details for a user by ID from the authenticated API."""
    user = await _fetch_json(ctx, "GET", f"/users/{user_id}", ToolError)
    return {
        "id": user["id"],
        "name": user["name"],
        "username": user["username"],
        "email": user["email"],
        "company": user.get("company", {}).get("name"),
    }


# --- URI Resource Templates ---


@mcp.resource(
    "api://posts/{post_id}",
    name="Post by ID",
    description="Post record by numeric ID from the authenticated API.",
    mime_type="application/json",
)
async def post_resource(post_id: int, ctx: Context) -> str:
    """Return a single post as JSON for a given post_id."""
    post = await _fetch_json(ctx, "GET", f"/posts/{post_id}", ResourceError)
    return json.dumps(post, indent=2)


@mcp.resource(
    "api://users/{user_id}",
    name="User Profile by ID",
    description="User profile by numeric ID from the authenticated API.",
    mime_type="application/json",
)
async def user_resource(user_id: int, ctx: Context) -> str:
    """Return a user profile as JSON for a given user_id."""
    user = await _fetch_json(ctx, "GET", f"/users/{user_id}", ResourceError)
    return json.dumps(user, indent=2)


@mcp.resource(
    "api://users/{user_id}/posts",
    name="Posts by User ID",
    description="All posts authored by a given user ID from the authenticated API.",
    mime_type="application/json",
)
async def user_posts_resource(user_id: int, ctx: Context) -> str:
    """Return all posts for user_id as JSON."""
    posts = await _fetch_json(
        ctx, "GET", "/posts", ResourceError, params={"userId": user_id}
    )
    return json.dumps(posts, indent=2)


if __name__ == "__main__":
    mcp.run()
