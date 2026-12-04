# DataTrace — full context for an AI assistant

> **How to use this file:** paste the whole file into a new AI chat, then ask your question.
> Everything here was checked against the real code and database in December 2026.
> If the AI can also read the project files, tell it the repository is at `C:\Datatrace-main`.

---

## 0. Instructions for the AI reading this

- I am a student in a final-year group project (Department of AI & DS, VIT Pune, 2026–27, Group 32). DataTrace is our project. I use it for viva (oral exam) preparation and further development.
- **Explain in simple language**, step by step, with everyday comparisons. I prefer story-like explanations.
- **Accuracy rules (important):**
  - Do not invent features, endpoints, tables, metrics or test results. If something is not in this file and you can't see the code, say "I'm not sure, check `<file>`".
  - Never claim DataTrace *guarantees* reproducibility, or that Docker isolation is *fully* secure.
  - Never claim DataTrace is better than DVC or MLflow. It is an integrated student prototype; they are mature tools.
  - Label future or unbuilt work clearly as "not implemented".
- **Project rules if you change code:**
  - The repo is connected to **Lovable**. Never rewrite pushed git history (no force push, no amending or rebasing pushed commits). Commits pushed to `main` sync to Lovable, so keep `main` working.
  - Don't run the backend against the real database `backend/datatrace.db` just to test (startup writes to it). Test with a copy: set `DATABASE_URL`, `DATA_STORAGE_PATH` and `DATATRACE_STORAGE_DIR` to a scratch folder, and `EXECUTION_MODE=thread`.
  - Files in the repo use LF line endings.

---

## 1. What DataTrace is (one paragraph)

**DataTrace — Data Versioning & Lineage Tracking System for ML Pipelines.** An ML result depends on four things: code, data, environment (Python and library versions) and settings. Usually only the code is versioned (Git), so nobody can say why accuracy changed. DataTrace:
- saves **frozen, fingerprinted versions** of ML project code (from a ZIP or a public GitHub repo) and of datasets;
- **runs** each code version inside a limited **Docker** container, through a **Redis queue** and a **worker**;
- **automatically records** the metrics, exact libraries, data versions and the model produced;
- **links everything in a lineage graph:** code version → run → model, and dataset version → run;
- has a **compare** screen (what changed between V1 and V2 and how the metrics moved), **Reproduce** (re-run and check the metrics match), and a **Python SDK** for logging from scripts you run yourself.

**Demo example:** the churn project. V1 gives accuracy **0.7425**. V2 changes the data, algorithm and libraries at once and gives **0.73**. DataTrace shows all three changes on one screen.

---

## 2. Technology stack

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript, TanStack Start / Router / Query, Vite 8 (dev port **8080**), Tailwind 4, recharts (charts on the execution page), custom SVG lineage graph, sonner toasts, lucide icons |
| Backend | Python, FastAPI (port **8000**, docs at `/docs`), Pydantic, SQLAlchemy 2 |
| Database | SQLite file `backend/datatrace.db`, **13 tables** |
| Queue | Redis 7 (Docker container `datatrace-redis`, port 6379) + RQ, queue name `datatrace-exec`; worker `backend/run_worker.py` (SimpleWorker + TimerDeathPenalty, needed on Windows) |
| Running code | Docker (Python SDK `docker`), base image `python:<version>-slim` |
| Auth | JWT HS256, valid 1440 min (24 h), stored in the browser as `localStorage["datatrace-token"]`; passwords hashed with bcrypt; API keys `dt_live_` + random, stored only as SHA-256, sent in the `X-API-Key` header |
| Other | git (GitHub import), PyYAML (`datatrace.yaml`), hashlib SHA-256, httpx (SDK and tests) |

The frontend was started from a Lovable template, so `vite.config.ts` and some unused mock files come from Lovable.

---

## 3. Folder map

