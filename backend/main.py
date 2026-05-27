"""
FastAPI backend for the delivery app ranker.

Endpoints:
    GET  /rank?area=Kochi&pincode=682003   - ranked apps for a location
    GET  /explain                          - feature importance from the model
    POST /feedback                         - submit helpful/not helpful vote
    GET  /feedback-stats                   - aggregated feedback counts
    POST /retrain                          - trigger model retraining
    GET  /health                           - health check

Run:
    cd backend
    python main.py
    # or: uvicorn main:app --reload
"""

import os
import sys
import json
import subprocess
import joblib
import pandas as pd
from datetime import datetime
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Delivery App Ranker", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Load model and data at startup
# ---------------------------------------------------------------------------

MODEL_PATH = os.path.join("ml", "saved", "ranking_model.pkl")
COLS_PATH = os.path.join("ml", "saved", "feature_cols.pkl")
DATA_PATH = os.path.join("..", "data", "engineered_features.csv")
FEEDBACK_FILE = "feedback_log.jsonl"

model = None
feature_cols = None
df_data = None

try:
    model = joblib.load(MODEL_PATH)
    feature_cols = joblib.load(COLS_PATH)
    df_data = pd.read_csv(DATA_PATH)
    print(f"Model loaded. Data: {len(df_data)} rows.")
except FileNotFoundError as e:
    print(f"Startup warning: {e}")
    print("Run seed_data.py then ml/train.py before starting the server.")

# In-memory feedback store (persisted to FEEDBACK_FILE)
feedback_store = []


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_feedback_from_disk():
    if not os.path.exists(FEEDBACK_FILE):
        return
    with open(FEEDBACK_FILE) as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    feedback_store.append(json.loads(line))
                except Exception:
                    pass


_load_feedback_from_disk()


def _explain_row(row: pd.Series) -> str:
    parts = []
    if row["rating"] >= 4.5:
        parts.append("excellent rating")
    elif row["rating"] >= 4.0:
        parts.append("good rating")
    if row["delivery_time"] <= 20:
        parts.append("very fast delivery")
    elif row["delivery_time"] <= 35:
        parts.append("reasonable delivery time")
    if row["delivery_fee"] == 0:
        parts.append("free delivery")
    elif row["delivery_fee"] <= 20:
        parts.append("low delivery fee")
    if row["offers"] >= 3:
        parts.append("multiple active offers")
    elif row["offers"] >= 1:
        parts.append("active offers")
    return ", ".join(parts) if parts else "solid overall score"


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/rank")
def rank(area: str = None, pincode: str = None, category: str = None):
    if df_data is None:
        raise HTTPException(status_code=503, detail="No data loaded. Run seed_data.py then ml/train.py first.")

    df = df_data.copy()

    # Try pincode first, then area, then fuzzy area match
    if pincode:
        df_pin = df[df["pincode"].astype(str) == str(pincode)]
        if not df_pin.empty:
            df = df_pin
        elif area:
            # Pincode not found — try area name
            df_area = df[df["area"].str.lower() == area.lower()]
            if not df_area.empty:
                df = df_area
            else:
                # Try partial match (e.g. "Kakkanad" matches "kochi")
                df_partial = df[df["area"].str.lower().str.contains(area.lower()[:4], na=False)]
                if not df_partial.empty:
                    df = df_partial
                else:
                    raise HTTPException(status_code=404, detail=f"No data for area='{area}' pincode='{pincode}'.")
        else:
            raise HTTPException(status_code=404, detail=f"No data for pincode='{pincode}'.")
    elif area:
        df_area = df[df["area"].str.lower() == area.lower()]
        if not df_area.empty:
            df = df_area
        else:
            df_partial = df[df["area"].str.lower().str.contains(area.lower()[:4], na=False)]
            if not df_partial.empty:
                df = df_partial
            else:
                raise HTTPException(status_code=404, detail=f"No data for area='{area}'.")
    else:
        raise HTTPException(status_code=400, detail="Provide area or pincode.")

    # Category filter
    if category:
        category = category.lower()
        if category in ["pizza", "burger", "biryani", "chinese", "desserts", "groceries"]:
            pass  # All categories use same ranking — no app-specific filtering without Blinkit

    # Score with model if available
    if model is not None and feature_cols is not None:
        X = df[feature_cols].fillna(0)
        df = df.copy()
        df["predicted_score"] = model.predict(X)
    else:
        df = df.copy()
        df["predicted_score"] = df["score"]

    grouped = (
        df.groupby("app")
        .agg(
            score=("predicted_score", "mean"),
            avg_delivery_time=("delivery_time", "mean"),
            avg_rating=("rating", "mean"),
            avg_fee=("delivery_fee", "mean"),
            avg_offers=("offers", "mean"),
        )
        .reset_index()
        .sort_values("score", ascending=False)
    )

    rankings = []
    for rank_pos, (_, row) in enumerate(grouped.iterrows(), start=1):
        rankings.append({
            "rank": rank_pos,
            "app": row["app"],
            "score": round(row["score"], 1),
            "avg_delivery_time_min": round(row["avg_delivery_time"], 1),
            "avg_rating": round(row["avg_rating"], 2),
            "avg_delivery_fee": round(row["avg_fee"], 1),
            "avg_active_offers": round(row["avg_offers"], 1),
            "feedback_id": f"{row['app']}_{pincode or area}_{rank_pos}",
        })

    return {
        "area": area or pincode,
        "pincode": pincode,
        "category": category,
        "model_used": model is not None,
        "rankings": rankings,
        "timestamp": datetime.now().isoformat(),
    }


