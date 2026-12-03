# Architecture Decision Records

Each ADR records one decision: its context, the decision and its consequences. To change a decision, add a new ADR that supersedes the old one. Don't rewrite an accepted ADR.

| # | Decision | Status |
|---|---|---|
| [0001](0001-monorepo-two-deployable-units.md) | Monorepo with two independently deployable units | Accepted |
| [0002](0002-contracts-first-json-schema.md) | Contracts-first JSON Schema with codegen and N/N-1 support | Accepted |
| [0003](0003-blazor-web-app-dotnet10.md) | Blazor Web App on .NET 10 LTS, Interactive Server | Accepted |
| [0004](0004-async-jobs-single-writer.md) | Async jobs: AgentCore async invoke, events, single-writer DynamoDB | Accepted |
| [0005](0005-langgraph-on-agentcore-hexagonal.md) | LangGraph agent on AgentCore Runtime with hexagonal ports | Accepted |
| [0006](0006-aws-native-observability-and-evals.md) | AWS-native observability and in-repo evals | Accepted |
| [0007](0007-layered-test-strategy.md) | Layered test strategy with offline replay and live LLM tests | Accepted |
| [0008](0008-terraform-layout-and-state.md) | Terraform layout, per-environment accounts, S3-native state locking | Accepted |
| [0009](0009-no-static-credentials.md) | No static credentials: IAM roles, GitHub OIDC, Secrets Manager, AgentCore Identity | Accepted |

Template for a new ADR: `# NNNN. Title` · **Status** · **Date** · **Context** · **Decision** · **Consequences**
