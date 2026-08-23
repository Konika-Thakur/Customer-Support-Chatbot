#!/usr/bin/env python3
"""
Terminal chat client for the ParcelPilot backend — useful for testing
without the browser frontend.

Usage:
    export GROQ_API_KEY=...
    uvicorn app.main:app --reload &          # start the server first
    python scripts/cli_chat.py --role customer --account ACC-NORTHSTAR
    python scripts/cli_chat.py --role internal
"""
import argparse
import json
import sys

import requests

BASE_URL = "http://localhost:8000"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--role", choices=["customer", "internal"], default="customer")
    parser.add_argument("--account", default="ACCT-001", help="account_id for customer sessions")
    parser.add_argument("--base-url", default=BASE_URL)
    args = parser.parse_args()

    payload = {"role": args.role}
    if args.role == "customer":
        payload["account_id"] = args.account

    r = requests.post(f"{args.base_url}/api/session", json=payload)
    r.raise_for_status()
    session_id = r.json()["session_id"]
    print(f"Session started: {session_id} ({args.role}"
          f"{', ' + args.account if args.role == 'customer' else ''})")
    print("Type a message and press enter. Ctrl-C to quit.\n")

    while True:
        try:
            message = input("you> ").strip()
        except (KeyboardInterrupt, EOFError):
            print()
            sys.exit(0)
        if not message:
            continue

        r = requests.post(f"{args.base_url}/api/chat", json={"session_id": session_id, "message": message})
        if r.status_code != 200:
            print(f"[error {r.status_code}] {r.text}")
            continue
        result = r.json()

        for item in result["transcript"]:
            if item["type"] == "text":
                print(f"agent> {item['text']}")
            elif item["type"] == "tool_call":
                print(f"  [tool: {item['name']}] input={json.dumps(item['input'])}")
                print(f"    -> {json.dumps(item['output'])[:400]}")

        for action in result["pending_actions"]:
            print(f"\n  ⚠ PENDING CONFIRMATION — {action['action_id']} ({action['action_type']}): "
                  f"{action['summary']}")
            choice = input("    confirm? [y/N] ").strip().lower()
            endpoint = "confirm" if choice == "y" else "cancel"
            cr = requests.post(f"{args.base_url}/api/actions/{session_id}/{action['action_id']}/{endpoint}")
            print(f"    -> {cr.json()}")


if __name__ == "__main__":
    main()
