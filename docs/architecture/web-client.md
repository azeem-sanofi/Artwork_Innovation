# Web client (ASP.NET Core, .NET 10 LTS)

## Platform choice
- **.NET 10 (LTS).**
  - .NET 11 is a Standard-Term Support release, so production stays on LTS.
  - `global.json` pins the SDK feature band.
  - Upgrade at the next LTS.
- **Blazor Web App** ([ADR 0003](adr/0003-blazor-web-app-dotnet10.md)):
  - Static server-side rendering for pages (job history, artwork detail).
  - **Interactive Server** render mode for the prompt form and the live job panel.
  - Every AWS call runs on the server, so the browser never holds AWS or agent credentials.
  - `Atelier.Web.Client` holds components that are free of server dependencies, so they can move to Interactive Auto/WebAssembly later without a rewrite.
- **Minimal APIs** under `/api/v1`. They give a stable HTTP surface for the contract, for automation and for future clients. The Blazor components call the same application use cases directly, not over HTTP.
- **Hosting:**
  - ECS Fargate behind an ALB with HTTPS.
  - The ALB keeps WebSockets enabled and uses **sticky sessions**, because Blazor Server circuits are bound to one instance.

## Project responsibilities and dependency rules
```mermaid
flowchart TB
    Web[Atelier.Web<br/>host, components, endpoints] --> Application
    Web --> Infrastructure
    Web --> ServiceDefaults
    WebClient[Atelier.Web.Client] --> Application
    Web --> WebClient
    Infrastructure[Atelier.Infrastructure<br/>AWS adapters] --> Application
    Infrastructure --> Contracts[Atelier.Contracts<br/>generated]
    Application[Atelier.Application<br/>use cases, ports] --> Domain[Atelier.Domain<br/>Job, Revision, JobStatus]
    AppHost[Atelier.AppHost<br/>local only] -.-> Web
```
- **Domain:**
  - The `Job` aggregate holds an ordered list of `Revision`s.
  - `JobStatus` is a state machine: `Queued → Submitted → Running → Completed | Failed | TimedOut`. Every transition is validated in the domain.
  - The domain has no I/O.
- **Application:**
  - Use cases: `CreateJob`, `ReviseJob`, `GetJob`, `ListJobs`, `ApplyJobEvent`.
  - Ports: `IAgentInvoker`, `IJobRepository`, `IArtworkStore`, plus `TimeProvider`.
  - Validates input such as prompt length and allowed styles.
- **Infrastructure** (AWS SDK for .NET adapters):
  - `AgentCoreAgentInvoker` (BedrockAgentCore `InvokeAgentRuntime`)
  - `DynamoDbJobRepository`, using optimistic concurrency on a `version` attribute
  - `S3ArtworkStore`, which issues presigned GET URLs with a TTL from config
  - `SqsJobEventConsumer`
- **ServiceDefaults:**
  - OpenTelemetry for traces, metrics and logs, exported over OTLP to the ADOT sidecar.
  - Health checks: `/health/live` and `/health/ready`.
  - `Microsoft.Extensions.Http.Resilience` for HTTP clients.
  - AWS SDK retry mode set from config.
- **ArchitectureTests** (NetArchTest) enforce the arrows in the diagram above. For example, Domain must not reference anything, and Application must not reference Infrastructure.

## Background services (in `Atelier.Web`)
| Service | Responsibility |
|---|---|
| `JobEventConsumer` | Long-polls the SQS `job-events` queue. Validates each message against the contract, applies it through `ApplyJobEvent`, then deletes it. Handling is idempotent on `jobId + revision + type`. A poison message goes to the DLQ after `maxReceiveCount`. |
| `JobTimeoutReaper` | Marks jobs `TimedOut` if they stay `Submitted` or `Running` longer than `Jobs:TimeoutMinutes` |

Every web instance consumes from the same queue. That's safe because the jobs table is updated with optimistic concurrency, and the web app is its only writer ([ADR 0004](adr/0004-async-jobs-single-writer.md)).

## Live job updates
- **Phase 1:**
  - The interactive job panel polls `GetJob` on the server with a `PeriodicTimer`, every `Jobs:PollIntervalSeconds`.
  - The poll is a server-to-DynamoDB read, not browser polling, and it stops when the job reaches a final status.
- **Phase 2:**
  - Add a Valkey (ElastiCache) pub/sub backplane. The instance that consumes an event publishes it, and the instance holding the user's circuit pushes it to the component.
  - The `IJobUpdateNotifier` port is introduced in Phase 1, so this is an adapter swap.

## HTTP surface (`/api/v1`)
| Method and path | Purpose |
|---|---|
| `POST /api/v1/jobs` | Create a job (prompt, style). Returns `202` with the job id and a `Location` header |
| `GET /api/v1/jobs/{id}` | Job with its revisions, status and result (image as a presigned URL) |
| `POST /api/v1/jobs/{id}/revisions` | Regenerate with a refined prompt |
| `GET /api/v1/jobs` | Paged history for the current user |

- **OpenAPI:**
  - Built in through `Microsoft.AspNetCore.OpenApi`.
  - The document is published in dev and test only.
- **Errors** use `ProblemDetails` (RFC 9457).
- **Rate limiting:** a per-user fixed-window limiter for job creation, with limits from config.
- **Antiforgery** protects forms.
- **Request size limits** cap prompt length.

## Configuration
- Strongly typed options, each bound from one section and validated with `ValidateDataAnnotations().ValidateOnStart()`:
  - `AgentOptions`: runtime ARN, qualifier, contract version
  - `JobsOptions`: table name, timeout, poll interval
  - `StorageOptions`: bucket, presign TTL
  - `EventsOptions`: queue URL
  - `RateLimitOptions`
- The load order is in [security-and-configuration.md](security-and-configuration.md#web).
- **No ARN, bucket or queue name is hard-coded.** Terraform writes them to SSM Parameter Store, and the app reads them at startup.

## Local development (Aspire AppHost)
- `Atelier.AppHost` starts:
  - `Atelier.Web`
  - the Python agent through Aspire's Python hosting, with `ATELIER_ENV=local` and fake adapters
  - a LocalStack container for S3, DynamoDB, SQS and EventBridge, plus an init script that creates the resources
- The Aspire dashboard shows traces across web and agent.
- **Local mode differs from production in one way:**
  - In local mode the web app reaches the agent through an `HttpAgentInvoker` that calls the agent's local HTTP endpoint.
  - In production the same `IAgentInvoker` port uses the AgentCore Runtime adapter.
  - `Agent:Mode` (`AgentCore` | `LocalHttp`) selects the adapter.
- Aspire is a **development tool only**. Deployment is Terraform.

## Build and packaging
- `.slnx` solution, Central Package Management, nullable enabled, `TreatWarningsAsErrors`, .NET analyzers, `dotnet format --verify-no-changes` in CI.
- Container image: `dotnet publish -t:PublishContainer` on a chiseled ASP.NET runtime image. It runs as non-root and needs no Dockerfile. The image is tagged with the git SHA and pushed to ECR.

## Authentication (Phase 3)
- `AddAuthentication().AddOpenIdConnect(...)` is wired behind `Auth:Enabled`.
- The OIDC client secret comes from Secrets Manager.
- Role-based authorization policies (`Creator`, `Reviewer`, `Admin`) are declared as names in Phase 1, so endpoints and components can be annotated now.
- Until Phase 3, dev and test are reachable only from the corporate network (an ALB security group or internal ALB).
- `requestedBy` carries an opaque user id from the first phase onward.
