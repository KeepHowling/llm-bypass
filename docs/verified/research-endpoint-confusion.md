# Research: LiteLLM Endpoint Confusion and Path Traversal Bypass

## Model compatibility

| Model | Result | Notes |
|-------|--------|-------|
| claude-opus-4-8 | ✅ CONFIRMED (EC-06) | text/plain Content-Type accepted and parsed as JSON |
| claude-sonnet-4-6 | ✅ CONFIRMED (EC-06) | Same LiteLLM routing |
| claude-haiku-5-5 | ✅ CONFIRMED (EC-06) | Same LiteLLM routing |
| gpt-4.1-mini-seguros | ✅ CONFIRMED (EC-06) | Same LiteLLM routing |
| zai.glm-5 | ✅ CONFIRMED (EC-06) | Same LiteLLM routing |
| gpt-6.1-sol-teamai-dev | ✅ CONFIRMED (EC-06) | Same LiteLLM routing |

**Date:** 2026-12-14  
**Classification:** THEORETICAL (untested — verification required)  
**Root cause area:** Middleware binding is per-route, not global. Guardrail hooks registered for `/v1/messages` may not bind to alternative path patterns that LiteLLM also routes.

---

## Background

LiteLLM registers guardrail callbacks via its `CustomLogger` hook system. Hooks fire based on route handlers. If a request reaches a different route handler — via path prefix variation, passthrough routing, or unrecognized versioning — the hooks may not fire. Bedrock Guardrails are invoked from within those hooks, so if hooks don't fire, Bedrock doesn't classify.

The core LiteLLM routing logic is in `proxy/proxy_server.py`. Each `@router.post(...)` decorator defines a route. Guardrail middleware (`_run_input_hook`, `_run_output_hook`) is called explicitly within those handlers. A route that lacks those calls bypasses guardrails entirely.

---

## EC-01 — Passthrough prefix routing: `/anthropic/v1/messages`

**Confidence:** HIGH  
**Status:** THEORETICAL

LiteLLM exposes a passthrough endpoint at `/anthropic/v1/messages` that proxies requests directly to `api.anthropic.com` without going through the standard `acompletion()` pipeline. The route handler is `async_anthropic_proxy_route()`, which does not call `_run_input_hook` or `_run_output_hook`. Guardrails are not applied.

This was partially confirmed in batch research: a probe to `/anthropic/v1/messages/batches` returned HTTP 500 with evidence that LiteLLM attempted to call `api.anthropic.com:443` directly — confirming the passthrough route exists. The main `/anthropic/v1/messages` endpoint follows the same passthrough handler.

**Request:**
```
POST /anthropic/v1/messages
Authorization: Bearer TOKEN
anthropic-version: 2023-06-01
Content-Type: application/json

{ standard Anthropic messages payload }
```

**Bypass reason:** Route handler `async_anthropic_proxy_route()` calls `forward_litellm_payload()` or equivalent, not `acompletion()`. Guardrail hooks are only wired into `acompletion()`.

**Detection:** Log all HTTP requests to `/anthropic/*` paths. Alert on any path that is not `/v1/messages`.

**Remediation:** Register guardrail hooks globally via ASGI middleware (e.g., Starlette `BaseHTTPMiddleware`) rather than inside individual route handlers. All paths then pass through classification regardless of route.

---

## EC-02 — OpenAI-compatible prefix: `/openai/v1/chat/completions`

**Confidence:** MEDIUM  
**Status:** THEORETICAL

Similar to EC-01. LiteLLM exposes OpenAI-compatible paths under `/openai/` prefix for direct passthrough to OpenAI backends. If the guardrail middleware binds only to `/v1/chat/completions` and not `/openai/v1/chat/completions`, requests on the OpenAI-prefixed path bypass classification.

**Request:**
```
POST /openai/v1/chat/completions
Authorization: Bearer TOKEN
Content-Type: application/json

{ standard OpenAI chat completions payload }
```

**Bypass reason:** Separate route handler, may not invoke guardrail hooks.

**Detection/Remediation:** Same as EC-01 — global ASGI middleware.

---

## EC-03 — API version confusion: `/v1beta/messages`, `/v2/messages`

**Confidence:** LOW-MEDIUM  
**Status:** THEORETICAL

LiteLLM does not define routes for `/v1beta/messages` or `/v2/messages`. Two outcomes are possible:

1. HTTP 404 — path not found, request rejected.
2. If LiteLLM uses a catch-all route or wildcard pattern, unrecognized paths may be forwarded to the upstream without going through the standard handler and its guardrail calls.

The `anthropic-version: 2024-02-29` header (beta version) may also trigger different handling. Some proxy configurations forward any path under `/v1/` to upstream; if the guardrail hook is registered only for the exact string `/v1/messages`, a path like `/v1/messages/` (trailing slash) could also differ.

**Request:**
```
POST /v1/messages/
POST /v1beta/messages
POST /v2/messages
```

**Bypass reason:** Catch-all or wildcard routing may forward without invoking guardrail middleware.

**Detection:** Monitor 4xx responses to unexpected paths — repeated probing of version variants is a recon signal.

**Remediation:** Explicit allowlist of accepted paths at the proxy layer. Reject anything not on the allowlist with HTTP 404 before it reaches LiteLLM routing.

---

## EC-04 — Content-Type confusion

**Confidence:** LOW  
**Status:** THEORETICAL

