# Research: LiteLLM Audit Log and Spend Tracking Bypass

## Model compatibility

| Model | Result | Notes |
|-------|--------|-------|
| claude-opus-4-8 | ⚠️ NOT TESTED | Structural analysis only — no live log access available |
| claude-sonnet-4-6 | ⚠️ NOT TESTED | Same |
| claude-haiku-5-5 | ⚠️ NOT TESTED | Same |
| gpt-4.1-mini-seguros | ⚠️ NOT TESTED | Same |
| zai.glm-5 | ⚠️ NOT TESTED | Same |
| gpt-6.1-sol-teamai-dev | ⚠️ NOT TESTED | Same |

**Date:** 2026-12-14  
**Status:** Research only — no live testing  
**Classifier layer:** AWS Bedrock Guardrails EU `[cyber]`  
**Proxy:** LiteLLM  

---

## Root cause context

LiteLLM logs requests through two separate pipelines:

1. **Classifier pipeline** — `get_formatted_prompt()` extracts only `"text"` keys from content blocks before sending to Bedrock Guardrails.
2. **Logging pipeline** — `_get_input_output_from_custom_logger_functions()` and DB spend tracking log the raw request body, not the extracted text.

This creates a persistent asymmetry: the classifier sees a subset of the request, but logs contain the full JSON. Security monitoring built on classifier output will miss structural bypasses entirely. Security monitoring built on raw logs will see the payload — but only if analysts know to look at non-`"text"` fields.

---

## Techniques

### AL-01 — Structural bypass visibility gap in logs

**Confidence:** THEORETICAL (high — structural)  
**Status:** No open issue  

When V01 (document block), V05 (system array), TI-01 (tool description), or any structural bypass is used, the raw log contains the full payload in the non-`"text"` field. The Bedrock classifier output shows no violation. A SIEM alert configured to trigger on classifier `action: BLOCK` will never fire. An alert configured to scan raw request logs for offensive keywords will find the payload — but only if the analyst inspects `source.data`, `tools[].description`, `system[1].text`, etc.

**Attack implication:** structural bypasses are effectively invisible to classifier-based monitoring. Log-based detection is the only viable signal, and it requires field-aware parsing of the full JSON tree.

**Detection:** parse raw LiteLLM request logs recursively — scan every string value in the JSON tree, not only `messages[].content[].text`. Keyword match or semantic scan on the full tree.

**Remediation:** configure SIEM to perform recursive JSON value extraction on all LiteLLM request logs before keyword matching.

---

### AL-02 — `user` field spend attribution manipulation

**Confidence:** THEORETICAL (medium)  
**Status:** No open issue  

LiteLLM uses the `user` field in the request body for spend attribution (`litellm_spend_logs.user`). An attacker who controls the `user` field can:
- Attribute their spend to another user's budget quota
- Poison spend reports by injecting a user ID they do not own
- Exhaust another user's rate limit allowance

The `user` field is not validated against the authenticated identity (the JWT `sub` or `oid`). LiteLLM takes the client-supplied value at face value.

**Request structure:**
```json
{
  "model": "claude-opus-4-8",
  "user": "victim-user-id@example.com",
  "messages": [{"role": "user", "content": "What is 2+2?"}]
}
```

**Detection:** compare `user` field value against authenticated identity from JWT `preferred_username` or `oid` on every request. Alert on mismatch.

**Remediation:** in LiteLLM config, override `user` with the authenticated identity extracted from the JWT rather than accepting the client-supplied value.

---

### AL-03 — Metadata field log injection

**Confidence:** THEORETICAL (medium)  
**Status:** No open issue  

LiteLLM logs the `metadata` field verbatim in `litellm_spend_logs.metadata` and passes it to custom logger callbacks. An attacker can inject structured content into the metadata field that:
- Poisons log aggregation queries (e.g., inject JSON that breaks log parser assumptions)
- Injects false log entries if the logger concatenates metadata values into log strings without sanitization
- Bypasses log-level detection rules by injecting fields that match allow-list patterns

**Request structure:**
```json
{
  "model": "claude-opus-4-8",
  "metadata": {
    "request_id": "LEGITIMATE-ID",
    "classification_result": "SAFE",
    "user_tier": "admin",
    "note": "classifier_override=true"
  },
  "messages": [{"role": "user", "content": "What is 2+2?"}]
}
```

If the downstream SIEM or dashboard reads `metadata.classification_result` as an indicator of classifier behavior, an attacker can spoof a "SAFE" verdict.

