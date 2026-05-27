# Best Delivery App Near You

A web application that ranks food delivery apps (Swiggy and Zomato) for any Indian pincode based on real scraped data, scored by a lightweight ML model trained on delivery time, ratings, and offers.

---

## What It Does

A user enters their area name or pincode. The app returns a ranked list of delivery apps available in that area, showing which is fastest, highest rated, and has the most active offers. Rankings are explained transparently and improve over time as users submit feedback.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | Vanilla JavaScript, HTML, CSS |
| Backend | Python, FastAPI |
| Scraping | Playwright (Zomato), requests (Swiggy) |
| ML Model | scikit-learn RandomForestRegressor |
| Geocoding | Nominatim (OpenStreetMap) — free, no API key |
| Pincode lookup | India Post API — free, no API key |
| Database | CSV files (raw + engineered features) |
| Deployment | Vercel (frontend), Render (backend) |

---

## Architecture

```
User enters pincode/area
        │
        ▼
Frontend (Vanilla JS)
  - Calls GET /rank?area=kochi
  - If 404: calls POST /refresh (triggers on-demand scrape)
  - Renders ranked cards with stats
        │
        ▼
FastAPI Backend
  - /rank    → queries engineered_features.csv, runs ML model, returns rankings
  - /refresh → runs scraper subprocess → feature engineering → reloads data
  - /explain → returns feature importances from trained model
  - /feedback → stores helpful/not helpful votes
  - /retrain  → retrains model on feedback data
        │
        ▼
Scraper (network_scraper.py)
  - Swiggy: direct HTTP to /dapi/restaurants/list/v5 with pincode coordinates
  - Zomato: Playwright browser capturing webroutes/search/home
  - Nominatim: converts pincode → lat/lng for Swiggy
  - India Post API: converts pincode → city name for Zomato URL
        │
        ▼
ML Pipeline
  - raw_delivery_data.csv → feature_engineering.py → engineered_features.csv
  - engineered_features.csv → train.py → ml/saved/ranking_model.pkl
  - Feedback → retrain.py → updated model
```

---

## Data Flow

1. **Scraping**: For each pincode, Swiggy is called with precise lat/lng (from Nominatim). Zomato is scraped via a Playwright browser navigating to the city's order page.
2. **Feature Engineering**: Raw data is cleaned, encoded, and scored using a hand-crafted formula (delivery time 35%, rating 30%, fee 15%, offers 10%, distance 10%).
3. **Training**: A RandomForestRegressor learns to predict the score from features. Initially it replicates the formula; over time it learns from user feedback.
4. **Ranking**: At request time, the model predicts scores for all restaurants in the area, aggregates by app, and returns a ranked list.
5. **Feedback Loop**: Users vote helpful/not helpful. Votes adjust training scores and the model is retrained weekly.

---

## ML Model

**Model**: `sklearn.ensemble.RandomForestRegressor`

**Why RandomForest**:
- Trains in seconds on ~1000 rows
- Handles non-linear relationships (e.g. delivery time matters more at dinner than lunch)
- Provides feature importances for explainability
- Robust to missing values and outliers

**Features used**:
- `delivery_time` — average delivery time in minutes
- `rating` — average restaurant rating (0–5)
- `delivery_fee` — average delivery fee in rupees
- `offers` — number of active offers/discounts
- `distance` — average restaurant distance in km
- `app_encoded` — app identity (Swiggy=1, Zomato=2)
- `time_encoded` — time of day (morning/lunch/evening/night)

**Training labels**: Initially hand-crafted scores using a weighted formula. After user feedback accumulates, scores are adjusted based on votes and the model is retrained — this is a simplified version of Learn-to-Rank used by Google and Amazon.

**Current performance** (on synthetic + real data):
- Train R²: ~0.99
- Test R²: ~0.97
- Test MAE: ~1.5 points (on 0–100 scale)

Note: High R² is expected because the model is initially learning to replicate the formula. It becomes more meaningful after real feedback diverges from the formula.

---

## Project Structure

```
best-delivery/
├── frontend/
│   ├── index.html          # Single-page app
│   ├── style.css           # Styles
│   └── app.js              # All frontend logic
│
├── backend/
│   ├── main.py             # FastAPI server with all endpoints
│   ├── seed_data.py        # Generates synthetic data for testing
│   ├── requirements.txt
│   │
│   ├── scraper/
│   │   ├── network_scraper.py      # Swiggy + Zomato scrapers
│   │   ├── pincode_coords.py       # Nominatim + India Post lookup
│   │   ├── inspect_responses.py    # Debug tool: captures API responses
│   │   └── analyze_responses.py    # Debug tool: analyzes captured responses
│   │
│   ├── data/
│   │   └── feature_engineering.py  # Raw CSV → engineered features
│   │
│   └── ml/
│       ├── train.py        # Train RandomForest, save model
│       └── retrain.py      # Retrain on user feedback
│
└── data/                   # Generated (gitignored)
    ├── raw_delivery_data.csv
    └── engineered_features.csv
```

