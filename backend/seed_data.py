"""
Generates synthetic data so you can test the full pipeline
(feature engineering, model training, API) without waiting for real scraping.

Run this first to verify everything works end-to-end, then replace
with real scraped data later.

Usage:
    python seed_data.py
"""

import random
import os
import pandas as pd

AREAS = {
    "682003": "Kochi",
    "680001": "Thrissur",
    "673123": "Kannur",
    "600001": "Chennai",
    "201301": "Noida",
    "411001": "Pune",
    "500001": "Hyderabad",
    "302001": "Jaipur",
    "380001": "Ahmedabad",
    "400001": "Mumbai",
    "700001": "Kolkata",
    "110001": "Delhi",
    "560001": "Bangalore",
    "560034": "Bangalore East",
    "530001": "Visakhapatnam",
}
APPS = ["Swiggy", "Zomato"]
TIMES = ["morning", "lunch", "evening", "night"]
APP_MAP = {"Swiggy": 1, "Zomato": 2}
TIME_MAP = {"morning": 0, "lunch": 1, "evening": 2, "night": 3}


def make_row(pincode, area, app):
    time_of_day = random.choice(TIMES)
    delivery_time = random.randint(8, 60)
    rating = round(random.uniform(3.0, 5.0), 1)
    delivery_fee = random.choice([0, 20, 30, 40, 50])
    offers = random.randint(0, 5)
    distance = round(random.uniform(0.5, 8.0), 1)

    time_score = (60 - min(delivery_time, 60)) / 60
    rating_score = rating / 5.0
    fee_score = (80 - min(delivery_fee, 80)) / 80
    offer_score = min(offers / 5.0, 1.0)
    dist_score = (10 - min(distance, 10)) / 10
    score = (
        0.35 * time_score +
        0.30 * rating_score +
        0.15 * fee_score +
        0.10 * offer_score +
        0.10 * dist_score
    ) * 100

    return {
        "app": app,
        "name": f"{app} Restaurant {random.randint(1, 200)}",
        "area": area,
        "pincode": pincode,
        "rating": rating,
        "delivery_time": delivery_time,
        "delivery_fee": delivery_fee,
        "offers": offers,
        "distance": distance,
        "app_encoded": APP_MAP[app],
        "time_encoded": TIME_MAP[time_of_day],
        "time_of_day": time_of_day,
        "score": round(score, 2),
    }


if __name__ == "__main__":
    rows = []
    for pincode, area in AREAS.items():
        for app in APPS:
            for _ in range(40):  # 40 rows per app per area = 1800 total
                rows.append(make_row(pincode, area, app))

    df = pd.DataFrame(rows)
    os.makedirs("../data", exist_ok=True)
    df.to_csv("../data/engineered_features.csv", index=False)
    print(f"Generated {len(df)} synthetic rows.")
    print(f"Saved to data/engineered_features.csv")
    print(f"\nRows per app:\n{df['app'].value_counts().to_string()}")
    print("\nNow run: python ml/train.py")