| Path | What it does |
|---|---|
| `backend/app/main.py` | Creates the app, CORS, 8 routers; on startup runs `ensure_schema()` and `reap_stale_jobs()`; `/api/health` |
| `backend/app/models.py` | The 13 database tables (SQLAlchemy) |
| `backend/app/auth.py` | JWT, bcrypt, `get_current_user` (accepts `X-API-Key` **or** Bearer JWT) |
| `backend/app/config.py` | Settings from `backend/.env` (`DATABASE_URL`, `JWT_SECRET`, `DATA_STORAGE_PATH`, `CORS_ORIGINS`) |
| `backend/app/versioning.py` | Safe ZIP unpacking, GitHub clone, file manifest + fingerprint, `datatrace.yaml` parsing (`detect_config`), change detection, **input-data detection (`detect_inputs`)** |
| `backend/app/routers_versions.py` | Create version (ZIP / GitHub), compare, start a run (`start_execution`), executions, **input-data endpoints** |
| `backend/app/execution/queue.py` | `enqueue_execution`: Redis/RQ, or a background thread as fallback |
| `backend/app/execution/worker.py` | `process_execution_job`: the whole run pipeline |
| `backend/app/execution/docker_runner.py` | Image caching, container limits, timeout |
| `backend/app/services.py` | `fingerprint`, `create_dataset_version`, `write_snapshot`, `add_lineage`, `input_dataset` |
| `backend/app/routers_data.py` | Dataset endpoints: upload, compare (row-level), download, restore |
| `backend/app/routers_runs.py`, `routers_models.py`, `routers_lineage.py`, `routers_dashboard.py`, `routers_projects.py`, `routers_auth.py` | The other API areas |
| `backend/app/migrate.py` | `ensure_schema` (creates missing tables/columns), `reap_stale_jobs` |
| `backend/run_worker.py` | Starts the RQ worker |
| `backend/tests/sdk_data_models.py` | Integration test (42 checks) |
| `backend/tests/e2e_workflow.py` | End-to-end test with real Docker (24 checks; churn V1 → V2) |
| `sdk/datatrace/client.py` | The Python SDK |
| `src/services/api.ts`, `src/services/versions-api.ts` | Frontend API calls |
| `src/hooks/use-datatrace.ts` | TanStack Query hooks (loading, saving, polling) |
| `src/pages/*.tsx` | Screens: dashboard, projects, project-detail, version-detail, version-compare, execution-detail, reproduce, datasets, dataset-detail, dataset-compare, experiments, run-detail, lineage, models, model-detail, integrate, settings, auth, landing |
| `src/components/lineage-graph.tsx` | Draws the lineage map (SVG) |
| `src/components/project-versions.tsx` | Upload-version card + versions table |
| `src/components/version-inputs.tsx`, `src/hooks/use-run-error.ts` | **New:** "Input data" panel and Run-error handling |
| `examples/churn_project/` | `make_demo.py` builds `churn_v1.zip` / `churn_v2.zip` |
| `examples/showcase/` | `github_wine`, `github_wine_v2`, `zip_diabetes`, `sdk_cancer` demos |
| `.datatrace-storage/` | Runtime storage: `project_versions/`, `staging/`, `workspaces/`, `artifacts/` |
| `backend/storage/datasets/` | Dataset snapshot copies |
| `viva-prep/` | Study material (not committed), including `DataTrace_Project_Explained.pdf` (61 pages) |

---

## 4. API (46 endpoints + `/api/health`, 8 routers)

auth 3 · projects 7 (+2 older routes) · data 9 · runs 7 · models 6 · lineage 1 · versions 10 · dashboard 1. *(The new input-data feature adds 2 more under versions, so the live total is now 48.)*

**Key endpoints:**
- **Versions:**
  - `POST /api/projects/{p}/versions/upload` (multipart `file`, `message`, `run`)
  - `POST /api/projects/{p}/versions/github?run=` (JSON `url`, `branch`, `message`)
  - `GET /api/projects/{p}/versions/compare?base=&target=`
- **Runs:**
  - `POST /api/projects/{p}/versions/{v}/executions[?allow_missing=true]`
  - `GET /api/projects/{p}/executions/{id}`
