"""Minimal test app for E2E deployment verification.

Zero dependencies — uses only Python stdlib.
Listens on port 8080 (App Runner default).
"""

import json
import os
from datetime import datetime, timezone
from http.server import HTTPServer, BaseHTTPRequestHandler


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health" or self.path == "/":
            body = json.dumps({
                "status": "healthy",
                "app": "g13u-e2e-test",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body.encode())
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        print(f"[{datetime.now(timezone.utc).isoformat()}] {args[0]}")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    server = HTTPServer(("0.0.0.0", port), Handler)
    print(f"g13u E2E test app listening on port {port}")
    server.serve_forever()
