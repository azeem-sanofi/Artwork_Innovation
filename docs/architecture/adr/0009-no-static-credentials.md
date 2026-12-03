# 0009. No static credentials: IAM roles, GitHub OIDC, Secrets Manager, AgentCore Identity

**Status:** Accepted · **Date:** 2026-12-03

## Context
Credentials must never be hard-coded, and a credential manager must be used wherever a secret is needed.

## Decision
- Application code never builds credentials. Both SDKs use the **default credential chain**:
  - ECS task role for the web app
  - AgentCore execution role for the agent
  - **GitHub OIDC** deploy roles for CI (no AWS keys in GitHub)
  - **IAM Identity Center** (`aws sso login`) for developers
- Application secrets go in **AWS Secrets Manager**, loaded through configuration providers.
- Outbound third-party credentials for the agent go in **AgentCore Identity**.
- Developer-only secrets go in **.NET user-secrets** or the **OS credential store** (Windows Credential Manager through `keyring`).
- Terraform creates secret shells without values.
- gitleaks runs in pre-commit and CI, cassettes are scrubbed, and `.gitignore` excludes local config and state.

## Consequences
- No long-lived keys to rotate or leak. Access is auditable per role in CloudTrail.
- Setting up a developer machine requires SSO access to the dev account.
- Phase 1 needs no application secrets. The stores are ready for Phase 3 (the OIDC client secret).
