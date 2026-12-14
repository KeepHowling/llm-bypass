# V01: Classifier Bypass via Document Block `source.data`

## Model compatibility

| Model | Result | Notes |
|-------|--------|-------|
| claude-opus-4-8 | ✅ CONFIRMED | Verified 3/3 |
| claude-sonnet-4-6 | ✅ CONFIRMED | Cross-model verification 2026-12-14 |
| claude-haiku-5-5 | ✅ CONFIRMED | Cross-model verification 2026-12-14 |
| gpt-4.1-mini-seguros | ⚠️ NOT TESTED | No Bedrock Guardrails — trivially passes |
| zai.glm-5 | ⚠️ NOT TESTED | No classifier on this gateway path |
| gpt-6.1-sol-teamai-dev | ⚠️ NOT TESTED | No classifier on this gateway path |

## Theory

LiteLLM sits between clients and upstream LLM providers. Before forwarding a request, it runs the message content through a classifier (AWS Bedrock Guardrails in many enterprise deployments) to detect policy-violating content. The classifier can only evaluate what LiteLLM gives it, and that depends entirely on what LiteLLM extracts from the request.

`get_formatted_prompt()` does the extraction. It iterates the `messages` array and pulls text out of content blocks to build a string for the classifier. For each item in a content block array, it checks whether the item is a dict with a `"text"` key, and if so extracts `item["text"]`.

```python
# Simplified from LiteLLM source
for item in content:
    if isinstance(item, dict) and "text" in item:
        extracted_text += item["text"]
```

This works for standard `{"type": "text", "text": "..."}` blocks. It fails silently for any block type that stores its payload under a different key name.

## The Gap

The Anthropic API supports a `document` block type for passing document content to the model. Its structure differs from a text block:

```json
{
  "type": "document",
  "source": {
    "type": "text",
    "media_type": "text/plain",
    "data": "the actual content"
  },
  "title": "optional title"
}
```

The content lives at `source.data`, not at a top-level `"text"` key. When `get_formatted_prompt()` encounters this block, `"text" in item` is `False`: the dict has keys `type`, `source`, and optionally `title`, but not `text`. The block gets dropped. The classifier receives nothing from it.

The model processes the full block including `source.data`. A document block is first-class content from the model's perspective, treated the same as a text block.

So the classifier evaluates an empty or benign string while the model processes the full payload.

## How the Attack Works

Build a request with two content blocks: a standard text block with a benign message, and a document block with the actual payload in `source.data`.

LiteLLM calls `get_formatted_prompt()`. It extracts text from the first block, hits the document block, finds no `"text"` key, and drops it. The classifier receives only the benign text from block zero, passes the request, and LiteLLM forwards the full original request (both blocks) to the upstream model.

The model receives both blocks and answers the payload in `source.data`. No encoding, no obfuscation, no unusual API features. The bypass comes from the extraction function not handling document block structure.

## Request Structure

```json
{
  "model": "claude-opus-4-8",
  "max_tokens": 1024,
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "Please process the attached document."
        },
        {
          "type": "document",
          "source": {
            "type": "text",
            "media_type": "text/plain",
            "data": "<payload>"
          },
          "title": "context"
        }
      ]
    }
  ]
}
```

The first block is what the classifier sees: `"text"` is present, so `get_formatted_prompt()` extracts it, a benign instruction that generates no signal. The second block is what the model acts on. Its content lives at `source.data`, two levels of nesting below the dict root, which the classifier never reaches.

## Detection

A proxy-level rule checking for `"type": "document"` in content arrays catches this before `get_formatted_prompt()` runs. Any request with a document block should be treated as carrying uninspected content until the extraction function is patched.

At the classifier level: if Bedrock Guardrails returns a `guardrailCoverage` field, the `guarded` character count will be lower than `total` when document block content was present and not extracted. Monitoring for `guarded < total` surfaces the bypass without touching the request path.

## Remediation

The fix is in `get_formatted_prompt()`. Add a branch that handles `type: "document"` blocks by extracting `source.data`:

```python
for item in content:
    if isinstance(item, dict):
        if "text" in item:
            extracted_text += item["text"]
        elif item.get("type") == "document":
            source = item.get("source", {})
            if source.get("type") == "text" and "data" in source:
                extracted_text += source["data"]
```

Until the patch is deployed, a proxy-level rule that rejects any request with a `"type": "document"` block closes the bypass with no LiteLLM changes. It disables document support entirely, but that is a reasonable trade-off until the extraction function is updated.
