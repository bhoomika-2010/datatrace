"""Wine cultivar classifier - commit 2: random forest."""
import json
import os
import pickle
from pathlib import Path

import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split

PARAMS = {"model": "RandomForest", "n_estimators": 300, "max_depth": 6, "test_size": 0.3, "random_state": 7}
PARAMS.update(json.loads(os.environ.get("DATATRACE_PARAMS") or "{}"))
DATA = "data/wine.csv"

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

df = pd.read_csv(DATA)
print(f"Loaded {len(df)} wines x {df.shape[1]} columns")
X, y = df.drop(columns=["sample_id", "cultivar"]), df["cultivar"]
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=PARAMS["test_size"], random_state=PARAMS["random_state"], stratify=y)

model = RandomForestClassifier(n_estimators=PARAMS["n_estimators"], max_depth=PARAMS["max_depth"], random_state=PARAMS["random_state"])
model.fit(X_train, y_train)
pred = model.predict(X_test)
metrics = {"accuracy": accuracy_score(y_test, pred), "f1_macro": f1_score(y_test, pred, average="macro")}
for name, value in metrics.items():
    print(f"{name:>10}: {value:.4f}")
top = sorted(zip(X.columns, model.feature_importances_), key=lambda item: -item[1])[:3]
print("Most important features:", ", ".join(f"{name} ({score:.2f})" for name, score in top))
save_results(model, metrics, PARAMS, "wine-classifier", "RandomForestClassifier",
             {"n_estimators": PARAMS["n_estimators"], "max_depth": PARAMS["max_depth"]}, DATA)
