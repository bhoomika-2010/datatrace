# DataTrace showcase: three demos

Each demo uses a different, real public dataset (shipped with scikit-learn and exported to CSV). Each also has a v1 → v2 change, so you can show versioning, comparison, lineage and the model registry.

| Demo | Entry path | Dataset | v1 → v2 |
|---|---|---|---|
| `github_wine/` | GitHub import | UCI Wine, 178 samples, 3 cultivars (https://archive.ics.uci.edu/dataset/109/wine) | Decision tree (acc ≈ 0.89) → random forest (acc ≈ 0.98); code-only change |
| `zip_diabetes/` | ZIP upload | Diabetes progression, 442 patients (https://www4.stat.ncsu.edu/~boos/var.select/diabetes.html) | Ridge (R² 0.357) → cleaned data + engineered features (R² 0.382); data, code and dependency changes |
| `sdk_cancer/` | Python SDK (training runs on your laptop) | Breast Cancer Wisconsin, 569 cases (https://archive.ics.uci.edu/dataset/17/breast+cancer+wisconsin+diagnostic) | Full dataset → reduced dataset; dataset v1/v2, model v1/v2, learning curves |

The files are already generated. To rebuild them, run `python examples/showcase/make_showcase.py` (needs pandas and scikit-learn).

Before presenting, start the backend, the worker, Docker Desktop and the frontend, then sign in.

## 1. GitHub demo (`github_wine/`)

One-time setup: create an empty **public** GitHub repo (for example `datatrace-wine-demo`) and push the folder as commit 1:

Copy the folder outside this project first, so you don't create a git repo inside the DataTrace repo:

```powershell
Copy-Item -Recurse examples/showcase/github_wine $HOME\datatrace-wine-demo
Copy-Item examples/showcase/github_wine_v2 $HOME\datatrace-wine-demo-v2 -Recurse
cd $HOME\datatrace-wine-demo
git init; git add .; git commit -m "Decision tree baseline"
git branch -M main
git remote add origin https://github.com/<your-user>/datatrace-wine-demo.git
git push -u origin main
```

Live demo:
1. **Dashboard → Import from GitHub.** Name the project "Wine classifier", paste the repo URL, keep "Run the first experiment" ticked.
2. Watch the live logs. The result is accuracy ≈ 0.89, with the dataset `data/wine.csv` v1 and model `wine-classifier` v1 registered and the commit SHA recorded.
3. Push commit 2:

   ```powershell
   Copy-Item ..\datatrace-wine-demo-v2\train.py train.py
   git commit -am "Random forest"; git push
   ```

4. On the project page, import from GitHub again with the same URL. You get Version 2 with `train.py` modified; the dataset is unchanged, so no new dataset version is created. Run it: accuracy ≈ 0.98. It starts almost immediately because the requirements didn't change, so the cached Docker image is reused.
5. **Compare V1 ↔ V2** shows the code diff, the param changes (DecisionTree → RandomForest) and the metric deltas.

## 2. ZIP demo (`zip_diabetes/`)

1. **Dashboard → Upload ZIP.** Name the project "Diabetes progression" and upload `diabetes_v1.zip`. The result is R² 0.357 and RMSE 56.5.
2. On the project page, upload `diabetes_v2.zip`. DataTrace detects:
   - added `features.py`
   - deleted `notes.txt`
   - modified `train.py`, `requirements.txt` and `data/patients.csv`
   - new dependency `joblib`

   The new requirements build a new image once; later runs reuse it.
3. Run V2: R² 0.382, RMSE 54.6.
4. **Compare V1 ↔ V2**, then open **Datasets → data/patients.csv → Compare versions**: 2 outlier patients removed, plus the added `bmi_x_bp` column.
5. **Lineage** shows Version → Dataset version → Run → Model for both versions.
6. Upload `diabetes_v1.zip` again: it's detected as a duplicate and no new version is created.

## 3. SDK demo (`sdk_cancer/`)

1. Create an empty project "Tumor classifier (SDK)" (Create project → Empty project). Note its id from the URL `/projects/<id>`.
2. Open **Integrate SDK** (or Settings) and create an API key for that project.
3. On your machine (Python with pandas and scikit-learn):

   ```powershell
   pip install -e sdk
   $env:DATATRACE_API_KEY = "dt_live_..."
   python examples/showcase/sdk_cancer/sdk_demo.py --project <id>
   python examples/showcase/sdk_cancer/sdk_demo.py --project <id> --variant v2
   ```

4. Show:
   - **Experiments:** two runs with params, final metrics and a `val_loss` / `val_accuracy` learning curve.
   - **Datasets → tumors.csv:** v1 and v2 with different SHA-256 hashes. Compare them (40 rows and 10 `worst_*` columns removed); download or restore a snapshot.
   - **Models → tumor-classifier:** v1 and v2, each linked to its run and dataset version, with a downloadable artifact.
   - Running v1 again reuses dataset v1 instead of creating a duplicate.
