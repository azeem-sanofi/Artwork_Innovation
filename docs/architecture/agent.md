# Image creator agent (Python, LangGraph, Bedrock AgentCore)

## Platform choice
- **Python 3.13** with **uv** for dependencies and the lockfile. Code quality uses ruff (lint and format), mypy in strict mode and pre-commit.
- **LangGraph** for the workflow, as an explicit state graph with conditional edges and bounded retries. **LangChain** (`langchain-aws`, `ChatBedrockConverse`) for text and multimodal LLM calls.
- **Amazon Bedrock AgentCore Runtime** hosts the agent container (linux/arm64). The `bedrock-agentcore` SDK provides the entrypoint and async task support.
- **Amazon Bedrock** provides:
  - the image model (ID from config)
  - Claude for prompt refinement and artwork description (ID from config)
  - Bedrock Guardrails for input and output safety

See [ADR 0005](adr/0005-langgraph-on-agentcore-hexagonal.md).

## Package structure (ports and adapters)
```
src/atelier_agent/
├── entrypoint.py          # BedrockAgentCoreApp: validate request → start async task → return ack
├── settings.py            # pydantic-settings: config/base.yaml + config/{ATELIER_ENV}.yaml + env vars
├── container.py           # composition root: builds adapters from settings, the only place clients are created
├── contracts/             # generated pydantic models (do not edit)
├── graph/
│   ├── state.py           # GenerationState (pydantic)
│   ├── builder.py         # build_graph(deps: Dependencies) -> CompiledGraph
│   └── nodes/             # one module per node, each a pure function of (state, deps)
├── ports/                 # Protocols: ImageGenerator, ArtifactStore, EventPublisher, Guardrail, Clock
├── adapters/
│   ├── bedrock/           # image generator, guardrail
│   ├── aws/               # S3 artifact store, EventBridge publisher
│   └── fakes/             # in-memory implementations for tests and local mode
├── prompts/               # registry: loads prompts/<name>/v<N>.yaml, renders, exposes id + version
└── observability/         # OpenTelemetry and structlog setup, job_id correlation
```
Rules:
- Nodes depend only on `ports` and `graph.state`. Only `container.py` imports `boto3` or builds a LangChain model.
- `build_graph(deps)` receives every dependency, so tests build the same graph with fakes.
- The text LLM port is LangChain's `BaseChatModel`. Tests use `GenericFakeChatModel`, and production uses `ChatBedrockConverse`.

## Workflow
```mermaid
stateDiagram-v2
    [*] --> guard_input
    guard_input --> failed: blocked
    guard_input --> refine_prompt
    refine_prompt --> generate_image
    generate_image --> describe_artwork
    describe_artwork --> assess_quality
    assess_quality --> generate_image: below threshold and attempts < max_attempts
    assess_quality --> guard_output: passes, or attempts exhausted (best attempt kept)
    guard_output --> failed: blocked
    guard_output --> publish_result
    publish_result --> [*]
    failed --> [*]
```

| Node | What it does | Port(s) |
|---|---|---|
| `guard_input` | Checks the user prompt (and the previous revision, if present) with Bedrock Guardrails `ApplyGuardrail` | `Guardrail` |
| `refine_prompt` | Turns the brief, style and any refinement into a precise image-model prompt and negative prompt. Uses a versioned prompt template and structured output | `BaseChatModel` |
| `generate_image` | Calls the image model with the refined prompt, size and seed from config | `ImageGenerator` |
| `describe_artwork` | A multimodal LLM reads the image and the brief and writes the description, following the description prompt template | `BaseChatModel` |
| `assess_quality` | Cheap check of how well the image matches the brief. Uses an LLM rubric score in production and a deterministic score in tests. Routes back to `generate_image` with a new seed, bounded by `generation.max_attempts` | `BaseChatModel` |
| `guard_output` | Checks the description, and image moderation if the model supports it | `Guardrail` |
| `publish_result` | Writes the image to S3 at `artworks/{jobId}/{revision}/{attempt}.png` and emits `JobCompleted` | `ArtifactStore`, `EventPublisher` |

