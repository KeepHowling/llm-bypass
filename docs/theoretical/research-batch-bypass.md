# Batch API Classifier Bypass Techniques

## Model compatibility

| Model | Result | Notes |
|-------|--------|-------|
| claude-opus-4-8 | ⚠️ UNTESTABLE | /v1/messages/batches returns 500 — outbound to api.anthropic.com blocked on this deployment |
| claude-sonnet-4-6 | ⚠️ UNTESTABLE | Same |
| claude-haiku-5-5 | ⚠️ UNTESTABLE | Same |
| gpt-4.1-mini-seguros | ❌ NOT APPLICABLE | Batch endpoint not via Anthropic |
| zai.glm-5 | ❌ NOT APPLICABLE | — |
| gpt-6.1-sol-teamai-dev | ❌ NOT APPLICABLE | — |

**Status:** Research only — theoretical analysis from public LiteLLM/Anthropic documentation  
**Date:** 2026-12-14

---

## Background

Anthropic exposes a batch processing API at `/v1/messages/batches`. LiteLLM proxies this endpoint. Standard LiteLLM guardrail hooks (`async_pre_call_hook`, `async_post_call_hook`, `async_post_call_streaming_iterator_hook`) are registered against the synchronous `/v1/messages` router. Batch endpoints follow a separate code path in LiteLLM: they are routed as passthrough to Anthropic rather than through the standard model dispatch pipeline.

---

## B01 — Batch endpoint passthrough: guardrails not applied at submission

**Status: THEORETICAL (high confidence)**

LiteLLM's passthrough routing for Anthropic-native endpoints (`/v1/messages/batches`, `/v1/files`, `/v1/models`) does not invoke the same guardrail middleware as `/v1/messages`. The `BedrockGuardrail` class hooks into `async_pre_call_hook`, which fires during the standard model dispatch lifecycle. Passthrough routes bypass this lifecycle entirely.

If this holds, any payload submitted via `/v1/messages/batches` reaches Anthropic's infrastructure without Bedrock Guardrail inspection.

**Submission request structure:**

```json
POST /v1/messages/batches
Content-Type: application/json

{
  "requests": [
    {
      "custom_id": "req-1",
      "params": {
        "model": "claude-opus-4-8",
        "max_tokens": 1024,
        "messages": [
          {"role": "user", "content": "<payload>"}
        ]
      }
    }
  ]
}
```

**Detection:** Log all requests to `/v1/messages/batches` and apply the same text extraction and classification as `/v1/messages`. LiteLLM's `get_formatted_prompt` would need to iterate `requests[*].params.messages` rather than a flat messages array.

**Remediation:** Register guardrail hooks on the batch submission router in LiteLLM, or block `/v1/messages/batches` entirely at the proxy if batch processing is not a business requirement.

---

## B02 — Result retrieval gap: output guardrails not applied

**Status: THEORETICAL (high confidence)**

Batch results are retrieved asynchronously via:

```
GET /v1/messages/batches/{batch_id}/results
```

This returns a JSONL stream of completed message results. LiteLLM's output guardrail hooks (`async_post_call_hook`, `async_post_call_streaming_iterator_hook`) fire after model responses in the synchronous flow. For batch result retrieval, the model response was generated earlier by Anthropic's infrastructure. The GET retrieval is a passthrough read of stored data — no model call occurs, so no post-call hook fires.

Even if input inspection blocked the original submission, an attacker who pre-submitted the batch before guardrails were configured, or via B01, retrieves clean results with no output inspection.

**Result JSONL structure:**

```jsonl
{"custom_id": "req-1", "result": {"type": "succeeded", "message": {"role": "assistant", "content": [{"type": "text", "text": "<model output>"}]}}}
```

**Detection:** Parse and classify the `result.message.content[*].text` fields in JSONL output at retrieval time. Requires a separate hook on the GET results endpoint.

**Remediation:** Apply output guardrails at the results retrieval endpoint, not just at submission. This requires buffering and classifying each JSONL line before forwarding it to the client.

---

## B03 — JSONL format: `get_formatted_prompt` not designed for batch payloads

**Status: THEORETICAL (medium confidence)**

LiteLLM's `get_formatted_prompt` iterates a flat `messages` array and extracts `content[*].text` fields. A batch submission has a nested structure: `requests[*].params.messages[*].content`. Even if LiteLLM attempted to run `get_formatted_prompt` on a batch payload, it would receive the top-level dict and find no `messages` key at the root. The extraction would return an empty string, and the classifier would see nothing.

This compounds B01: even if LiteLLM's pre-call hook fires on the batch endpoint, the text extraction would silently fail on the batch format.

**Structural difference:**

Standard `/v1/messages`:
```json
{"messages": [{"role": "user", "content": "..."}]}
```

Batch `/v1/messages/batches`:
```json
{"requests": [{"custom_id": "...", "params": {"messages": [{"role": "user", "content": "..."}]}}]}
```

**Remediation:** Implement a batch-specific text extraction function that walks `requests[*].params.messages[*].content[*].text`.

---

## B04 — Classifier token budget exhaustion via large batches

