.PHONY: help install test run lint format clean

BACKEND_DIR = backend
FRONTEND_DIR = frontend
PYTHON = python3
VENV = $(BACKEND_DIR)/.venv
PIP = $(VENV)/bin/pip
PYTEST = $(VENV)/bin/pytest

help:
	@echo "Tomorrow Me — local development commands"
	@echo ""
	@echo "  make install        Install all dependencies (backend + frontend)"
	@echo "  make test           Run all tests"
	@echo "  make test-backend   Run backend tests only"
	@echo "  make test-frontend  Run frontend tests only"
	@echo "  make run            Start backend + frontend in development mode"
	@echo "  make run-backend    Start backend locally (SAM local or mock server)"
	@echo "  make run-frontend   Start frontend dev server"
	@echo "  make lint           Lint all code"
	@echo "  make format         Auto-format all code"
	@echo "  make clean          Remove build artifacts and caches"

# ── Install ───────────────────────────────────────────────────────────────────

install: install-backend install-frontend

install-backend:
	$(PYTHON) -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -r $(BACKEND_DIR)/requirements-dev.txt

install-frontend:
	cd $(FRONTEND_DIR) && npm install

# ── Test ──────────────────────────────────────────────────────────────────────

test: test-backend test-frontend

test-backend:
	cd $(BACKEND_DIR) && $(PYTEST) tests/ -v

test-frontend:
	cd $(FRONTEND_DIR) && npm test -- --run

# ── Run ───────────────────────────────────────────────────────────────────────

run:
	@echo "Starting backend and frontend…"
	@$(MAKE) run-backend &
	@$(MAKE) run-frontend

run-backend:
	cd $(BACKEND_DIR) && MOCK_PROVIDERS=true $(VENV)/bin/python -m src.local_server

run-frontend:
	cd $(FRONTEND_DIR) && npm run dev

# ── Lint / Format ─────────────────────────────────────────────────────────────

lint: lint-backend lint-frontend

lint-backend:
	$(VENV)/bin/ruff check $(BACKEND_DIR)/src $(BACKEND_DIR)/tests

lint-frontend:
	cd $(FRONTEND_DIR) && npm run lint

format: format-backend

format-backend:
	$(VENV)/bin/ruff format $(BACKEND_DIR)/src $(BACKEND_DIR)/tests

# ── Clean ─────────────────────────────────────────────────────────────────────

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	rm -rf $(BACKEND_DIR)/.venv $(BACKEND_DIR)/dist $(BACKEND_DIR)/.pytest_cache
	rm -rf $(FRONTEND_DIR)/node_modules $(FRONTEND_DIR)/dist
