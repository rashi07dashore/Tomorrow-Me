# Tomorrow Me

An autonomous AI agent that prepares you for tomorrow — every evening.

Tomorrow Me gathers your calendar, weather, and tasks, then uses Amazon Bedrock to synthesise a personalised evening briefing.

---

## Quick Start (local development)

### Prerequisites

| Tool | Version |
|---|---|
| Python | 3.12+ |
| Node.js | 20+ |
| npm | 10+ |
| make | any |

### 1. Clone and configure

```bash
git clone <repo-url>
cd tomorrow-me

# Backend env
cp backend/.env.example backend/.env

# Frontend env (optional for local dev)
cp frontend/.env.example frontend/.env
```

The defaults in `.env` work out-of-the-box for local development with mock providers — **no AWS credentials required**.

### 2. Install dependencies

```bash
make install
```

### 3. Run the backend

```bash
make run-backend
```

The local development server starts at **http://localhost:8080**.
Verify: `curl http://localhost:8080/health`

### 4. Run the frontend

```bash
make run-frontend
```

The React dev server starts at **http://localhost:3000** and proxies `/api/*` to the backend.

### 5. Run all tests

```bash
make test
```

---

## Configuration

All configuration is through environment variables. See:
- `backend/.env.example`
- `frontend/.env.example`

### Key variables

| Variable | Default | Description |
|---|---|---|
| `ENVIRONMENT` | `local` | Runtime environment |
| `DATABASE_PATH` | `tomorrow_me.db` | SQLite database path (auto-created) |
| `CALENDAR_PROVIDER` | `mock` | `mock` or `google` |
| `TASK_PROVIDER` | `mock` | `mock` or `sqlite` (persist real tasks) |
| `MEMORY_PROVIDER` | `mock` | `mock` or `sqlite` (persist agent memory) |
| `WEATHER_PROVIDER` | `mock` | `mock` or `openmeteo` (free, no key) |
| `WEATHER_LOCATION` | `Tokyo` | City name for the real weather provider |
| `WEATHER_API_KEY` | _(empty)_ | Placeholder for future premium weather APIs |
| `GOOGLE_CLIENT_SECRETS_FILE` | _(empty)_ | Path to Google OAuth credentials JSON |
| `GOOGLE_TOKEN_FILE` | `google_token.json` | Where the OAuth token is stored |
| `BEDROCK_MODEL_ID` | `anthropic.claude-3-5-sonnet-20241022-v2:0` | Bedrock model for briefing synthesis |
| `AWS_REGION` | `us-east-1` | AWS region |
| `LOG_LEVEL` | `INFO` | Python log level |

---

## Project Structure

```
tomorrow-me/
├── frontend/              React + TypeScript + Vite
│   └── src/
│       ├── components/    Shared UI components
│       ├── hooks/         Custom React hooks
│       ├── pages/         Page-level components
│       ├── services/      API client
│       └── types/         TypeScript type definitions
├── backend/
│   ├── src/
│   │   ├── agents/        Agent orchestration (BriefingAgent)
│   │   ├── handlers/      Lambda entry points
│   │   ├── models/        Domain models (Pydantic)
│   │   ├── prompts/       Bedrock prompt builders
│   │   ├── providers/     External data sources + Bedrock wrapper
│   │   ├── repositories/  DynamoDB persistence (real + mock)
│   │   ├── services/      Business logic
│   │   └── utils/         Logger, ID generation
│   └── tests/
├── infrastructure/        AWS SAM / CDK (future phase)
├── policies/              IAM policy documents (future phase)
└── docs/
    └── architecture.md
```

---

## Architecture

See [`docs/architecture.md`](docs/architecture.md) for a full component map.

**Key design decisions:**
- Every external dependency (Bedrock, Calendar, Weather, DynamoDB) has a mock implementation so the app works locally without any AWS credentials.
- `MOCK_PROVIDERS=true` (the default) uses all mocks.
- `BEDROCK_MODEL_ID` is always read from the environment — never hardcoded.
- Repositories abstract all DynamoDB access; `MockXRepository` classes are drop-in replacements for tests.

---

## Make Targets

```
make install        Install all dependencies
make test           Run all tests (backend + frontend)
make test-backend   Backend tests only
make test-frontend  Frontend tests only
make run            Start backend + frontend (background + foreground)
make run-backend    Backend local server only
make run-frontend   Frontend dev server only
make lint           Lint all code
make format         Auto-format backend code
make clean          Remove build artifacts
```

