# 0001. Monorepo with two independently deployable units

**Status:** Accepted · **Date:** 2026-12-03

## Context
The solution has a .NET web client and a Python agent, with different languages, toolchains and release cadences. The Epic requires a versioned contract between them and infrastructure delivered with each feature. One team owns both.

## Decision
- One repository with top-level `web/`, `agent/`, `contracts/` and `infra/` folders.
- Each of `web/` and `agent/` builds its own container image, pushes it to its own ECR repository and has its own path-filtered CI workflow.
- Deployment is one Terraform root per environment that takes both image digests as variables.

## Consequences
- A change that touches the contract and both sides can land in one PR, with tests on both sides running against the same schemas.
- Either side can be released alone. The coupling is limited to `contracts/` (see ADR 0002).
- CI must use path filters so a web change doesn't rebuild the agent, and the reverse.
- If teams split later, `web/` and `agent/` can move to separate repos with little change, because neither imports the other.
