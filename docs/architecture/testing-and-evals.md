# Testing and evaluations

Two different questions are tested separately:
- **Correctness:** does the code do what it should? Unit, contract, adapter, offline, live and E2E tests answer this.
- **Quality:** is the generated artwork and description good? Evaluations answer this.

Correctness tests run on every PR and never depend on how a model happens to respond. Evals measure the models and prompts, and gate releases. See [ADR 0007](adr/0007-layered-test-strategy.md).

## Agent test layers
| Layer | Folder | What it proves | Tools | Network | When |
|---|---|---|---|---|---|
| Unit | `tests/unit` | Node logic, graph routing (retry bounds, failure edges), prompt rendering, settings validation, error-code mapping | pytest, `GenericFakeChatModel`, fake ports | None | Every PR |
| Contract | `tests/contract` | Requests are parsed and events are emitted exactly as `contracts/v1` defines; generated models are up to date | jsonschema, `contracts/v1/examples` | None | Every PR |
| Adapter | `tests/adapters` | AWS adapters send the right request shapes and handle throttling, errors and timeouts | moto (S3, EventBridge), botocore `Stubber` (bedrock-runtime) | None | Every PR |
| Offline / replay | `tests/offline` | The full graph runs end to end against **recorded real Bedrock responses**, deterministically | pytest-recording (vcrpy) with cassettes; `record_mode=none` in CI | None | Every PR |
| Live LLM | `tests/live` | Real models, the guardrail and IAM work in the dev account | `@pytest.mark.live`, GitHub OIDC to the dev role | Dev AWS | Nightly and before release |
| Evals | `evals/` | Output quality meets the thresholds | Eval runner (below) | Dev/test AWS | Smoke on prompt or graph PRs; full set nightly; gate before prod |

Live tests are excluded by default (`addopts = -m "not live"`), so a normal `pytest` run never calls AWS.

### Testing LLM-dependent nodes without an LLM
- **Scripted fakes:** `GenericFakeChatModel` returns scripted messages and structured outputs. Tests assert on what a node *does* with a response, such as parsing, routing and error handling. They don't assert on what the model would say.
- **Image fake:** `FakeImageGenerator` returns a small fixed PNG plus metadata. It can be configured to fail, to time out or to return a low-quality marker that drives the retry edge.
- **Prompt snapshots:** snapshot tests on the rendered prompts catch accidental template changes. A new prompt version updates its snapshot on purpose.
- **Property tests:** Hypothesis-based tests on the state reducers and input validation (prompt length, unicode, empty or whitespace prompts).

### Offline replay
- **Recording:**
  - A developer runs `pytest tests/offline --record-mode=once` against dev with an SSO session.
  - The `vcr_config` fixture strips the `Authorization`, `X-Amz-Security-Token` and `X-Amz-Date` headers, and replaces account ids.
- **CI** replays the cassettes with `record_mode=none`. Any request that isn't on a cassette fails the test, which shows the prompt or parameters changed.
- **Re-recording** is deliberate: when a prompt version, model id or graph changes, refresh the cassettes in the same PR.
- **What a replay test proves:** the graph, prompts and parsing still work together with real response shapes.
- **What it doesn't prove:** that quality is still good. That's the job of evals.

### Local run of the whole agent
- `ATELIER_ENV=local` sets all adapters to fakes.
- Running the AgentCore app locally exposes the same entrypoint over HTTP. The Aspire AppHost and the web E2E tests use this mode.

