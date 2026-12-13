<<<<<<< HEAD
# FastMCP Authenticated API

A Python FastMCP server that exposes REST API operations as MCP tools and resource templates, with optional OAuth2 bearer-token refresh and persistent refresh-token storage.

## Features

- Public API support with JSONPlaceholder
- OAuth2 bearer access-token refresh
- Refresh-token rotation
- Atomic file or OS keyring storage
- MCP tools and URI resource templates
- Local mock OAuth2 + REST server

## Quick Start

```bash
cd fastmcp_authenticated_api
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS/Linux
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
fastmcp run server.py --transport http --port 8000
```

The default `.env.example` uses the public JSONPlaceholder API. To test authentication locally:

```bash
python demo_mock_server.py
```

Then configure the MCP server with the mock API and start it:

```bash
fastmcp dev server.py
```

## Documentation

See the full setup, configuration, client examples, mock OAuth flow, testing instructions, and project structure in [the project README](fastmcp_authenticated_api/README.md).

## Test

```bash
cd fastmcp_authenticated_api
pytest
```
=======
Running mcp server
>>>>>>> 26e5fe074549b1eb439bcdf6a1c6341d48754e5f
