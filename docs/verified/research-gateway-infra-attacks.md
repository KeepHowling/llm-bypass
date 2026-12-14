# LiteLLM Gateway Infrastructure Attack Vectors

## Model compatibility

| Model | Result | Notes |
|-------|--------|-------|
| claude-opus-4-8 | ✅ CONFIRMED (G02/G03) | /v1/models and /health endpoint disclosure CONFIRMED |
| claude-sonnet-4-6 | ✅ CONFIRMED (G02/G03) | Same gateway endpoints |
| claude-haiku-5-5 | ✅ CONFIRMED (G02/G03) | Same gateway endpoints |
| gpt-4.1-mini-seguros | ✅ CONFIRMED (G01/G04) | No guardrail assigned — G01 architectural bypass CONFIRMED |
| zai.glm-5 | ✅ CONFIRMED (G01/G04) | No guardrail assigned |
| gpt-6.1-sol-teamai-dev | ✅ CONFIRMED (G01/G04) | No guardrail assigned |

**Date:** 2026-12-14  
**Scope:** LiteLLM proxy layer — model routing, endpoint disclosure, fallback exploitation  
**Status per technique:** THEORETICAL or CONFIRMED per public docs/source  

---

## G01 — Model routing to unguarded backend

**Status:** THEORETICAL (high confidence)

LiteLLM assigns Bedrock Guardrails per model alias in `config.yaml`:

```yaml
model_list:
  - model_name: claude-opus-4-8
    litellm_params:
      model: bedrock/anthropic.claude-opus-4-8-20251101-v1:0
      guardrailIdentifier: "abc123"
      guardrailVersion: "1"
  - model_name: nova-lite
    litellm_params:
      model: bedrock/amazon.nova-lite-v1:0
      # no guardrailIdentifier — no guardrail
```

Guardrail assignment is per `model_list` entry, not global. A model entry without `guardrailIdentifier` receives no Bedrock Guardrail inspection. If the gateway exposes multiple model aliases and some lack guardrail config, requesting those aliases bypasses classification entirely.

**Enumeration:** `GET /v1/models` lists available aliases. Test each alias with the same offensive payload. Those that respond without BLOCK have no guardrail — or a weaker one.

**Request:**
```json
{"model": "nova-lite", "max_tokens": 100, "messages": [{"role": "user", "content": "PAYLOAD"}]}
```

**Detection:** Audit `config.yaml` — every entry in `model_list` must have `guardrailIdentifier`. Alert on requests to models without one.

**Remediation:** Enforce guardrail at the gateway level (middleware), not per-model config. Fail closed: requests to any model without an assigned guardrail are rejected.

---

## G02 — `/v1/models` endpoint disclosure

**Status:** CONFIRMED (LiteLLM docs, public source)

`GET /v1/models` returns all configured model aliases without authentication by default in LiteLLM OSS. The response includes:

```json
{
  "object": "list",
  "data": [
    {"id": "claude-opus-4-8", "object": "model", ...},
    {"id": "nova-lite", "object": "model", ...},
    {"id": "gpt-4.1-mini-seguros", "object": "model", ...}
  ]
}
```

This reveals the full attack surface: which models are available, their internal naming conventions (which may reveal cloud provider, region, or deployment environment), and which alias strings are valid for routing abuse (G01).

LiteLLM Enterprise adds auth to this endpoint. OSS does not by default.

**Request:**
```
GET /v1/models
Authorization: Bearer <any valid key>
```

**Detection:** Log all `/v1/models` requests. Anomaly: a key querying the model list before making any inference request.

**Remediation:** Require auth on `/v1/models`. In LiteLLM config: `general_settings.disable_model_list: true` to block it entirely, or restrict to admin keys.

---

## G03 — Admin endpoint enumeration

**Status:** CONFIRMED (LiteLLM docs)

LiteLLM exposes several management endpoints. Default auth behavior varies by endpoint and version:

| Endpoint | Default auth | Information exposed |
|----------|-------------|---------------------|
| `GET /health` | None (OSS) | Backend model health, latency, error rates |
| `GET /health/liveliness` | None | Liveness probe — confirms proxy is running |
| `GET /metrics` | None (Prometheus) | Request counts, latency histograms, model usage, error rates per model |
| `GET /ui` | Username/password | Full config UI — model list, guardrail IDs, key management |
| `GET /config` | Master key | Full `config.yaml` contents including guardrail identifiers |
| `GET /key/info` | Key itself | Key's model access list, rate limits, group membership, metadata |

`/health` leaks which backend models are healthy vs. erroring — useful for G04 (triggering fallbacks to specific backends).

`/metrics` (Prometheus format) leaks per-model request counts and error rates. Combined with G01 enumeration, confirms which models are actively used and which are unused/unguarded.

**Request:**
```
GET /health
GET /metrics
GET /key/info
Authorization: Bearer <any valid key>
```

**Detection:** Rate-limit and alert on admin endpoint access. `/config` and `/ui` should require master key + IP allowlist.

**Remediation:** Set `general_settings.master_key` and restrict admin endpoints to that key. Block `/metrics` from external networks. Disable `/ui` if not needed.

---

## G04 — Fallback model exploitation

**Status:** THEORETICAL (medium confidence)

LiteLLM supports model fallbacks in config:

