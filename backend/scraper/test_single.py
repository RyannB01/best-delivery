"""
Fixed test — uses the correct endpoints for each app.

Swiggy: hit the /dapi/restaurants/list/v5 API directly with lat/lng params
Zomato: use webroutes/search/home which fires on the listing page

Run: python scraper/test_single.py
"""
import time
import json
import os
import requests
from playwright.sync_api import sync_playwright

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

STEALTH_JS = """
    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
    Object.defineProperty(navigator, 'languages', { get: () => ['en-IN', 'en'] });
    window.chrome = { runtime: {} };
"""

# ---------------------------------------------------------------------------
# SWIGGY — call the API directly via requests (no browser needed)
# The /dapi/restaurants/list/v5 endpoint is public and doesn't need auth
# ---------------------------------------------------------------------------

def test_swiggy_direct():
    print("\n=== Swiggy — Direct API call ===")

    # Kochi coordinates
    lat, lng = 9.9816, 76.2999

    url = f"https://www.swiggy.com/dapi/restaurants/list/v5?lat={lat}&lng={lng}&is-seo-homepage=true&page_type=DESKTOP_WEB_LISTING"

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "application/json",
        "Accept-Language": "en-IN,en;q=0.9",
        "Referer": "https://www.swiggy.com/",
        "Origin": "https://www.swiggy.com",
    }

    try:
        resp = requests.get(url, headers=headers, timeout=15)
        print(f"Status: {resp.status_code}")
        if resp.status_code == 200:
            data = resp.json()
            print(f"Top-level keys: {list(data.keys())}")
            # Save for inspection
            out = os.path.join(BACKEND_DIR, "swiggy_direct.json")
            with open(out, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            print(f"Saved to swiggy_direct.json")
            print(f"\nPreview:\n{json.dumps(data, indent=2)[:1000]}")
        else:
            print(f"Response: {resp.text[:500]}")
    except Exception as e:
        print(f"Error: {e}")


# ---------------------------------------------------------------------------
# ZOMATO — webroutes/search/home fires on the listing page
# Need to capture it via browser since it needs cookies/session
# ---------------------------------------------------------------------------

def test_zomato_search():
    print("\n=== Zomato — webroutes/search/home ===")
    captured = []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 800},
            locale="en-IN",
            timezone_id="Asia/Kolkata",
        )
        context.add_init_script(STEALTH_JS)
        page = context.new_page()

        def on_response(response):
            url = response.url
            # Capture webroutes/search/home — this is the restaurant listing API
            if "zomato.com/webroutes/search/home" in url:
                try:
                    body = response.json()
                    captured.append({"url": url, "body": body})
                    print(f"  *** CAPTURED: {url[:80]}")
                    print(f"  Keys: {list(body.keys())}")
                    # Print sections keys
                    sections = body.get("sections", [])
                    print(f"  sections type: {type(sections)}, len: {len(sections) if isinstance(sections, list) else 'dict'}")
                    if isinstance(sections, list) and sections:
                        print(f"  First section keys: {list(sections[0].keys()) if isinstance(sections[0], dict) else sections[0]}")
                except Exception as e:
                    print(f"  Parse error: {e}")

        page.on("response", on_response)

        print("Loading Zomato Kochi listing...")
        try:
            page.goto("https://www.zomato.com/kochi/order-food-online",
                     wait_until="networkidle", timeout=45000)
        except Exception as e:
            print(f"  Load note: {e}")

        time.sleep(5)

        print("Scrolling to trigger more calls...")
        for i in range(5):
            try:
                page.evaluate("window.scrollBy(0, 800)")
                time.sleep(2)
                print(f"  Scroll {i+1} — {len(captured)} captured")
            except Exception:
                break

        browser.close()

    print(f"\nTotal captured: {len(captured)}")
    if captured:
        out = os.path.join(BACKEND_DIR, "zomato_search.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump(captured, f, indent=2, ensure_ascii=False)
        print(f"Saved to zomato_search.json")
        print(f"\nFirst response preview:\n{json.dumps(captured[0]['body'], indent=2)[:1500]}")


if __name__ == "__main__":
    test_swiggy_direct()
    test_zomato_search()
