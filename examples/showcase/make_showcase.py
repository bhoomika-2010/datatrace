"""Builds the three DataTrace showcase demos from real datasets bundled with scikit-learn.

    python examples/showcase/make_showcase.py

Creates:
  github_wine/       Wine classification   -> push to a GitHub repo (v1 commit, then copy github_wine_v2/ over it as commit 2)
  zip_diabetes/      Diabetes regression   -> diabetes_v1.zip, diabetes_v2.zip (upload in the UI)
  sdk_cancer/        Breast-cancer model   -> sdk_demo.py runs locally and logs to DataTrace through the SDK
"""
import shutil
import textwrap
import zipfile
from pathlib import Path

import numpy as np
from sklearn.datasets import load_breast_cancer, load_diabetes, load_wine

ROOT = Path(__file__).resolve().parent
REQS = "pandas==2.2.3\nscikit-learn==1.5.2\n"  # same pins as the churn demo -> reuses its cached image


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text).lstrip(), encoding="utf-8", newline="\n")


def frame(loader, target_name):
    data = loader(as_frame=True)
    df = data.frame.rename(columns={"target": target_name})
    df.columns = [c.replace(" ", "_").replace("/", "_").replace("(", "").replace(")", "") for c in df.columns]
    return df


def zip_dir(folder: Path, target: Path) -> None:
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in sorted(folder.rglob("*")):
            if file.is_file():
                archive.write(file, file.relative_to(folder).as_posix())


RESULTS_WRITER = '''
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
'''


# ----------------------------------------------------------------------------- 1. GitHub: wine classification
def github_demo():
    base, v2 = ROOT / "github_wine", ROOT / "github_wine_v2"
    for folder in (base, v2):
        shutil.rmtree(folder, ignore_errors=True)
    wine = frame(load_wine, "cultivar")
    wine.insert(0, "sample_id", range(1, len(wine) + 1))
    (base / "data").mkdir(parents=True)
    wine.to_csv(base / "data" / "wine.csv", index=False)
    write(base / "requirements.txt", REQS)
    write(base / "datatrace.yaml", """
        # DataTrace execution config
        python_version: "3.11"
        entrypoint: train.py
        requirements: requirements.txt
        dataset: data/wine.csv
        timeout: 600
    """)
    write(base / "README.md", """
        # Wine cultivar classifier (DataTrace GitHub demo)

        Predicts which of 3 cultivars a wine comes from using 13 chemical measurements.
        Dataset: UCI Wine (178 samples), https://archive.ics.uci.edu/dataset/109/wine

        Commit 1: shallow decision tree baseline. Commit 2: random forest (300 trees).
    """)
    train = '''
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
        __RESULTS__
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
    '''
    write(base / "train.py", textwrap.dedent(train).replace("__RESULTS__", RESULTS_WRITER))
    train_v2 = '''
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
        __RESULTS__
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
    '''
    write(v2 / "train.py", textwrap.dedent(train_v2).replace("__RESULTS__", RESULTS_WRITER))


