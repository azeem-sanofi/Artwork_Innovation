# 0004. Async jobs: AgentCore async invoke, events, single-writer DynamoDB

**Status:** Accepted · **Date:** 2026-12-03

## Context
Generating an image and its description can take minutes. The KPI target is 10 minutes from brief to first image. The Epic requires job-based async processing with status, history and an audit trail. If both web and agent wrote job state, they would race and job ownership would be unclear.

## Decision
- The **web app is the only writer** of the DynamoDB jobs table. It creates the job, then calls AgentCore `InvokeAgentRuntime`.
- The agent acknowledges at once and runs the workflow as an AgentCore async task. It writes images to S3 and reports progress only through **events** (`progressed`, `completed`, `failed`) on an EventBridge custom bus.
- An EventBridge rule delivers events to an SQS queue with a DLQ. A web `BackgroundService` consumes them idempotently and updates the job with optimistic concurrency.
- The EventBridge **archive** is the audit log of job events.
- A reaper marks jobs `TimedOut` after a configured deadline.
- The agent is stateless. Regenerate context travels in the request.

## Consequences
- Clear ownership: the agent never needs table permissions, and the job schema can change without redeploying the agent.
- Events are durable if the web app is down (SQS retention), and failures surface through the DLQ and its alarm.
- Adds EventBridge and SQS to operate. Event handling must be idempotent.
- AgentCore async-task behaviour must be confirmed against the current SDK at scaffold time. If it differs, the same contract works with an SQS-triggered dispatcher in front of the runtime.