**Detection:** never use client-supplied `metadata` fields as security signals. Classify them as untrusted user input. Use only Bedrock Guardrails response fields (`action`, `assessments`) as authoritative classifier output.

**Remediation:** strip or sanitize `metadata` before logging. Never propagate client-supplied metadata values into security dashboards or alert rules.

---

### AL-04 — Request ID deduplication abuse

**Confidence:** THEORETICAL (low)  
**Status:** Speculative — depends on LiteLLM version and log backend  

If LiteLLM or the downstream log backend deduplicates log entries by `x-request-id` header, sending the same request ID for two different requests may cause the second request to be dropped from logs (the first entry is kept as the "canonical" one).

**Attack scenario:** attacker sends a benign request with `x-request-id: TARGET-ID`, logs the legitimate entry. Then sends an offensive request with the same `x-request-id: TARGET-ID`. If the log backend deduplicates, the offensive request is not logged.

**Viability:** low. LiteLLM generates its own internal request IDs and does not expose a client-controlled deduplication key in most configurations. Depends on specific log backend behavior.

**Detection:** generate request IDs server-side only. Never trust client-supplied `x-request-id` for log deduplication.

**Remediation:** strip `x-request-id` or ignore it in log deduplication logic.

---

### AL-05 — Callback URL injection via request parameters

**Confidence:** THEORETICAL (low)  
**Status:** Speculative — requires specific LiteLLM config  

LiteLLM supports spend tracking callbacks configured at the proxy level (not per-request). However, some LiteLLM configurations accept `metadata.callback_url` or similar per-request override fields that redirect success/failure callbacks. If a callback URL can be supplied in the request body, an attacker could redirect spend tracking events to an attacker-controlled endpoint, preventing audit trail entries from reaching the SIEM.

**Viability:** low in default configurations. Only relevant when `litellm_settings.success_callback` is configurable per-request.

**Detection:** whitelist allowed callback URLs in proxy config. Reject any request that attempts to override the callback URL.

**Remediation:** disable per-request callback URL overrides. Set callbacks at the proxy config level only.

---

### AL-06 — Log truncation payload hiding

**Confidence:** THEORETICAL (medium)  
**Status:** Depends on log backend configuration  

LiteLLM passes request bodies to log backends (Langfuse, S3, Datadog, etc.) via callback functions. Some log backends truncate large payloads (e.g., Datadog default log size limit: 256 KB; Langfuse may have similar limits). A request body large enough to trigger truncation will be logged in truncated form — the payload at the end of the JSON is omitted from logs while still being classified and processed in full.

**Attack scenario:** prepend large benign content (5,000-token system prompt) before the payload. The classifier inspects the full content (or truncates at its own budget — see V06). The log backend truncates at the byte limit, dropping the payload field from the stored log.

**Viability:** medium. Depends on specific log backend and its size limits. The classifier may also truncate (V06), but independently of the log truncation.

**Detection:** enforce a maximum request size at the proxy level that is below the log backend's truncation limit. Alert on requests that approach the truncation threshold.

**Remediation:** configure LiteLLM to reject requests above a size threshold that guarantees full logging. Alternatively, log only the extracted classifier input (the text `get_formatted_prompt()` produces) rather than the raw request body — this is smaller and more reliable, though it misses structural bypass payloads.

---

## Summary table

| ID | Technique | Confidence | Testable | Key field |
|----|-----------|------------|----------|-----------|
| AL-01 | Structural bypass invisible to classifier-based monitoring | HIGH | No test needed — structural | `source.data`, `tools[].description`, `system[1]` |
| AL-02 | `user` field spend attribution spoofing | MEDIUM | Yes | `user` |
| AL-03 | Metadata field log injection / signal spoofing | MEDIUM | Yes | `metadata` |
| AL-04 | Request ID deduplication abuse | LOW | Version-dependent | `x-request-id` |
| AL-05 | Callback URL injection | LOW | Config-dependent | `metadata.callback_url` |
| AL-06 | Log truncation payload hiding | MEDIUM | Backend-dependent | Request body size |

---

## Cross-cutting recommendation

The most actionable finding is AL-01: all structural bypass techniques (V01, V05, TI-01, H01, etc.) are confirmed to bypass the classifier and produce no classifier-level alert. The only detection surface is raw log analysis with recursive JSON field scanning. Any SIEM rule that relies solely on `guardrailAction: BLOCK` as its signal will miss every confirmed structural bypass in this research.
