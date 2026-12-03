# Infrastructure and deployment

Everything is provisioned with **Terraform** (≥ 1.10, AWS provider 6.x). Nothing is created by hand except the bootstrap apply, which is itself Terraform. See [ADR 0008](adr/0008-terraform-layout-and-state.md).

## Layout
```
infra/
├── bootstrap/              # applied once per AWS account by a platform admin
│   ├── state.tf            # S3 state bucket: versioned, SSE-KMS, public access blocked
│   ├── github_oidc.tf      # IAM OIDC provider for token.actions.githubusercontent.com
│   └── deploy_roles.tf     # one deploy role per environment
├── modules/
│   ├── network/            # VPC, private subnets, VPC endpoints
│   ├── ecr/                # web and agent repos: immutable tags, scan on push, lifecycle
│   ├── web_service/        # ECS cluster/service/task, ALB + ACM, security groups, task role, ADOT sidecar
│   ├── agent_runtime/      # AgentCore runtime + endpoint, execution role, env vars
│   ├── guardrails/         # Bedrock guardrail + version
│   ├── storage/            # S3 artworks + evals buckets, DynamoDB jobs table, KMS keys
│   ├── events/             # custom event bus, rules, SQS job-events + DLQ, archive
│   ├── observability/      # log groups + retention, alarms, dashboard, Transaction Search
│   └── app_config/         # SSM parameters from outputs; Secrets Manager secret shells
└── envs/
    ├── dev/   ├── test/   └── prod/
        ├── backend.tf      # S3 backend, use_lockfile = true, key per env
        ├── main.tf         # module composition (identical across envs)
        ├── variables.tf
        ├── terraform.tfvars  # env-specific, no secrets
        └── outputs.tf
```

## Environments and state
- **Separate AWS accounts** for dev, test and prod are recommended, aligned with the Sanofi landing zone (open item). If that isn't possible, use one account with environment-prefixed resources and separate state keys. The modules support both, through the `name_prefix` variable.
- **State:** an S3 backend with **native S3 locking** (`use_lockfile = true`), so no DynamoDB lock table is needed. There is one state file per environment, and the bucket is versioned so state can be recovered.
- **Region:** the `aws_region` variable sets it, and every environment states it explicitly.
- **Images:** the root modules take `web_image_digest` and `agent_image_digest`. Pipelines pass the digest of the image built from the commit being deployed. Mutable tags are never deployed.

## Key module details
- **network:**
  - Private subnets for ECS tasks and the AgentCore runtime (VPC network mode).
  - Interface or gateway endpoints for `bedrock-runtime`, `bedrock-agentcore`, S3, DynamoDB, SQS, EventBridge, ECR (api and dkr), CloudWatch Logs, SSM, Secrets Manager and STS.
  - Egress to the internet only if a later integration needs it.
- **web_service:**
  - Fargate service with at least two tasks across AZs and target-tracking autoscaling.
  - ALB with HTTPS only (an HTTP listener redirects), an ACM certificate, application-cookie stickiness and WebSockets.
  - The task role may: read/write the jobs table; read the artworks prefix (for presigning); call `InvokeAgentRuntime` on this runtime's ARN; consume the `job-events` queue; read `/atelier/{env}/web/*` in SSM.
- **agent_runtime:**
  - The AgentCore runtime points at the agent ECR image digest. Environment variables carry the resource names and the guardrail id and version.
  - The execution role may: call `bedrock:InvokeModel` / `Converse` on **only** the configured model ARNs or inference profiles; call `ApplyGuardrail` on this guardrail; `PutObject` to `artworks/*`; `PutEvents` to the bus; write logs and traces.
- **guardrails:** content filters and denied topics come from variables (to be refined by the Phase 3 compliance and brand enablers). The published version number is passed to the agent.
- **storage:**
  - **Artworks bucket:** SSE-KMS with a customer-managed key, public access blocked, TLS-only bucket policy, versioning, and lifecycle rules for old attempts.
  - **Jobs table:** on-demand capacity, point-in-time recovery, KMS, TTL for abandoned drafts.
- **events:**
  - A custom bus `atelier-{env}`.
  - A rule for `source = atelier.agent` that targets the SQS `job-events` queue. That queue has a DLQ (`maxReceiveCount` from tfvars) and a KMS key.
  - An archive on the bus gives the audit trail, with retention from tfvars.
- **observability:**
  - Alarms on: DLQ depth > 0, the job failure rate, p95 time to first image approaching the KPI, 5xx on the ALB, and agent error metrics.
  - One dashboard per environment.
- **app_config:**
  - Writes non-secret runtime config, such as ARNs and names, to SSM Parameter Store under `/atelier/{env}/...`.
  - Creates Secrets Manager **secrets without values**. Values are set out-of-band, so they never enter Terraform state or the repo.

## GitHub Actions
| Workflow | Trigger | Steps |
|---|---|---|
| `ci-web.yml` | PR / push on `web/**`, `contracts/**` | restore → build → `dotnet format --verify-no-changes` → unit, component, architecture, integration (Testcontainers) and E2E tests → on `main`: publish the container image and push to dev ECR |
| `ci-agent.yml` | PR / push on `agent/**`, `contracts/**` | `uv sync --frozen` → ruff → mypy → pytest (unit, contract, adapters, offline) → codegen check → eval smoke (only if prompts, graph or model config changed) → on `main`: buildx arm64 image and push to dev ECR |
| `ci-infra.yml` | PR / push on `infra/**` | `terraform fmt -check` → `validate` → tflint → checkov → `plan` per environment, posted to the PR |
| `deploy.yml` (reusable) | Called after CI on `main`, or manually | Inputs: environment, image digests. Steps: OIDC role → `terraform plan` → `apply`. **dev** runs automatically. **test** and **prod** use GitHub Environments with required reviewers. **prod** also requires the full eval gate to pass against test |
| `eval-nightly.yml` | Schedule | Live LLM tests and the full eval set against dev. Publishes the report and opens an issue on regression |

Rules for every workflow:
- **No AWS keys in GitHub.** AWS access is only through `aws-actions/configure-aws-credentials` with `role-to-assume`. The OIDC trust policy restricts `sub` to `repo:<org>/<repo>:environment:<env>` (or `ref:refs/heads/main` for dev).
- Least-privilege `permissions:` at the job level (`id-token: write` only where needed).
- Third-party actions are pinned to a commit SHA.
- Dependabot or Renovate updates NuGet, uv, Terraform providers and actions.
- gitleaks runs on every PR.

## Promotion flow
```mermaid
flowchart LR
    pr[PR] --> ci[CI: tests + plan]
    ci --> merge[merge to main]
    merge --> build[build images<br/>push to ECR, digest]
    build --> dev[deploy dev<br/>auto]
    dev --> test[deploy test<br/>approval]
    test --> gate{full eval<br/>on test}
    gate -- pass --> prod[deploy prod<br/>approval]
    gate -- fail --> stop[blocked]
```
- Images are promoted by digest. ECR replication or a cross-account pull policy makes the dev-built image available to test and prod without a rebuild.
- **Rollback:** re-run `deploy.yml` with the previous digests. Terraform state and image immutability make this a plan/apply.
