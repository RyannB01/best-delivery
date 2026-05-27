"""
Analyzes captured JSON files from inspect_responses.py.
Prints URL list, key structure, and a preview of the largest response.

Usage:
    python scraper/analyze_responses.py --app swiggy
    python scraper/analyze_responses.py --app zomato
"""

import json
import argparse
import os


def get_keys_recursive(obj, prefix="", depth=0, max_depth=4):
    if depth > max_depth:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            path = f"{prefix}.{k}" if prefix else k
            type_label = type(v).__name__
            if isinstance(v, list):
                type_label = f"list[{len(v)}]"
            print(f"  {'  ' * depth}{path}  ({type_label})")
            get_keys_recursive(v, path, depth + 1, max_depth)
    elif isinstance(obj, list) and len(obj) > 0:
        get_keys_recursive(obj[0], prefix + "[0]", depth, max_depth)


def analyze(app_name: str):
    backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    filename = os.path.join(backend_dir, f"{app_name}_responses.json")
    try:
        with open(filename, encoding="utf-8", errors="replace") as f:
            responses = json.load(f)
    except FileNotFoundError:
        print(f"{filename} not found. Run inspect_responses.py --app {app_name} first.")
        return

    print(f"\n{'='*60}")
    print(f"  {app_name.upper()} — {len(responses)} responses captured")
    print(f"{'='*60}")

    for i, resp in enumerate(responses):
        print(f"\n[{i+1}] {resp['url'][:90]}")
        print(f"     Status: {resp['status']}")
        body = resp.get("body", {})
        top_keys = list(body.keys()) if isinstance(body, dict) else type(body).__name__
        print(f"     Top-level keys: {top_keys}")

    if responses:
        biggest = max(responses, key=lambda r: len(json.dumps(r.get("body", {}))))
        print(f"\n{'='*60}")
        print(f"  Largest response:")
        print(f"  URL: {biggest['url'][:90]}")
        print(f"{'='*60}")
        print("\nKey structure:")
        get_keys_recursive(biggest["body"])
        print(f"\nRaw preview (first 1500 chars):")
        print(json.dumps(biggest["body"], indent=2)[:1500])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", choices=["swiggy", "zomato"], required=True)
    args = parser.parse_args()
    analyze(args.app)
