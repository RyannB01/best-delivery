"""
Inspects API responses from Swiggy and Zomato.
Useful for debugging the scraper or updating parsers when APIs change.

Usage:
    python scraper/inspect_responses.py --app swiggy --wait 90
    python scraper/inspect_responses.py --app zomato --wait 90

The browser stays open for --wait seconds (default 90).
Interact with the page during that time — scroll, allow location, etc.
"""

import json
import argparse
import os
from datetime import datetime
from playwright.sync_api import sync_playwright

STEALTH_JS = """
    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
    Object.defineProperty(navigator, 'plugins', {
        get: () => [{ name: 'Chrome PDF Plugin' }, { name: 'Chrome PDF Viewer' }]
    });
    Object.defineProperty(navigator, 'languages', { get: () => ['en-IN', 'en-US', 'en'] });
    window.chrome = { runtime: {} };
"""

TARGETS = {
    "swiggy": {
        "url": "https://www.swiggy.com/city/kochi/order-online",
        "filter": lambda url: "swiggy.com" in url and any(
            x in url for x in ["/api/", "/dapi/", "/mapi/", "restaurants", "listing"]
        ),
        "instructions": [
            "Page should show food delivery restaurants for Kochi.",
            "If it shows Dineout instead, click the 'Order Online' tab.",
            "Scroll down slowly — each scroll fires API calls.",
        ],
    },
    "zomato": {
        "url": "https://www.zomato.com/kochi/order-food-online",
        "filter": lambda url: "zomato.com" in url and any(
            x in url for x in ["/api/", "/graphql", "/webroutes/", "restaurants"]
        ),
        "instructions": [
            "Page should show food delivery listings for Kochi.",
            "If asked for location, click Allow or type Kochi.",
            "Scroll down to trigger more API calls.",
        ],
    },
}

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def inspect(app_name: str, wait_seconds: int = 90):
    target = TARGETS[app_name]
    captured = []
    all_urls_seen = set()

    print(f"\n--- {app_name.upper()} ---")
    print(f"Browser open for {wait_seconds} seconds. What to do:")
    for step in target["instructions"]:
        print(f"  - {step}")
    print()

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox", "--start-maximized"],
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 800},
            locale="en-IN",
            timezone_id="Asia/Kolkata",
            geolocation={"latitude": 9.9312, "longitude": 76.2673},
            permissions=["geolocation"],
        )
        context.add_init_script(STEALTH_JS)
        page = context.new_page()

        def on_response(response):
            url = response.url
            if app_name + ".com" in url:
                all_urls_seen.add(url[:100])
            if target["filter"](url):
                try:
                    body = response.json()
                    captured.append({
                        "url": url,
                        "status": response.status,
                        "captured_at": datetime.now().isoformat(),
                        "body": body,
                    })
                    print(f"  [{len(captured)}] {response.status} — {url[:80]}")
                except Exception:
                    pass

        page.on("response", on_response)

        try:
            page.goto(target["url"], wait_until="domcontentloaded", timeout=30000)
        except Exception as e:
            print(f"  Navigation note: {e}")

        for remaining in range(wait_seconds, 0, -10):
            try:
                page.wait_for_timeout(10000)
                print(f"  {remaining - 10}s left — {len(captured)} responses captured")
            except Exception:
                print(f"  Browser closed early — saving {len(captured)} captured responses")
                break

        try:
            browser.close()
        except Exception:
            pass

    output_file = os.path.join(BACKEND_DIR, f"{app_name}_responses.json")
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(captured, f, indent=2, ensure_ascii=False)

    print(f"\nCaptured {len(captured)} matching responses.")
    print(f"Saved to: {output_file}")

    if len(captured) == 0:
        print("\nNothing matched. All URLs seen:")
        for u in sorted(all_urls_seen)[:20]:
            print(f"  {u}")
    else:
        print("\nCaptured URLs:")
        for r in captured[:10]:
            print(f"  {r['url'][:90]}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", choices=["swiggy", "zomato"], required=True)
    parser.add_argument("--wait", type=int, default=90)
    args = parser.parse_args()
    inspect(args.app, wait_seconds=args.wait)