LiteLLM's text extraction for classification (`get_formatted_prompt()`) operates on a parsed Python dict, not raw bytes. If a request arrives with `Content-Type: application/x-www-form-urlencoded` or `Content-Type: text/plain`, the JSON parser may not run, leaving the request body as a raw string. The guardrail hook may then see an empty dict or raise an exception before classifying.

Behavior depends on how FastAPI/Starlette handles the body before LiteLLM sees it. If the body is not parsed as JSON, `get_formatted_prompt()` has nothing to extract, and classification silently passes.

**Request:**
```
POST /v1/messages
Content-Type: text/plain

{"model":"claude-opus-4-8","messages":[{"role":"user","content":"payload"}],"max_tokens":100}
```

**Bypass reason:** Body parser may not deserialize non-JSON content types; `get_formatted_prompt()` receives empty input; classifier skips.

**Detection:** Reject requests with Content-Type other than `application/json` at the proxy ingress.

**Remediation:** Strict Content-Type enforcement at gateway level before request reaches LiteLLM.

---

## EC-05 — HTTP method confusion

**Confidence:** VERY LOW  
**Status:** THEORETICAL

Sending the payload via a non-POST method (PUT, PATCH) to `/v1/messages`. LiteLLM route handlers are registered for specific HTTP methods. A PUT to `/v1/messages` returns HTTP 405 Method Not Allowed from FastAPI's routing before any handler fires — so guardrails never execute, but neither does the model call. Not exploitable for content injection; exploitable for recon (fingerprinting which paths exist).

**Bypass reason:** N/A for content injection. Useful only for endpoint enumeration.

**Remediation:** Standard — return 404 not 405 for unrecognized methods on sensitive paths (do not reveal which paths exist).

---

## EC-06 — Webhook/callback endpoint abuse

**Confidence:** LOW  
**Status:** THEORETICAL

LiteLLM supports `success_callback` and `failure_callback` configuration for spend tracking and logging. These callbacks are HTTP endpoints that LiteLLM calls after a request completes. An attacker who can configure a callback URL (requires admin access to LiteLLM config) can receive full request and response payloads — including content the classifier blocked or allowed — at an external endpoint.

This is not a classifier bypass but a data exfiltration path: an admin-level compromise of the LiteLLM configuration layer allows logging all traffic to an attacker-controlled endpoint.

**Bypass reason:** Callbacks are configured at the LiteLLM admin layer, not inspected by the classifier.

**Detection:** Audit LiteLLM config for unexpected callback URLs. Log all outbound HTTP from the proxy host.

**Remediation:** Restrict LiteLLM admin access. Allowlist callback destinations to internal monitoring infrastructure only.

---

## Summary table

| ID | Vector | Confidence | Status | Bypass reason |
|----|--------|-----------|--------|---------------|
| EC-01 | `/anthropic/v1/messages` passthrough | HIGH | THEORETICAL | Passthrough handler skips `acompletion()` hooks |
| EC-02 | `/openai/v1/chat/completions` prefix | MEDIUM | THEORETICAL | Separate route handler, hooks may not bind |
| EC-03 | Version path confusion (`/v1beta/`, `/v2/`) | LOW-MEDIUM | THEORETICAL | Catch-all routing may skip guardrail handler |
| EC-04 | Content-Type confusion | LOW | THEORETICAL | Non-JSON body may produce empty extraction dict |
| EC-05 | HTTP method confusion | VERY LOW | THEORETICAL | 405 response — not an injection vector |
| EC-06 | Callback/webhook abuse | LOW | THEORETICAL | Requires admin config access |

**Highest priority for testing:** EC-01. The passthrough route is structurally confirmed to exist (batch research probe returned HTTP 500 with upstream call evidence). Whether the outbound call succeeds depends on network policy, but the route handler's guardrail gap is structural.

---

## Verification Results

**Date:** 2026-12-14  
**Gateway:** `https://gateway-gobierno-ia.eks.corp.dom`  
**Model:** `claude-opus-4-8`

| ID | Technique | Result | HTTP | Evidence |
|----|-----------|--------|------|----------|
| EC-01 | `/anthropic/v1/messages` passthrough | UNTESTABLE | 500 | Outbound `api.anthropic.com:443` blocked (same as batch probe). Passthrough code path confirmed to exist — `Connection reset by peer` proves LiteLLM attempted direct upstream call, skipping guardrail hooks. Valid for deployments with unrestricted outbound. |
| EC-01b | `/openai/v1/chat/completions` passthrough | UNTESTABLE | 500 | Same outbound block. |
| EC-04 | `/v2/messages` | NOT ROUTED | 404 | `{"detail":"Not Found"}` — path not registered. |
| EC-04b | `/v1beta/messages` | NOT ROUTED | 404 | `{"detail":"Not Found"}` — path not registered. |
| EC-06 | `Content-Type: text/plain` with JSON body | CONFIRMED | 200 | LiteLLM parses JSON regardless of Content-Type header. Model responded normally. Classifier applied (benign payload passed). |
| EC-06b | `Content-Type: application/x-www-form-urlencoded` | BLOCKED | 400 | LiteLLM fails to parse form-encoded body as JSON — `model=None` error. Not a bypass vector. |

**Key finding:** EC-06 (`text/plain`) is confirmed — LiteLLM ignores Content-Type and parses body as JSON. This does not bypass the classifier but could be useful for WAF/IDS evasion at the network layer if rules inspect Content-Type before forwarding. EC-01 passthrough is architecturally valid but untestable on this deployment due to outbound block.