- **Input data (new):**
  - `GET /api/projects/{p}/versions/{v}/inputs`
  - `POST /api/projects/{p}/versions/{v}/inputs` (multipart `path`, `file`)
- **Datasets:**
  - `POST /api/projects/{p}/datasets/upload`
  - `POST /api/datasets/{id}/compare`
  - `GET /api/datasets/{id}/versions/{v}/snapshot` (download, sends the `X-Content-SHA256` header)
  - `POST /api/datasets/{id}/restore`
- **Models:**
  - `POST /api/projects/{p}/models` and `/models/upload`
  - `GET /api/models/{id}/versions/{v}/artifact`
- **Lineage:** `GET /api/projects/{p}/lineage`
- **Dashboard:** `GET /api/dashboard`

**Ownership:** every endpoint checks the item belongs to the logged-in user. Other users get **404** (not 403), so they can't even learn that the item exists.

---

## 5. Database (13 tables)

`users`, `projects`, `api_keys`, `project_versions`, `execution_jobs`, `training_runs`, `run_parameters`, `run_metrics`, `datasets`, `dataset_versions`, `models`, `model_versions`, `lineage_edges`.

- **project_versions:**
  - `version_number` (V1, V2… per project), `source_type` (zip/github), `source_ref`, `commit_sha`;
  - `content_hash` (manifest fingerprint), `manifest_json` (each file's path, sha256 and size), `storage_path` (frozen copy);
  - `config_json`, `config_error`, `requirements_text`, `changes_json`.
- **execution_jobs:** one attempt to run a version. Fields: status (queued → running → completed/failed), logs, exit_code, image_tag, environment_json, results_json, artifacts_json, run_id. The "Execution #N" number is its ID, shared across all projects.
- **training_runs:** the experiment record ("Run #N", also a shared ID). Links: project_version_id, execution_job_id, dataset_version_id.
- **datasets / dataset_versions:**
  - a dataset is a name inside a project; runs name captured datasets by their **project path**, e.g. `data/wine.csv`;
  - a version stores a SHA-256 fingerprint (unique within a dataset), rows, columns, column types, size, parent version, storage_path and a change summary;
  - `datasets.current_version_id` marks the current version.
- **models / model_versions:** version number per model name, artifact path + fingerprint, metrics, type, config, run_id, dataset_version_id. **No staging/production labels.**
- **lineage_edges:** a general link table (source type+id → target type+id). The API shows these relationship names:
  - `executed_as` as **"code"** (version → run);
  - `used_by` as **"trained on"** (dataset version → run);
  - `produced` (run → model version);
  - plus "next version" links built from parent IDs.

**Real database counts (read-only check, 4 Dec 2026, before the latest test work):**

| Table | Rows |
|---|---|
| users | 7 |
| projects | 15 |
| project_versions | 18 (15 zip, 3 github) |
| execution_jobs | 40 (27 completed, 13 failed) |
| training_runs | 31 |
| datasets | 9 |
| dataset_versions | 19 |
| models | 9 |
| model_versions | 21 |
| lineage_edges | 66 |
| run_metrics | 93 |
| run_parameters | 73 |
| api_keys | 2 |

---

## 6. Workflow 1 — GitHub import (in order)

1. **Paste link.** Only `https://github.com/owner/repo` is accepted: https, github.com, no credentials, query or fragment. Private repos fail.
2. **Clone.** `git clone --depth 1 [--branch X]` into `.datatrace-storage/staging/<random>/`. Password prompts are disabled and there is a **180 s** limit. The commit SHA is read from `.git`.
3. **Required files:**
   - an entrypoint `.py`: from `datatrace.yaml`, or else the first of `train.py`, `main.py`, `run.py`, `src/train.py`, `src/main.py`;
   - recommended: `requirements.txt`;
   - the script should write `artifacts/results.json` for metrics.

   Ignored: `.git`, `__pycache__`, venvs, `node_modules`, IDE folders, `.pyc`. Maximum 20,000 files.
4. **`datatrace.yaml`** (optional; parsed with `yaml.safe_load`):
   - `python_version` (default "3.11"; unquoted 3.10 is fixed from 3.1);
   - `entrypoint` (must be a `.py` file inside the project);
   - `requirements`;
   - `network` (default false);
   - `timeout` (default 900, clamped 30–3600);
   - `params` (passed to the script as the env var `DATATRACE_PARAMS` JSON);
   - `dataset` / `datasets` (data files the code uses).

   An invalid config is saved as `config_error`: the version exists but can't run.
5. **`train.py` is never executed by the server.** It is only read with Python's `ast` (new feature) to find data files it reads.
6. **Fingerprint.**
   - Each file gets SHA-256 (read in 1 MB chunks).
   - `manifest_hash` = SHA-256 over sorted lines `path\0sha256\n`, so file dates and zip order don't matter.
   - If it equals the **latest** version's hash, it is a duplicate and nothing new is created.
   - Otherwise the next number is used and the files are copied to `.datatrace-storage/project_versions/<project>/v<N>/` (frozen).
   - It computes the changes against the previous version: files added/modified/deleted, libraries added/removed/changed, settings changed.
7. **Missing-data check (new):** if the code needs a data file that is neither in the version nor provided earlier, "Run after upload" is skipped and the UI asks you to upload it.
8. **Run:**
   - an `execution_jobs` row is created with status queued;
   - **only the job ID** is put on the Redis queue;
   - the API answers immediately.
   - If Redis or the worker is unavailable ("auto" mode), it runs in a background thread inside the API instead (lost if the API restarts). `EXECUTION_MODE=queue` makes Redis mandatory (503 without it).
   - RQ job timeout: 5400 s.
9. **Worker:**
   1. marks the job running;
   2. copies the version to `.datatrace-storage/workspaces/<job>/` and deletes any old `artifacts/results.json`;
   3. **(new)** copies provided input data into place;
   4. gets the image;
   5. runs the container.
10. **Docker caching:**
    - image tag = `datatrace-runner:` + first 16 hex characters of SHA-256(`"v2|" + python_version + "|" + requirements bytes`);
    - if the image exists, it is reused (cache hit);
    - otherwise it is built from `python:<ver>-slim` with `pip install -r requirements.txt`;
    - code is **not** in the image; it is attached at run time, so code changes don't rebuild.
11. **Container:**
    - the workspace is mounted at `/workspace`;
    - limits: 2 GB memory (memswap 2 GB), 2 CPUs, 512 processes, `cap_drop ALL`, `no-new-privileges`;
    - no network unless `network: true`;
    - env: `DATATRACE_PARAMS`, `DATATRACE_ARTIFACTS_DIR`;
    - before the script it writes `.datatrace/env.json` (Python version, platform) and `.datatrace/pip_freeze.txt`, then runs `python -u <entrypoint>`;
    - logs are pushed to the database about every 2 s;
    - on timeout the container is killed and the exit code is set to **124**;
    - the container is removed afterwards.
12. **Collect results:**
    1. environment + pip list;
    2. `results.json`: `{"metrics": {...}, "params": {...}, "model": {name, type, path, config}, "dataset": "..."}`. Lists of numbers become step history; text values are ignored; an older flat format `{"accuracy": 0.9}` is also accepted;
    3. `artifacts/` files are copied to `.datatrace-storage/artifacts/<job>/` with fingerprints;
    4. a **TrainingRun is created even on failure**, linked "code";
    5. params and metrics rows are saved;
    6. datasets are captured: declared/provided first, then discovered data files, up to 10, max 200 MB each. Same fingerprint reuses the version; a new one creates the next version with a summary like "+N rows; added columns: …". Each is linked "trained on";
    7. **model registered only if the run succeeded:** the declared path, or the first `.pkl/.joblib/.pt/.h5/.onnx…` in artifacts. It is linked "produced";
    8. the job is marked completed, or failed (with the last 15 output lines); the workspace is deleted. Log size is capped at 400,000 characters.
13. **Frontend:** the execution page polls every 2 s while active; the project and version pages poll every 3 s; then it shows logs, metrics, params, dataset, model, artifacts, environment and the pip list.
14. **V2 change detection:**
    - per-file fingerprints for code;
    - parsed `requirements.txt` for libraries;
    - `datatrace.yaml` values for settings;
    - data-file fingerprints, plus new dataset versions at run time;
    - a new model version on each successful run;
    - a new image tag if requirements changed.
15. **Compare page (V1 vs V2):**
    - file diffs (unified diff for text up to 256 KB / 400 lines);
    - library diff and config diff;
    - data files added/deleted/modified;
    - metrics from each version's latest **successful** run, with the difference;
    - params changed and run history.

    **Dataset compare:** metadata, column/type changes, and row-level differences keyed on the first column if it is unique in both (else compared as a multiset). CSV/TSV only, up to 100 MB.
16. **Previous versions:**
    - **code:** old frozen copies stay forever; you can view files and re-run or **Reproduce** an old version (Reproduce re-runs and compares metrics with tolerance 1e-9). No "download whole code version" button;
    - **data:** download any version (fingerprint verified; 409 if corrupt). "Restore" writes a version back to its registered server file path; this only works for datasets registered from a server path. Captured/uploaded datasets say "download instead". Re-uploading an old file makes that old version current again (same fingerprint);
    - **models:** download any version (fingerprint verified).
17. **Model registry:**
    - Model = a name per project; model versions are v1, v2…;
    - each version stores the artifact + hash, metrics, type, config, run and dataset version;
    - created automatically (successful runs) or with SDK `log_model` / `register_model`. The SDK path removes duplicates (same run + same artifact returns the existing version). The worker path always makes a new version for each successful run;
    - no stages or approvals.

## 7. Workflow 2 — ZIP upload

Same as GitHub from step 3 on. Differences:
- the file must be `.zip`; saved in chunks, max **200 MB**;
- **safe extraction:** blocks zip-slip (`../`), absolute or drive paths, symlinks, more than 20,000 entries, and more than **500 MB** of bytes actually written (zip-bomb protection; it counts real bytes, not header sizes);
- a single top-level folder is unwrapped;
- commit SHA only if the ZIP contains `.git`; otherwise the version is identified as `snapshot:<hash>`;
- staging is deleted afterwards.

## 8. Workflow 3 — Python SDK

- **Install:** `pip install -e sdk`. The Integrate page shows `pip install datatrace`, but the package is local.
- **API key:** create it in Settings or Integrate. It is shown once and stored as SHA-256. Pass it as `api_key` or `DATATRACE_API_KEY`; the server is set with `DATATRACE_URL` (default `http://localhost:8000`). The key **acts as the project's owner user**, and there is **no revoke endpoint**.

```python
from datatrace import DataTrace
dt = DataTrace()
with dt.start_run(project_id=5, run_name="baseline") as run:   # auto Completed / Failed on exception
    run.log_dataset("data/train.csv")      # upload → fingerprint → reuse or new version → link "trained on"
    run.log_params({"C": 1.0})
    run.log_metric("loss", 0.5, step=1)
    run.log_metrics({"accuracy": 0.93})
    run.log_model("churn-clf", path="model.pkl", model_type="LogisticRegression")  # artifact + hash, link "produced"
```

Also available:
- `register_dataset`, `list_datasets`, `dataset_versions`, `compare_datasets`;
- `restore_dataset(id, version, target)` downloads with fingerprint check;
- `register_model`, `list_models`, `get_model`, `download_model` (fingerprint check).

**Reliability:** retries connection errors and 502/503/504 up to 3 times. A request that may already have been applied is retried only if it is idempotent. Downloads go to a temp file, are verified, then renamed.

**The SDK does not run code:** no Docker, queue, code version, captured environment or Reproduce.

---

## 9. NEW feature: asking for missing input data (added Dec 2026, **not committed yet**)

**Problem:** a GitHub repo often has the code but not the dataset (e.g. `train.py` reads `data/wine.csv`, which isn't in the repo). The run failed, and the container has no internet to download it.

**Solution:** code comes from GitHub; data comes from the user **once**; DataTrace copies it into the job folder before each run.

1. **Detection** (`versioning.detect_inputs`):
   - paths in `datatrace.yaml` `datasets:`, plus paths the Python code *reads*, found with `ast`: `read_csv`, `read_table`, `read_parquet`, `read_feather`, `read_excel`, `read_json`, `loadtxt`, `genfromtxt`, `open()` without a write mode;
   - also `X = "path"` followed by `read_csv(X)`, and `Path("...")`;
   - only relative data files (`.csv .tsv .parquet .feather .xlsx .jsonl`) inside the project; not under `artifacts/`; no URLs or `..`.
2. **Status per file:**
   - `in_version` (in the code);
   - `provided` (a project dataset *named exactly that path* with a valid current snapshot);
   - `missing`.
3. **API:**
   - `GET …/versions/{v}/inputs` lists them;
   - `POST …/versions/{v}/inputs` (path + file) uploads through the normal dataset upload with name = path;
   - Run returns **409** `{message, missing_inputs}` if something is missing, unless `?allow_missing=true` ("Run anyway");
   - ZIP/GitHub upload with run=true **skips** the run and returns `missing_inputs`.
4. **Worker** (`provide_inputs`): before Docker, it copies each provided dataset's current snapshot to `workspace/<path>` and logs `Provided data/wine.csv from dataset v1 (sha256 …)`. After the run the same file is recognised by fingerprint, so there is no duplicate version and the run is linked to exactly that dataset version.
5. **UI:**
   - an **Input data** panel on the version page, with status badges, dataset info and Upload/Replace buttons;
   - Run is disabled while something is missing;
   - "Run anyway" link;
   - the upload card warns and redirects to the version page;
   - other Run buttons show an error toast with a **Provide data** action.
6. **Limits:**
   - detection is a static scan, so unusual patterns can be missed (declaring the file in `datatrace.yaml` always works);
   - a run uses the dataset's **current** version, which is not pinned per code version (the run still records which one it used);
   - provided files are not shown in the compare page's "data files" section (only files inside the code version are).
7. **Tests done on an isolated copy:**
   - a new feature test: **28/28 passed** (refusal, upload, run, exact lineage, V2 reuse, replace → dataset v2, Run anyway, bundled data unchanged, real GitHub import of an iris repo, path safety, other user gets 404);
   - existing `sdk_data_models.py`: all passed;
   - `e2e_workflow.py`: 24/24 passed (V1 0.7425, V2 0.73);
   - browser check of all 19 pages, plus Reproduce with provided data: metrics matched exactly;
   - `tsc` clean.
   - It also fixed an older React duplicate-key warning in `src/components/page-kit.tsx` (the Workflow component).
8. **Files changed:**
   - backend: `versioning.py`, `services.py`, `routers_versions.py`, `execution/worker.py`;
   - frontend: `services/api.ts`, `services/versions-api.ts`, `hooks/use-datatrace.ts`, `pages/version-detail.tsx`, `pages/execution-detail.tsx`, `pages/reproduce.tsx`, `components/project-versions.tsx`, `components/page-kit.tsx`;
   - new: `components/version-inputs.tsx`, `hooks/use-run-error.ts`.
   - The API and worker must be restarted to use it.

---

## 10. Evidence (real recorded results)

- `backend/tests/sdk_data_models.py`: **42/42** checks passed (3 Dec 2026).
- `backend/tests/e2e_workflow.py`: about 24 checks; passes.
- **Executions #20–#40 in the database:** 19 completed and 2 deliberate failures. #26 failed with exit code 1. #38 failed with exit code 3 but still recorded accuracy 0.9.
- **Churn V1** gave accuracy **0.7425 in 8 of 8 runs** (#20, 21, 23, 27, 28, 30, 31, 33). **V2 gave 0.73 in 4 of 4** (#22, 29, 32, 34). The image is reused per requirements: V1 `…a7d696234f877c85`, V2 `…41f86acbe4bf0fe5`.
- **GitHub run #40** (repo `datatrace-test-project`, commit fa951e6, uses sklearn's built-in iris data): accuracy **0.9667** in 11.41 s.
- **Not tested:** unit tests, website tests, CI, load/performance, security penetration testing, user study.
- The numbers in `backend/seed.py` and `src/data/mock-data.ts` are **made-up demo data**, never evidence.

---

## 11. Honest limitations

1. **One computer:** SQLite, local disk, one worker; not load-tested.
2. **Dataset links are inferred:** declared, provided and discovered files, captured after the run; not what the script actually opened.
3. **Docker reduces risk but is not complete isolation:** shared kernel, writable workspace; `network: true` re-enables the internet.
4. **Reproducibility is not guaranteed:** unpinned libraries, a changing `python:X-slim` base image, missing random seeds.
5. **Security gaps:**
   - default JWT secret if `.env` isn't set;
   - token in localStorage;
   - API keys act as the owner and can't be revoked;
   - the server-path dataset route can read and write server files;
   - no login-attempt limit.
6. **Storage only grows:** full copy per version, no cleanup, Docker images pile up.
7. **Missing features:**
   - no Cancel button, no per-user job limit;
   - public GitHub only and latest commit only;
   - no GPU, no pipelines, no sharing;
   - Alembic is set up but has no migrations;
   - two simultaneous uploads can clash on a version number (the uniqueness rule makes one fail).
8. **Slow recovery from a crashed worker:** a job stays "running" until the API restarts *and* 5400 + 600 s have passed (older-style jobs: 1 h).
9. **No data-drift or model-drift monitoring.**

**Comparison facts (general knowledge):**
- **DVC:** Git-based data versioning and pipelines; mature and scales further.
- **MLflow:** tracking, projects, model format, registry with stages.
- **DataTrace's contribution is integration and automation** (an engineering contribution), not a new algorithm. Lineage is captured as a side effect of running, plus a one-screen "why did it change" comparison.

---

## 12. Running it locally (Windows PowerShell, from the repo root)

**First-time setup:**
```powershell
cd backend; python -m venv .venv; .venv\Scripts\python -m pip install -r requirements.txt; Copy-Item .env.example .env; cd ..
npm install
docker run -d --name datatrace-redis -p 6379:6379 redis:7-alpine
```

**Each time** (Docker Desktop must be running):
- Terminal 1: `docker start datatrace-redis`, then `cd backend; .venv\Scripts\python -m uvicorn app.main:app --reload --reload-dir app --port 8000`
- Terminal 2: `cd backend; .venv\Scripts\python run_worker.py`
- Terminal 3: `$env:VITE_API_URL="http://localhost:8000"; npm run dev` → http://localhost:8080

**Tests** (they need the API, worker and Docker running):
```powershell
backend\.venv\Scripts\python backend\tests\sdk_data_models.py
backend\.venv\Scripts\python backend\tests\e2e_workflow.py
```
Use `$env:DATATRACE_API` to point the tests at another port.

**Known pitfalls:**
- `uvicorn --reload` without `--reload-dir app` restarted mid-request when uploads wrote `.py` files, and could hang on Windows. Runtime storage was moved to `.datatrace-storage/` for this reason.
- Some pages log "localStorage is not defined" during server-side rendering (`use-datatrace.ts` `currentProjectId`). The pages still load.
- The Black Book (separate report document) wrongly says the Reproduce page is "UI only"; it actually works. Not fixed yet.

---

## 13. Good questions to ask the next AI

- "Run a mock viva with me on Chapter X, one question at a time, and correct my answers."
- "Explain how `process_execution_job` works line by line."
- "How would I add a Cancel button for running jobs?" (future work)
- "How would I pin the dataset version per code version for the input-data feature?" (future work)
- "Write unit tests for `detect_inputs` and `manifest_hash`."
