"""DataTrace Python SDK.

    from datatrace import DataTrace
    dt = DataTrace(api_key="dt_live_...", server_url="http://localhost:8000")   # or DATATRACE_API_KEY / DATATRACE_URL
    with dt.start_run(project_id=1, run_name="baseline") as run:
        run.log_dataset("data/train.csv")
        run.log_params({"C": 1.0, "max_iter": 200})
        run.log_metric("accuracy", 0.93)
        run.log_model("churn-classifier", path="model.pkl", model_type="LogisticRegression")
"""
from __future__ import annotations
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any
import httpx


class DataTraceError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class DataTrace:
    """Client for the DataTrace API. Authenticates every request with a project API key."""

    RETRY_STATUSES = {502, 503, 504}

    def __init__(self, api_key: str | None = None, server_url: str | None = None, timeout: float = 30, retries: int = 3):
        api_key = api_key or os.getenv("DATATRACE_API_KEY")
        if not api_key:
            raise DataTraceError("No API key given: pass api_key=... or set DATATRACE_API_KEY (create one in Settings > API keys)")
        self.api_key = api_key
        self.server_url = (server_url or os.getenv("DATATRACE_URL") or "http://localhost:8000").rstrip("/")
        self.timeout, self.retries = timeout, retries

    # ------------------------------------------------------------------ transport
    def _send(self, method: str, path: str, idempotent: bool, **kwargs: Any) -> httpx.Response:
        """Retries connection failures and gateway errors. A request that may already have been
        processed (read timeout) is only retried when the endpoint is idempotent."""
        headers = {"X-API-Key": self.api_key}
        last: Exception | None = None
        for attempt in range(self.retries + 1):
            files = kwargs.get("files")
            if files:  # rewind file handles before a retry
                for value in files.values():
                    handle = value[1] if isinstance(value, tuple) else value
                    if hasattr(handle, "seek"):
                        handle.seek(0)
            try:
                response = httpx.request(method, self.server_url + path, headers=headers, timeout=self.timeout, **kwargs)
            except (httpx.ConnectError, httpx.ConnectTimeout) as error:
                last = error
            except httpx.TransportError as error:
                if not idempotent:
                    raise DataTraceError(f"{method} {path} failed and was not retried because it may have been applied: {error}") from error
                last = error
            else:
                if response.status_code in self.RETRY_STATUSES and attempt < self.retries:
                    last = DataTraceError(f"HTTP {response.status_code}", response.status_code)
                elif response.status_code >= 400:
                    try:
                        detail = response.json().get("detail", response.text)
                    except ValueError:
                        detail = response.text
                    if response.status_code == 401:
                        detail = f"{detail} (check the API key)"
                    raise DataTraceError(f"{method} {path} -> HTTP {response.status_code}: {detail}", response.status_code)
                else:
                    return response
            if attempt < self.retries:
                time.sleep(0.5 * (attempt + 1))
        raise DataTraceError(f"{method} {path} failed after {self.retries + 1} attempts: {last} (is the server running at {self.server_url}?)")

    def _request(self, method: str, path: str, idempotent: bool | None = None, **kwargs: Any) -> Any:
        response = self._send(method, path, method in ("GET", "PUT", "DELETE") if idempotent is None else idempotent, **kwargs)
        return response.json()

    # ------------------------------------------------------------------ auth & runs
    def whoami(self) -> dict[str, Any]:
        """Verify the API key; returns the owning user."""
        return self._request("GET", "/api/auth/me")

    def start_run(self, project_id: int, run_name: str = "Training run", git_commit: str | None = None, entrypoint: str | None = None) -> "Run":
        return Run(self, project_id, self._request("POST", f"/api/projects/{project_id}/runs", json={"run_name": run_name, "git_commit": git_commit, "entrypoint": entrypoint}))

    def get_run(self, run_id: int) -> dict[str, Any]:
        return self._request("GET", f"/api/runs/{run_id}")

    # ------------------------------------------------------------------ datasets
    def register_dataset(self, project_id: int, path: str | os.PathLike[str], name: str | None = None, change_summary: str = "") -> dict[str, Any]:
        """Upload a dataset file. The server hashes it (SHA-256), stores a snapshot and creates a new
        version only if the content changed. Returns the dataset with `registered_version_id` and `new_version`."""
        file_path = Path(path)
        if not file_path.is_file():
            raise DataTraceError(f"Dataset file not found: {file_path}")
        with file_path.open("rb") as handle:
            return self._request("POST", f"/api/projects/{project_id}/datasets/upload", idempotent=True,
                                 files={"file": (file_path.name, handle)}, data={"name": name or file_path.name, "change_summary": change_summary})

    def list_datasets(self, project_id: int) -> list[dict[str, Any]]:
        return self._request("GET", f"/api/projects/{project_id}/datasets")

    def dataset_versions(self, dataset_id: int) -> list[dict[str, Any]]:
        return self._request("GET", f"/api/datasets/{dataset_id}/versions")

    def compare_datasets(self, dataset_id: int, base_version_id: int, compare_version_id: int) -> dict[str, Any]:
        return self._request("POST", f"/api/datasets/{dataset_id}/compare", idempotent=True, json={"base_version_id": base_version_id, "compare_version_id": compare_version_id})

    def restore_dataset(self, dataset_id: int, version_id: int, target_path: str | os.PathLike[str]) -> Path:
        """Download a version's snapshot, verify its SHA-256 and atomically write it to target_path."""
        version = self._request("GET", f"/api/datasets/{dataset_id}/versions/{version_id}")
        return self._download(f"/api/datasets/{dataset_id}/versions/{version_id}/snapshot", Path(target_path), version["content_hash"])

    # ------------------------------------------------------------------ models
    def register_model(self, project_id: int, name: str, path: str | os.PathLike[str] | None = None, run_id: int | None = None,
                       dataset_version_id: int | None = None, metrics: dict[str, float] | None = None, model_type: str | None = None,
                       config: dict[str, Any] | None = None) -> dict[str, Any]:
        """Register a new version of a model (uploading the artifact when `path` is a file). Registering the
        same artifact for the same run again returns the existing version instead of a duplicate."""
        if path is not None:
            file_path = Path(path)
            if not file_path.is_file():
                raise DataTraceError(f"Model artifact not found: {file_path}")
            data = {"name": name, "metrics": json.dumps(metrics or {}), "config": json.dumps(config or {}, default=str)}
            data.update({k: str(v) for k, v in {"run_id": run_id, "dataset_version_id": dataset_version_id, "model_type": model_type}.items() if v is not None})
            with file_path.open("rb") as handle:
                return self._request("POST", f"/api/projects/{project_id}/models/upload", idempotent=True, files={"file": (file_path.name, handle)}, data=data)
        return self._request("POST", f"/api/projects/{project_id}/models", idempotent=run_id is not None, json={
            "name": name, "run_id": run_id, "dataset_version_id": dataset_version_id, "metrics_json": metrics or {}, "model_type": model_type, "config_json": config or {}})

    def list_models(self, project_id: int) -> list[dict[str, Any]]:
        return self._request("GET", f"/api/projects/{project_id}/models")

    def get_model(self, model_id: int) -> dict[str, Any]:
        return self._request("GET", f"/api/models/{model_id}")

    def download_model(self, model_id: int, version_id: int, target_path: str | os.PathLike[str]) -> Path:
        version = self._request("GET", f"/api/models/{model_id}/versions/{version_id}")
        return self._download(f"/api/models/{model_id}/versions/{version_id}/artifact", Path(target_path), version.get("artifact_hash"))

    def _download(self, path: str, target: Path, expected_hash: str | None) -> Path:
        response = self._send("GET", path, True)
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_name(f".{target.name}.download")
        temp.write_bytes(response.content)
        if expected_hash and _sha256(temp) != expected_hash:
            temp.unlink(missing_ok=True)
            raise DataTraceError(f"Downloaded file failed SHA-256 verification ({path})")
        os.replace(temp, target)
        return target


