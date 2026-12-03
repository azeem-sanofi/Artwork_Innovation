# Security and configuration

## Rule: no credentials in code, config files or Terraform state
Application code never builds credentials. The .NET and Python AWS SDKs both use their **default credential chain**, which finds the right identity in each place. See [ADR 0009](adr/0009-no-static-credentials.md).

| Where the code runs | Identity | How it gets AWS access |
|---|---|---|
| Web on ECS Fargate | ECS **task role** | Container credentials endpoint (automatic) |
| Agent on AgentCore Runtime | AgentCore **execution role** | Provided by the runtime (automatic) |
| GitHub Actions | Per-environment **deploy role** | GitHub OIDC → `sts:AssumeRoleWithWebIdentity` |
| Developer laptop | IAM Identity Center user | `aws sso login --profile atelier-dev`. The CLI caches short-lived tokens in the user profile, never in the repo |

## Where secrets live ("credential managers")
| Secret type | Store | Read by |
|---|---|---|
| Application secrets (for example the Phase 3 OIDC client secret) | **AWS Secrets Manager** `/atelier/{env}/...` | Web: the `Amazon.Extensions.Configuration.SystemsManager` provider at startup, with a reload interval. Agent: the Secrets Manager client with a TTL cache, if one is ever needed |
| Credentials for any outbound third-party API the agent calls | **Bedrock AgentCore Identity** (token vault) | The agent, through the AgentCore Identity SDK, at call time |
| Developer-only local secrets | **.NET user-secrets** (web). **OS credential store** through `keyring` (Windows Credential Manager; Python) | Local runs only |
| Git credentials | **Git Credential Manager** | git |

Phase 1 needs **no application secrets at all**: every AWS call uses IAM roles. The stores above are in place so later phases have a home for secrets that isn't the code.

### Safeguards
- **Terraform** creates Secrets Manager secrets *without* values (`aws_secretsmanager_secret` only). Values are set by an authorised person or an automated rotation, so they never enter state, plans or the repo.
- **gitleaks** runs in pre-commit and in CI. A finding fails the build.
- **`.gitignore`** covers `.env*`, `appsettings.*.local.json`, `*.tfstate*`, `.terraform/` and cassette files that haven't been scrubbed (`tests/offline/cassettes/*.raw.yaml`).
- **vcrpy filters** strip auth and session headers from recorded cassettes. A CI check fails if a cassette contains `X-Amz-Security-Token` or an account id pattern.
- **Logs** never contain secrets. Prompts and descriptions are logged only at the level allowed by the data-classification enabler (Phase 3). Until then, log their length and hash, not the full text.

## Configuration
Every tunable value lives in a configuration file or comes from Terraform outputs. Code holds no environment-specific literals: no ARNs, bucket names, model IDs, timeouts or thresholds.

### Web
Later sources override earlier ones:
1. `appsettings.json`: defaults, with no environment values
2. `appsettings.{Environment}.json`: `Development`, `Dev`, `Test`, `Prod` overlays
3. SSM Parameter Store `/atelier/{env}/web/*`: written by Terraform `app_config`
4. Secrets Manager references through the same provider
5. Environment variables, set in the ECS task definition by Terraform
6. Locally only: `dotnet user-secrets`

Bound to typed Options classes and checked with `ValidateDataAnnotations().ValidateOnStart()`. A missing or invalid value stops startup.

| Section | Examples |
|---|---|
| `Agent` | `Mode` (`AgentCore`/`LocalHttp`), `RuntimeArn`, `Qualifier`, `ContractVersion`, `LocalBaseUrl` |
| `Jobs` | `TableName`, `TimeoutMinutes`, `PollIntervalSeconds` |
| `Storage` | `ArtworksBucket`, `PresignTtlMinutes` |
| `Events` | `QueueUrl`, `MaxMessages`, `WaitTimeSeconds` |
| `RateLimit` | `JobsPerWindow`, `WindowSeconds` |
| `Auth` (Phase 3) | `Enabled`, `Authority`, `ClientId`, `ClientSecret` (Secrets Manager reference) |

### Agent
Later sources override earlier ones:
1. `agent/config/base.yaml`: defaults
2. `agent/config/{ATELIER_ENV}.yaml`: `local`, `dev`, `test`, `prod`
3. Environment variables, prefixed `ATELIER_` and set on the AgentCore runtime by Terraform (resource names, guardrail id and version)

Loaded by `pydantic-settings` into one validated `Settings` object, which fails fast on startup. The keys are listed in [agent.md](agent.md#configuration-agentconfig).

### Evals and infrastructure
| File | Holds |
|---|---|
| `agent/evals/thresholds.yaml` | Pass levels per metric and dataset, and the judge calibration threshold |
| `agent/evals/rubrics/*.yaml` | Versioned judge rubrics |
| `infra/envs/*/terraform.tfvars` | Region, sizing, retention, alarm thresholds, model ARNs allowed for IAM. **No secrets** |

## Data protection
- **Encryption at rest:** KMS customer-managed keys for S3, DynamoDB, SQS, CloudWatch Logs and Secrets Manager.
- **Encryption in transit:** TLS only. Bucket policies deny requests that aren't TLS.
- **Network:** traffic from ECS and the agent to AWS services goes through VPC endpoints. Until Phase 3 authentication, the web app is reachable only from the corporate network.
- **Least privilege:** each role is scoped to specific resource ARNs, and Bedrock access to the configured model ARNs only. IAM Access Analyzer runs in each account.
- **Content safety:** Bedrock Guardrails run on both input and output. Adversarial eval cases must pass before prod.
- **Abuse limits:** maximum prompt length, per-user rate limits, the job deadline and `max_attempts` together bound how much cost one user can cause.
- **Audit:** CloudTrail (management and data events on the artworks bucket), the EventBridge archive of every job event, and provenance on every result.
- **Pending enablers (Epic, Phase 3):** data classification of briefs and outputs, IP and content rules, brand rules. The design keeps hooks for them: guardrail configuration, logging levels and retention variables.
