# 0006. AWS-native observability and in-repo evals

**Status:** Accepted · **Date:** 2026-12-03

## Context
The Epic requires auditable agent decisions and an eval set, with quality measured before each release. Data classification of briefs and outputs is still pending (Phase 3), so sending prompts and images to third-party SaaS (for example LangSmith) needs approval we don't have.

## Decision
- **Tracing and metrics:**
  - OpenTelemetry in both services.
  - The agent uses `aws-opentelemetry-distro`, which feeds AgentCore Observability, CloudWatch and X-Ray. The web app exports through an ADOT sidecar.
  - Spans follow the GenAI semantic conventions.
- **Evals:**
  - An in-repo runner (`agent/evals/`) with JSONL datasets, deterministic evaluators, and model-graded evaluators that use a Bedrock-hosted judge with versioned rubrics, plus Titan multimodal embeddings.
  - Reports go to an S3 bucket in the same account, and aggregate scores to CloudWatch metrics.
- Nothing leaves the AWS account.

## Consequences
- Data residency stays simple, and no SaaS API keys are needed.
- We build and maintain a small eval runner and dashboards ourselves, instead of using a hosted experiment UI.
- If a SaaS tool is approved later, an OpenTelemetry exporter can be added by config without changing the code.
