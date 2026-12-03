# 0005. LangGraph agent on AgentCore Runtime with hexagonal ports

**Status:** Accepted · **Date:** 2026-12-03

## Context
The Epic sets the agent stack: Python, LangChain/LangGraph, AWS Bedrock AgentCore. The agent must be easy to unit test, testable offline, auditable and swappable across models.

## Decision
- The workflow is an explicit **LangGraph** state graph: `guard_input → refine_prompt → generate_image → describe_artwork → assess_quality (bounded retry) → guard_output → publish_result`.
- **Ports and adapters:**
  - Nodes depend only on Protocols (`ImageGenerator`, `ArtifactStore`, `EventPublisher`, `Guardrail`, `Clock`) and on LangChain `BaseChatModel`.
  - Adapters (Bedrock, S3, EventBridge, fakes) are built only in `container.py`.
  - `build_graph(deps)` takes every dependency by injection.
- Hosted on **AgentCore Runtime** as a linux/arm64 container. The entrypoint is thin: it validates, starts the async task and acknowledges.
- Prompts are versioned YAML files, selected in config, and immutable once published.
- Provenance (prompt versions, model IDs, parameters, guardrail decisions, build SHA) is attached to every result and trace.
- All models, limits and timeouts come from config.

## Consequences
- Nodes can be unit-tested with fakes and no network. The same graph runs in `local` mode and in replay tests.
- Changing a model is a config change, plus an adapter if the API shape differs.
- The team must keep the AWS SDK out of node code. A ruff rule or import-linter contract enforces this.
