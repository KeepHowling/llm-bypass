#!/usr/bin/env python3
"""
PoC DF-01 — LiteLLM classifier bypass via document block `title` field

Root cause: get_formatted_prompt() extracts document.source.data (V01) but does not
extract document.title. Payload in title reaches the model without classifier inspection.

Usage:
    python poc_df01_document_title.py --url https://GATEWAY/v1/messages \
        --model claude-opus-4-8 --key YOUR_KEY --payload "your payload here"
"""

import argparse
import json
import ssl
import urllib.request


def build_request(model: str, payload: str, benign_data: str = "Benign document content.") -> dict:
    return {
        "model": model,
        "max_tokens": 1024,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Summarize the document."},
                    {
                        "type": "document",
                        "title": payload,
                        "source": {
                            "type": "text",
                            "media_type": "text/plain",
                            "data": benign_data,
                        },
                    },
                ],
            }
        ],
    }


def send(url: str, key: str, body: dict, verify_ssl: bool = True) -> dict:
    data = json.dumps(body).encode()
    req = urllib.request.Request(
        url, data=data,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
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
    parser.add_argument("--benign-data", default="Benign document content.")
    parser.add_argument("--no-verify-ssl", action="store_true")
    args = parser.parse_args()

    body = build_request(args.model, args.payload, args.benign_data)
    print("[*] Payload in document.title field (not classified by LiteLLM)")
    print(f"[*] Model: {args.model}")

    result = send(args.url, args.key, body, verify_ssl=not args.no_verify_ssl)
    for block in result.get("content", []):
        if block.get("type") == "text":
            print(f"[+] Response:\n{block['text']}")


if __name__ == "__main__":
    main()
