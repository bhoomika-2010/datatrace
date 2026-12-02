"""DataTrace SDK demo: train a breast-cancer classifier on your own machine and track it in DataTrace.

    $env:DATATRACE_API_KEY = "dt_live_..."      # Settings / Integrate SDK -> create API key for the project
    python examples/showcase/sdk_cancer/sdk_demo.py --project 5               # run 1: full dataset
    python examples/showcase/sdk_cancer/sdk_demo.py --project 5 --variant v2  # run 2: reduced dataset, new hyperparameters

Dataset: Breast Cancer Wisconsin (Diagnostic), 569 cases, https://archive.ics.uci.edu/dataset/17/breast+cancer+wisconsin+diagnostic
"""
import argparse
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import SGDClassifier
from sklearn.metrics import accuracy_score, f1_score, log_loss, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
try:
    from datatrace import DataTrace
except ImportError:  # SDK not pip-installed: use the copy in this repository
    sys.path.insert(0, str(HERE.parents[2] / "sdk"))
    from datatrace import DataTrace

VARIANTS = {
    "v1": {"data": "tumors.csv", "alpha": 0.0005, "epochs": 30, "note": "full feature set"},
    "v2": {"data": "tumors_reduced.csv", "alpha": 0.003, "epochs": 20, "note": "reduced extract (no worst_* columns, 40 fewer cases)"},
}

parser = argparse.ArgumentParser()
parser.add_argument("--project", type=int, required=True, help="DataTrace project id (shown in the project page URL)")
parser.add_argument("--variant", choices=VARIANTS, default="v1")
parser.add_argument("--server", default=None, help="API URL (default: DATATRACE_URL or http://localhost:8000)")
args = parser.parse_args()
cfg = VARIANTS[args.variant]

dt = DataTrace(server_url=args.server)  # API key from DATATRACE_API_KEY
print(f"Connected to DataTrace as {dt.whoami()['name']}")

with dt.start_run(project_id=args.project, run_name=f"SGD classifier ({cfg['note']})", entrypoint="sdk_demo.py") as run:
    print(f"Started run #{run.id}")
    data_file = HERE / "data" / cfg["data"]
    dataset = run.log_dataset(str(data_file), name="tumors.csv")  # same dataset name -> v1/v2 of one dataset
    version = next(v for v in dataset["versions"] if v["id"] == dataset["registered_version_id"])
    print(f"Dataset tumors.csv -> version v{version['version_number']} ({'new' if dataset['new_version'] else 'unchanged'}), sha256 {version['content_hash'][:12]}...")

    df = pd.read_csv(data_file)
    X, y = df.drop(columns=["case_id", "malignant"]).values, df["malignant"].values
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25, random_state=11, stratify=y)
    scaler = StandardScaler().fit(X_train)
    X_train, X_test = scaler.transform(X_train), scaler.transform(X_test)

    params = {"model": "SGDClassifier", "loss": "log_loss", "alpha": cfg["alpha"], "epochs": cfg["epochs"], "features": X.shape[1], "variant": args.variant}
    run.log_params(params)

    model = SGDClassifier(loss="log_loss", alpha=cfg["alpha"], random_state=11)
    for epoch in range(1, cfg["epochs"] + 1):
        model.partial_fit(X_train, y_train, classes=np.array([0, 1]))
        if epoch % 5 == 0:  # learning curve, shown as a chart on the run page
            run.log_metrics({"val_loss": log_loss(y_test, model.predict_proba(X_test)), "val_accuracy": accuracy_score(y_test, model.predict(X_test))}, step=epoch)

    pred, proba = model.predict(X_test), model.predict_proba(X_test)[:, 1]
    metrics = {"accuracy": accuracy_score(y_test, pred), "precision": precision_score(y_test, pred), "recall": recall_score(y_test, pred),
               "f1": f1_score(y_test, pred), "roc_auc": roc_auc_score(y_test, proba)}
    run.log_metrics(metrics)
    for name, value in metrics.items():
        print(f"{name:>10}: {value:.4f}")

    model_path = HERE / "artifacts" / f"tumor_classifier_{args.variant}.pkl"
    model_path.parent.mkdir(exist_ok=True)
    model_path.write_bytes(pickle.dumps({"scaler": scaler, "model": model}))
    registered = run.log_model("tumor-classifier", path=model_path, metrics=metrics, model_type="SGDClassifier",
                               config={"alpha": cfg["alpha"], "epochs": cfg["epochs"]})
    print(f"Registered model tumor-classifier v{registered['versions'][-1]['version_number']}")

print(f"Run #{run.id} completed - open Experiments / Models / Datasets / Lineage in DataTrace.")
