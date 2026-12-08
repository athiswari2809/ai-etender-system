"""
ml/bid_model.py
AI Bid Recommendation + Fraud Detection using Scikit-learn
"""

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.preprocessing import StandardScaler
import pickle
import os

MODEL_PATH  = os.path.join(os.path.dirname(__file__), "bid_model.pkl")
SCALER_PATH = os.path.join(os.path.dirname(__file__), "scaler.pkl")


def _generate_training_data():
    np.random.seed(42)
    n       = 200
    budgets = np.random.uniform(500000, 10000000, n)
    bidders = np.random.randint(3, 20, n)
    avg_past = budgets * np.random.uniform(0.70, 0.95, n)
    targets  = budgets * 0.80 - (bidders * 5000) + np.random.normal(0, 20000, n)
    targets  = np.clip(targets, budgets * 0.50, budgets * 0.95)
    X = np.column_stack([budgets, bidders, avg_past])
    return X, targets


def train_model():
    X, y   = _generate_training_data()
    scaler = StandardScaler()
    X_sc   = scaler.fit_transform(X)
    model  = LinearRegression()
    model.fit(X_sc, y)
    with open(MODEL_PATH, "wb") as f: pickle.dump(model, f)
    with open(SCALER_PATH, "wb") as f: pickle.dump(scaler, f)
    return model, scaler


def load_model():
    if not os.path.exists(MODEL_PATH):
        return train_model()
    with open(MODEL_PATH, "rb") as f:  model  = pickle.load(f)
    with open(SCALER_PATH, "rb") as f: scaler = pickle.load(f)
    return model, scaler


def recommend_bid(budget: float, num_bidders: int, avg_past_bid: float = None) -> dict:
    model, scaler = load_model()
    if avg_past_bid is None:
        avg_past_bid = budget * 0.82
    X         = np.array([[budget, num_bidders, avg_past_bid]])
    X_scaled  = scaler.transform(X)
    predicted = model.predict(X_scaled)[0]
    predicted = max(budget * 0.40, min(predicted, budget * 0.98))
    return {
        "recommended": round(predicted, 2),
        "range_low":   round(predicted * 0.93, 2),
        "range_high":  round(predicted * 1.07, 2),
        "confidence":  "High" if num_bidders >= 5 else "Medium",
    }


def detect_fraud(bids: list) -> list:
    alerts = []
    seen   = {}
    for bid in bids:
        key = (bid["vendor_id"], bid["tender_id"])
        if key in seen:
            alerts.append({
                "vendor_id": bid["vendor_id"],
                "tender_id": bid["tender_id"],
                "vendor_name": bid.get("vendor_name", "Unknown"),
                "reason": "Duplicate bid: vendor submitted multiple bids for the same tender.",
            })
        else:
            seen[key] = bid["bid_amount"]

    amounts = {}
    for bid in bids:
        tid = bid["tender_id"]
        if tid not in amounts:
            amounts[tid] = []
        amounts[tid].append((bid["vendor_id"], bid["bid_amount"], bid.get("vendor_name", "?")))

    for tid, entries in amounts.items():
        for i in range(len(entries)):
            for j in range(i + 1, len(entries)):
                v1, a1, n1 = entries[i]
                v2, a2, n2 = entries[j]
                if v1 != v2 and abs(a1 - a2) / max(a1, a2) < 0.005:
                    alerts.append({
                        "vendor_id": v1,
                        "tender_id": tid,
                        "vendor_name": n1,
                        "reason": f"Suspected collusion: {n1} and {n2} submitted nearly identical bids (Rs.{a1:,.0f} vs Rs.{a2:,.0f}).",
                    })
    return alerts


if __name__ == "__main__":
    train_model()
    print("Model trained successfully.")
    print(recommend_bid(5000000, 8))
