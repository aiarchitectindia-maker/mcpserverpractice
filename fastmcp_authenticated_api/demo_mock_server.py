"""Optional local mock upstream REST + OAuth2 server for testing without external credentials."""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

CURRENT_ACCESS_TOKEN = "initial-short-lived-access-token"
CURRENT_REFRESH_TOKEN = "initial-bootstrap-refresh-token"
ROTATION_COUNT = 0

POSTS = [
    {"id": 1, "userId": 1, "title": "First Post", "body": "Hello from local mock API"},
    {"id": 2, "userId": 1, "title": "Second Post", "body": "Another mock post"},
    {"id": 3, "userId": 2, "title": "User 2 Post", "body": "Post authored by user 2"},
]

USERS = {
    1: {
        "id": 1,
        "name": "Ada Lovelace",
        "username": "ada",
        "email": "ada@example.com",
        "company": {"name": "Analytical Engines"},
    },
    2: {
        "id": 2,
        "name": "Grace Hopper",
        "username": "grace",
        "email": "grace@example.com",
        "company": {"name": "Compiler Works"},
    },
}


class MockHandler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, payload: object) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _is_authorized(self) -> bool:
        auth = self.headers.get("Authorization", "")
        return auth == f"Bearer {CURRENT_ACCESS_TOKEN}"

    def do_POST(self) -> None:
        global CURRENT_ACCESS_TOKEN, CURRENT_REFRESH_TOKEN, ROTATION_COUNT
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length).decode("utf-8")

        if parsed.path == "/oauth/token":
            form = parse_qs(raw_body)
            grant = form.get("grant_type", [""])[0]
            token = form.get("refresh_token", [""])[0]
            if grant != "refresh_token" or token != CURRENT_REFRESH_TOKEN:
                self._send_json(400, {"error": "invalid_grant"})
                return

            ROTATION_COUNT += 1
            CURRENT_ACCESS_TOKEN = f"access-token-v{ROTATION_COUNT}"
            CURRENT_REFRESH_TOKEN = f"refresh-token-v{ROTATION_COUNT}"
            self._send_json(
                200,
                {
                    "access_token": CURRENT_ACCESS_TOKEN,
                    "refresh_token": CURRENT_REFRESH_TOKEN,
                    "token_type": "Bearer",
                    "expires_in": 300,
                },
            )
            return

        if not self._is_authorized():
            self._send_json(401, {"error": "unauthorized"})
            return

        if parsed.path == "/posts":
            data = json.loads(raw_body)
            new_post = {
                "id": len(POSTS) + 1,
                "userId": data.get("userId", 1),
                "title": data["title"],
                "body": data["body"],
            }
            POSTS.append(new_post)
            self._send_json(201, new_post)
            return

        self._send_json(404, {"error": "not_found"})

    def do_GET(self) -> None:
        if not self._is_authorized():
            self._send_json(401, {"error": "unauthorized"})
            return

        parsed = urlparse(self.path)
        if parsed.path == "/posts":
            qs = parse_qs(parsed.query)
            if "userId" in qs:
                uid = int(qs["userId"][0])
                self._send_json(200, [p for p in POSTS if p["userId"] == uid])
            else:
                self._send_json(200, POSTS)
            return

        if parsed.path.startswith("/posts/"):
            post_id = int(parsed.path.split("/")[-1])
            match = next((p for p in POSTS if p["id"] == post_id), None)
            if match:
                self._send_json(200, match)
            else:
                self._send_json(404, {"error": "not_found"})
            return

        if parsed.path.startswith("/users/"):
            user_id = int(parsed.path.split("/")[-1])
            user = USERS.get(user_id)
            if user:
                self._send_json(200, user)
            else:
                self._send_json(404, {"error": "not_found"})
            return

        self._send_json(404, {"error": "not_found"})

    def log_message(self, format: str, *args) -> None:
        print(f"[MockAPI] {self.address_string()} - {format % args}")


if __name__ == "__main__":
    server = HTTPServer(("127.0.0.1", 8080), MockHandler)
    print("Mock OAuth2 + REST API listening on http://127.0.0.1:8080")
    server.serve_forever()
