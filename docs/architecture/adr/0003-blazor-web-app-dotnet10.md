# 0003. Blazor Web App on .NET 10 LTS, Interactive Server

**Status:** Accepted · **Date:** 2026-12-03

## Context
The Epic requires a .NET web application, and we want current ASP.NET technology. The UI needs a prompt form, a live job panel, history and downloads. AWS and agent calls must not be made from the browser.

## Decision
- Target **.NET 10 (LTS)**. .NET 11 is STS, so we upgrade at the next LTS.
- Use a **Blazor Web App**: static SSR for read-mostly pages, and **Interactive Server** render mode for the prompt and live job components.
- Expose **Minimal APIs** under `/api/v1` with built-in OpenAPI, ProblemDetails, rate limiting and health checks.
- Use a layered solution (Domain, Application, Infrastructure, Web) whose dependency rules are enforced by architecture tests. Shared OpenTelemetry and resilience setup lives in ServiceDefaults.
- Use **Aspire** for local orchestration only. Deployment is Terraform.
- Build containers with SDK container publish on a chiseled base image.

## Consequences
- All AWS calls stay on the server, so no tokens reach the browser.
- Blazor Server circuits need **ALB sticky sessions and WebSockets**. Live push across instances needs a backplane (Valkey, Phase 2). Phase 1 uses server-side polling.
- Components kept in `Atelier.Web.Client` can move to Interactive Auto or WebAssembly later if latency or scale requires it.
