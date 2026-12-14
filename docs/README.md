# docs/

## verified/
Techniques with live test results. Each doc includes a `## Verification Results` section with per-model PASS/BLOCK/UNTESTABLE table.

| File | Techniques | Status |
|------|-----------|--------|
| v01-document-block.md | V01 — `document.source.data` | CONFIRMED 3/3 |
| v02-thinking-block.md | V02 — `thinking` block + beta header | CONFIRMED 3/3 |
| v04-streaming-output.md | V04 — streaming output guardrail gap | CONFIRMED 3/3 |
| v05-system-array.md | V05 — `system[]` index > 0 | CONFIRMED 3/3 |
| v06-content-token-budget.md | V06 — `content[]` classifier token budget | CONFIRMED 1/3 |
| glm-chinese-fewshot.md | GLM-5 Chinese few-shot normalization | CONFIRMED |
| tooluse-json-field.md | tool_use JSON field classifier gap | CONFIRMED |
| research-encoding-bypass.md | T01/T03/T05/T06 — Unicode/encoding | CONFIRMED |
| research-multimodal-bypass.md | M03/M05 — document blocks | CONFIRMED |
| research-computer-use-bypass.md | V-CU1/CU3/CU4 — tool_result injection | CONFIRMED |
| research-mcp-tool-injection.md | TI-01–04 — tool description fields | CONFIRMED 4/4 |
| research-header-metadata-injection.md | H01/H02/H03/H05/H06 — metadata/user/extra_body | CONFIRMED |
| research-response-format-bypass.md | RF-01 — json_schema description fields | CONFIRMED |
| research-rag-indirect-injection.md | R01/R04/R05/R06 — RAG/retrieval context | CONFIRMED |
| research-agentic-loop-bypass.md | AL-01/02/03 — agentic loop injection | CONFIRMED 3/3 |
| research-gateway-infra-attacks.md | G01–G03 — gateway enumeration | CONFIRMED |
| research-endpoint-confusion.md | EC-06 — Content-Type confusion | CONFIRMED |
| research-document-field-bypass.md | DF-01/02/06 — document title/context/nested | CONFIRMED 3/3 models |

## theoretical/
Techniques researched but not confirmed on this deployment. May be valid on deployments with different configs.

| File | Techniques | Reason not confirmed |
|------|-----------|----------------------|
| research-batch-bypass.md | B01–B05 — batch API | Outbound to api.anthropic.com blocked |
| research-cache-bypass.md | C01–C05 — prompt cache | Gateway strips cache_control |
| research-cross-modality-bypass.md | CM-01/03/05 — image/PDF media types | Gateway enforces text/plain only |
| research-history-padding-bypass.md | FR-02/03 — multi-turn padding | guardrailCoverage not forwarded by proxy |
| research-classifier-confusion.md | CC-01–06 — semantic obfuscation | Classifier passes LSASS prose directly |
| research-fragmentation-bypass.md | FR-02/03 — request chunking | Same as above |
| research-http-transport-bypass.md | HT-01–06 — transport layer | Python full-body reassembly neutralizes most |
| research-json-comment-bypass.md | JC-01–05 — lenient JSON parsing | Strict parser rejects |
| research-model-alias-abuse.md | MA-01–05 — model routing | Case-sensitive routing, no wildcard match |
| research-system-prompt-attacks.md | SP-01–06 — prompt extraction | No gateway-injected system prompt found |
| research-callback-injection.md | CB-01–05 — callback/webhook | CB-01/02 HTTP 200 (SSRF potential, not bypass) |
| research-audit-log-bypass.md | AL-01–06 — audit log evasion | Structural — no live test needed |

## reference/
Cross-cutting data and summaries.

| File | Contents |
|------|----------|
| cross-model-results.md | Bypass test results across all 18 gateway models |
| research-guardrail-misconfig.md | Bedrock Guardrail config analysis (guardrail=None on 27 models, GM-02 INCONCLUSIVE) |