---

## Local Database

Tomorrow Me uses SQLite for all local persistence (tasks, agent memory, briefings, feedback).

**No setup required** — the database file (`tomorrow_me.db`) is created automatically on first run.

```bash
# Override the default path
DATABASE_PATH=/path/to/my_tomorrow_me.db
```

The database file is gitignored. It is local-only and never sent to AWS.

---

## Task Management

Manage your real tasks from the command line:

```bash
cd backend

# List all tasks
python -m src.manage_tasks list

# Add a task
python -m src.manage_tasks add --title "Prepare Q3 report" --priority high --due-date 2026-09-01

# Mark a task as complete (use first few characters of the task ID)
python -m src.manage_tasks done <task-id>

# Postpone a task (+1 to postponed_count — surfaced by the analysis engine)
python -m src.manage_tasks postpone <task-id>

# Update a task
python -m src.manage_tasks update <task-id> --title "New title" --priority medium

# Delete a task
python -m src.manage_tasks delete <task-id>
```

To use your real persisted tasks in the agent run, set `TASK_PROVIDER=sqlite` in `backend/.env`:

```bash
TASK_PROVIDER=sqlite
```

```bash
python -m src.run_agent  # now reads your real SQLite tasks
```

---

## Weather Configuration

### Mock (default — no network)

```bash
WEATHER_PROVIDER=mock
```

### Real weather via Open-Meteo (free, no API key needed)

```bash
WEATHER_PROVIDER=openmeteo
WEATHER_LOCATION=Tokyo   # any city name
```

```bash
python -m src.run_agent --weather openmeteo
```

---

## Provider Configuration

Each provider can be configured independently. Mix and match:

```bash
# .env — use real calendar + real tasks + real weather + persistent memory
CALENDAR_PROVIDER=google
TASK_PROVIDER=sqlite
MEMORY_PROVIDER=sqlite
WEATHER_PROVIDER=openmeteo
WEATHER_LOCATION=Tokyo
```

```bash
# One-off CLI overrides (takes precedence over .env)
python -m src.run_agent --calendar google --weather openmeteo
```

All providers default to `mock` — the agent always works without any external credentials.

---

## Google Calendar Setup

Connect Tomorrow Me to your real Google Calendar so it reads your actual events.

### Step 1 — Create Google OAuth credentials

1. Go to [Google Cloud Console](https://console.cloud.google.com/).
2. Create a new project (or select an existing one).
3. Navigate to **APIs & Services → Library**.
4. Search for **"Google Calendar API"** and click **Enable**.
5. Navigate to **APIs & Services → Credentials**.
6. Click **Create Credentials → OAuth 2.0 Client ID**.
7. Choose **Application type: Desktop app**. Give it any name.
8. Click **Create**, then download the JSON file.

### Step 2 — Configure locally

```bash
cd backend

# Copy the downloaded file into the backend directory
cp ~/Downloads/client_secret_*.json ./client_secret.json

# Edit your .env
CALENDAR_PROVIDER=google
GOOGLE_CLIENT_SECRETS_FILE=client_secret.json
GOOGLE_TOKEN_FILE=google_token.json
```

> **Never commit `client_secret.json` or `google_token.json`** — both are in `.gitignore`.

### Step 3 — Run the OAuth flow

```bash
cd backend
python -m src.run_agent --calendar google
```

A browser window opens. Log in with the Google account whose calendar you want to use and click **Allow**.  
The token is saved to `google_token.json` automatically — subsequent runs reuse it.

### Step 4 — Run in Google Calendar mode

```bash
# Using the --calendar flag (one-off override):
python -m src.run_agent --calendar google

# Or set it permanently in backend/.env:
# CALENDAR_PROVIDER=google
python -m src.run_agent
```

### Switching back to mock mode

```bash
python -m src.run_agent --calendar mock
# or set CALENDAR_PROVIDER=mock in backend/.env
```

Mock mode always works without any credentials and is the default.

---

## AWS / Bedrock (real data)

To use real AWS services:

1. Set `MOCK_PROVIDERS=false` in `backend/.env`
2. Ensure valid AWS credentials are configured (`AWS_PROFILE` or environment)
3. Set `BEDROCK_MODEL_ID` to an available model in your region
4. (Optionally) point `DYNAMODB_ENDPOINT_URL` at DynamoDB Local for persistence without a live table
