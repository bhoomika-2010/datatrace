"""Integration test: datasets (versioning, snapshots, restore, compare), SDK and model registry.

Runs against a live API. To avoid touching real data, start an isolated instance first:
    cd backend
    $env:DATABASE_URL="sqlite:///$env:TEMP/dt-test.db"; $env:DATA_STORAGE_PATH="$env:TEMP/dt-test/datasets"; $env:DATATRACE_STORAGE_DIR="$env:TEMP/dt-test/storage"
    .venv\\Scripts\\python -m uvicorn app.main:app --port 8011
    $env:DATATRACE_API="http://localhost:8011"; .venv\\Scripts\\python tests\\sdk_data_models.py
"""
import csv
import hashlib
import os
import secrets
import sys
import tempfile
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sdk"))
from datatrace import DataTrace, DataTraceError  # noqa: E402

API = os.getenv("DATATRACE_API", "http://localhost:8011")
failures = 0


def check(condition, message):
    global failures
    print(("PASS " if condition else "FAIL ") + message)
    if not condition:
        failures += 1


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_csv(path, header, rows):
    with open(path, "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def account(client):
    email = f"sdk-{secrets.token_hex(4)}@example.com"
    token = client.post("/api/auth/signup", json={"name": "SDK test", "email": email, "password": "sdk-password-123"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def main():
    web = httpx.Client(base_url=API, timeout=60)
    web.headers.update(account(web))
    pid = web.post("/api/projects", json={"name": "SDK project"}).json()["id"]
    key = web.post(f"/api/projects/{pid}/api-keys", json={"name": "test"}).json()["key"]
    tmp = Path(tempfile.mkdtemp(prefix="dt-sdk-"))

    # ---------------------------------------------------------------- SDK init & auth
    dt = DataTrace(api_key=key, server_url=API, retries=1)
    check(dt.whoami()["name"] == "SDK test", "SDK authenticates with API key")
    try:
        DataTrace(api_key="dt_live_wrong", server_url=API).whoami(); check(False, "bad key rejected")
    except DataTraceError as error:
        check(error.status_code == 401 and "API key" in str(error), f"bad key -> clear 401 error: {error}")
    try:
        DataTrace(api_key=key, server_url="http://127.0.0.1:9", retries=0).whoami(); check(False, "unreachable server error")
    except DataTraceError as error:
        check("is the server running" in str(error), "unreachable server -> helpful error")

    # ---------------------------------------------------------------- dataset registration & versioning
    data = tmp / "customers.csv"
    write_csv(data, ["id", "age", "plan"], [[1, 30, "basic"], [2, 41, "pro"], [3, 25, "basic"]])
    run = dt.start_run(pid, run_name="sdk run")
    r1 = run.log_dataset(str(data))
    v1 = r1["registered_version_id"]
    ver1 = next(v for v in r1["versions"] if v["id"] == v1)
    check(r1["new_version"] and ver1["version_number"] == 1, "first registration creates v1")
    check(ver1["content_hash"] == sha(data), "SHA-256 of content recorded")
    check(ver1["row_count"] == 3 and ver1["column_count"] == 3 and len(ver1["schema_json"]["columns"]) == 3, "rows/columns/schema profiled")
    check(ver1["file_size"] == data.stat().st_size and ver1["created_at"], "file size and timestamp stored")
    snap1 = Path(ver1["storage_path"])
    check(snap1.is_file() and sha(snap1) == ver1["content_hash"] and ver1["snapshot_available"], "physical snapshot stored and verified")
    check(run.dataset_version_id == v1, "dataset version linked to run")
    dataset_id = r1["id"]

    again = dt.register_dataset(pid, data)
    check(not again["new_version"] and again["registered_version_id"] == v1 and len(again["versions"]) == 1, "unchanged content -> no duplicate version")

    write_csv(data, ["id", "age", "plan", "region"], [[1, 30, "basic", "eu"], [2, 42, "pro", "us"], [3, 25, "basic", "eu"], [4, 51, "pro", "us"]])
    r2 = dt.register_dataset(pid, data)
    v2 = r2["registered_version_id"]
    ver2 = next(v for v in r2["versions"] if v["id"] == v2)
    check(r2["new_version"] and ver2["version_number"] == 2 and ver2["parent_version_id"] == v1, "changed content -> v2 with parent v1")
    check(sha(snap1) == ver1["content_hash"], "v1 snapshot untouched by v2")
    check(Path(ver2["storage_path"]) != snap1 and Path(ver2["storage_path"]).is_file(), "version-specific snapshot path")

    # ---------------------------------------------------------------- comparison
    cmp = dt.compare_datasets(dataset_id, v1, v2)
    check(cmp["row_level"] and cmp["added_rows"] == 1 and cmp["modified_rows"] == 1 and cmp["removed_rows"] == 0, f"row-level diff +1/~1/-0 ({cmp['added_rows']}/{cmp['modified_rows']}/{cmp['removed_rows']})")
    check(any(c["name"] == "region" and c["change"] == "added" for c in cmp["schema_changes"]), "added column detected")
    meta = {m["field"]: m for m in cmp["metadata"]}
    check(meta["content_hash"]["changed"] and meta["row_count"]["delta"] == 1 and meta["column_count"]["delta"] == 1, "metadata comparison (hash, rows, columns)")

    # ---------------------------------------------------------------- SDK restore (client side)
    restored = dt.restore_dataset(dataset_id, v1, tmp / "restored.csv")
    check(sha(restored) == ver1["content_hash"], "SDK restore writes the exact v1 file")
    write_csv(data, ["id", "age", "plan"], [[1, 30, "basic"], [2, 41, "pro"], [3, 25, "basic"]])
    back = dt.register_dataset(pid, data)
    check(not back["new_version"] and back["current_version_id"] == v1, "reverting content re-selects v1 as current, no new version")

    # server restore on an uploaded dataset has no server-side location
    response = web.post(f"/api/datasets/{dataset_id}/restore", json={"version_id": v2})
    check(response.status_code == 400 and "Download the snapshot" in response.text, "restore without file location -> clear 400")

    # ---------------------------------------------------------------- server-side restore (path-registered dataset)
    local = tmp / "local.csv"
    write_csv(local, ["k", "v"], [["a", 1], ["b", 2]])
    d = web.post(f"/api/projects/{pid}/datasets", json={"name": "local.csv", "path": str(local)}).json()
    lid, lv1 = d["id"], d["current_version_id"]
    write_csv(local, ["k", "v"], [["a", 1], ["b", 3], ["c", 4]])
    d = web.post(f"/api/projects/{pid}/datasets", json={"name": "local.csv", "path": str(local)}).json()
    lv2 = d["current_version_id"]
    check(lv2 != lv1 and len(d["versions"]) == 2, "path-registered dataset versioned")
    res = web.post(f"/api/datasets/{lid}/restore", json={"version_id": lv1})
    check(res.status_code == 200 and sha(local) == d["versions"][0]["content_hash"], "server restore rewrites the actual file to v1")
    check(web.get(f"/api/datasets/{lid}").json()["current_version_id"] == lv1, "current pointer updated after restore")
    check(web.post(f"/api/datasets/{lid}/restore", json={"version_id": v1}).status_code == 404, "version from another dataset rejected")

    # corrupt snapshot: restore refused, pointer unchanged
    snap_v2 = Path(d["versions"][1]["storage_path"])
    original = snap_v2.read_bytes()
    snap_v2.write_bytes(b"tampered")
    res = web.post(f"/api/datasets/{lid}/restore", json={"version_id": lv2})
    check(res.status_code == 409 and web.get(f"/api/datasets/{lid}").json()["current_version_id"] == lv1, "corrupt snapshot -> 409, pointer unchanged")
    check(sha(local) == d["versions"][0]["content_hash"], "target file untouched after failed restore")
    # missing snapshot is repaired when the same content is registered again
    snap_v2.unlink()
    check(web.get(f"/api/datasets/{lid}/versions/{lv2}/snapshot").status_code == 404, "missing snapshot -> 404")
    write_csv(local, ["k", "v"], [["a", 1], ["b", 3], ["c", 4]])
    web.post(f"/api/projects/{pid}/datasets", json={"name": "local.csv", "path": str(local)})
    check(snap_v2.is_file() and snap_v2.read_bytes() == original, "missing snapshot repaired on re-registration")

    # ---------------------------------------------------------------- params, metrics, run completion
    run.log_params({"C": 1.0, "solver": "lbfgs"})
    run.log_metrics({"loss": 0.9}, step=1)
    run.log_metric("accuracy", 0.91)
    model_file = tmp / "model.pkl"
    model_file.write_bytes(b"model-bytes-v1")
    m1 = run.log_model("churn-clf", path=model_file, metrics={"accuracy": 0.91}, model_type="LogisticRegression", config={"C": 1.0})
    mv1 = m1["versions"][-1]
    check(mv1["version_number"] == 1 and mv1["created_version"] and mv1["run_id"] == run.id, "model v1 registered with run")
    check(mv1["dataset_version_id"] == v1 and mv1["model_type"] == "LogisticRegression" and mv1["config_json"] == {"C": 1.0}, "model linked to dataset version + metadata")
    check(mv1["artifact_stored"] and mv1["artifact_hash"] == sha(model_file), "model artifact stored with hash")
    dup = run.log_model("churn-clf", path=model_file, metrics={"accuracy": 0.91})
    check(len(dup["versions"]) == 1 and dup["versions"][0]["created_version"] is False, "same artifact + run -> no duplicate version")
    model_file.write_bytes(b"model-bytes-v2")
    m2 = run.log_model("churn-clf", path=model_file, metrics={"accuracy": 0.93})
    check([v["version_number"] for v in m2["versions"]] == [1, 2], "second artifact -> model v2")
    m3 = dt.register_model(pid, "churn-clf", run_id=run.id, metrics={"accuracy": 0.95})
    check(m3["versions"][-1]["version_number"] == 3 and not m3["versions"][-1]["artifact_stored"], "metadata-only version -> v3")
    got = dt.download_model(m1["id"], mv1["id"], tmp / "dl.pkl")
    check(got.read_bytes() == b"model-bytes-v1", "model v1 artifact retrieved intact")
    one = web.get(f"/api/models/{m1['id']}/versions/{m2['versions'][1]['id']}").json()
    check(one["version_number"] == 2 and one["metrics_json"] == {"accuracy": 0.93}, "single model version via API")
    check(len(dt.list_models(pid)) == 1, "models listed for project")

    ended = run.end()
    check(ended["status"] == "Completed" and ended["end_time"], "run completed")
    stored = dt.get_run(run.id)
    check({p["key"] for p in stored["parameters"]} == {"C", "solver"} and any(m["key"] == "loss" and m["step"] == 1 for m in stored["metrics"]), "params and stepped metrics stored")
    try:
        with dt.start_run(pid, run_name="ctx") as failing:
            raise ValueError("boom")
    except ValueError:
        pass
    check(dt.get_run(failing.id)["status"] == "Failed", "context manager marks failed run")

    # ---------------------------------------------------------------- isolation
    other = httpx.Client(base_url=API, timeout=30)
    other.headers.update(account(other))
    check(other.get(f"/api/models/{m1['id']}").status_code == 404, "other user cannot read model")
    check(other.get(f"/api/datasets/{dataset_id}/versions/{v1}/snapshot").status_code == 404, "other user cannot download snapshot")
    check(other.get(f"/api/models/{m1['id']}/versions/{mv1['id']}/artifact").status_code == 404, "other user cannot download artifact")

    print(f"\n{'ALL PASSED' if failures == 0 else f'{failures} FAILED'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
