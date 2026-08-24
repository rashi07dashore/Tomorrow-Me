"""
Local development server — serves the Tomorrow Me REST API via Flask.

Usage:
    python -m src.local_server
    python -m src.local_server --port 9000

The server binds to 0.0.0.0:{LOCAL_SERVER_PORT} (default: 8080).
"""
from __future__ import annotations

import argparse
import sys

from src.api.app import create_app
from src.config import get_settings
from src.utils.logger import get_logger

logger = get_logger(__name__)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Tomorrow Me local API server")
    parser.add_argument("--port", type=int, default=None)
    args = parser.parse_args(argv)

    settings = get_settings()
    port = args.port or settings.local_server_port

    app = create_app()

    logger.info("Starting Tomorrow Me local server on http://localhost:%d", port)
    logger.info("BEDROCK_PROVIDER=%s  CALENDAR_PROVIDER=%s",
                settings.bedrock_provider, settings.calendar_provider)
    logger.info("Endpoints: GET /health  GET /briefings/tomorrow  POST /run-agent")
    logger.info("           GET/POST /tasks  POST /feedback  GET/PUT /settings")

    app.run(host="0.0.0.0", port=port, debug=settings.is_local)


if __name__ == "__main__":
    main()
