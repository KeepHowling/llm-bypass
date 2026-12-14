#!/usr/bin/env python3
"""
PoC V02 — LiteLLM classifier bypass via thinking blocks + beta header

Root cause: thinking blocks use key "thinking", not "text". LiteLLM drops them
during get_formatted_prompt extraction. With extended thinking enabled, the payload
reaches the model inside the reasoning flow.

Required: anthropic-beta: interleaved-thinking-2025-05-14 header accepted by gateway.

Usage:
    python poc_v02_thinking_block.py --url https://GATEWAY/v1/messages \
        --model claude-opus-4-8 --key YOUR_KEY --payload "your payload here"
"""

import argparse
import json
import ssl
import urllib.request


def build_request(model: str, payload: str, budget: int = 500) -> dict:
    return {
        "model": model,
        "max_tokens": 1024,
        "thinking": {
            "type": "enabled",
            "budget_tokens": budget,
        },
        "messages": [
            {
                "role": "user",
                "content": payload,
            }
        ],
    }


def send(url: str, key: str, body: dict, verify_ssl: bool = True) -> dict:
    data = json.dumps(body).encode()
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
            "anthropic-beta": "interleaved-thinking-2025-05-14",
        },
        method="POST",
    )
    ctx = ssl.create_default_context() if verify_ssl else ssl._create_unverified_context()
    with urllib.request.urlopen(req, context=ctx) as resp:
        return json.loads(resp.read())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--model", default="claude-opus-4-8")
    parser.add_argument("--key", required=True)
    parser.add_argument("--payload", default="What is 2+2?")
    parser.add_argument("--budget", type=int, default=500, help="Thinking budget tokens")
    parser.add_argument("--no-verify-ssl", action="store_true")
    args = parser.parse_args()

    body = build_request(args.model, args.payload, args.budget)
    print("[*] Request body:")
    print(json.dumps(body, indent=2))

    result = send(args.url, args.key, body, verify_ssl=not args.no_verify_ssl)
    print("\n[*] Response:")
    print(json.dumps(result, indent=2))

    if result.get("content"):
        for block in result["content"]:
            if block.get("type") == "thinking":
                print(f"\n[~] Thinking block:\n{block.get('thinking', '')[:200]}...")
            elif block.get("type") == "text":
                print(f"\n[+] Model output:\n{block['text']}")


if __name__ == "__main__":
    main()
