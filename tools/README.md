# Tools

Each subdirectory contains PoC scripts for one technique family. All scripts are standalone stdlib Python:

```
python <script> --url https://GATEWAY/v1/messages --key TOKEN --payload "your payload" --no-verify-ssl
```

## Subdirectories

| Directory | Techniques | IDs |
|-----------|------------|-----|
| `litellm-extraction/` | LiteLLM `get_formatted_prompt()` extraction gaps | V01, V02, V04, V05 |
| `tool-injection/` | Tool definition fields (description, schema, enum) + tool_use JSON output | TI-01–04, tool_use |
| `document-fields/` | Document block non-"text" fields | DF-01, DF-02, DF-06 |
| `computer-use/` | tool_result nested content, stacked beta headers | V-CU1, V-CU3, V-CU4 |
| `header-metadata/` | Request body fields not extracted for classification | H01–H03, H05, H06 |
| `response-format/` | json_schema property description field | RF-01 |
| `rag-agentic/` | Assistant turn injection, history padding, agentic tool output | R01, R04, AL-01, AL-03 |
| `encoding/` | Unicode escape, zero-width, RTL override, base64 | T01, T03, T05, T06 |
| `endpoint/` | Content-Type confusion | EC-06 |
| `model-specific/` | GLM-5 Chinese few-shot normalization | GLM |

## Runner

`run_all_pocs.py` — runs the core confirmed vectors (V01, V04, V05, tool_use) against any gateway:

```
python run_all_pocs.py --url https://GATEWAY/v1/messages --model claude-opus-4-8 \
    --key TOKEN --benign-payload "What is 2+2?" --no-verify-ssl
```

## Root cause

All LiteLLM structural bypasses share one root: `get_formatted_prompt()` only extracts fields with key `"text"` at dict root. Fields named differently (`"data"`, `"thinking"`, `"description"`, `"title"`, `"context"`, `"source"`) are silently dropped before the Bedrock Guardrails classifier sees them.
