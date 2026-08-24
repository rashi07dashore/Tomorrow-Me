# Architecture

## Overview

Tomorrow Me is an AWS serverless application. Every evening it:
1. Triggers briefing generation for each user (EventBridge scheduled rule)
2. Gathers context from data providers (calendar, weather, tasks)
3. Synthesises a personalised briefing via Amazon Bedrock
4. Persists the briefing in DynamoDB
5. Serves the briefing to the React frontend via API Gateway + Lambda

## Component Map

```
Frontend (React + Vite)
    │
    ▼
API Gateway
    │
    ├── GET  /health          → health.handler
    ├── GET  /briefings/{id}  → briefing.get_briefing
    └── POST /briefings       → briefing.trigger_briefing
                                        │
                                        ▼
                               BriefingService
                                        │
                                        ▼
                               BriefingAgent
                               ├── CalendarProvider
                               ├── WeatherProvider
                               └── BedrockProvider (BEDROCK_MODEL_ID)
                                        │
                                        ▼
                               BriefingRepository → DynamoDB
```

## Directory Structure

```
tomorrow-me/
├── frontend/          React + TypeScript + Vite
├── backend/
│   ├── src/
│   │   ├── agents/        Agent orchestration
│   │   ├── handlers/      Lambda entry points
│   │   ├── models/        Domain models (Pydantic)
│   │   ├── prompts/       Bedrock prompt builders
│   │   ├── providers/     External data sources + Bedrock
│   │   ├── repositories/  DynamoDB persistence
│   │   ├── services/      Business logic
│   │   └── utils/         Shared utilities
│   └── tests/
├── infrastructure/    AWS SAM / CDK (future phase)
├── policies/          IAM policy documents
└── docs/
```

## Configuration

All configuration is driven by environment variables. See `.env.example`.
Key variables:

| Variable | Purpose |
|---|---|
| `BEDROCK_MODEL_ID` | Bedrock model used for briefing synthesis |
| `MOCK_PROVIDERS` | `true` to use mock data locally |
| `DYNAMODB_ENDPOINT_URL` | Point at DynamoDB Local for offline dev |
| `ENVIRONMENT` | `local` / `staging` / `production` |

## Local Development

See the top-level `README.md`.
