# 0008. Terraform layout, per-environment accounts, S3-native state locking

**Status:** Accepted · **Date:** 2026-12-03

## Context
The Epic requires infrastructure as code with Terraform, delivered with each feature, across dev, test and prod.

## Decision
- **`infra/bootstrap/`** (once per account): the state bucket, the GitHub OIDC provider and per-environment deploy roles.
- **`infra/modules/`**: reusable modules (network, ecr, web_service, agent_runtime, guardrails, storage, events, observability, app_config).
- **`infra/envs/{dev,test,prod}/`**: thin root modules with identical composition. Differences live only in `terraform.tfvars`.
- **Separate AWS accounts** per environment (recommended; it depends on the landing zone). Modules also support a single account through `name_prefix`.
- **State:** an S3 backend with **native locking** (`use_lockfile = true`, Terraform ≥ 1.10), one key per environment, a versioned and KMS-encrypted bucket.
- Deploys pass **image digests** as variables.
- Secrets Manager secrets are created without values.
- AWS provider 6.x. The exact AgentCore resource names and the minimum version are confirmed at scaffold time.

## Consequences
- Environments can't drift in shape, and promotion is plan/apply with different variables.
- Rollback means applying the previous digests.
- Bootstrap needs a one-time admin apply per account.
