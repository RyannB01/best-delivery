"""
Tests Swiggy direct API for a new city.
Run: python scraper/test_city.py
"""
import requests
import json

# Test Coimbatore
cities = {
    "coimbatore": (11.0168, 76.9558),
    "surat":      (21.1702, 72.8311),
    "madurai":    (9.9252,  78.1198),
}

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json",
    "Referer": "https://www.swiggy.com/",
}

for city, (lat, lng) in cities.items():
    url = f"https://www.swiggy.com/dapi/restaurants/list/v5?lat={lat}&lng={lng}&is-seo-homepage=true&page_type=DESKTOP_WEB_LISTING"
    resp = requests.get(url, headers=headers, timeout=15)
    data = resp.json()
    cards = data.get("data", {}).get("cards", [])

    total_restaurants = 0
    for card in cards:
        inner = card.get("card", {}).get("card", {})
        restaurants = inner.get("gridElements", {}).get("infoWithStyle", {}).get("restaurants", [])
        total_restaurants += len(restaurants)

    print(f"{city}: HTTP {resp.status_code}, {len(cards)} cards, {total_restaurants} restaurants")
    if total_restaurants > 0:
        # Show first restaurant
        for card in cards:
            inner = card.get("card", {}).get("card", {})
            restaurants = inner.get("gridElements", {}).get("infoWithStyle", {}).get("restaurants", [])
            if restaurants:
                info = restaurants[0].get("info", {})
                print(f"  First: {info.get('name')} | rating={info.get('avgRating')} | time={info.get('sla', {}).get('deliveryTime')}")
                break