# ----------------------------------------------------------------------------- 2. ZIP: diabetes regression
def zip_demo():
    folder = ROOT / "zip_diabetes"
    shutil.rmtree(folder, ignore_errors=True)
    df = frame(load_diabetes, "progression")
    df.insert(0, "patient_id", range(1001, 1001 + len(df)))
    v1, v2 = folder / "v1", folder / "v2"
    for version in (v1, v2):
        (version / "data").mkdir(parents=True)
        write(version / "datatrace.yaml", """
            # DataTrace execution config
            python_version: "3.11"
            entrypoint: train.py
            requirements: requirements.txt
            dataset: data/patients.csv
            timeout: 600
        """)
    df.to_csv(v1 / "data" / "patients.csv", index=False)
    # v2 data: drop extreme-outlier patients and add a BMI x blood-pressure interaction column
    cleaned = df[(np.abs((df["bmi"] - df["bmi"].mean()) / df["bmi"].std()) < 3)].copy()
    cleaned["bmi_x_bp"] = (cleaned["bmi"] * cleaned["bp"]).round(6)
    cleaned.to_csv(v2 / "data" / "patients.csv", index=False)
    write(v1 / "requirements.txt", REQS)
    write(v2 / "requirements.txt", REQS + "joblib==1.4.2\n")
    write(v1 / "README.md", """
        # Diabetes progression regression (DataTrace ZIP demo, V1)
        Predicts disease progression one year after baseline from 10 clinical measurements.
        Dataset: Efron et al. (2004) diabetes data, 442 patients, https://www4.stat.ncsu.edu/~boos/var.select/diabetes.html
        V1: ridge regression baseline.
    """)
    write(v1 / "notes.txt", "Baseline experiment notes: try tree models next.\n")
    write(v2 / "README.md", """
        # Diabetes progression regression (DataTrace ZIP demo, V2)
        V2: outlier patients removed, new bmi_x_bp / age_x_bmi / s5_squared features, lighter ridge regularisation (alpha 0.01), joblib added.
    """)
    common = '''
        import json
        import os
        import pickle
        from pathlib import Path

        import numpy as np
        import pandas as pd
        from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
        from sklearn.model_selection import train_test_split
    '''
    v1_train = '''
        """Diabetes progression - V1: ridge regression baseline."""
        __COMMON__
        from sklearn.linear_model import Ridge

        PARAMS = {"model": "Ridge", "alpha": 1.0, "test_size": 0.25, "random_state": 0}
        PARAMS.update(json.loads(os.environ.get("DATATRACE_PARAMS") or "{}"))
        DATA = "data/patients.csv"
        __RESULTS__
        df = pd.read_csv(DATA)
        print(f"Loaded {len(df)} patients x {df.shape[1]} columns")
        X, y = df.drop(columns=["patient_id", "progression"]), df["progression"]
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=PARAMS["test_size"], random_state=PARAMS["random_state"])
        model = Ridge(alpha=PARAMS["alpha"]).fit(X_train, y_train)
        pred = model.predict(X_test)
        metrics = {"r2": r2_score(y_test, pred), "rmse": float(np.sqrt(mean_squared_error(y_test, pred))), "mae": mean_absolute_error(y_test, pred)}
        for name, value in metrics.items():
            print(f"{name:>6}: {value:.4f}")
        save_results(model, metrics, PARAMS, "diabetes-progression", "Ridge", {"alpha": PARAMS["alpha"]}, DATA)
    '''
    v2_train = '''
        """Diabetes progression - V2: cleaned data, engineered features, lighter regularisation."""
        __COMMON__
        from sklearn.linear_model import Ridge
        from features import add_features

        PARAMS = {"model": "Ridge", "alpha": 0.01, "test_size": 0.25, "random_state": 0}
        PARAMS.update(json.loads(os.environ.get("DATATRACE_PARAMS") or "{}"))
        DATA = "data/patients.csv"
        __RESULTS__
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
    '''
    for target, code in ((v1, v1_train), (v2, v2_train)):
        write(target / "train.py", textwrap.dedent(code).replace("__COMMON__", textwrap.dedent(common).strip()).replace("__RESULTS__", RESULTS_WRITER))
    write(v2 / "features.py", '''
        """Feature engineering added in V2."""
        import pandas as pd


        def add_features(df: pd.DataFrame) -> pd.DataFrame:
            df = df.copy()
            df["age_x_bmi"] = df["age"] * df["bmi"]
            df["s5_squared"] = df["s5"] ** 2
            return df
    ''')
    zip_dir(v1, folder / "diabetes_v1.zip")
    zip_dir(v2, folder / "diabetes_v2.zip")


# ----------------------------------------------------------------------------- 3. SDK: breast cancer, trained locally
def sdk_demo():
    folder = ROOT / "sdk_cancer"
    shutil.rmtree(folder / "data", ignore_errors=True)
    df = frame(load_breast_cancer, "malignant")
    df["malignant"] = 1 - df["malignant"]  # sklearn encodes benign=1; make malignant the positive class
    df.insert(0, "case_id", range(1, len(df) + 1))
    (folder / "data").mkdir(parents=True, exist_ok=True)
    df.to_csv(folder / "data" / "tumors.csv", index=False)
    # "v2" of the data: drop 'worst_*' columns (simulates a narrower data extract) and the last 40 cases
    narrow = df.drop(columns=[c for c in df.columns if c.startswith("worst_")]).iloc[:-40]
    narrow.to_csv(folder / "data" / "tumors_reduced.csv", index=False)


if __name__ == "__main__":
    github_demo()
    zip_demo()
    sdk_demo()
    print("Showcase demos written to", ROOT)
