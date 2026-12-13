# FastMCP Authenticated API

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastMCP](https://img.shields.io/badge/FastMCP-2+-6B7280)](https://gofastmcp.com/)

A FastMCP server that exposes REST API operations as MCP tools and resource templates. It works with public APIs out of the box and includes optional OAuth2 bearer-token refresh, refresh-token rotation, concurrent refresh protection, and persistent token storage.

## Features

- Public API mode for JSONPlaceholder or compatible REST APIs
- OAuth2 bearer access tokens with automatic refresh
- Single-flight refresh handling for concurrent `401` responses
- Refresh close to token expiry or after an upstream `401`
- Persistent rotated refresh tokens through an atomic file store or OS keyring
- MCP tools for listing, filtering, retrieving, and creating posts
- MCP resource templates for posts and users
- Included local mock OAuth2 and REST server for offline testing

## Available MCP Tools

| Tool | Description |
| --- | --- |
| `get_posts` | Fetch up to 50 posts, optionally filtered by `user_id` |
| `get_post_by_id` | Fetch a post by numeric ID |
| `create_post` | Create a post |
| `get_user` | Fetch a user profile |

## Resource Templates

| URI | Description |
| --- | --- |
| `api://posts/{post_id}` | Retrieve a post as JSON |
| `api://users/{user_id}` | Retrieve a user profile as JSON |
| `api://users/{user_id}/posts` | Retrieve posts for a user |

## Requirements

- Python 3.11 or newer
- `pip` or `uv`
- Internet access for the default public API, or a local/mock API for offline testing

## Installation

```bash
git clone <your-repository-url>
cd fastmcp_authenticated_api

python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
# source .venv/bin/activate

pip install -r requirements.txt
```

To install the project with optional development dependencies:

```bash
pip install -e ".[dev]"
```

For OS keyring support:

```bash
pip install -e ".[keyring]"
```

## Configuration

Copy the environment template:

```bash
cp .env.example .env
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

### Public API Configuration

The default configuration uses JSONPlaceholder and does not require authentication:

```env
API_BASE_URL=https://jsonplaceholder.typicode.com
```

### Authenticated API Configuration

Set all three OAuth settings to enable bearer authentication:

```env
API_BASE_URL=https://api.example.com
API_TOKEN_URL=https://auth.example.com/oauth/token
API_ACCESS_TOKEN=initial-access-token
API_REFRESH_TOKEN=initial-refresh-token
API_CLIENT_ID=optional-client-id
API_CLIENT_SECRET=optional-client-secret
```

Optional token-store settings:

```env
API_TOKEN_STORE_BACKEND=file
API_TOKEN_STATE_PATH=./.state/refresh-token.json
```

Supported token stores:

- `file` — stores the rotated refresh token in a JSON file with atomic replacement and restricted permissions
- `keyring` — stores the rotated refresh token using the operating system keyring

For keyring storage:

```env
API_TOKEN_STORE_BACKEND=keyring
API_KEYRING_SERVICE=fastmcp-upstream-api
API_KEYRING_USERNAME=default
```

## Run the Server

Start the MCP HTTP server on port 8000:

```bash
fastmcp run server.py --transport http --port 8000
```

Open the MCP development UI:

```bash
fastmcp dev server.py
```

The HTTP MCP endpoint is normally available at:

```text
http://127.0.0.1:8000/mcp
```

## Run the Included Client Examples

With the server running, retrieve one post:

```bash
python get_post_demo.py --post-id 1
```

Retrieve five posts using the in-process FastMCP client:

```bash
python get_five_posts.py
```

## Offline OAuth and API Demo

Two terminals can demonstrate an expired access token, refresh-token rotation, and persisted state without external credentials.

In terminal 1, start the mock API:

```bash
python demo_mock_server.py
```

In terminal 2, configure the mock endpoints:

```env
API_BASE_URL=http://127.0.0.1:8080
API_TOKEN_URL=http://127.0.0.1:8080/oauth/token
API_ACCESS_TOKEN=expired-on-purpose
API_REFRESH_TOKEN=initial-bootstrap-refresh-token
API_TOKEN_STORE_BACKEND=file
API_TOKEN_STATE_PATH=./.state/refresh-token.json
```

Then start the MCP server:

```bash
fastmcp dev server.py
```

Invoking `get_posts` or reading `api://posts/1` will:

1. Send the configured access token to the mock API
2. Receive `401 Unauthorized`
3. Exchange the refresh token at `/oauth/token`
4. Receive and persist a rotated refresh token
5. Retry the original API request with the new access token

## Testing

Run the test suite:

```bash
pytest
```

The tests cover file-store round trips, corrupt-state fallback, public API configuration, partial OAuth configuration, and complete OAuth configuration.

## Project Structure

```text
.
├── server.py             # FastMCP server and bearer authentication
├── token_store.py        # File and OS keyring token stores
├── demo_mock_server.py   # Local OAuth2 and REST API demo
├── get_post_demo.py      # HTTP MCP client example
├── get_five_posts.py     # In-process MCP client example
├── test_project.py       # pytest test suite
├── pyproject.toml        # Package metadata and dependencies
├── requirements.txt      # Runtime dependencies
└── .env.example          # Environment variable template
```

## Security Notes

- Never commit `.env` or real access and refresh tokens
- Restrict access to `.state/refresh-token.json`
- Use HTTPS upstream endpoints in production
- Rotate credentials immediately if a token is exposed
- Keep the OS keyring backend enabled only when keyring dependencies and system support are available

