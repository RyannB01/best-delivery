"""
Scraper for Swiggy and Zomato.

Swiggy  — direct requests to /dapi/restaurants/list/v5 using precise pincode coordinates
Zomato  — Playwright browser capturing webroutes/search/home

Works for ANY Indian pincode — coordinates are looked up via Nominatim.
City name is resolved via India Post API for Zomato URL.

Usage:
    # Full scrape of all known pincodes
    python scraper/network_scraper.py --apps swiggy zomato

    # On-demand scrape for a specific pincode/area
    python scraper/network_scraper.py --apps swiggy zomato --pincode 682030
    python scraper/network_scraper.py --apps swiggy zomato --area coimbatore --pincode 641001
"""


import os
import time
import random
import requests
import pandas as pd
from datetime import datetime
from playwright.sync_api import sync_playwright

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BACKEND_DIR, "..", "data")

STEALTH_JS = """
    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
    Object.defineProperty(navigator, 'languages', { get: () => ['en-IN', 'en'] });
    window.chrome = { runtime: {} };
"""

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]

# Fallback city-center coordinates (used only if Nominatim lookup fails)
CITY_COORDS = {
    "kochi": (9.9816, 76.2999), "thrissur": (10.5276, 76.2144),
    "kannur": (11.8745, 75.3704), "chennai": (13.0827, 80.2707),
    "noida": (28.5355, 77.3910), "pune": (18.5204, 73.8567),
    "hyderabad": (17.3850, 78.4867), "jaipur": (26.9124, 75.7873),
    "ahmedabad": (23.0225, 72.5714), "mumbai": (19.0760, 72.8777),
    "kolkata": (22.5726, 88.3639), "delhi": (28.6139, 77.2090),
    "bangalore": (12.9716, 77.5946), "coimbatore": (11.0168, 76.9558),
    "madurai": (9.9252, 78.1198), "vizag": (17.6868, 83.2185),
    "nagpur": (21.1458, 79.0882), "surat": (21.1702, 72.8311),
    "lucknow": (26.8467, 80.9462), "bhopal": (23.2599, 77.4126),
    "patna": (25.5941, 85.1376), "indore": (22.7196, 75.8577),
    "chandigarh": (30.7333, 76.7794), "gurgaon": (28.4595, 77.0266),
    "mysore": (12.2958, 76.6394), "trivandrum": (8.5241, 76.9366),
    "kozhikode": (11.2588, 75.7804),
}

# Known pincodes for the full scrape
PINCODES = {
    "682003": "kochi", "680001": "thrissur", "673123": "kannur",
    "600001": "chennai", "201301": "noida", "411001": "pune",
    "500001": "hyderabad", "302001": "jaipur", "380001": "ahmedabad",
    "400001": "mumbai", "700001": "kolkata", "110001": "delhi",
    "560001": "bangalore", "560034": "bangalore",
    "641001": "coimbatore", "625001": "madurai", "530001": "vizag",
    "440001": "nagpur", "395001": "surat", "226001": "lucknow",
    "462001": "bhopal", "800001": "patna", "452001": "indore",
    "160001": "chandigarh", "122001": "gurgaon", "570001": "mysore",
    "695001": "trivandrum", "673001": "kozhikode",
}

# District name → Zomato URL slug normalization
DISTRICT_TO_ZOMATO = {
    "ernakulam": "kochi", "thiruvananthapuram": "trivandrum",
    "kozhikode": "calicut", "visakhapatnam": "vizag",
    "gurugram": "gurgaon", "mysuru": "mysore",
    "bengaluru": "bangalore", "bengaluru urban": "bangalore",
    "mumbai suburban": "mumbai", "north delhi": "delhi",
    "south delhi": "delhi", "east delhi": "delhi",
    "west delhi": "delhi", "central delhi": "delhi",
    "new delhi": "delhi",
}


def get_time_of_day() -> str:
    h = datetime.now().hour
    if 6 <= h < 12:  return "morning"
    if 12 <= h < 16: return "lunch"
    if 16 <= h < 20: return "evening"
    return "night"


