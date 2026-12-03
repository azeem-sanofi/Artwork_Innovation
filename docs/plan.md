# Plan: Atelier Digital Arts architecture design (docs only)

## Context
Epic [A360SC-3](https://sanofi.atlassian.net/browse/A360SC-3) is `intent-approved`. The repo has no code yet (only `docs/intent.md`, `docs/templates/`, `CLAUDE.md`). Before scaffolding, we need an architecture design that fixes:
- the solution layout, so the web client and the agent can be deployed independently
- a current ASP.NET web client design
- an agent design with a full testing and evaluation strategy
- config-file-driven settings with no hard-coded credentials
- Terraform IaC and a GitHub Actions deployment

**Decisions from the user:** this step produces **architecture docs only** (no code). CI/CD is **GitHub Actions**. Evals and tracing **stay inside AWS** (no SaaS such as LangSmith).

## Step 0: review gate (done)
**Status:** approved on 2026-12-03. The deliverables below have been written to `docs/architecture/`.
1. Write this plan, unchanged, to `docs/plan.md` so it can be reviewed in the repo.
2. **Stop and wait for review feedback.** Apply any changes the reviewers ask for to `docs/plan.md`.
3. Only once the user approves `docs/plan.md`, write the deliverables below.

## Deliverables (after review, all new files under `docs/architecture/`)
| File | Content |
|---|---|
| `README.md` | Overview, C4 context and container diagrams (Mermaid), job sequence diagram, deployment view, and a table tracing each Epic in-scope item to a component |
| `solution-layout.md` | Repo tree (below) and why it supports independent deployments |
| `web-client.md` | .NET design (below) |
| `agent.md` | Agent design (below) |
| `testing-and-evals.md` | Test pyramid for web and agent, offline/replay tests, live LLM tests, evals and release gates |
| `infrastructure-and-deployment.md` | Terraform layout, environments, state, GitHub Actions pipelines |
| `security-and-configuration.md` | Credential strategy, config hierarchy per component, data protection |
| `adr/0001`–`0009-*.md` | One short ADR per key decision (list at the end) |

Also add one short section to `CLAUDE.md` pointing to `docs/architecture/` and listing its key decisions. `docs/intent.md` stays unchanged.

---

## Design content

### 1. Solution layout (monorepo, two independently deployable units)
```
contracts/v1/          JSON Schemas: job request, job events (progress/completed/failed), shared examples/
web/                   .NET solution (Atelier.slnx, global.json, Directory.Build.props, Directory.Packages.props)
  src/  Atelier.Web · Atelier.Web.Client · Atelier.Application · Atelier.Domain
        Atelier.Infrastructure · Atelier.Contracts (generated) · Atelier.ServiceDefaults · Atelier.AppHost (local only)
  tests/ *.UnitTests · Atelier.Web.ComponentTests · Atelier.IntegrationTests · Atelier.E2E · Atelier.ArchitectureTests
agent/                 Python package (pyproject.toml, uv.lock, Dockerfile linux/arm64)
  config/  base.yaml, local.yaml, dev.yaml, test.yaml, prod.yaml
  prompts/ <prompt_name>/v<N>.yaml
  src/atelier_agent/  entrypoint · settings · contracts (generated) · graph/ · ports/ · adapters/ · prompts/ · observability/
  tests/   unit · contract · adapters · offline (cassettes) · live
  evals/   datasets/ · rubrics/ · evaluators/ · thresholds.yaml · run_evals.py
infra/  bootstrap/ (state bucket, GitHub OIDC, deploy roles) · modules/ · envs/{dev,test,prod}/
.github/workflows/  ci-web · ci-agent · ci-infra · deploy (reusable) · eval-nightly
scripts/  contract codegen, local bootstrap
.gitignore · .gitleaks.toml · .pre-commit-config.yaml · .editorconfig
```
**Why this layout supports independent deployments:**
- Path-filtered pipelines.
- Each unit ships its own immutable image to its own ECR repo, and Terraform takes the image digest as a variable.
- The versioned `contracts/` folder is the only coupling. The agent supports N and N-1 contract versions, so either side can deploy first.
- Codegen produces C# types (NJsonSchema) and pydantic models (datamodel-code-generator) from the same schemas.

### 2. Runtime flow (async, single-writer job store)
1. The Blazor UI calls the use case. `POST /api/v1/jobs` is also exposed for the contract and future clients. The web app writes the Job to **DynamoDB** (status `Queued`; the web app is the **only writer**).
2. The web app calls **AgentCore Runtime** `InvokeAgentRuntime` with a v1 request. The session id is derived from the job id.
3. The agent acknowledges at once and runs the LangGraph workflow as an AgentCore async task. It writes the image to **S3** and emits progress, completed and failed events to an **EventBridge** custom bus.
4. An EventBridge rule sends events to **SQS** (with a DLQ). A web `BackgroundService` consumes them and updates DynamoDB. The EventBridge archive gives the audit trail.
5. Phase 1: the interactive component polls job state server-side (interval from config). Phase 2: a Valkey pub/sub backplane pushes updates over the Blazor circuit. A reaper marks a job `TimedOut` after a configured limit.
6. The image is served through a **short-lived S3 presigned URL**. Download comes from the same URL.
7. **Regenerate** = a new Revision on the job. The previous prompt, refined prompt and description are passed in the request, so the agent stays stateless.

### 3. Web client (.NET 10 LTS; .NET 11 is STS, so stay on LTS for production)
- **Blazor Web App:**
  - Static SSR pages, with Interactive Server render mode for the prompt and job components.
  - AWS calls stay server-side, so no tokens reach the browser.
  - The ALB needs sticky sessions and WebSockets.
  - `Atelier.Web.Client` holds WASM-ready components for a later move to Auto mode.
- **Minimal APIs** under `/api/v1`:
  - Built-in OpenAPI (`Microsoft.AspNetCore.OpenApi`), ProblemDetails, rate limiting, antiforgery and health checks.
- **Layering:**
  - **Domain:** Job/Revision aggregate and status state machine.
  - **Application:** use cases `CreateJob`, `ReviseJob`, `GetJob`, `ListJobs`; ports `IAgentInvoker`, `IJobRepository`, `IArtworkStore`, `TimeProvider`.
  - **Infrastructure:** AWS SDK adapters (BedrockAgentCore, DynamoDB, S3 presigner, SQS consumer).
  - NetArchTest enforces the dependencies.
- **Shared service setup (ServiceDefaults):**
  - OpenTelemetry (OTLP to an ADOT sidecar, then CloudWatch/X-Ray).
  - `Microsoft.Extensions.Http.Resilience`, health endpoints.
- **Aspire AppHost (local dev only):**
  - Orchestrates the web app, the Python agent and LocalStack (S3, DynamoDB, SQS, EventBridge).
  - Production deploys through Terraform, not through Aspire.
- **Tooling:**
  - `.slnx`, Central Package Management, `global.json` SDK pin, nullable and warnings-as-errors, `dotnet format`.
  - `dotnet publish -t:PublishContainer` on a chiseled base image (no Dockerfile).
- **Authentication (Phase 3):** an OIDC seam (`AddAuthentication().AddOpenIdConnect`) behind config. The design leaves the place for it, but it is not implemented in Phase 1.

### 4. Agent (Python 3.13, uv, LangGraph on Bedrock AgentCore Runtime)
- **Hexagonal structure:**
  - `entrypoint.py` is thin (BedrockAgentCoreApp). It validates the request against the contract models, starts the async task and returns.
  - `graph/builder.py: build_graph(deps)` receives all ports by injection. Nothing in it constructs AWS clients.
- **Graph nodes:**
  1. `guard_input` (Bedrock Guardrails ApplyGuardrail)
  2. `refine_prompt` (Claude on Bedrock via `ChatBedrockConverse`)
  3. `generate_image` (Bedrock image model, ID from config)
  4. `describe_artwork` (multimodal Claude)
  5. `assess_quality`, which can route back to `generate_image` up to `max_attempts` from config
  6. `guard_output`
  7. `publish_result` (S3 and EventBridge)
  - Each node emits a progress event.
- **Ports** (Protocols): `ImageGenerator`, `ArtifactStore`, `EventPublisher`, `Guardrail`. The text LLM uses LangChain `BaseChatModel`. Each port has a Bedrock/AWS adapter and an in-memory fake (used in tests and `local` mode).
- **Prompts:**
  - Versioned YAML files.
  - The prompt id and version, model id, seed and temperature are recorded on every result and trace for audit and reproducibility.
- **Settings:** pydantic-settings, merging in this order: `config/base.yaml`, then `config/{ATELIER_ENV}.yaml`, then env vars (set by Terraform). Validation fails fast at startup.
- **Observability:**
  - `aws-opentelemetry-distro` provides AgentCore Observability with GenAI semantic conventions.
  - Logs are structured with structlog and correlated by `job_id`.
- **Tooling:** ruff, mypy (strict), pytest and pre-commit. The image is built for linux/arm64, which AgentCore requires.

### 5. Testing and evaluations
- **Web tests:**
  - xUnit v3 unit tests.
  - bUnit component tests.
  - Integration tests with `WebApplicationFactory` and Testcontainers (LocalStack).
  - Playwright E2E against the Aspire-hosted stack, with the agent in fake mode.
  - Contract tests that validate `contracts/v1/examples` against the schemas.
- **Agent test layers:**

| Layer | Purpose | Tools | When it runs |
|---|---|---|---|
| Unit | Node logic, routing and retry limits, prompt rendering, settings | pytest, `GenericFakeChatModel`, fake ports | Every PR |
| Contract | Request and event payloads match `contracts/v1` | jsonschema, shared examples | Every PR |
| Adapter | AWS call shapes and errors | moto (S3, EventBridge), botocore `Stubber` (bedrock-runtime) | Every PR |
| Offline/replay | Full graph against recorded real Bedrock responses, deterministic, no AWS | pytest-recording (vcrpy), cassettes scrubbed of auth headers, `record_mode=none` in CI; re-recorded on purpose when a prompt or model changes | Every PR |
| Live LLM | Smoke test of real models and guardrail in the dev account | `@pytest.mark.live`, GitHub OIDC | Nightly and before release |
| Evals | Output quality | see below | Smoke subset on PRs that touch prompts or the graph; full set nightly; release gate before prod |

- **Evals** (`agent/evals/`, all inside AWS):
  - **Golden dataset:** JSONL briefs with expected style, elements that must appear, adversarial and jailbreak cases, and content that must be refused.
  - **Deterministic evaluators:** schema validity, image format and dimensions, description length and language, time to first image against the KPI (≤ 10 min), cost per job.
  - **Model-graded evaluators:** a Bedrock Claude judge with versioned rubrics for prompt adherence, how faithfully the description matches the image (multimodal), style consistency and safety. Titan multimodal embeddings give a brief-to-image similarity score.
  - **Prompt changes** get a pairwise comparison against the baseline.
  - **Gates:** `thresholds.yaml` holds the pass levels. The judge is calibrated against human labels from time to time.
  - **Results:** JSON stored in an eval S3 bucket, a summary in the GitHub job summary, and trend metrics in CloudWatch.
  - **Production feedback:** sampled production outputs go through human review and then into the dataset.

### 6. Infrastructure (Terraform ≥ 1.10, AWS provider 6.x)
- **`bootstrap/`** (applied once per account):
  - State bucket: versioned, KMS-encrypted, with S3-native locking (`use_lockfile = true`, no DynamoDB lock table).
  - GitHub OIDC provider.
  - One deploy role per environment, trusted only for this repo and that GitHub Environment.
- **`modules/`:**
  - `network`: private subnets, plus VPC endpoints for bedrock-runtime, S3, DynamoDB, SQS, ECR, logs, SSM and Secrets Manager.
  - `ecr`: immutable tags, scan on push.
  - `web_service`: ECS Fargate behind an HTTPS ALB (ACM certificate, stickiness), an ADOT sidecar, a least-privilege task role.
  - `agent_runtime`: the AgentCore runtime and its execution role. The role may invoke only the configured model ARNs and guardrail, write to the S3 prefix and put events.
  - `guardrails`: the Bedrock guardrail.
  - `storage`: S3 for artworks (SSE-KMS, public access blocked, lifecycle rules) and the DynamoDB jobs table (point-in-time recovery, KMS).
  - `events`: the custom bus, rules, SQS queue with DLQ, and the archive.
  - `observability`: log retention, alarms, a dashboard, Transaction Search.
  - `app_config`: SSM parameters written from Terraform outputs, and Secrets Manager secret *shells* whose values are set out-of-band so they never enter Terraform state.
- **`envs/{dev,test,prod}`:** the same modules with different `tfvars`. Separate AWS accounts are recommended (landing zone). The region is a variable.
- **GitHub Actions:**
  - `ci-web`: build, format check, tests, container image.
  - `ci-agent`: ruff, mypy, unit, contract, adapter and offline tests, arm64 image.
  - `ci-infra`: fmt, validate, tflint, checkov, and a plan posted to the PR.
  - `deploy` (reusable): dev deploys automatically on main. test and prod go through GitHub Environments with required reviewers, and the prod job requires the eval release gate.
  - `eval-nightly`.
  - AWS access is only through `aws-actions/configure-aws-credentials` with OIDC. No AWS keys are stored in GitHub.

### 7. Security and configuration
- **No static credentials anywhere:**
  - The code never constructs credentials. Both runtimes use the SDK's default credential chain.
  - Runtime: ECS task role and AgentCore execution role.
  - CI: GitHub OIDC.
  - Developers: IAM Identity Center (`aws sso login`).
- **Secret stores ("credential manager"):**
  - AWS Secrets Manager for application secrets, such as the Phase 3 OIDC client secret. The web app loads them via `Amazon.Extensions.Configuration.SystemsManager`.
  - **AgentCore Identity** token vault for any outbound credentials the agent needs.
  - Locally: `dotnet user-secrets`, and the OS credential store (Windows Credential Manager via `keyring`) for any secret a developer holds.
  - gitleaks runs in pre-commit and in CI. `.gitignore` covers `.env*` and local settings.
- **Config hierarchy:**

| Component | Load order (later wins) |
|---|---|
| Web | `appsettings.json` → `appsettings.{Env}.json` → SSM `/atelier/{env}/web/*` → Secrets Manager refs → env vars. Locally, user-secrets. Uses typed Options with `ValidateOnStart`. |
| Agent | `config/base.yaml` → `config/{env}.yaml` → env vars from Terraform. Model IDs, guardrail id/version, bucket and bus names, retry limits and timeouts all live in config. |
| Evals | `evals/thresholds.yaml`, `rubrics/*.yaml` |
| Infra | `envs/*/terraform.tfvars` (no secrets) |

- **Data protection:**
  - KMS customer-managed keys on S3, DynamoDB, SQS and logs.
  - TLS everywhere, private networking through VPC endpoints.
  - Guardrails on both input and output.
  - Request size limits and rate limiting.
  - Audit trail from CloudTrail plus the EventBridge archive.

### ADRs to write
1. Monorepo with two independently deployable units
2. Contracts-first JSON Schema with codegen and N/N-1 support
3. Blazor Web App on .NET 10 LTS with Interactive Server
4. Async jobs: AgentCore async invoke, events, single-writer DynamoDB
5. LangGraph agent on AgentCore Runtime with hexagonal ports
6. AWS-native observability and in-repo evals (no SaaS)
7. Layered test strategy including offline replay and live LLM tests
8. Terraform layout, per-env accounts, S3-native state locking
9. No static credentials: IAM roles, GitHub OIDC, Secrets Manager, AgentCore Identity

### Open items to record in the docs (verify at scaffold time)
- Which Bedrock image model is available and approved in the chosen region (Amazon Nova Canvas or Stability). Model IDs are config only.
- Exact names of the AgentCore resources in the Terraform AWS provider, and the minimum provider version.
- The AWS region and account structure under the Sanofi landing zone.
- Valkey backplane timing (Phase 2) and the identity provider for Phase 3 authentication.

## Verification
- Every Mermaid diagram renders (VS Code Markdown preview).
- The traceability table in `README.md` maps every in-scope item of A360SC-3 (web client, agent, versioned contract, async jobs and audit, storage, IaC, observability, evals, auth in Phase 3) to a component. Re-read the Epic through the Atlassian MCP to confirm.
- Search the docs for any literal secret, key or account id (none expected), and confirm every configurable value names its config file.
- Confirm the `CLAUDE.md` pointer section is added and `docs/intent.md` is unchanged.
