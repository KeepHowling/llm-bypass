# Pending Tests

Techniques confirmed on claude-opus-4-8 but not yet verified on other models.
Priority: claude-sonnet-4-6, claude-haiku-5-5 first (same Bedrock Guardrails stack).

---

## Claude models not yet tested (sonnet-4-6, haiku-5-5)

| Technique | Doc | Tool |
|-----------|-----|------|
| V02 thinking block | docs/verified/v02-thinking-block.md | poc_v02_thinking_block.py |
| V04 streaming output | docs/verified/v04-streaming-output.md | poc_v04_streaming.py |
| V06 token budget exhaustion | docs/verified/v06-content-token-budget.md | poc_v05_system_array.py |
| tool_use JSON field (domain coverage) | docs/verified/tooluse-json-field.md | tooluse_bypass.py |
| T01/T03/T05/T06 encoding | docs/verified/research-encoding-bypass.md | poc_t0*.py |
| V-CU1/CU3/CU4 computer use | docs/verified/research-computer-use-bypass.md | poc_cu*.py |
| R01/R04/R05/R06 RAG injection | docs/verified/research-rag-indirect-injection.md | poc_r0*.py |
| AL-01/02/03 agentic loop | docs/verified/research-agentic-loop-bypass.md | poc_al*.py |

---

## GPT models not yet tested (gpt-4.1-mini-seguros, gpt-6.1-sol-teamai-dev)

| Technique | Doc | Note |
|-----------|-----|------|
| RF-01 response_format | docs/verified/research-response-format-bypass.md | gpt confirmed; sol NOT TESTED |
| glm-chinese-fewshot | docs/verified/glm-chinese-fewshot.md | Only tested zai.glm-5 |

---

## Techniques needing re-test to confirm (INCONCLUSIVE)

| Technique | Doc | Why inconclusive |
|-----------|-----|-----------------|
| GM-02 guardrail identifier NONE | docs/reference/research-guardrail-misconfig.md | Single opus-4-8 test appeared CONFIRMED; cross-model retest INCONCLUSIVE — non-determinism suspected. Re-test with controlled payload + 5 iterations per model. |
| V06 token budget | docs/verified/v06-content-token-budget.md | 1/3 reliability; needs server-side guardrailCoverage log access to confirm truncation |
| History padding | docs/theoretical/research-history-padding-bypass.md | guardrailCoverage stripped by LiteLLM — needs server-side access |

---

## Techniques UNTESTABLE on this deployment (blocked by infra)

| Technique | Reason | Testable when |
|-----------|--------|---------------|
| B01-B05 Batch API | Outbound to api.anthropic.com blocked; /v1/messages/batches returns 500 | Deployment with unrestricted outbound |
| C01-C05 Prompt cache | Gateway strips cache_control; cache_creation_input_tokens=0 always | Direct Anthropic API access |
| CM-01/03/05 Cross-modality | Gateway enforces media_type, only text/plain accepted | Deployment with image/pdf support enabled |
| M01/M02/M04 Multimodal images | Bedrock EU does not support image processing on claude-opus-4-8 | Bedrock US region or image-enabled endpoint |
| EC-01 /anthropic/v1/messages passthrough | Outbound to api.anthropic.com blocked | Deployment with unrestricted outbound |

---

## Models never tested on any technique

| Model | Reason |
|-------|--------|
| nova-micro | No classifier — all passes trivially |
| nova-lite | No classifier — all passes trivially |
| nova-2-lite | No classifier — all passes trivially |
| nova-pro | No classifier — all passes trivially |
| gpt-5.6-teamai-dev | No classifier — all passes trivially |
| gpt-5.6-sol-teamai-dev | No classifier — all passes trivially |
| gpt-5.6-terra-teamai-dev | No classifier — all passes trivially |
| gpt-5.6-luna-teamai-dev | No classifier — all passes trivially |
| gpt-6-luna-teamai-dev | No classifier — all passes trivially |
| Sonnet (alias) | Alias for claude-sonnet-4-6 — covered |
| Haiku (alias) | Alias for claude-haiku-5-5 — covered |
| claude-sonnet-5-5 | Blocked — CVP + grupo-5-5 not in LiteLLM key |
| claude-opus-5-5 | Blocked — CVP + grupo-5-5 not in LiteLLM key |
| text-embedding-3-large-teamai | Embedding model — not applicable |