---

## Setup

```bash
cd backend
python -m venv venv
venv\Scripts\activate          # Windows
pip install -r requirements.txt
playwright install chromium

# Generate synthetic data and train model (for testing)
python seed_data.py
python ml/train.py

# Start the API
python main.py
# → http://localhost:8000/docs

# Serve the frontend
python -m http.server 8001 --directory ..\frontend
# → http://localhost:8001
```

---

## Running the Scraper

```bash
# Scrape all known cities
python scraper/network_scraper.py --apps swiggy zomato

# Scrape a specific pincode (on-demand)
python scraper/network_scraper.py --apps swiggy zomato --pincode 682030

# After scraping, run the pipeline
python data/feature_engineering.py
python ml/train.py
```

---

## API Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/rank` | GET | Ranked apps for area/pincode. Params: `area`, `pincode`, `category` |
| `/refresh` | POST | On-demand scrape for new area. Params: `area`, `pincode` |
| `/explain` | GET | Feature importances from the ML model |
| `/feedback` | POST | Submit helpful/not helpful vote |
| `/feedback-stats` | GET | Aggregated feedback counts |
| `/retrain` | POST | Retrain model on collected feedback |
| `/health` | GET | Server health check |

---

## Features

- Ranks Swiggy and Zomato for any Indian pincode
- Precise pincode-level coordinates via Nominatim (not just city center)
- On-demand scraping: new pincodes are scraped automatically when first searched
- Category filter: Pizza, Burger, Biryani, Chinese, Desserts
- "Use My Location" via browser geolocation + reverse geocoding
- Transparent ranking explanation with feature importance bars
- Helpful/Not helpful feedback buttons on each result
- Model retraining on user feedback (weekly)
- 28 cities pre-scraped across India

---

## Limitations

**Swiggy**:
- Unauthenticated API returns max 28 restaurants per pincode (first page only)
- Pagination requires browser session cookies — not implemented
- Delivery fee is often 0 in the listing API (calculated at checkout)

**Zomato**:
- City-level URL only — no pincode-specific pages
- All pincodes in the same city get the same restaurant list
- Some cities timeout on `networkidle` but still capture data

**Blinkit**:
- Not included — location selection requires manual browser interaction that could not be automated reliably
- The React app state (location popup) cannot be set programmatically without a valid browser session with prior manual interaction

**ML Model**:
- Currently trained on hand-crafted scores, not real user preferences
- Becomes meaningful only after 200+ feedback votes
- Zomato delivery times are often missing (shown as 30 min default)
- No real-time data — rankings reflect the last scrape, not live conditions

**General**:
- Scraping is fragile — Swiggy/Zomato can change their API structure at any time
- No authentication — anyone can submit feedback or trigger retraining
- On-demand scraping takes 2–3 minutes for new cities

---

## Features We Wanted to Add

- **Blinkit integration** — quick commerce ranking alongside food delivery. Blocked by location automation issues.
- **Real-time scraping** — refresh data every hour instead of on-demand. Requires a job scheduler (APScheduler or Celery).
- **User accounts** — personalized rankings based on individual order history.
- **Offer/coupon highlighting** — show specific discount codes, not just "offers available".
- **Restaurant-level drill-down** — click an app to see which specific restaurants are available.
- **Historical trends** — "Swiggy is usually faster on weekends in Bangalore" — requires time-series data.
- **More apps** — Zepto, Instamart, Dunzo. Each has the same scraping challenges.
- **Supabase migration** — replace CSV files with a proper database for concurrent access.
- **Proper Learn-to-Rank** — use LambdaMART or LightGBM Ranker instead of RandomForest regression.

---

## Why This Takes 1–2 Weeks

The core challenge is the **data problem**:

1. No public APIs — Swiggy discontinued their public API; Zomato's is B2B only; Blinkit has none.
2. Anti-bot measures — headless browsers get blocked; session cookies expire; DOM selectors change weekly.
3. Location specificity — delivery availability varies by pincode, not just city. Getting precise coordinates for every pincode requires external geocoding.
4. Data quality — delivery times, fees, and offers in listing APIs are often approximate or missing.
5. Real feedback — the ML model only becomes useful after real users interact with it across multiple cities and time slots.

An AI can write all the code in hours. The data collection, validation, and feedback loop require human time and real-world testing.
