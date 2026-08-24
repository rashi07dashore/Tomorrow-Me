# Infrastructure

AWS serverless infrastructure for Tomorrow Me.

> **Phase 1:** No infrastructure is defined yet. This directory is a placeholder.
> Infrastructure will be added in a later phase using AWS SAM or CDK.

## Planned Resources

- API Gateway (REST)
- Lambda functions (Python 3.12)
  - `health` — liveness check
  - `briefing-trigger` — starts briefing generation
  - `briefing-get` — retrieves a briefing
- DynamoDB tables
  - `tomorrow-me-users`
  - `tomorrow-me-briefings`
- EventBridge — scheduled evening trigger
- IAM roles & policies (see `../policies/`)

## Scripts

Helper scripts for local development go in `scripts/`.