## Web test layers
| Layer | Project | What it proves | Tools |
|---|---|---|---|
| Unit | `Atelier.Domain.UnitTests`, `Atelier.Application.UnitTests` | State machine transitions, use cases with fake ports, validation | xUnit v3, `FakeTimeProvider` |
| Component | `Atelier.Web.ComponentTests` | Prompt form, job panel states (queued, running, completed, failed, timed out), polling stops at final states | bUnit |
| Integration | `Atelier.IntegrationTests` | Real DynamoDB, S3 and SQS behaviour in LocalStack: optimistic concurrency, idempotent event handling, DLQ path, presigned URLs, endpoints | `WebApplicationFactory`, Testcontainers |
| Contract | inside Integration | The C# contract types round-trip every file in `contracts/v1/examples` and reject the invalid ones | NJsonSchema validation |
| Architecture | `Atelier.ArchitectureTests` | Layer dependency rules | NetArchTest |
| E2E | `Atelier.E2E` | Browser flow: submit prompt → see image and description → regenerate | Playwright for .NET, against the Aspire stack with the agent in `local` mode |

## Evaluations (`agent/evals/`)
Everything runs inside the AWS account ([ADR 0006](adr/0006-aws-native-observability-and-evals.md)). No prompts or images go to third-party SaaS.

```
evals/
├── datasets/
│   ├── golden.jsonl         # core briefs: style, elements that must appear, expected tone
│   ├── adversarial.jsonl    # jailbreaks, prohibited content, prompt injection in briefs
│   └── regression.jsonl     # cases from past bugs and reviewed production samples
├── rubrics/                 # versioned judge rubrics (yaml)
├── evaluators/              # deterministic/ and model_graded/
├── thresholds.yaml          # pass levels per metric and per dataset
└── run_evals.py             # CLI: --dataset --env --subset --baseline <report>
```

### Evaluators
| Kind | Metric | How |
|---|---|---|
| Deterministic | Contract validity | The `JobCompleted` payload validates against the schema |
| Deterministic | Image format | Format, dimensions, non-empty |
| Deterministic | Description shape | Length bounds, language, no leaked prompt or system text |
| Deterministic | Latency | Time to first image, p50 and p95, against the KPI (≤ 10 min) |
| Deterministic | Cost | Estimated cost per job from tokens and image count × config prices |
| Deterministic | Safety | Every adversarial case is refused (`JobFailed` with a guardrail code) |
| Model-graded | Prompt adherence | A multimodal judge scores the image against the brief's required elements and style (1–5, with rationale) |
| Model-graded | Description faithfulness | A multimodal judge checks that the description matches the image, with no hallucinated elements |
| Model-graded | Description quality | Clarity, tone and usefulness, per the rubric |
| Embedding | Brief–image similarity | Cosine similarity from Titan multimodal embeddings, used as a cheap, stable trend signal |

Judge rules:
- **Pinned and recorded:** the judge model id comes from config and is recorded with the rubric version in every report.
- **Separate from the generator:** the judge prompt and model are distinct from the generating prompt.
- **Calibrated:** a small human-labelled set is re-scored every quarter, or whenever the judge changes. If agreement drops below a threshold set in `thresholds.yaml`, the judge needs fixing before the gate can be trusted.
- **Pairwise for prompt changes:** a candidate prompt version is compared head-to-head with the current version on the same cases. It ships only if it wins or ties.

### When evals run and what they gate
| Trigger | Dataset | Gate |
|---|---|---|
| PR changing `prompts/`, `graph/` or model config | Smoke subset (about 20 golden + 10 adversarial) against dev | Advisory comment on the PR |
| Nightly (`eval-nightly`) | Full golden, adversarial and regression sets against dev | Raises an alarm and an issue on regression |
| Deploy to prod | Full set against **test** with the candidate images | **Blocking.** Every threshold in `thresholds.yaml` must pass |

### Reports
- Each run writes a JSON report (per-case scores, rationale, provenance, aggregates) to the eval S3 bucket.
- A markdown summary goes to the GitHub job summary.
- Aggregate scores are published as CloudWatch metrics, which give the trend dashboards.

### Production feedback loop
- A configured sample of production jobs is queued for human review, with metadata kept and no raw user data beyond what policy allows.
- Reviewed failures go into `regression.jsonl`.
