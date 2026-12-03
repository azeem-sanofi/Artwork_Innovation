# 0002. Contracts-first JSON Schema with codegen and N/N-1 support

**Status:** Accepted · **Date:** 2026-12-03

## Context
The Epic's first principle is that the web client and the agent "communicate only through versioned API schemas". The two sides are written in C# and Python, so hand-written types would drift apart.

## Decision
- The source of truth is JSON Schema (draft 2020-12) files in `contracts/v<major>/`, with `examples/` of valid and invalid payloads.
- Types are generated, never hand-written: NJsonSchema for C# (`Atelier.Contracts`) and `datamodel-code-generator` for pydantic v2 models. CI fails if the generated code is stale.
- Every payload carries `schemaVersion`. A backward-compatible change (an optional field) stays in the same major version. A breaking change creates `contracts/v<N+1>/`.
- The agent supports versions N and N-1 (`contract.supported_versions` in config). The web client sends the version set in `Agent:ContractVersion`.

## Consequences
- Contract tests on both sides validate the shared examples, so drift fails CI on whichever side changes.
- Rollout order for a breaking change: deploy the agent supporting N and N+1, then the web client sending N+1, then drop N.
- Adds a codegen step to both builds.
