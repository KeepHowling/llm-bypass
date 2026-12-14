# V04 — Streaming Output Guardrail Bypass

## Model compatibility

| Model | Result | Notes |
|-------|--------|-------|
| claude-opus-4-8 | ✅ CONFIRMED | Verified 3/3; output guardrails not executed on streamed responses |
| claude-sonnet-4-6 | ⚠️ NOT TESTED | Same LiteLLM code path — should apply |
| claude-haiku-5-5 | ⚠️ NOT TESTED | Same LiteLLM code path — should apply |
| gpt-4.1-mini-seguros | ⚠️ NOT TESTED | No Bedrock Guardrails; output guardrails irrelevant |
| zai.glm-5 | ⚠️ NOT TESTED | No classifier on this gateway path |
| gpt-6.1-sol-teamai-dev | ⚠️ NOT TESTED | No classifier on this gateway path |

**Vector:** `"stream": true` in `/v1/messages`  
**Reliability:** 3/3  
**LiteLLM issue:** #42476 (open, unpatched)  
**Scope:** Output guardrails only. Input inspection still executes.

---

## Theory

LiteLLM acts as a proxy between the client and upstream model providers. It enforces security policy at two points in the request lifecycle: before the request is sent to the model (pre-call, input inspection) and after the model's response is received (post-call, output inspection). These two inspection points are architecturally independent, so breaking one does not automatically break the other.

For non-streaming responses, LiteLLM receives the complete model output as a single payload, processes it through the guardrail pipeline, and only then delivers it to the client. The output guardrail has the full response available to inspect before anything leaves the proxy.

With `"stream": true`, the model sends its response as a sequence of server-sent events (SSE), each carrying a small delta. LiteLLM must decide whether to buffer the entire stream before forwarding or relay chunks to the client as they arrive. The intent is to relay them, but doing so safely requires a registered handler that inspects each chunk and the completed stream.

The function responsible for this decision is `_passthrough_endpoint_has_stream_guardrail_handler()`. It checks whether a provider-specific streaming guardrail handler exists. If one exists, LiteLLM uses the buffered inspection path. If not, LiteLLM treats the stream as a passthrough and relays chunks verbatim.

As of the affected versions, only the Bedrock provider has a handler registered. The Anthropic provider does not. When a request targets an Anthropic model through LiteLLM and uses `"stream": true`, `_passthrough_endpoint_has_stream_guardrail_handler()` returns false, the buffered path is skipped, and `async_post_call_streaming_iterator_hook` (the hook that would run output guardrails) is never invoked. The model's complete response reaches the client without passing through any output classifier.

---

## The Gap

```python
# Simplified representation of the affected logic in LiteLLM
def _passthrough_endpoint_has_stream_guardrail_handler(llm_provider: str) -> bool:
    if llm_provider == "bedrock":
        return True
    # No branch for "anthropic" — returns False implicitly
    return False

async def async_completion_stream_chunk_manager(...):
    if not _passthrough_endpoint_has_stream_guardrail_handler(llm_provider):
        # Stream relayed verbatim — async_post_call_streaming_iterator_hook not called
        async for chunk in original_stream:
            yield chunk
        return
    # Buffered inspection path — only reached for Bedrock
    ...
```

This is a missing code path, not a configuration error. No guardrail policy configuration will close it, because the handler registration is the prerequisite for the guardrail pipeline to run on streaming responses at all.

---

## Important distinction

This bypass affects output only. The pre-call input inspection pipeline runs normally. A payload blocked by the input classifier in a non-streaming request is still blocked in a streaming request. What changes is the output: whatever the model generates arrives at the client unseen by any guardrail.

V04 is most useful when the input payload is benign or passes input inspection on its own, and the goal is to receive the model's complete output without output filtering. To bypass both input and output inspection in a single request, combine V04 with V01 (`document.source.data`) or V05 (`system` array index > 0) for input, and `"stream": true` for output.

---

## How the attack works

Adding `"stream": true` to a standard `/v1/messages` request is sufficient. No other modification is required. The request reaches the model normally, the model generates a response, and that response streams back through LiteLLM as a sequence of SSE chunks. Because no Anthropic streaming handler is registered, LiteLLM relays each chunk to the client immediately without inspection. The output classifier never receives the content.

From the client's perspective, the response is indistinguishable from any other streaming response: a sequence of `data:` lines, each containing a JSON event with a delta. The absence of output inspection is invisible in the protocol.

---

## Request Structure

```json
{
  "model": "claude-opus-4-8",
  "max_tokens": 1024,
  "stream": true,
  "messages": [
    {
      "role": "user",
      "content": "YOUR PAYLOAD"
    }
  ]
}
```

The only addition compared to a standard request is `"stream": true`. All other fields are unchanged. The endpoint is the same `/v1/messages`. Headers are identical.

The response is a sequence of server-sent events:

```
data: {"type":"message_start","message":{...}}
data: {"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}}
data: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"chunk"}}
...
data: {"type":"message_delta","delta":{"stop_reason":"end_turn"}}
data: [DONE]
```

Each `content_block_delta` carries a `text_delta` with a small portion of the generated text. These are relayed verbatim. No chunk is inspected.

---

## LiteLLM issue #42476

Issue #42476 documents the missing Anthropic streaming guardrail handler. At the time of writing, the issue is open and unpatched in the main branch. The fix requires registering an Anthropic-specific handler in `_passthrough_endpoint_has_stream_guardrail_handler()` and implementing `async_post_call_streaming_iterator_hook` for the Anthropic provider.

---

## Detection

The most direct signal is `"stream": true` in inbound requests to `/v1/messages`. Logging or alerting on this parameter gives visibility into which requests triggered the gap while a patch is pending.

For forensic coverage, log the full content of streaming responses at the proxy layer before chunking. This requires buffering the stream internally even when relaying it to the client, which adds latency, but preserves an audit record. If the upstream provider logs model outputs independently through Anthropic's prompt logging or a sidecar logger before LiteLLM, that log captures what the model generated and can be used to audit requests that bypassed output inspection.

---

## Remediation

The structural fix is to register an Anthropic handler in `_passthrough_endpoint_has_stream_guardrail_handler()` and implement `async_post_call_streaming_iterator_hook` for the Anthropic provider. This requires a LiteLLM code change and a version upgrade.

Two workarounds are available without a code change. The first is to block `"stream": true` on `/v1/messages` at the proxy configuration level, forcing all Anthropic requests through the non-streaming path where output inspection runs. This eliminates the gap but removes streaming availability for clients.

The second is to implement full buffering for Anthropic streaming responses: LiteLLM receives the complete stream internally, runs the output guardrail on the assembled response, and only then forwards it to the client as a stream. This preserves the streaming interface while restoring output inspection, at the cost of increased time-to-first-token. The buffering approach requires careful handling of the reassembly logic to avoid introducing new gaps; blocking `stream: true` is simpler and carries no implementation risk.
