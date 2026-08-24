"""
Minimal HTTP server for local development — no SAM or AWS required.
Wraps Lambda handlers so they can be called via curl / the frontend dev server.
"""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

from src.config import get_settings
from src.handlers import health as health_handler
from src.utils.logger import get_logger

logger = get_logger(__name__)


class RequestHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: object) -> None:
        logger.info(fmt, *args)

    def _send(self, status: int, body: dict) -> None:
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(payload)

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            result = health_handler.handler({}, None)
            self._send(result["statusCode"], json.loads(result["body"]))
        else:
            self._send(404, {"message": "Not found"})

    def do_POST(self) -> None:  # noqa: N802
        self._send(501, {"message": "Not implemented yet"})


def run() -> None:
    settings = get_settings()
    port = settings.local_server_port
    server = HTTPServer(("0.0.0.0", port), RequestHandler)
    logger.info("Local server running on http://localhost:%d", port)
    logger.info("MOCK_PROVIDERS=%s", settings.mock_providers)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("Server stopped.")


if __name__ == "__main__":
    run()