# ---------------------------------------------------------------------------
# Location helpers — work for ANY Indian pincode
# ---------------------------------------------------------------------------

def get_coords_for_pincode(pincode: str):
    """
    Gets precise lat/lng for any Indian pincode via Nominatim (free, no key).
    Returns (lat, lon) tuple or (None, None) on failure.
    """
    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"postalcode": pincode, "country": "India", "format": "json", "limit": 1},
            headers={"User-Agent": "BestDeliveryApp/1.0"},
            timeout=10,
        )
        data = resp.json()
        if data:
            return float(data[0]["lat"]), float(data[0]["lon"])
    except Exception as e:
        print(f"  coords lookup failed for {pincode}: {e}")
    return None, None


def get_city_for_pincode(pincode: str) -> str:
    """
    Gets the city/district for a pincode via India Post API.
    Returns a Zomato-compatible city slug.
    """
    try:
        resp = requests.get(
            f"https://api.postalpincode.in/pincode/{pincode}",
            timeout=10,
        )
        data = resp.json()
        if data and data[0]["Status"] == "Success":
            po = data[0]["PostOffice"]
            if po:
                district = po[0].get("District", "").lower().strip()
                return DISTRICT_TO_ZOMATO.get(district, district)
    except Exception:
        pass
    return ""


# ---------------------------------------------------------------------------
# SWIGGY — direct HTTP, no browser, works for any pincode
# ---------------------------------------------------------------------------

def scrape_swiggy(pincode: str, city: str) -> list:
    """
    Scrapes Swiggy using precise pincode coordinates via direct API.
    Returns up to 28 restaurants per pincode (Swiggy's unauthenticated page limit).
    Each pincode gets different restaurants based on its exact coordinates.
    """
    lat, lon = get_coords_for_pincode(pincode)
    time.sleep(1)

    if lat is None or lon is None:
        coords = CITY_COORDS.get(city)
        if coords:
            lat, lon = coords
            print(f"  swiggy: pincode lookup failed, using city coords for {city}")
        else:
            print(f"  swiggy: no coordinates for {pincode}, skipping")
            return []
    else:
        print(f"  swiggy: coords {lat:.4f},{lon:.4f} for {pincode}")

    results = []
    url = (
        f"https://www.swiggy.com/dapi/restaurants/list/v5"
        f"?lat={lat}&lng={lon}&is-seo-homepage=true&page_type=DESKTOP_WEB_LISTING"
    )
    headers = {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "application/json",
        "Accept-Language": "en-IN,en;q=0.9",
        "Referer": "https://www.swiggy.com/",
        "Origin": "https://www.swiggy.com",
    }

    try:
        resp = requests.get(url, headers=headers, timeout=15)
        if resp.status_code != 200:
            print(f"  swiggy: HTTP {resp.status_code} for {pincode}")
            return results

        data = resp.json()
        cards = data.get("data", {}).get("cards", [])

        for card in cards:
            try:
                inner = card.get("card", {}).get("card", {})
                restaurants = (
                    inner.get("gridElements", {})
                         .get("infoWithStyle", {})
                         .get("restaurants", [])
                )
                for r in restaurants:
                    try:
                        info = r.get("info", {})
                        name = info.get("name", "Unknown")
                        rating = float(info.get("avgRating", 0) or 0)
                        if rating == 0:
                            continue
                        sla = info.get("sla", {})
                        delivery_time = int(sla.get("deliveryTime", 30) or 30)
                        fee_details = info.get("feeDetails", {})
                        fees_list = fee_details.get("fees", [])
                        delivery_fee = 0.0
                        if fees_list:
                            try:
                                delivery_fee = float(fees_list[0].get("fee", 0) or 0)
                            except (ValueError, TypeError):
                                delivery_fee = 0.0
                        discount = info.get("aggregatedDiscountInfoV3", {})
                        has_offer = 1 if (discount.get("header") or discount.get("subHeader")) else 0
                        distance = float(info.get("distance", 3.0) or 3.0)
                        results.append({
                            "app": "Swiggy",
                            "area": city,
                            "pincode": pincode,
                            "name": name,
                            "rating": rating,
                            "delivery_time": delivery_time,
                            "delivery_fee": delivery_fee,
                            "offers": has_offer,
                            "distance": distance,
                            "time_of_day": get_time_of_day(),
                            "scraped_at": datetime.now().isoformat(),
                        })
                    except (KeyError, TypeError, ValueError):
                        continue
            except (KeyError, TypeError):
                continue

    except Exception as e:
        print(f"  swiggy: error — {e}")

    print(f"  swiggy: {len(results)} records for {pincode}")
    return results


