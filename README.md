# Samadhan AI

An autonomous, proactive, AI-assisted grievance redressal ecosystem for the HackFusion 4.0 synthetic-data challenge.

## Current state

This repository is in **Phase 0: architecture and delivery planning**. No application code, credentials, production integrations, or copied datasets have been added yet.

## Design commitments

- Citizens confirm an AI-extracted grievance before it is registered.
- Category policy flags are the source of truth for sensitive and identity-hiding handling.
- AI outputs are recommendations; deterministic policy and backend authorization control consequential actions.
- Sensitive, restricted, and uncertain cases go to human review. The system never auto-rejects a grievance or silently merges records.
- All routing and notification integrations are explicitly mock/demo integrations until separately authorized.

## Phase 0 documents

- [Architecture](docs/ARCHITECTURE.md)
- [Implementation plan](docs/IMPLEMENTATION_PLAN.md)
- [Database design](docs/DATABASE_DESIGN.md)
- [API contracts](docs/API_CONTRACTS.md)
- [Security design](docs/SECURITY.md)
- [Agent workflows](docs/AGENT_WORKFLOWS.md)
- [Project status](docs/PROJECT_STATUS.md)

## Planned local setup

Phase 1 will add the application packages and reproducible local setup. Dataset locations and ingestion expectations are documented in the architecture; the source CSV files remain outside this repository until an explicit data-handling decision is made.