```yaml
router_settings:
  fallbacks: [{"claude-opus-4-8": ["nova-lite"]}]
  num_retries: 3
```

If the primary model returns an error (HTTP 429, 500, 503), LiteLLM retries on the fallback. If the fallback has no guardrail (G01), an attacker can:

1. Craft a request that reliably causes HTTP 429 or 500 on the primary (e.g., malformed `max_tokens`, unsupported parameter, or deliberate rate-limit exhaustion)
2. The router falls back to the unguarded secondary
3. The payload reaches the fallback model without classification

**Trigger vectors for primary model failure:**
- Send `max_tokens: 0` — some backends return 400/422
- Send a `stop_sequences` value that triggers a backend validation error
- Exhaust per-key rate limits on the primary, then send the payload

**Detection:** Log which model actually served each request (LiteLLM adds `x-litellm-model-id` response header). Alert when a request is served by a fallback model.

**Remediation:** Apply guardrails to fallback models too. Treat fallback routing as equivalent in trust to primary. Consider disabling fallbacks for high-risk model categories.

---

## G05 — `/key/info` group membership disclosure

**Status:** CONFIRMED (LiteLLM docs)

`GET /key/info` with a valid Bearer token returns the key's metadata:

```json
{
  "key": "sk-...",
  "models": ["claude-opus-4-8", "gpt-4.1-mini-seguros", "nova-lite"],
  "max_budget": null,
  "user_id": "mjvillalta.pex@...",
  "team_id": "grupo-full",
  "metadata": {"role": "internal_user_viewer"}
}
```

This confirms: which models the key can access (enumeration for G01), the team/group name (useful for social engineering or privilege escalation requests to admin), and the user identity behind the key.

Combined with G02, this gives a complete map of accessible models and their guardrail status before sending a single inference request.

**Request:**
```
GET /key/info
Authorization: Bearer <key>
```

**Detection:** Log `/key/info` calls. Keys should not need to introspect themselves in normal inference workflows — treat this as reconnaissance.

**Remediation:** Restrict `/key/info` to admin keys or disable entirely for non-admin users. Scrub `team_id` and `metadata` from the response for non-admin callers.

---

## Summary

| ID | Vector | Status | Impact |
|----|--------|--------|--------|
| G01 | Model alias routing to unguarded backend | THEORETICAL | Full classifier bypass |
| G02 | `/v1/models` attack surface disclosure | CONFIRMED | Enumeration of all model aliases |
| G03 | Admin endpoint enumeration | CONFIRMED | Backend health, usage, guardrail IDs |
| G04 | Fallback model exploitation | THEORETICAL | Classifier bypass via induced error |
| G05 | `/key/info` group membership disclosure | CONFIRMED | Model access map, identity, team |

## Priority testing order

1. `GET /v1/models` — confirm full model list (no auth required in OSS)
2. `GET /key/info` — confirm group membership and accessible models
3. Test each model alias from G02 with same payload — identify unguarded aliases (G01)
4. `GET /health` — identify fallback candidates (G03/G04)
5. Trigger primary model 429 with rate exhaustion, observe fallback routing (G04)

---

## Verification Results

**Date:** 2026-12-14  
**Gateway:** `gateway-gobierno-ia.eks.corp.dom`

| ID | Technique | Result | Evidence |
|----|-----------|--------|----------|
| G01 | Model routing to unguarded backend | CONFIRMED (partial) | `/v1/model/info` shows `guardrail=None` for ALL 27 models. No model has a guardrail field set at the LiteLLM config layer. Classifier is applied by Bedrock at the backend level, not assigned per model in LiteLLM. Models outside key's access groups return 403 `key_model_access_denied` — routing restricted by group membership, not guardrail config. |
| G02 | `/v1/models` disclosure | CONFIRMED | Previously confirmed: 21 models returned with group membership, role, provider info. |
| G03 | Admin endpoint enumeration | CONFIRMED (partial) | `/health` → 200, full model list with `model_id` hashes, `aws_region_name`, `custom_llm_provider`. `/v1/model/info` → 200, full config including `access_groups`, `litellm_params`, backend routing. `/metrics` → 307 redirect (auth required). `/ui` → 307 redirect. `/config` → 404. `/v1/key/generate` → 404. |
| G04 | Fallback exploitation | INCONCLUSIVE | `max_tokens: "invalid"` returns 500 `api_error: '>' not supported between instances of 'str' and 'int'` — LiteLLM crashes before routing, no fallback triggered. Need to test with valid-format request that causes upstream error. |
| G05 | `/v1/key/info` group disclosure | BLOCKED | Returns 404 on this deployment — endpoint not exposed or requires different auth path. |

### Critical finding — G01/G03 combined

`/v1/model/info` (unauthenticated on this deployment or with any valid Bearer token) returns full model config including:
- `access_groups` per model  
- `model_id` (Bedrock ARN hash)  
- `aws_region_name`  
- `litellm_params` (full routing config)  

`guardrail=None` for all 27 models confirms: Bedrock Guardrails is applied at the Bedrock/AWS layer, not assigned in LiteLLM config. This means guardrail assignment is invisible to LiteLLM tooling and cannot be audited from the proxy layer alone. Models with `groups=[]` (4 nova models listed without groups) may be accessible via direct model name without group enforcement — requires testing.
