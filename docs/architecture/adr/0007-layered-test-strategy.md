# 0007. Layered test strategy with offline replay and live LLM tests

**Status:** Accepted · **Date:** 2026-12-03

## Context
LLM and image-model outputs vary from run to run and cost money. PR checks must be fast, free and deterministic, but we still need to know that the real models, IAM and guardrails work, and that quality holds.

## Decision
We separate **correctness** from **quality**:
- **Every PR**, no network:
  - unit tests with LangChain fake chat models and fake ports
  - contract tests against the shared examples
  - adapter tests with moto and botocore `Stubber`
  - **offline replay** tests of the full graph against scrubbed vcrpy cassettes of real Bedrock responses (`record_mode=none`)
- **Nightly and before release:** `@pytest.mark.live` tests against real Bedrock in dev through GitHub OIDC.
- **Quality:** evals ([ADR 0006](0006-aws-native-observability-and-evals.md)).
  - A smoke subset runs on PRs that touch prompts, the graph or model config.
  - The full set runs nightly.
  - A blocking gate runs before prod.
- **Web:** xUnit v3, bUnit, `WebApplicationFactory` with Testcontainers (LocalStack), architecture tests and Playwright E2E with the agent in fake mode.

## Consequences
- PR CI never calls a model, so it is deterministic and costs nothing.
- Cassettes must be re-recorded on purpose when prompts or models change. Cassette scrubbing is checked in CI.
- Regressions in model behaviour are caught nightly or at the release gate, not on the PR.
