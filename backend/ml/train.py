"""
Trains a RandomForestRegressor on engineered features.
Run this after feature_engineering.py has produced engineered_features.csv.

Usage:
    python ml/train.py
"""

import os
import pandas as pd
import joblib
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, r2_score

FEATURE_COLS = [
    "rating",
    "delivery_time",
    "delivery_fee",
    "offers",
    "distance",
    "app_encoded",
    "time_encoded",
]

MODEL_DIR = os.path.join(os.path.dirname(__file__), "saved")


def train():
    df = pd.read_csv("../data/engineered_features.csv")
    print(f"Training on {len(df)} rows")

    X = df[FEATURE_COLS].fillna(0)
    y = df["score"].fillna(50)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42
    )

    model = RandomForestRegressor(
        n_estimators=100,
        max_depth=10,
        min_samples_split=5,
        random_state=42,
        n_jobs=-1,
    )
    model.fit(X_train, y_train)

    train_r2 = r2_score(y_train, model.predict(X_train))
    test_r2 = r2_score(y_test, model.predict(X_test))
    test_mae = mean_absolute_error(y_test, model.predict(X_test))

    print(f"\nModel performance:")
    print(f"  Train R2 : {train_r2:.3f}")
    print(f"  Test  R2 : {test_r2:.3f}")
    print(f"  Test  MAE: {test_mae:.2f}")

    importance = pd.DataFrame({
        "feature": FEATURE_COLS,
        "importance": model.feature_importances_,
    }).sort_values("importance", ascending=False)

    print(f"\nFeature importance:")
    print(importance.to_string(index=False))

    os.makedirs(MODEL_DIR, exist_ok=True)
    joblib.dump(model, os.path.join(MODEL_DIR, "ranking_model.pkl"))
    joblib.dump(FEATURE_COLS, os.path.join(MODEL_DIR, "feature_cols.pkl"))
    print(f"\nModel saved to ml/saved/ranking_model.pkl")

    return model


if __name__ == "__main__":
    train()
