# DataTrace

DataTrace versions ML projects and datasets, runs them in Docker, and links every result to the code, data and model behind it. It has a React dashboard, a FastAPI backend and a Python SDK.

## Prerequisites

- Python 3.10 or newer
- Node.js 22 or newer
- Git
- Docker Desktop, running (needed to execute projects, and for Redis)

The commands below are for Windows PowerShell. Start every block from the repository root.

## First-time setup

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
cd ..
npm install
docker run -d --name datatrace-redis -p 6379:6379 redis:7-alpine
```

Then open `backend/.env` and set `JWT_SECRET` to a long random value. The SQLite database is created the first time the API starts.

## Start the project

Start Docker Desktop, then use three terminals.

**Terminal 1: Redis and API**

```powershell
docker start datatrace-redis
cd backend
.venv\Scripts\python -m uvicorn app.main:app --reload --reload-dir app --port 8000
```

**Terminal 2: execution worker**

```powershell
cd backend
.venv\Scripts\python run_worker.py
```

**Terminal 3: dashboard**

```powershell
$env:VITE_API_URL="http://localhost:8000"
npm run dev
```

Open the URL printed by Vite (normally http://localhost:8080) and sign up. API documentation is at http://localhost:8000/docs.

Without Redis or a worker, runs fall back to a background thread in the API. Docker is always required to run a project.

Optional sample data (made-up numbers, for looking around the UI only):

```powershell
cd backend
$env:PYTHONPATH="."
.venv\Scripts\python seed.py
```

Sample login: `demo@datatrace.com` / `datatrace-demo`.

## Use it

1. **Get a sample project.** This builds `churn_v1.zip` and `churn_v2.zip` in `examples/churn_project`:

   ```powershell
   backend\.venv\Scripts\python examples/churn_project/make_demo.py
   ```

2. **Dashboard → Upload ZIP**, choose `churn_v1.zip` and run it. You can also use **Import from GitHub** with a public repository URL.
3. Open the execution to see logs, metrics, the environment and artifacts. The first run with new dependencies takes longer because it builds the Docker image.
4. On the project page, upload `churn_v2.zip` and run it.
5. **Compare** V1 and V2 to see code, dependency, data and metric changes.
6. Open **Datasets**, **Models** and **Lineage** to follow the result from data to model.

More demos (GitHub, ZIP and SDK) are in [examples/showcase/README.md](examples/showcase/README.md).

## Python SDK

Use the SDK to log runs from scripts you run yourself. Create an API key on the **Integrate** page, and use the project id from the URL `/projects/<id>`:

```powershell
python -m pip install -e sdk
$env:DATATRACE_API_KEY="<your key>"
$env:DATATRACE_PROJECT_ID="<project id>"
python examples/customer_churn/train.py
```

SDK reference (`DATATRACE_API_KEY` / `DATATRACE_URL` can replace the constructor arguments):

```python
from datatrace import DataTrace
dt = DataTrace(api_key="dt_live_...", server_url="http://localhost:8000")
with dt.start_run(project_id=1, run_name="baseline") as run:        # ends as Completed, or Failed on exception
    run.log_dataset("data/train.csv")        # uploads; server hashes (SHA-256), snapshots, versions only on change
    run.log_params({"C": 1.0}); run.log_metric("accuracy", 0.93); run.log_metrics({"loss": 0.4}, step=3)
    run.log_model("churn-clf", path="model.pkl", model_type="LogisticRegression")   # new model version, linked to run + dataset version
dt.restore_dataset(dataset_id, version_id, "data/train.csv")   # downloads the snapshot and verifies its hash
dt.download_model(model_id, version_id, "model.pkl")
```

## Project structure

| Path | Contents |
|---|---|
| `src/` | React dashboard (TanStack Start) |
| `backend/app/` | FastAPI API, versioning, and the Docker execution worker in `execution/` |
| `backend/tests/` | Integration and end-to-end scripts |
| `sdk/` | Python SDK |
| `examples/` | Sample projects |

Metadata is stored in SQLite (`backend/datatrace.db`), dataset snapshots in `backend/storage/datasets`, and project versions and artifacts in `.datatrace-storage`. None of these are committed.

## How versions and runs work

1. Create a project, open it, and upload a ZIP or public GitHub URL. Each distinct upload becomes an immutable **project version** (V1, V2, …) stored under `.datatrace-storage/project_versions` (override with `DATATRACE_STORAGE_DIR`). Re-uploading content identical to the latest version reuses it.
2. Every version records per-file SHA-256 hashes, `requirements.txt`, the parsed config and the added/modified/deleted files and dependency changes versus the previous version.
3. **Run** executes the exact snapshot in Docker (2 GB RAM, 2 CPUs, 512 pids, all capabilities dropped, network off unless `network: true`). The environment image is cached per (Python version, requirements hash). A version can be run any number of times.
4. Collected per execution: status, exit code, duration, live logs, metrics, params, Python version + `pip freeze`, artifacts (with hashes), datasets (auto-versioned with row/column/schema profile) and the model (registered in the model registry with lineage).
5. **Compare** shows source diffs, dependency/config changes, dataset changes, params, model config and metric deltas between any two versions. **Reproduce** on a run re-executes its version and compares the metrics.

### Project configuration (`datatrace.yaml`, optional)

```yaml
python_version: "3.11"        # default 3.11
entrypoint: train.py          # default: train.py / main.py / run.py
requirements: requirements.txt
dataset: data/customers.csv   # optional; CSVs in the project are detected automatically
network: false                # allow outbound network during the run
timeout: 900                  # seconds (max 3600)
params: {C: 1.0}              # recorded, and passed to the code as DATATRACE_PARAMS (JSON)
```

### Results contract (`artifacts/results.json`)

```json
{"metrics": {"accuracy": 0.93, "loss": [0.9, 0.5, 0.3]},
 "params": {"C": 1.0},
 "model": {"name": "churn-classifier", "type": "LogisticRegression", "path": "artifacts/model.pkl", "config": {}},
 "dataset": "data/customers.csv"}
```

A flat `{"accuracy": 0.93}` file also works. List-valued metrics are stored as step history.

### Tests

```powershell
cd backend; .venv\Scripts\python tests\e2e_workflow.py   # full API workflow check (needs API, worker, Docker)
```

`backend/tests/sdk_data_models.py` checks dataset versioning, snapshots, restore and comparison, the SDK, and the model registry. It creates users and files, so run it against an isolated API instance; the docstring has the commands.

## Troubleshooting

- **The dashboard cannot reach the API:** check that the API is on port 8000 and that the dashboard URL is listed in `CORS_ORIGINS` in `backend/.env`, then restart the API.
- **A run fails immediately:** check that Docker Desktop is running.
- **A run stays queued:** check that the worker terminal is still open.
- **"Container name already in use" for Redis:** run `docker start datatrace-redis`.