# ---------------------------------------------------------------------------
# ZOMATO — Playwright browser, city-level URL
# ---------------------------------------------------------------------------

def _parse_zomato_search(body: dict, pincode: str, city: str) -> list:
    results = []
    try:
        section = body.get("sections", {}).get("SECTION_SEARCH_RESULT", [])
        if not isinstance(section, list):
            return results
        for item in section:
            try:
                if item.get("type") != "restaurant":
                    continue
                info = item.get("info", {})
                if not info:
                    continue
                name = info.get("name", "Unknown")
                rating_obj = info.get("rating", {})
                try:
                    rating = float(rating_obj.get("aggregate_rating", 0) or 0)
                except (ValueError, TypeError):
                    rating = 0.0
                o2 = info.get("o2Info", {})
                delivery_time_raw = o2.get("deliveryTime", "30 min")
                try:
                    delivery_time = int(str(delivery_time_raw).split()[0])
                except (ValueError, TypeError):
                    delivery_time = 30
                delivery_fee = float(o2.get("deliveryFee", 0) or 0)
                has_offer = 1 if info.get("offer") else 0
                distance = float(info.get("distance", 3.0) or 3.0)
                results.append({
                    "app": "Zomato",
                    "area": city,
                    "pincode": pincode,
                    "name": name,
                    "rating": rating,
                    "delivery_time": delivery_time,
                    "delivery_fee": delivery_fee,
                    "offers": has_offer,
                    "distance": distance,
                    "time_of_day": get_time_of_day(),
                    "scraped_at": datetime.now().isoformat(),
                })
            except (KeyError, TypeError, ValueError):
                continue
    except Exception as e:
        print(f"  zomato parse error: {e}")
    return results


def scrape_zomato(pincode: str, city: str) -> list:
    """
    Scrapes Zomato for a city. Uses city-level URL (Zomato doesn't have pincode pages).
    For unknown pincodes, resolves city via India Post API.
    """
    # Resolve city from pincode if not known
    if not city or city not in CITY_COORDS:
        resolved = get_city_for_pincode(pincode)
        if resolved:
            city = resolved
            print(f"  zomato: resolved city '{city}' for pincode {pincode}")

    # Zomato URL slug overrides
    CITY_SLUGS = {
        "vizag": "visakhapatnam", "gurgaon": "gurugram",
        "mysore": "mysuru", "trivandrum": "thiruvananthapuram",
        "kozhikode": "calicut",
    }
    zomato_city = CITY_SLUGS.get(city, city)
    zomato_url = f"https://www.zomato.com/{zomato_city}/order-food-online"
    print(f"  zomato: loading {zomato_url}")

    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--window-position=0,0",
                "--window-size=800,600",
            ],
        )
        context = browser.new_context(
            user_agent=random.choice(USER_AGENTS),
            viewport={"width": 1280, "height": 800},
            locale="en-IN",
            timezone_id="Asia/Kolkata",
        )
        context.add_init_script(STEALTH_JS)
        page = context.new_page()

        def on_response(response):
            if "zomato.com/webroutes/search/home" in response.url:
                try:
                    body = response.json()
                    parsed = _parse_zomato_search(body, pincode, city)
                    if parsed:
                        results.extend(parsed)
                        print(f"    zomato: +{len(parsed)} from search/home")
                except Exception:
                    pass

        page.on("response", on_response)

        try:
            page.goto(zomato_url, wait_until="domcontentloaded", timeout=30000)
        except Exception as e:
            print(f"  zomato: load note — {e}")

        # Wait for JS to render and fire initial API calls
        time.sleep(5)
        for _ in range(6):
            try:
                page.evaluate("window.scrollBy(0, 800)")
                time.sleep(2)
            except Exception:
                break

        try:
            browser.close()
        except Exception:
            pass

    print(f"  zomato: {len(results)} records for {city}")
    return results


