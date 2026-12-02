"""End-to-end check of the upload -> version -> execute -> compare workflow.

Requires the API (port 8000), Redis, a worker (run_worker.py) and Docker.
    cd backend
    .venv\\Scripts\\python tests\\e2e_workflow.py
"""
import secrets
import sys
import time
from pathlib import Path

import httpx

import os
API = os.getenv("DATATRACE_API", "http://localhost:8000")
DEMO = Path(__file__).resolve().parents[2] / "examples" / "churn_project"


def check(condition, message):
    print(("PASS " if condition else "FAIL ") + message)
    if not condition:
        sys.exit(1)


def wait(client, project_id, execution_id, timeout=1500):
    deadline = time.time() + timeout
    while time.time() < deadline:
        data = client.get(f"/api/projects/{project_id}/executions/{execution_id}").json()
        if data["status"] in ("completed", "failed"):
            return data
        time.sleep(3)
    raise TimeoutError(execution_id)


def main():
    client = httpx.Client(base_url=API, timeout=300)
    email = f"e2e-{secrets.token_hex(4)}@example.com"
    token = client.post("/api/auth/signup", json={"name": "E2E", "email": email, "password": "e2e-password-123"}).json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"
    project = client.post("/api/projects", json={"name": "E2E churn", "description": "workflow test"}).json()
    pid = project["id"]

    def upload(name, run=False):
        with open(DEMO / name, "rb") as handle:
            response = client.post(f"/api/projects/{pid}/versions/upload", files={"file": (name, handle, "application/zip")}, data={"run": str(run).lower()})
        check(response.status_code == 200, f"upload {name} -> {response.status_code} {response.text[:200]}")
        return response.json()

    v1 = upload("churn_v1.zip")
    check(v1["version"]["version_number"] == 1 and not v1["duplicate"], "V1 created")
    check(v1["version"]["config"]["entrypoint"] == "train.py", "config detected")

    e1 = client.post(f"/api/projects/{pid}/versions/{v1['version']['id']}/executions").json()
    r1 = wait(client, pid, e1["id"])
    print(r1["logs"][-1500:])
    check(r1["status"] == "completed", f"V1 execution completed ({r1.get('error_message')})")
    check(0.5 < r1["run"]["metrics"]["accuracy"] <= 1, f"V1 genuine accuracy {r1['run']['metrics']['accuracy']:.4f}")
    check(r1["run"]["dataset_version"] is not None, "dataset version linked")
    check(len(r1["run"]["models"]) == 1, "model registered")
    check(any(a["path"] == "artifacts/model.pkl" for a in r1["artifacts"]), "model artifact collected")
    check(r1["environment"].get("python_version", "").startswith("3.11"), f"python {r1['environment'].get('python_version')}")
    check(any(p.lower().startswith("scikit-learn==") for p in r1["environment"]["packages"]), "pip freeze captured")

    dup = upload("churn_v1.zip")
    check(dup["duplicate"] and dup["version"]["version_number"] == 1, "unchanged upload detected (no V2)")

    e1b = client.post(f"/api/projects/{pid}/versions/{v1['version']['id']}/executions").json()
    r1b = wait(client, pid, e1b["id"])
    check(r1b["status"] == "completed" and r1b["environment"]["image_cache_hit"], "second V1 run reused cached image")
    check(abs(r1b["run"]["metrics"]["accuracy"] - r1["run"]["metrics"]["accuracy"]) < 1e-9, "V1 rerun reproduced identical accuracy")

    v2 = upload("churn_v2.zip", run=True)
    changes = v2["version"]["changes"]
    check(v2["version"]["version_number"] == 2, "V2 created")
    check([f["path"] for f in changes["files"]["added"]] == ["features.py"], f"added {changes['files']['added']}")
    check({f["path"] for f in changes["files"]["modified"]} == {"data/customers.csv", "requirements.txt", "train.py"}, f"modified {[f['path'] for f in changes['files']['modified']]}")
    check([f["path"] for f in changes["files"]["deleted"]] == ["notes.txt"], "deleted notes.txt")
    check([d["name"] for d in changes["dependencies"]["added"]] == ["joblib"], "dependency added: joblib")
    r2 = wait(client, pid, v2["execution"]["id"])
    check(r2["status"] == "completed", f"V2 execution completed ({r2.get('error_message')})")
    check(r2["image_tag"] != r1["image_tag"], f"changed requirements use a different image ({r1['image_tag']} -> {r2['image_tag']})")

    cmp = client.get(f"/api/projects/{pid}/versions/compare", params={"base": v1["version"]["id"], "target": v2["version"]["id"]}).json()
    acc = next(m for m in cmp["metrics"] if m["key"] == "accuracy")
    print(f"accuracy V1={acc['base']:.4f} V2={acc['target']:.4f} delta={acc['delta']:+.4f}")
    check(any(d["path"] == "data/customers.csv" and d["status"] == "modified" for d in cmp["datasets"]), "dataset change detected")
    check(any(p["key"] == "model" and p["changed"] for p in cmp["params"]), "param change detected")
    check(any(f["path"] == "train.py" and f["diff"] for f in cmp["files"]["modified"]), "source diff produced")

    versions = client.get(f"/api/projects/{pid}/versions").json()
    check([v["version_number"] for v in versions] == [2, 1] and versions[1]["execution_count"] == 2, "both versions + history preserved")
    print(f"\nAll checks passed. Project id {pid} ({email})")


if __name__ == "__main__":
    main()