@app.post("/refresh")
def refresh(area: str = None, pincode: str = None):
    """
    Scrapes live data for a new area/pincode not in the DB.
    Called automatically when the frontend gets a 404 from /rank.
    """
    global df_data

    if not area and not pincode:
        raise HTTPException(status_code=400, detail="Provide area or pincode.")

    backend_dir = os.path.dirname(os.path.abspath(__file__))

    try:
        # Step 1: Scrape Swiggy + Zomato for this area
        scrape_result = subprocess.run(
            [
                sys.executable, "scraper/network_scraper.py",
                "--apps", "swiggy", "zomato",
                "--pincode", pincode or "",
                "--area", area or "",
            ],
            capture_output=True, text=True,
            cwd=backend_dir,
            timeout=180,
        )
        print(f"Scrape stdout: {scrape_result.stdout[-500:]}")
        print(f"Scrape stderr: {scrape_result.stderr[-200:]}")

        # Step 2: Re-run feature engineering
        fe_result = subprocess.run(
            [sys.executable, "data/feature_engineering.py"],
            capture_output=True, text=True,
            cwd=backend_dir,
            timeout=60,
        )
        print(f"FE stdout: {fe_result.stdout[-200:]}")

        # Step 3: Reload data into memory
        try:
            df_data = pd.read_csv(DATA_PATH)
            print(f"Data reloaded: {len(df_data)} rows")
        except Exception as e:
            print(f"Data reload error: {e}")

        return {
            "status": "scraped",
            "rows": len(df_data) if df_data is not None else 0,
            "scrape_output": scrape_result.stdout[-300:],
        }
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="Scraping timed out after 3 minutes.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/explain")
def explain():
    """
    Returns feature importance from the trained model.
    """
    if model is None or feature_cols is None:
        return {
            "model_trained": False,
            "message": "Model not trained yet. Run ml/train.py first.",
            "formula_weights": {
                "delivery_time": "35%",
                "rating": "30%",
                "delivery_fee": "15%",
                "offers": "10%",
                "distance": "10%",
            },
        }

    importances = {
        col: round(float(imp), 4)
        for col, imp in zip(feature_cols, model.feature_importances_)
    }
    sorted_imp = dict(sorted(importances.items(), key=lambda x: x[1], reverse=True))

    return {
        "model_trained": True,
        "feature_importances": sorted_imp,
        "top_factor": max(importances, key=importances.get),
        "note": "Importances sum to 1.0. Higher = more influence on ranking.",
    }


@app.post("/feedback")
def feedback(feedback_id: str, helpful: bool, notes: str = ""):
    """
    Records whether a ranking was helpful.
    feedback_id format: AppName_pincode_rank (e.g. Swiggy_682003_1)
    """
    record = {
        "feedback_id": feedback_id,
        "helpful": helpful,
        "notes": notes,
        "timestamp": datetime.now().isoformat(),
    }
    feedback_store.append(record)

    with open(FEEDBACK_FILE, "a") as f:
        f.write(json.dumps(record) + "\n")

    return {
        "status": "recorded",
        "total_feedback": len(feedback_store),
    }


@app.get("/feedback-stats")
def feedback_stats():
    total = len(feedback_store)
    if total == 0:
        return {"total": 0, "helpful": 0, "not_helpful": 0, "helpful_rate": 0}

    helpful = sum(1 for f in feedback_store if f["helpful"])
    return {
        "total": total,
        "helpful": helpful,
        "not_helpful": total - helpful,
        "helpful_rate": round(helpful / total, 3),
    }


@app.post("/retrain")
def retrain():
    """
    Triggers model retraining on collected feedback.
    Runs synchronously — for production, move this to a background task.
    """
    if len(feedback_store) < 10:
        return {
            "status": "skipped",
            "reason": f"Only {len(feedback_store)} feedback entries. Need at least 10.",
        }

    try:
        import subprocess
        result = subprocess.run(
            ["python", "ml/retrain.py"],
            capture_output=True,
            text=True,
            cwd=os.path.dirname(__file__) or ".",
        )
        return {
            "status": "completed",
            "feedback_used": len(feedback_store),
            "output": result.stdout[-500:] if result.stdout else "",
            "errors": result.stderr[-200:] if result.stderr else "",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
def health():
    return {
        "status": "ok",
        "model_loaded": model is not None,
        "data_rows": len(df_data) if df_data is not None else 0,
        "feedback_count": len(feedback_store),
        "timestamp": datetime.now().isoformat(),
    }


@app.get("/")
def root():
    return {
        "name": "Delivery App Ranker API",
        "docs": "/docs",
        "endpoints": ["/rank", "/explain", "/feedback", "/feedback-stats", "/retrain", "/health"],
    }


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn
    print("Starting server at http://localhost:8000")
    print("Swagger UI at http://localhost:8000/docs")
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