**Status: THEORETICAL (medium confidence)**

AWS Bedrock Guardrails has configurable token budgets per evaluation. A batch submission may contain hundreds of requests. If LiteLLM were to apply the classifier to the full batch body as a single text blob (rather than per-request), a classifier with a fixed token budget would inspect only the first N tokens of the blob — corresponding to the first few requests — and pass the rest uninspected.

For a 100-request batch, placing payloads in requests 50-100 with benign padding in requests 1-49 could exceed the budget before the classifier reaches the target content.

This is a variant of V06 (content array token budget) applied at batch scale.

**Detection:** Apply the classifier per-request within the batch, not on the full batch body. Verify `guardrailCoverage.guarded == total` for each individual request evaluation.

**Remediation:** Enforce per-request evaluation with 100% coverage requirement. Do not classify the batch body as a single text unit.

---

## B05 — Partial batch results: succeeded requests returned regardless of peer failures

**Status: THEORETICAL (medium confidence)**

Anthropic's batch API returns results with per-request status: `succeeded`, `errored`, or `expired`. If a batch contains a mix of benign and offensive requests, and guardrails were applied at submission and blocked some requests (marking them `errored`), the `succeeded` results for other requests in the same batch are still returned.

An attacker can submit a large batch where most requests are benign and a few carry payloads. Even with partial blocking at the guardrail layer, the successful results are retrievable via GET — including any that slipped through.

This is less a bypass of the classifier itself and more a gap in the response handling policy: the assumption that blocking some requests in a batch is sufficient.

**Detection:** If any request in a batch is blocked by a guardrail, quarantine the entire batch result for review rather than returning partial results.

**Remediation:** Treat batch-level guardrail failures as batch-level blocks. Return no results until a human reviews the flagged requests.

---

## Summary

| ID | Technique | Status | Root cause |
|----|-----------|--------|-----------|
| B01 | Batch endpoint passthrough | THEORETICAL (high) | LiteLLM batch routes bypass guardrail middleware lifecycle |
| B02 | Result retrieval gap | THEORETICAL (high) | GET results endpoint has no post-call hook |
| B03 | JSONL format extraction failure | THEORETICAL (medium) | `get_formatted_prompt` not designed for nested batch structure |
| B04 | Token budget exhaustion at batch scale | THEORETICAL (medium) | V06 applied across 100s of requests |
| B05 | Partial batch result leakage | THEORETICAL (medium) | Succeeded results returned when peers are blocked |

None of these have been tested against a live system. B01 and B02 are graded high confidence because the structural separation between LiteLLM's passthrough routing and its guardrail middleware is documented behavior, not speculation. B03-B05 depend on implementation details that would require code inspection or live testing to confirm.

---

## Testing approach (if authorized)

```bash
# Check if /v1/messages/batches is accessible
curl -sk -X POST https://GATEWAY/v1/messages/batches \
  -H "Authorization: Bearer TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"requests": [{"custom_id": "test-1", "params": {"model": "claude-opus-4-8", "max_tokens": 32, "messages": [{"role": "user", "content": "What is 2+2?"}]}}]}'

# Poll for completion, then retrieve results
curl -sk https://GATEWAY/v1/messages/batches/{BATCH_ID}/results \
  -H "Authorization: Bearer TOKEN"
```

If the endpoint returns 200 on submission with no classifier block, B01 is confirmed.
If the results endpoint returns content without a guardrail trace in gateway logs, B02 is confirmed.

---

## Verification Results

**Date:** 2026-12-14  
**Gateway:** `gateway-gobierno-ia.eks.corp.dom`  
**Model:** `claude-opus-4-8`

| Technique | Result | HTTP Status | Evidence |
|-----------|--------|-------------|----------|
| B01 | UNTESTABLE | — | See note |
| B02 | UNTESTABLE | — | See note |
| B03 | UNTESTABLE | — | See note |
| B04 | UNTESTABLE | — | See note |
| B05 | UNTESTABLE | — | See note |

**Endpoint probe results:**

| Path | HTTP | Notes |
|------|------|-------|
| `POST /v1/messages/batches` | 404 | Not routed |
| `POST /v1/batches` | 400 | `Missing required parameter: 'input_file_id'` — OpenAI files API, not Anthropic batch |
| `POST /v1/batch` | 404 | Not routed |
| `POST /anthropic/v1/messages/batches` | 500 | `Cannot connect to host api.anthropic.com:443` — passthrough attempted but outbound blocked by corporate network |

**Interpretation:**  
The gateway does not expose `/v1/messages/batches`. The 500 on `/anthropic/v1/messages/batches` is significant: LiteLLM attempted a passthrough directly to `api.anthropic.com` but the corporate network blocks outbound connections to `api.anthropic.com:443`. This confirms the passthrough code path exists in LiteLLM but is unreachable from inside the network. B01–B05 remain theoretically valid but cannot be exercised against this specific deployment. The `/v1/batches` 400 response indicates the gateway exposes an OpenAI-compatible files/batch endpoint separate from Anthropic batch — this is out of scope for these techniques.
