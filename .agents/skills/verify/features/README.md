# Simple Banking verification map

Start with [launch and doctor](../SKILL.md). Use the reported worktree URL and keep each run's evidence under that worktree's `.dev/evidence/` directory.

- [SQL readiness](readiness.md) exercises the real HTTP readiness route.
- [Swagger](swagger.md) checks the API documentation entry point and its OpenAPI schema.
- [Accounts and transfers](banking.md) verifies balances, duplicate requests, rejection, rollback, and retries.
- [Load and node failure](distribution.md) verifies three SQL gateways, replica placement, and writes during a node outage.
- [Worktree lifecycle](worktree-lifecycle.md) checks independent runtime state and restart behavior.