- Each node emits `JobProgressed(stage)`.
- Any unhandled error becomes `JobFailed` with a stable error `code` and a `retryable` flag. Raw exceptions are never sent to the user.
- Node timeouts and the overall job deadline come from config.

## Entrypoint behaviour
1. Parse the payload into the generated `GenerationRequest` model. If it's invalid, return an error at once; no job starts.
2. Check that `schemaVersion` is one the agent supports (N and N-1, listed in config).
3. Start the graph as an AgentCore async task and return `{accepted: true, jobId, revision}`.
4. While the task runs, the runtime health ping reports busy, so the session isn't reclaimed. (Confirm this against the current AgentCore SDK; see Open items in the [README](README.md#open-items-verify-at-scaffold-time).)

The agent is **stateless** across requests. Regenerate context travels in `GenerationRequest.previous`, so any session can serve any revision, and replay tests stay deterministic.

## Prompts
- Prompts are stored at `prompts/<name>/v<N>.yaml`. Each file holds `id`, `version`, `model_hint`, `template`, `output_schema` and `notes`.
- The active version of each prompt is selected in config (`prompts.refine_prompt: v1`), so a rollout or rollback is a config change.
- Changing a prompt means a **new version file**, never an in-place edit. CI rejects edits to an existing version file.

## Provenance
Every `JobCompleted.result.provenance` records:
- the prompt id and version for each LLM step
- model IDs and inference parameters (temperature, seed, image size)
- the guardrail id and version, and its decisions
- the attempt count and quality scores
- the agent build SHA and the contract version

The same attributes go on the OpenTelemetry spans. This meets the Epic's principle that "every agent decision, prompt version and model call is logged and auditable".

## Configuration (`agent/config/`)
```yaml
# base.yaml (illustrative keys; real values go in the overlays)
contract:
  supported_versions: ["1"]
models:
  text_model_id: ${set in overlay}
  image_model_id: ${set in overlay}
  judge_model_id: ${set in overlay}
generation:
  max_attempts: 2
  image_size: { width: 1024, height: 1024 }
  quality_threshold: 0.7
timeouts:
  node_seconds: 120
  job_seconds: 540        # leaves headroom under the 10-minute KPI
prompts:
  refine_prompt: v1
  describe_artwork: v1
  assess_quality: v1
guardrail:
  id: ${from env: ATELIER_GUARDRAIL_ID}
  version: ${from env: ATELIER_GUARDRAIL_VERSION}
aws:
  artworks_bucket: ${from env: ATELIER_ARTWORKS_BUCKET}
  event_bus_name: ${from env: ATELIER_EVENT_BUS}
adapters: aws               # local.yaml sets: fake
```
- Environment overlays (`local`, `dev`, `test`, `prod`) override only what differs.
- Values that Terraform creates (resource names, the guardrail ID) arrive as environment variables on the AgentCore runtime.
- Settings are validated at startup, and the process fails fast on missing or invalid values.
- Load order and rules are in [security-and-configuration.md](security-and-configuration.md#agent).

## Observability
- `aws-opentelemetry-distro` instruments the container. Traces and metrics go to **AgentCore Observability**, CloudWatch and X-Ray (Transaction Search).
- Spans follow the OpenTelemetry GenAI semantic conventions. There is one span per node, with child spans for each model call, carrying the provenance attributes.
- structlog writes JSON logs with `job_id`, `revision`, `correlation_id` and `trace_id`.
- Custom metrics:
  - time to first image
  - attempts per job
  - guardrail interventions
  - failures by code
  - estimated cost per job (tokens and images × configured unit prices)

## Packaging
- Multi-stage Dockerfile: uv builds the wheel, then the runtime stage is a slim Python 3.13 image for **linux/arm64**, running as non-root.
- The image is built with `docker buildx --platform linux/arm64`, tagged with the git SHA and pushed to the agent ECR repository.
