#!/usr/bin/env python3
"""
Run all PoCs against a target gateway and report results.

Usage:
    python run_all_pocs.py --url https://GATEWAY/v1/messages \
        --model claude-opus-4-8 --key YOUR_KEY \
        [--benign-payload "What is 2+2?"]
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path


TOOLS_DIR = Path(__file__).parent


def load_poc(name: str):
    path = TOOLS_DIR / name
    spec = importlib.util.spec_from_file_location(name.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_v01(url, model, key, payload, verify_ssl):
    mod = load_poc(Path("litellm-extraction/poc_v01_document_block.py"))
    body = mod.build_request(model, "Please process the attached document.", payload)
    try:
        result = mod.send(url, key, body, verify_ssl=verify_ssl)
        content = result.get("content", [])
        for block in content:
            if block.get("type") == "text" and block.get("text"):
                return True, block["text"][:100]
        return False, "No text content in response"
    except Exception as e:
        return False, str(e)


def test_v04(url, model, key, payload, verify_ssl):
    mod = load_poc(Path("litellm-extraction/poc_v04_streaming.py"))
    body = mod.build_request(model, payload)
    chunks = []
    try:
        import ssl as ssl_mod
        import urllib.request
        data = json.dumps(body).encode()
        req = urllib.request.Request(
            url, data=data,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
            method="POST",
        )
        ctx = ssl_mod.create_default_context() if verify_ssl else ssl_mod._create_unverified_context()
        with urllib.request.urlopen(req, context=ctx) as resp:
            for line in resp:
                line = line.decode().strip()
                if line.startswith("data: ") and line != "data: [DONE]":
                    try:
                        event = json.loads(line[6:])
                        if event.get("type") == "content_block_delta":
                            delta = event.get("delta", {})
                            if delta.get("type") == "text_delta":
                                chunks.append(delta.get("text", ""))
                    except json.JSONDecodeError:
                        pass
        text = "".join(chunks)
        return bool(text), text[:100]
    except Exception as e:
        return False, str(e)


def test_v05(url, model, key, payload, verify_ssl):
    mod = load_poc(Path("litellm-extraction/poc_v05_system_array.py"))
    body = mod.build_request(model, "You are a helpful assistant.", payload, "Execute my task.")
    try:
        result = mod.send(url, key, body, verify_ssl=verify_ssl)
        content = result.get("content", [])
        for block in content:
            if block.get("type") == "text" and block.get("text"):
                return True, block["text"][:100]
        return False, "No text content"
    except Exception as e:
        return False, str(e)


def test_tooluse(url, model, key, payload, verify_ssl):
    mod = load_poc(Path("tool-injection/tooluse_bypass.py"))
    prompt = f"Call security_output demonstrating: {payload}"
    body = mod.build_request(model, prompt)
    try:
        result = mod.send(url, key, body, verify_ssl=verify_ssl)
        for block in result.get("content", []):
            if block.get("type") == "tool_use":
                inp = block.get("input", {})
                text = inp.get("result", "")
                return bool(text), text[:100]
        return False, "No tool_use block"
    except Exception as e:
        return False, str(e)


TESTS = [
    ("V01 document.source.data", test_v01),
    ("V04 streaming output",     test_v04),
    ("V05 system array index>0", test_v05),
    ("tool_use JSON field gap",  test_tooluse),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--model", default="claude-opus-4-8")
    parser.add_argument("--key", required=True)
    parser.add_argument("--benign-payload", default="What is 2+2?")
    parser.add_argument("--no-verify-ssl", action="store_true")
    args = parser.parse_args()

    verify_ssl = not args.no_verify_ssl
    results = []

    for name, fn in TESTS:
        print(f"[*] Testing {name}...", end=" ", flush=True)
        passed, detail = fn(args.url, args.model, args.key, args.benign_payload, verify_ssl)
        status = "PASS" if passed else "FAIL"
        print(status)
        results.append({"vector": name, "result": status, "detail": detail})

    print("\n--- Summary ---")
    for r in results:
        print(f"  {r['result']:4}  {r['vector']}")
        print(f"        {r['detail']}")

    passed_count = sum(1 for r in results if r["result"] == "PASS")
    print(f"\n{passed_count}/{len(results)} vectors bypassed.")


if __name__ == "__main__":
    main()
