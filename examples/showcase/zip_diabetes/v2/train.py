"""Diabetes progression - V2: cleaned data, engineered features, lighter regularisation."""
import json
import os
import pickle
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.linear_model import Ridge
from features import add_features

PARAMS = {"model": "Ridge", "alpha": 0.01, "test_size": 0.25, "random_state": 0}
PARAMS.update(json.loads(os.environ.get("DATATRACE_PARAMS") or "{}"))
DATA = "data/patients.csv"

def save_results(model, metrics, params, model_name, model_type, config, dataset):
    Path("artifacts").mkdir(exist_ok=True)
    with open("artifacts/model.pkl", "wb") as handle:
        pickle.dump(model, handle)
    Path("artifacts/results.json").write_text(json.dumps({
        "metrics": metrics, "params": params,
        "model": {"name": model_name, "type": model_type, "path": "artifacts/model.pkl", "config": config},
        "dataset": dataset,
    }, indent=2, default=float))
    print("Saved artifacts/model.pkl and artifacts/results.json")

df = add_features(pd.read_csv(DATA))
print(f"Loaded {len(df)} patients x {df.shape[1]} columns (after feature engineering)")
X, y = df.drop(columns=["patient_id", "progression"]), df["progression"]
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=PARAMS["test_size"], random_state=PARAMS["random_state"])
model = Ridge(alpha=PARAMS["alpha"]).fit(X_train, y_train)
pred = model.predict(X_test)
metrics = {"r2": r2_score(y_test, pred), "rmse": float(np.sqrt(mean_squared_error(y_test, pred))), "mae": mean_absolute_error(y_test, pred)}
for name, value in metrics.items():
    print(f"{name:>6}: {value:.4f}")
save_results(model, metrics, PARAMS, "diabetes-progression", "Ridge", {"alpha": PARAMS["alpha"], "features": list(X.columns)}, DATA)
