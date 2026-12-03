# Atelier Digital Arts: architecture

**Intent (master):** Jira Epic [A360SC-3](https://sanofi.atlassian.net/browse/A360SC-3). This folder covers *how* we build what the Epic asks for. When scope or constraints change, update the Epic first, then these docs.

| Document | What it covers |
|---|---|
| [solution-layout.md](solution-layout.md) | Repo structure and why it lets the web client and the agent deploy independently |
| [web-client.md](web-client.md) | ASP.NET Core / Blazor web client design |
| [agent.md](agent.md) | Python LangGraph agent on Bedrock AgentCore |
| [testing-and-evals.md](testing-and-evals.md) | Test layers, offline and live LLM tests, evaluations, release gates |
| [infrastructure-and-deployment.md](infrastructure-and-deployment.md) | Terraform, environments, GitHub Actions |
| [security-and-configuration.md](security-and-configuration.md) | Credentials, configuration files, data protection |
| [adr/](adr/) | Architecture Decision Records |

## System context
```mermaid
flowchart LR
    user([Creator<br/>browser])
    subgraph atelier [Atelier Digital Arts - AWS account]
        web[Web client<br/>ASP.NET Core / Blazor]
        agent[Image creator agent<br/>LangGraph on AgentCore]
    end
    bedrock[(Amazon Bedrock<br/>image model, Claude, Guardrails)]
    idp[(Identity provider<br/>Phase 3)]

    user -- HTTPS --> web
    web -- InvokeAgentRuntime<br/>contracts/v1 --> agent
    agent -- events --> web
    agent --> bedrock
    web -. OIDC, Phase 3 .-> idp
```

## Containers
```mermaid
flowchart TB
    browser([Browser])
    subgraph vpc [VPC - private subnets]
        alb[ALB<br/>HTTPS, sticky sessions]
        subgraph ecs [ECS Fargate]
            webapp[Atelier.Web<br/>Blazor + /api/v1]
            adot[ADOT collector sidecar]
        end
    end
    runtime[AgentCore Runtime<br/>atelier_agent container, arm64]
    ddb[(DynamoDB<br/>jobs table)]
    s3[(S3<br/>artworks bucket)]
    bus{{EventBridge<br/>custom bus + archive}}
    sqs[[SQS job-events<br/>+ DLQ]]
    br[(Bedrock<br/>models + Guardrails)]
    cw[(CloudWatch / X-Ray<br/>AgentCore Observability)]
    ssm[(SSM Parameter Store<br/>Secrets Manager)]

    browser --> alb --> webapp
    webapp -- create / update job<br/>single writer --> ddb
    webapp -- InvokeAgentRuntime --> runtime
    webapp -- presigned GET --> s3
    runtime -- InvokeModel / Converse /<br/>ApplyGuardrail --> br
    runtime -- PutObject --> s3
    runtime -- PutEvents --> bus --> sqs
    sqs -- consume --> webapp
    webapp --> adot --> cw
    runtime --> cw
    webapp -. startup config .-> ssm
```

## Generation job sequence
```mermaid
sequenceDiagram
    autonumber
    actor U as Creator
    participant W as Atelier.Web
    participant D as DynamoDB (jobs)
    participant A as Agent (AgentCore)
    participant B as Bedrock
    participant S as S3
    participant E as EventBridge → SQS

    U->>W: Submit prompt
    W->>D: Put Job (Queued, revision 1)
    W->>A: InvokeAgentRuntime(GenerationRequest v1)
    A-->>W: Accepted (async task started)
    W->>D: Update Job (Submitted)
    A->>B: ApplyGuardrail (input)
    A->>B: Converse: refine prompt
    A->>E: JobProgressed(refined)
    A->>B: InvokeModel: generate image
    A->>S: PutObject(image)
    A->>B: Converse (multimodal): describe artwork
    A->>B: ApplyGuardrail (output)
    A->>E: JobCompleted(image key, description, provenance)
    E->>W: SQS message
    W->>D: Update Job (Completed, result)
    loop Phase 1: server-side poll
        W->>D: Get Job
    end
    W->>U: Show image (presigned URL) + description
    U->>W: Refine prompt → new revision (repeat from step 2)
```

Error paths:
- When a guardrail blocks, or retries run out, the agent emits `JobFailed` with a reason code.
- When no event arrives within `Jobs:TimeoutMinutes`, the web reaper marks the job `TimedOut`.
- Messages that fail processing go to the SQS DLQ and raise an alarm.

## Deployment view
```mermaid
flowchart LR
    gh[GitHub Actions<br/>OIDC]
    subgraph dev [AWS account: dev]
        d[web + agent + data]
    end
    subgraph test [AWS account: test]
        t[web + agent + data]
    end
    subgraph prod [AWS account: prod]
        p[web + agent + data]
    end
    gh -- auto on main --> dev
    gh -- approval --> test
    gh -- approval + eval gate --> prod
```
Every environment is built from the same Terraform modules with its own `tfvars` and state. See [infrastructure-and-deployment.md](infrastructure-and-deployment.md).

## Traceability to Epic A360SC-3
| Epic item | Where it is addressed |
|---|---|
| .NET web client to submit prompts and track results | [web-client.md](web-client.md) (Blazor Web App, `/api/v1/jobs`) |
| Agent backend producing image and description | [agent.md](agent.md) (LangGraph workflow) |
| Versioned API contract client ↔ agent | [solution-layout.md](solution-layout.md#contracts), [ADR 0002](adr/0002-contracts-first-json-schema.md) |
| Async jobs with status, history, audit trail | Sequence above, [ADR 0004](adr/0004-async-jobs-single-writer.md) |
| Storage of briefs, images and descriptions | DynamoDB jobs table and S3 artworks bucket ([infrastructure-and-deployment.md](infrastructure-and-deployment.md)) |
| Infrastructure as code (Terraform) | [infrastructure-and-deployment.md](infrastructure-and-deployment.md), [ADR 0008](adr/0008-terraform-layout-and-state.md) |
| Observability | AgentCore Observability and OpenTelemetry ([ADR 0006](adr/0006-aws-native-observability-and-evals.md)) |
| Evaluation set for the agent | [testing-and-evals.md](testing-and-evals.md) |
| Every agent decision, prompt version and model call logged | Provenance block on results and traces ([agent.md](agent.md#provenance)) |
| Guardrails on inputs and outputs | `guard_input` and `guard_output` nodes, Bedrock Guardrails |
| KPI: brief to first image ≤ 10 min | Deterministic latency evaluator and a CloudWatch metric |
| Authentication and RBAC (Phase 3) | OIDC seam in [web-client.md](web-client.md#authentication-phase-3) |
| No credentials in code | [security-and-configuration.md](security-and-configuration.md), [ADR 0009](adr/0009-no-static-credentials.md) |

## Phasing
| Phase | Architecture scope |
|---|---|
| 1: thin slice | One style. Prompt in, image and description out, regenerate. Server-side polling. Runs end to end in dev with all test layers and the eval gate. |
| 2 | More styles and formats, step-by-step refinement, push updates through a Valkey backplane, usage and cost reporting |
| 3 | OIDC authentication and RBAC, compliance, brand and data-classification enablers, integrations, scale and hardening |

## Open items (verify at scaffold time)
1. **Image model:** which Bedrock image model is available and approved in the chosen region (Amazon Nova Canvas or Stability). Model IDs are config only.
2. **Terraform resources:** the exact names of the AgentCore resources in the Terraform AWS provider, and the minimum provider version. Also confirm the AgentCore async-task and session-id behaviour against the current SDK.
3. **Region and accounts:** the AWS region and account structure under the Sanofi landing zone.
4. **Later phases:** when to add the Valkey backplane (Phase 2), and which identity provider to use for Phase 3 authentication.
