"""
Gets precise lat/lng coordinates for Indian pincodes using the free
India Post pincode API and OpenStreetMap Nominatim.

Usage:
    python scraper/pincode_coords.py 682003
    python scraper/pincode_coords.py 641001
"""

import requests
import time
import json
import sys


def get_coords_from_nominatim(pincode: str) -> tuple:
    """
    Uses OpenStreetMap Nominatim to get lat/lng for a pincode.
    Free, no API key needed.
    """
    url = f"https://nominatim.openstreetmap.org/search"
    params = {
        "postalcode": pincode,
        "country": "India",
        "format": "json",
        "limit": 1,
    }
    headers = {"User-Agent": "BestDeliveryApp/1.0"}

    try:
        resp = requests.get(url, params=params, headers=headers, timeout=10)
        data = resp.json()
        if data:
            lat = float(data[0]["lat"])
            lon = float(data[0]["lon"])
            display = data[0].get("display_name", "")
            return lat, lon, display
    except Exception as e:
        print(f"  Nominatim error: {e}")

    return None, None, None


def get_coords_from_postalpincode(pincode: str) -> tuple:
    """
    Uses India Post API to get area name, then geocodes it.
    """
    try:
        resp = requests.get(
            f"https://api.postalpincode.in/pincode/{pincode}",
            timeout=10
        )
        data = resp.json()
        if data and data[0]["Status"] == "Success":
            post_offices = data[0]["PostOffice"]
            if post_offices:
                po = post_offices[0]
                area = po.get("Name", "")
                district = po.get("District", "")
                state = po.get("State", "")
                return area, district, state
    except Exception as e:
        print(f"  PostalPincode error: {e}")
    return None, None, None


def get_pincode_info(pincode: str) -> dict:
    """
    Returns full info for a pincode: lat, lng, area, city, state.
    """
    print(f"Looking up pincode: {pincode}")

    # Try Nominatim first
    lat, lon, display = get_coords_from_nominatim(pincode)
    time.sleep(1)  # Nominatim rate limit: 1 req/sec

    # Get area name from India Post API
    area, district, state = get_postalpincode(pincode)

    result = {
        "pincode": pincode,
        "lat": lat,
        "lon": lon,
        "area": area or "",
        "city": district or "",
        "state": state or "",
        "display": display or "",
    }

    print(f"  lat={lat}, lon={lon}")
    print(f"  area={area}, city={district}, state={state}")
    return result


def get_postalpincode(pincode: str):
    try:
        resp = requests.get(
            f"https://api.postalpincode.in/pincode/{pincode}",
            timeout=10
        )
        data = resp.json()
        if data and data[0]["Status"] == "Success":
            post_offices = data[0]["PostOffice"]
            if post_offices:
                po = post_offices[0]
                return po.get("Name", ""), po.get("District", ""), po.get("State", "")
    except Exception:
        pass
    return None, None, None


if __name__ == "__main__":
    pincode = sys.argv[1] if len(sys.argv) > 1 else "682003"
    info = get_pincode_info(pincode)
    print(json.dumps(info, indent=2))
