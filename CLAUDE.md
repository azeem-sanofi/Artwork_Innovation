# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project state

**Atelier Digital Arts** is an agentic artwork creator. A user submits a text prompt in a web client, and an AI agent backend returns an artwork image with a matching description. The user can refine the prompt and regenerate.

There is no application code yet. The repo holds only planning docs. There are no build, lint or test commands. Add them here once the first projects exist.

## Requirements live in Jira, not the repo

- **Jira Epic [A360SC-3](https://sanofi.atlassian.net/browse/A360SC-3) is the master intent.** Scope, constraints, risks, milestones and decisions are kept there. Read it with the Atlassian MCP tools (cloudId `sanofi.atlassian.net`) before making scope or architecture decisions.
- `docs/intent.md` is a **minimal** pointer to the Epic: a link, the intent status, the labels, the last sync date and a short summary. Don't add detail to it. To update it, re-read the Epic and sync only those fields.
- **Intent status comes from the Epic's labels** (for example `draft` → `intent-approved`). It does not come from the Jira workflow status or the "Epic Status" custom field. Ignore mismatches with those fields.
- `docs/templates/epic-intent-template.md` is the structure the Epic description follows. `docs/templates/jira-story-template.md` is the structure for child stories. Stories use Given/When/Then acceptance criteria, have an "Agent / automation specifics" section for agentic work, and link to the parent Epic. The story status flow is Backlog > Ready for Dev (Approved) > In Progress > In Review > Done.
- Architecture detail belongs in `docs/architecture/`, not in the Epic or intent.md.

## Architecture

The approved design is in [docs/architecture/](docs/architecture/README.md). Its decisions are recorded as ADRs in `docs/architecture/adr/`. To change a decision, add a superseding ADR; don't edit an accepted one. The approved plan is in [docs/plan.md](docs/plan.md), and it leads: when `docs/plan.md` changes, a project hook ([.claude/hooks/plan_sync_check.py](.claude/hooks/plan_sync_check.py)) asks for the `architecture-sync` subagent ([.claude/agents/architecture-sync.md](.claude/agents/architecture-sync.md)) to bring `docs/architecture/` back in line.

Key decisions to respect when writing code:
- **Two independently deployable units in one repo:** `web/` (.NET 10 LTS Blazor Web App, Interactive Server, minimal APIs under `/api/v1`) and `agent/` (Python 3.13, uv, LangGraph on Bedrock AgentCore Runtime, linux/arm64).
- **Contracts first:** `contracts/v<N>/` JSON Schemas are the only coupling between web and agent. Generate the C# and pydantic types from them; never hand-write them. The agent supports contract versions N and N-1.
- **Async jobs, single writer:** the web app alone writes the DynamoDB jobs table. The agent writes images to S3 and reports only through EventBridge events (delivered to SQS and consumed by the web app). The agent is stateless; regenerate context travels in the request.
- **Agent ports and adapters:** graph nodes depend only on `ports/` Protocols and LangChain `BaseChatModel`. Only `container.py` creates AWS clients or models. Prompts are versioned YAML files and are immutable once published. Every result carries provenance.
- **Testing:** PR CI never calls a model (unit, contract, adapter and offline vcrpy replay tests). Live tests use `@pytest.mark.live` and run nightly. Evals in `agent/evals/` stay inside AWS and are a blocking gate before prod.
- **Configuration:** no environment-specific literals in code. Web uses appsettings, then SSM, then Secrets Manager, with validated Options. Agent uses `config/base.yaml`, then `config/{ATELIER_ENV}.yaml`, then env vars.
- **No static credentials:** use IAM roles, GitHub OIDC, Secrets Manager and AgentCore Identity. Locally, use `aws sso login`, user-secrets or the OS credential store.
- **Infrastructure:** Terraform in `infra/` (bootstrap, modules, envs/{dev,test,prod}) with S3-native state locking. Deploys pass image digests. CI/CD runs on GitHub Actions.

Open items to verify before scaffolding are listed in [docs/architecture/README.md](docs/architecture/README.md#open-items-verify-at-scaffold-time).

## Definition of done for code changes

1. Write the code and its tests.
2. Run the relevant non-live checks until they pass.
3. Run the `code-reviewer` subagent ([.claude/agents/code-reviewer.md](.claude/agents/code-reviewer.md)), passing it the changed files.
4. Fix every `blocking` finding and any `should-fix` the user agrees to. Re-run the checks, then run the reviewer again if the fixes were non-trivial.
5. Report the verdict to the user.

Don't call work done while the verdict is `changes requested`.
