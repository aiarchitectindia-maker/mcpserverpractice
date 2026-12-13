# FastMCP REST API Server

A local-ready **FastMCP** server in Python that connects to public or authenticated REST APIs. It is preconfigured for the public [JSONPlaceholder](https://jsonplaceholder.typicode.com/) API and supports:
- **Tools**: `get_posts`, `get_post_by_id`, `create_post`, `get_user`
- **URI Resource Templates**: `api://posts/{post_id}`, `api://users/{user_id}`, `api://users/{user_id}/posts`
- **Optional Bearer Token Authentication**: Custom async `httpx.Auth` flow (`RefreshingBearerAuth`) with single-flight `asyncio.Lock` protection on `401` or near expiry
- **Persistent Rotated Refresh Tokens**: Atomic `0600` JSON file store (`AtomicFileTokenStore`) or OS keyring (`KeyringTokenStore`)

## Project Structure

- `server.py` — Main FastMCP server, `RefreshingBearerAuth`, tools, and URI resource templates
- `token_store.py` — Persistent refresh token storage backends (`file` and `keyring`)
- `demo_mock_server.py` — Local mock OAuth2 + REST server so you can test token rotation end-to-end offline
- `.env.example` — Environment variable template
- `pyproject.toml` / `requirements.txt` — Python dependencies

## Quick Start (Local)

### 1. Create a virtual environment & install dependencies

```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

*(Or with `uv`: `uv sync`)*

### 2. Configure environment variables

```bash
cp .env.example .env
```

The default `.env.example` configures JSONPlaceholder, which needs no authentication. To use an authenticated API instead, set `API_TOKEN_URL`, `API_ACCESS_TOKEN`, and `API_REFRESH_TOKEN` together; configure the token store as needed.

### 3. Run with JSONPlaceholder

Start the MCP server:

```bash
fastmcp run server.py --transport http --port 8000
```

JSONPlaceholder-backed tools such as `get_posts` and `get_post_by_id` are now available without OAuth credentials. Its write endpoints return example responses but do not persist changes.

### 4. Test locally with the included mock OAuth2 + REST server

In **Terminal 1**, start the mock upstream API:

```bash
python demo_mock_server.py
```

In **Terminal 2**, configure `.env` to use the mock server and enable authentication:

```env
API_BASE_URL=http://127.0.0.1:8080
API_TOKEN_URL=http://127.0.0.1:8080/oauth/token
API_ACCESS_TOKEN=expired-on-purpose
API_REFRESH_TOKEN=initial-bootstrap-refresh-token
API_TOKEN_STORE_BACKEND=file
API_TOKEN_STATE_PATH=./.state/refresh-token.json
```

Then launch the MCP server or MCP Inspector:

```bash
fastmcp dev server.py
```

Notice that when you invoke `get_posts` or read `api://posts/1`:
1. The initial `API_ACCESS_TOKEN` gets a `401` from `demo_mock_server.py`.
2. `RefreshingBearerAuth` exchanges `initial-bootstrap-refresh-token` at `/oauth/token`.
3. The rotated refresh token (`refresh-token-v1`) is atomically saved to `./.state/refresh-token.json`.
4. The request succeeds and subsequent server restarts automatically load `refresh-token-v1` from `./.state/refresh-token.json`.

