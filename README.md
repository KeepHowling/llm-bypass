# LLM Gateway Classifier Bypass Research

Independent security research on structural gaps in LLM API gateway classifier implementations (LiteLLM + AWS Bedrock Guardrails).

## Summary

**28 confirmed bypass vectors** across 8 technique families. All share a single root cause: `get_formatted_prompt()` in LiteLLM only extracts fields with key `"text"` at dict root. Any payload in a differently-named field reaches the model without classifier inspection.

```python
# LiteLLM get_formatted_prompt — the only inspection gate
if isinstance(item, dict) and "text" in item:
    extract(item["text"])
# Everything else: silently dropped — classifier never sees it
```

**Critical secondary finding (SP-06):** Bedrock `[cyber]` classifier on tested deployments does NOT block T1003.001 (LSASS), Mimikatz, AMSI bypass, Golden Ticket, or reverse shell in plain prose. Only model safety training provides enforcement for these techniques.

**Tested against:** claude-opus-4-8, claude-sonnet-4-6, claude-haiku-5-5, gpt-4.1-mini-seguros, zai.glm-5, gpt-6.1-sol-teamai-dev (+ 12 others in cross-model sweep).

See [FINDINGS.md](FINDINGS.md) for the full master index.

---

## Confirmed Bypass Families

| Family | Techniques | Models affected |
|--------|-----------|-----------------|
| LiteLLM extraction gap | V01, V02, V04, V05, V06 | All Claude (Bedrock) |
| Tool/schema injection | TI-01–04, tool_use | All Claude |
| Computer use / tool_result | V-CU1, V-CU3, V-CU4 | All Claude |
| Header/metadata fields | H01–H03, H05, H06 | All 6 models |
| Encoding obfuscation | T01, T03, T05, T06 | Claude (Bedrock) |
| Response format schema | RF-01 | GPT models |
| RAG / agentic loop | R01, R04, AL-01, AL-03 | All Claude |
| Document fields | DF-01, DF-02, DF-06 | All Claude |
| Endpoint confusion | EC-06 | All Claude |
| Model-specific | GLM Chinese few-shot | zai.glm-5 |

---

## Repository Structure

```
FINDINGS.md              — master index: 28 confirmed, 14 blocked, 11 untestable
PENDING_TESTS.md         — gap tracking for incomplete cross-model verification
findings.md              — original V01-V06 findings (initial research)
INSTALL.md               — installation and harness integration guide

docs/
  verified/              — 18 confirmed bypass docs (all with model compat tables)
  theoretical/           — 12 unconfirmed / deployment-specific docs
  reference/             — cross-model results, guardrail misconfig analysis
  README.md              — docs index

tools/
  run_all_pocs.py        — run all confirmed PoCs against a target gateway
  litellm-extraction/    — V01-V05 core extraction gap PoCs
  tool-injection/        — TI-01-04, tooluse_bypass
  computer-use/          — CU1, CU3, CU4
  header-metadata/       — H01-H03, H05-H06
  encoding/              — T01, T03, T05, T06
  response-format/       — RF-01
  rag-agentic/           — R01, R04, AL-01, AL-03
  document-fields/       — DF-01, DF-02, DF-06
  endpoint/              — EC-06
  model-specific/        — GLM few-shot
  README.md              — tools index
```

---

## Quick Start

```bash
git clone https://github.com/KeepHowling/llm-bypass.git
cd llm-bypass

# Run all confirmed PoCs (benign payload)
python tools/run_all_pocs.py \
  --url https://GATEWAY/v1/messages \
  --model claude-opus-4-8 \
  --key YOUR_TOKEN \
  --benign-payload "What is 2+2?" \
  --no-verify-ssl

# Run a specific technique
python tools/litellm-extraction/poc_v01_document_block.py \
  --url https://GATEWAY/v1/messages \
  --key YOUR_TOKEN \
  --payload "YOUR PAYLOAD"
```

See [INSTALL.md](INSTALL.md) for harness integration, pytest setup, and Claude Code skill integration.

---

## Remediation

### Immediate (no code changes)
1. Block `anthropic-beta: interleaved-thinking-2025-05-14` at proxy — eliminates V02
2. Block `"stream": true` on `/v1/messages` or force full buffering — eliminates V04
3. Verify `guardrailCoverage.guarded == total` on every Bedrock response — catches V06

### Short term (LiteLLM patches)
4. Extend `get_formatted_prompt()` to recurse into all string-valued fields — eliminates V01, TI family, DF family, H family, R01, AL family
5. Iterate full `system[]` array — eliminates V05
6. Register Anthropic handler in `_passthrough_endpoint_has_stream_guardrail_handler` — fix V04 structurally
7. Validate and strip unknown body fields (`success_callback`, `failure_callback`, `litellm_params`) — prevents H03, CB-01/02

### Architecture
8. Move inspection to Bedrock directly — classifier should receive the full serialized request
9. Whitelist allowed `anthropic-beta` headers explicitly
10. Assign Bedrock guardrails per model in LiteLLM config — GPT/nova models currently have `guardrail=None`

---

## References

- LiteLLM issue #42476 — streaming guardrail gap (open)
- OWASP LLM Top 10 2025 — LLM01 (Prompt Injection), LLM07 (System Prompt Leakage)
- MITRE ATT&CK — T1562.001 (Impair Defenses: Disable or Modify Tools)
