"""
Debugs the Swiggy direct API response to find where restaurant data is.
Run: python scraper/debug_swiggy.py
"""
import json, os, requests, random

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

url = "https://www.swiggy.com/dapi/restaurants/list/v5?lat=9.9816&lng=76.2999&is-seo-homepage=true&page_type=DESKTOP_WEB_LISTING"
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json",
    "Referer": "https://www.swiggy.com/",
}

resp = requests.get(url, headers=headers, timeout=15)
data = resp.json()
cards = data.get("data", {}).get("cards", [])

print(f"Total cards: {len(cards)}\n")

for i, card in enumerate(cards):
    try:
        inner = card.get("card", {}).get("card", {})
        type_ = inner.get("@type", "unknown")
        # Check if it has restaurant info
        info = inner.get("info", {})
        name = info.get("name", "")
        rating = info.get("avgRating", "")

        # Also check gridElements pattern
        grid = inner.get("gridElements", {})
        infoWithStyle = grid.get("infoWithStyle", {})
        restaurants = infoWithStyle.get("restaurants", [])

        print(f"Card {i}: type={type_.split('.')[-1][:50]}")
        if name:
            print(f"  -> Restaurant: {name}, rating={rating}")
        if restaurants:
            print(f"  -> gridElements.restaurants: {len(restaurants)} items")
            if restaurants:
                r = restaurants[0].get("info", {})
                print(f"     First: {r.get('name')} | rating={r.get('avgRating')} | time={r.get('sla', {}).get('deliveryTime')}")
    except Exception as e:
        print(f"Card {i}: error — {e}")