class Run:
    def __init__(self, client: DataTrace, project_id: int, payload: dict[str, Any]): self.client, self.project_id, self.payload = client, project_id, payload

    @property
    def id(self) -> int: return self.payload["id"]

    @property
    def dataset_version_id(self) -> int | None: return self.payload.get("dataset_version_id")

    def __enter__(self) -> "Run": return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self.payload.get("status") not in ("Completed", "Failed"):
            self.end("Failed" if exc_type else "Completed")

    def log_dataset(self, path: str, row_count: int | None = None, column_count: int | None = None, schema: dict[str, Any] | None = None, name: str | None = None) -> dict[str, Any]:
        """Register (upload) the dataset and link its version to this run. Row/column counts and schema are
        computed by the server for CSV/TSV files; the legacy arguments are accepted for compatibility."""
        result = self.client.register_dataset(self.project_id, path, name=name, change_summary=f"Logged by run #{self.id}")
        version_id = result.get("registered_version_id") or (result.get("current_version") or {}).get("id")
        if version_id:
            self.payload.update(self.client._request("PATCH", f"/api/runs/{self.id}", idempotent=True, json={"dataset_version_id": version_id}))
        return result

    def log_param(self, key: str, value: Any) -> dict[str, Any]: return self.client._request("POST", f"/api/runs/{self.id}/parameters", json={"key": key, "value": value})

    def log_params(self, params: dict[str, Any]) -> None:
        for key, value in params.items():
            self.log_param(key, value)

    def log_metric(self, key: str, value: float, step: int | None = None) -> dict[str, Any]: return self.client._request("POST", f"/api/runs/{self.id}/metrics", json={"key": key, "value": float(value), "step": step})

    def log_metrics(self, metrics: dict[str, float], step: int | None = None) -> None:
        for key, value in metrics.items():
            self.log_metric(key, value, step)

    def log_model(self, name: str, path: str | os.PathLike[str] | None = None, metrics: dict[str, float] | None = None, model_type: str | None = None, config: dict[str, Any] | None = None) -> dict[str, Any]:
        """Register a model version produced by this run, linked to the run's dataset version."""
        return self.client.register_model(self.project_id, name, path=path, run_id=self.id, dataset_version_id=self.dataset_version_id, metrics=metrics, model_type=model_type, config=config)

    def end(self, status: str = "Completed") -> dict[str, Any]:
        self.payload.update(self.client._request("POST", f"/api/runs/{self.id}/complete", idempotent=True, json={"status": status}))
        return self.payload
