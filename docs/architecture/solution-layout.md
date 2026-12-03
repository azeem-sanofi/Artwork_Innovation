# Solution layout

One repository holds two **independently deployable units**: the web client and the agent. They share only the versioned contracts and the Terraform modules. See [ADR 0001](adr/0001-monorepo-two-deployable-units.md).

```
/
├── contracts/
│   └── v1/
│       ├── generation-request.schema.json     # web → agent
│       ├── job-event.schema.json               # agent → web (progressed | completed | failed)
│       └── examples/                           # valid and invalid payloads, used by tests on both sides
├── web/                                        # .NET solution
│   ├── Atelier.slnx
│   ├── global.json                             # SDK pin
│   ├── Directory.Build.props                   # nullable, warnings as errors, analyzers
│   ├── Directory.Packages.props                # central package versions
│   ├── src/
│   │   ├── Atelier.Web/                        # host: Blazor components, /api/v1 endpoints, BackgroundServices
│   │   ├── Atelier.Web.Client/                 # WASM-ready interactive components (for Auto mode later)
│   │   ├── Atelier.Application/                # use cases and ports
│   │   ├── Atelier.Domain/                     # Job / Revision aggregate, status state machine
│   │   ├── Atelier.Infrastructure/             # AWS SDK adapters
│   │   ├── Atelier.Contracts/                  # C# types generated from contracts/
│   │   ├── Atelier.ServiceDefaults/            # OpenTelemetry, health, resilience
│   │   └── Atelier.AppHost/                    # Aspire: local orchestration only
│   └── tests/
│       ├── Atelier.Domain.UnitTests/
│       ├── Atelier.Application.UnitTests/
│       ├── Atelier.Web.ComponentTests/         # bUnit
│       ├── Atelier.IntegrationTests/           # WebApplicationFactory + Testcontainers
│       ├── Atelier.ArchitectureTests/          # layer rules
│       └── Atelier.E2E/                        # Playwright
├── agent/                                      # Python package
│   ├── pyproject.toml / uv.lock / .python-version
│   ├── Dockerfile                              # linux/arm64 for AgentCore Runtime
│   ├── config/                                 # base.yaml + one overlay per environment
│   ├── prompts/                                # <prompt_name>/v<N>.yaml
│   ├── src/atelier_agent/
│   │   ├── entrypoint.py                       # AgentCore app, thin
│   │   ├── settings.py
│   │   ├── contracts/                          # pydantic models generated from contracts/
│   │   ├── graph/                              # state, builder, nodes/
│   │   ├── ports/                              # Protocols
│   │   ├── adapters/                           # bedrock/, aws/, fakes/
│   │   ├── prompts/                            # loader and registry
│   │   └── observability/
│   ├── tests/                                  # unit/ contract/ adapters/ offline/ live/
│   └── evals/                                  # datasets/ rubrics/ evaluators/ thresholds.yaml run_evals.py
├── infra/
│   ├── bootstrap/                              # once per account: state bucket, GitHub OIDC, deploy roles
│   ├── modules/                                # network, ecr, web_service, agent_runtime, guardrails,
│   │                                           # storage, events, observability, app_config
│   └── envs/{dev,test,prod}/                   # root modules: main.tf, backend.tf, terraform.tfvars
├── .github/workflows/                          # ci-web, ci-agent, ci-infra, deploy, eval-nightly
├── scripts/                                    # contract codegen, local bootstrap
├── docs/                                       # intent.md, templates/, architecture/
├── .editorconfig  .gitignore  .gitleaks.toml  .pre-commit-config.yaml
└── CLAUDE.md
```

## Why this layout makes deployments easier
| Concern | How the layout handles it |
|---|---|
| Deploy one side without the other | Each unit has its own pipeline, triggered by path filters (`web/**`, `agent/**`, `contracts/**`), and its own ECR repository |
| Know exactly what is running | Images are immutable and tagged with the git SHA. Terraform takes the **image digest** as a variable (`web_image_digest`, `agent_image_digest`), so a deploy is a reviewed `terraform plan` |
| Avoid breaking the other side | The agent accepts contract versions N and N-1. The web client sends the newest version that the running agent advertises in its config. So either side can deploy first |
| Same shape in every environment | `infra/envs/*` call the same modules. Only `terraform.tfvars` differs |
| Local development without AWS | The Aspire AppHost runs the web app, the agent (in `local` mode with fake adapters) and LocalStack |
| Change only what's needed | `infra/` changes go through `ci-infra`, which posts a plan per environment on the PR |

## Contracts
- `contracts/` is the **only** code-level coupling between web and agent.
- The schemas are JSON Schema (draft 2020-12). They are the source of truth, and both sides generate their types from them:
  - .NET: NJsonSchema generates `Atelier.Contracts` at build time.
  - Python: `datamodel-code-generator` generates pydantic v2 models into `atelier_agent/contracts/`, via `scripts/codegen`. CI fails if the generated files are stale.
- `contracts/v1/examples/` holds valid and invalid payloads. The contract tests on **both** sides validate these examples, so drift is caught on whichever side changes.
- Every payload carries `schemaVersion`. A new major version means a new `contracts/v2/` folder; v1 stays until no running web version sends it.

### v1 payloads (outline)
- **GenerationRequest:**
  - `schemaVersion`, `jobId`, `revision`, `prompt`
  - `style` (enum; one value in Phase 1)
  - `previous` (optional: prior prompt, refined prompt, description, image key; used for regenerate)
  - `requestedBy` (opaque user id)
  - `correlationId`
- **JobEvent:**
  - `schemaVersion`, `jobId`, `revision`, `type` (`progressed` | `completed` | `failed`), `occurredAt`
  - `stage` (for `progressed`)
  - `result` (for `completed`): `imageKey`, `description`, `refinedPrompt`, `provenance`
  - `error` (for `failed`): `code`, `message`, `retryable`
