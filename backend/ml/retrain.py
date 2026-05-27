"""
Retrains the model using collected user feedback.
Run this weekly once you have 50+ feedback entries.

Usage:
    python ml/retrain.py
"""

import os
import json
import pandas as pd
import joblib
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import r2_score
from datetime import datetime

FEATURE_COLS = [
    "rating", "delivery_time", "delivery_fee",
    "offers", "distance", "app_encoded", "time_encoded",
]
MODEL_DIR = os.path.join(os.path.dirname(__file__), "saved")
FEEDBACK_FILE = "feedback_log.jsonl"


def retrain():
    # Load original training data
    df = pd.read_csv("../data/engineered_features.csv")

    # Load feedback
    if not os.path.exists(FEEDBACK_FILE):
        print("No feedback file found. Collect feedback first via the /feedback endpoint.")
        return

    feedback = []
    with open(FEEDBACK_FILE) as f:
        for line in f:
            line = line.strip()
            if line:
                feedback.append(json.loads(line))

    if len(feedback) < 10:
        print(f"Only {len(feedback)} feedback entries. Need at least 10 to retrain.")
        return

    print(f"Retraining on {len(feedback)} feedback entries + {len(df)} original rows")

    # Adjust scores based on feedback
    # "helpful" = ranking was correct, boost that app's score
    # "not helpful" = ranking was wrong, reduce that app's score
    df_adjusted = df.copy()

    for entry in feedback:
        feedback_id = entry.get("feedback_id", "")
        helpful = entry.get("helpful", True)
        parts = feedback_id.split("_")
        if not parts:
            continue
        app_name = parts[0]
        multiplier = 1.05 if helpful else 0.95
        mask = df_adjusted["app"] == app_name
        df_adjusted.loc[mask, "score"] = (
            df_adjusted.loc[mask, "score"] * multiplier
        ).clip(0, 100)

    X = df_adjusted[FEATURE_COLS].fillna(0)
    y = df_adjusted["score"].fillna(50)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42
    )

    model = RandomForestRegressor(
        n_estimators=100, max_depth=10, random_state=42, n_jobs=-1
    )
    model.fit(X_train, y_train)

    train_r2 = r2_score(y_train, model.predict(X_train))
    test_r2 = r2_score(y_test, model.predict(X_test))
    print(f"Train R2: {train_r2:.3f} | Test R2: {test_r2:.3f}")

    os.makedirs(MODEL_DIR, exist_ok=True)
    joblib.dump(model, os.path.join(MODEL_DIR, "ranking_model.pkl"))

    log = {
        "timestamp": datetime.now().isoformat(),
        "feedback_count": len(feedback),
        "train_r2": round(train_r2, 3),
        "test_r2": round(test_r2, 3),
    }
    with open("retrain_log.jsonl", "a") as f:
        f.write(json.dumps(log) + "\n")

    print("Model updated and saved.")


if __name__ == "__main__":
    retrain()
