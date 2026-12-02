"""Wine cultivar classifier - commit 1: shallow decision tree baseline."""
import json
import os
import pickle
from pathlib import Path

import pandas as pd
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier

PARAMS = {"model": "DecisionTree", "max_depth": 2, "test_size": 0.3, "random_state": 7}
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

model = DecisionTreeClassifier(max_depth=PARAMS["max_depth"], random_state=PARAMS["random_state"])
model.fit(X_train, y_train)
pred = model.predict(X_test)
metrics = {"accuracy": accuracy_score(y_test, pred), "f1_macro": f1_score(y_test, pred, average="macro")}
for name, value in metrics.items():
    print(f"{name:>10}: {value:.4f}")
save_results(model, metrics, PARAMS, "wine-classifier", "DecisionTreeClassifier", {"max_depth": PARAMS["max_depth"]}, DATA)