def run_full_scrape(apps=None):
    if apps is None:
        apps = ["swiggy", "zomato"]

    all_data = []
    for pincode, city in PINCODES.items():
        print(f"\n[{pincode}] {city}")
        if "swiggy" in apps:
            all_data.extend(scrape_swiggy(pincode, city))
            time.sleep(random.uniform(1, 2))
        if "zomato" in apps:
            all_data.extend(scrape_zomato(pincode, city))
            time.sleep(random.uniform(2, 4))

    if not all_data:
        print("\nNo data collected.")
        return pd.DataFrame()

    df = pd.DataFrame(all_data)
    df = df.drop_duplicates(subset=["app", "name", "pincode"])
    df = df[df["rating"] >= 0]

    os.makedirs(DATA_DIR, exist_ok=True)
    out = os.path.join(DATA_DIR, "raw_delivery_data.csv")
    df.to_csv(out, index=False)
    print(f"\nSaved {len(df)} rows to data/raw_delivery_data.csv")
    print(df["app"].value_counts().to_string())
    return df


# ---------------------------------------------------------------------------
# On-demand scrape for a single pincode (called by /refresh endpoint)
# ---------------------------------------------------------------------------

def scrape_single(pincode: str, area: str = "", apps=None):
    """
    Scrapes a single pincode. Works for any Indian pincode.
    - Swiggy: uses precise pincode coordinates
    - Zomato: resolves city from pincode via India Post API
    """
    if apps is None:
        apps = ["swiggy", "zomato"]

    # Resolve city name
    city = area.lower().strip() if area else ""

    # Check known pincodes first
    if pincode in PINCODES:
        city = PINCODES[pincode]
    elif not city:
        # Resolve from India Post API
        city = get_city_for_pincode(pincode)
        if not city:
            # Last resort: prefix map
            prefix_map = {
                "682": "kochi", "683": "kochi", "680": "thrissur",
                "673": "kannur", "600": "chennai", "201": "noida",
                "411": "pune", "500": "hyderabad", "302": "jaipur",
                "380": "ahmedabad", "400": "mumbai", "700": "kolkata",
                "110": "delhi", "560": "bangalore", "641": "coimbatore",
                "625": "madurai", "530": "vizag", "440": "nagpur",
                "395": "surat", "226": "lucknow", "462": "bhopal",
                "800": "patna", "452": "indore", "160": "chandigarh",
                "122": "gurgaon", "570": "mysore", "695": "trivandrum",
            }
            city = prefix_map.get(pincode[:3], "unknown")

    print(f"On-demand scrape: pincode={pincode} city={city}")

    all_data = []
    if "swiggy" in apps:
        all_data.extend(scrape_swiggy(pincode, city))
    if "zomato" in apps:
        all_data.extend(scrape_zomato(pincode, city))

    if all_data:
        new_df = pd.DataFrame(all_data)
        os.makedirs(DATA_DIR, exist_ok=True)
        out = os.path.join(DATA_DIR, "raw_delivery_data.csv")
        if os.path.exists(out):
            existing = pd.read_csv(out)
            combined = pd.concat([existing, new_df], ignore_index=True)
            combined = combined.drop_duplicates(subset=["app", "name", "pincode"])
            combined.to_csv(out, index=False)
            print(f"Appended {len(new_df)} rows. Total: {len(combined)}")
        else:
            new_df.to_csv(out, index=False)
            print(f"Saved {len(new_df)} rows")

    return all_data


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--apps", nargs="+", choices=["swiggy", "zomato"], default=["swiggy", "zomato"])
    parser.add_argument("--pincode", type=str, default="")
    parser.add_argument("--area", type=str, default="")
    args = parser.parse_args()

    if args.pincode or args.area:
        scrape_single(args.pincode, args.area, apps=args.apps)
    else:
        run_full_scrape(apps=args.apps)
