"""Build the two demo uploads for the DataTrace upload-and-execute workflow.

    python examples/churn_project/make_demo.py

Creates examples/churn_project/v1/, v2/ and churn_v1.zip, churn_v2.zip.
V1: logistic regression on 2,000 customers.
V2: random forest + engineered features, 500 more customers with a new
    `support_tickets` column, an added dependency and a deleted notes file.
"""
import csv
import math
import random
import shutil
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent

TRAIN_V1 = '''"""Customer churn - V1: logistic regression baseline."""
import json
import os
import pickle
from pathlib import Path

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

PARAMS = {"model": "LogisticRegression", "C": 1.0, "max_iter": 500, "test_size": 0.2, "random_state": 42}
PARAMS.update(json.loads(os.environ.get("DATATRACE_PARAMS") or "{}"))

DATA = Path("data/customers.csv")
df = pd.read_csv(DATA)
print(f"Loaded {len(df)} rows x {df.shape[1]} columns from {DATA}")

features = pd.get_dummies(df.drop(columns=["customer_id", "churn"]), columns=["plan_type"], dtype=float)
X, y = features.values, df["churn"].values
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=PARAMS["test_size"], random_state=PARAMS["random_state"], stratify=y)

model = make_pipeline(StandardScaler(), LogisticRegression(C=PARAMS["C"], max_iter=PARAMS["max_iter"]))
model.fit(X_train, y_train)
pred = model.predict(X_test)
proba = model.predict_proba(X_test)[:, 1]

metrics = {
    "accuracy": accuracy_score(y_test, pred),
    "precision": precision_score(y_test, pred),
    "recall": recall_score(y_test, pred),
    "f1": f1_score(y_test, pred),
    "roc_auc": roc_auc_score(y_test, proba),
}
for name, value in metrics.items():
    print(f"{name:>10}: {value:.4f}")

Path("artifacts").mkdir(exist_ok=True)
with open("artifacts/model.pkl", "wb") as handle:
    pickle.dump(model, handle)
Path("artifacts/results.json").write_text(json.dumps({
    "metrics": metrics,
    "params": PARAMS,
    "model": {"name": "churn-classifier", "type": "LogisticRegression", "path": "artifacts/model.pkl",
              "config": {"C": PARAMS["C"], "max_iter": PARAMS["max_iter"], "features": list(features.columns)}},
    "dataset": str(DATA),
}, indent=2))
print("Saved artifacts/model.pkl and artifacts/results.json")
'''

FEATURES_V2 = '''import pandas as pd


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.drop(columns=["customer_id", "churn"]).copy()
    out["charges_per_month_of_tenure"] = out["monthly_charges"] / (out["tenure"] + 1)
    out["tickets_per_year"] = out["support_tickets"] / (out["tenure"] / 12 + 1)
    return pd.get_dummies(out, columns=["plan_type"], dtype=float)
'''

TRAIN_V2 = '''"""Customer churn - V2: random forest with engineered features."""
import json
import os
from pathlib import Path

import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split

from features import build_features

PARAMS = {"model": "RandomForestClassifier", "n_estimators": 300, "max_depth": 8, "min_samples_leaf": 3, "test_size": 0.2, "random_state": 42}
PARAMS.update(json.loads(os.environ.get("DATATRACE_PARAMS") or "{}"))

DATA = Path("data/customers.csv")
df = pd.read_csv(DATA)
print(f"Loaded {len(df)} rows x {df.shape[1]} columns from {DATA}")

features = build_features(df)
X, y = features.values, df["churn"].values
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=PARAMS["test_size"], random_state=PARAMS["random_state"], stratify=y)

model = RandomForestClassifier(n_estimators=PARAMS["n_estimators"], max_depth=PARAMS["max_depth"],
                               min_samples_leaf=PARAMS["min_samples_leaf"], random_state=PARAMS["random_state"], n_jobs=2)
model.fit(X_train, y_train)
pred = model.predict(X_test)
proba = model.predict_proba(X_test)[:, 1]

metrics = {
    "accuracy": accuracy_score(y_test, pred),
    "precision": precision_score(y_test, pred),
    "recall": recall_score(y_test, pred),
    "f1": f1_score(y_test, pred),
    "roc_auc": roc_auc_score(y_test, proba),
}
for name, value in metrics.items():
    print(f"{name:>10}: {value:.4f}")

Path("artifacts").mkdir(exist_ok=True)
joblib.dump(model, "artifacts/model.joblib")
importances = sorted(zip(features.columns, model.feature_importances_), key=lambda x: -x[1])[:8]
Path("artifacts/feature_importance.json").write_text(json.dumps(dict(importances), indent=2))
Path("artifacts/results.json").write_text(json.dumps({
    "metrics": metrics,
    "params": PARAMS,
    "model": {"name": "churn-classifier", "type": "RandomForestClassifier", "path": "artifacts/model.joblib",
              "config": {k: PARAMS[k] for k in ("n_estimators", "max_depth", "min_samples_leaf")} | {"features": list(features.columns)}},
    "dataset": str(DATA),
}, indent=2))
print("Saved artifacts/model.joblib, feature_importance.json and results.json")
'''

YAML = '''# DataTrace execution config
python_version: "3.11"
entrypoint: train.py
requirements: requirements.txt
dataset: data/customers.csv
timeout: 600
'''


def make_rows(n: int, seed: int, with_tickets: bool, start_id: int = 1):
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        tenure = rng.randint(1, 72)
        plan = rng.choices(["basic", "pro", "premium"], [0.5, 0.3, 0.2])[0]
        monthly = round({"basic": 30, "pro": 60, "premium": 95}[plan] + rng.gauss(0, 8), 2)
        tickets = max(0, int(rng.gauss(2, 1.6)))
        logit = 1.2 - 0.06 * tenure + 0.02 * (monthly - 50) + 0.45 * tickets + (0.4 if plan == "basic" else -0.2)
        churn = int(rng.random() < 1 / (1 + math.exp(-logit)))
        row = {"customer_id": start_id + i, "tenure": tenure, "plan_type": plan, "monthly_charges": monthly}
        if with_tickets:
            row["support_tickets"] = tickets
        row["churn"] = churn
        rows.append(row)
    return rows


def write_csv(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def build(version: str):
    root = HERE / version
    if root.exists():
        shutil.rmtree(root)
    root.mkdir()
    (root / "datatrace.yaml").write_text(YAML)
    (root / "README.md").write_text("# Customer churn demo\n\nTrains a churn classifier and writes artifacts/results.json for DataTrace.\n")
    if version == "v1":
        (root / "requirements.txt").write_text("pandas==2.2.3\nscikit-learn==1.5.2\n")
        (root / "train.py").write_text(TRAIN_V1)
        (root / "notes.txt").write_text("Baseline experiment notes.\n")
        write_csv(root / "data/customers.csv", make_rows(2000, 7, with_tickets=True))
    else:
        (root / "requirements.txt").write_text("pandas==2.2.3\nscikit-learn==1.5.2\njoblib==1.4.2\n")
        (root / "train.py").write_text(TRAIN_V2)
        (root / "features.py").write_text(FEATURES_V2)
        write_csv(root / "data/customers.csv", make_rows(2000, 7, with_tickets=True) + make_rows(500, 11, with_tickets=True, start_id=2001))
    archive = HERE / f"churn_{version}.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(root.rglob("*")):
            if path.is_file():
                zf.write(path, Path("churn-project") / path.relative_to(root))
    print(f"Wrote {archive}")


if __name__ == "__main__":
    build("v1")
    build("v2")
