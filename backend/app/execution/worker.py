"""Execution worker: runs one ExecutionJob for an exact ProjectVersion snapshot."""
from __future__ import annotations

import csv
import json
import shutil
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, select

from app.database import SessionLocal
from app.models import Dataset, DatasetVersion, ExecutionJob, Model, ModelVersion, Project, ProjectVersion, RunMetric, RunParameter, TrainingRun
from app.services import add_lineage, create_dataset_version, input_dataset, profile_csv
from app.versioning import ARTIFACTS_ROOT, DATA_EXTENSIONS, MODEL_EXTENSIONS, WORKSPACES_ROOT, detect_inputs, sha256_file
from app.execution.docker_runner import run_project

MAX_DATASET_BYTES = 200 * 1024 * 1024
MAX_DATASETS = 10
MAX_LOG_CHARS = 400_000


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------- result parsing

def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def normalize_results(data: Any) -> dict[str, Any]:
    """Accepts the structured contract or a legacy flat {name: number} file.

    Structured contract (artifacts/results.json):
      {"metrics": {"accuracy": 0.93, "loss": [0.9, 0.5, 0.3]},
       "params": {"C": 1.0},
       "model": {"name": "churn-clf", "type": "LogisticRegression", "config": {...}, "path": "artifacts/model.pkl"},
       "dataset": "data/customers.csv"}
    """
    out: dict[str, Any] = {"metrics": {}, "history": {}, "params": {}, "model": None, "datasets": []}
    if not isinstance(data, dict):
        return out
    metrics = data.get("metrics") if isinstance(data.get("metrics"), dict) else {k: v for k, v in data.items() if k not in {"params", "parameters", "model", "dataset", "datasets"}}
    for key, value in metrics.items():
        if _is_number(value):
            out["metrics"][str(key)] = float(value)
        elif isinstance(value, list) and value and all(_is_number(v) for v in value):
            out["history"][str(key)] = [float(v) for v in value]
            out["metrics"][str(key)] = float(value[-1])
    params = data.get("params") or data.get("parameters") or {}
    if isinstance(params, dict):
        out["params"] = {str(k): v for k, v in params.items()}
    model = data.get("model")
    if isinstance(model, str):
        model = {"type": model}
    if isinstance(model, dict):
        out["model"] = model
    datasets = data.get("datasets") or data.get("dataset")
    if isinstance(datasets, (str, dict)):
        datasets = [datasets]
    if isinstance(datasets, list):
        out["datasets"] = [d if isinstance(d, str) else d.get("path") for d in datasets if isinstance(d, (str, dict))]
        out["datasets"] = [d for d in out["datasets"] if isinstance(d, str)]
    return out


def _safe_relative(root: Path, value: str) -> Path | None:
    path = Path(value.replace("\\", "/").removeprefix("/workspace/"))
    if path.is_absolute() or ".." in path.parts:
        return None
    resolved = (root / path).resolve()
    return resolved if resolved.is_relative_to(root.resolve()) and resolved.is_file() else None


# --------------------------------------------------------------------------- datasets

def describe_dataset_change(parent: Any, profile: dict[str, Any]) -> str:
    if parent is None:
        return "Captured during execution"
    old_cols = {c["name"] for c in json.loads(parent.schema_json or "{}").get("columns", [])}
    new_cols = {c["name"] for c in profile.get("schema_json", {}).get("columns", [])}
    parts = []
    if parent.row_count is not None and profile.get("row_count") is not None:
        delta = profile["row_count"] - parent.row_count
        if delta:
            parts.append(f"{delta:+d} rows")
    if new_cols - old_cols:
        parts.append("added columns: " + ", ".join(sorted(new_cols - old_cols)))
    if old_cols - new_cols:
        parts.append("removed columns: " + ", ".join(sorted(old_cols - new_cols)))
    return "; ".join(parts) or "Content changed"


def register_datasets(db, job: ExecutionJob, run: TrainingRun, workspace: Path, declared: list[str], log) -> list[dict[str, Any]]:
    candidates: list[Path] = []
    for value in declared:
        path = _safe_relative(workspace, value)
        if path and path not in candidates:
            candidates.append(path)
        elif not path:
            log(f"[datatrace] Declared dataset not found in workspace: {value}")
    discovered = sorted(
        (p for p in workspace.rglob("*") if p.is_file() and p.suffix.lower() in DATA_EXTENSIONS
         and not any(part in {"artifacts", ".datatrace", ".git", "__pycache__"} for part in p.relative_to(workspace).parts)),
        key=lambda p: p.stat().st_size, reverse=True,
    )
    for path in discovered:
        if path not in candidates:
            candidates.append(path)

    used: list[dict[str, Any]] = []
    for path in candidates[:MAX_DATASETS]:
        if path.stat().st_size > MAX_DATASET_BYTES:
            log(f"[datatrace] Skipping dataset snapshot (too large): {path.name}")
            continue
        relative = path.relative_to(workspace).as_posix()
        dataset = db.scalar(select(Dataset).where(Dataset.project_id == job.project_id, Dataset.name == relative))
        if dataset is None:
            dataset = Dataset(project_id=job.project_id, name=relative, path="")
            db.add(dataset)
            db.flush()
        profile = profile_csv(path) if path.suffix.lower() in {".csv", ".tsv"} else {"row_count": None, "column_count": None, "schema_json": {}}
        parent = db.get(DatasetVersion, dataset.current_version_id) if dataset.current_version_id else None
        existing_ids = {v.id for v in dataset.versions}
        version = create_dataset_version(db, dataset, {**profile, "change_summary": describe_dataset_change(parent, profile)}, source_path=str(path))
        is_new = version.id not in existing_ids
        add_lineage(db, job.project_id, "dataset_version", version.id, "training_run", run.id, "used_by")
        used.append({"dataset_id": dataset.id, "name": relative, "dataset_version_id": version.id, "version_number": version.version_number,
                     "content_hash": version.content_hash, "rows": version.row_count, "columns": version.column_count, "new_version": is_new})
    if used:
        run.dataset_version_id = used[0]["dataset_version_id"]
        log("[datatrace] Datasets captured: " + ", ".join(f"{d['name']} v{d['version_number']}" for d in used))
    return used


def provide_inputs(db, job: ExecutionJob, version: ProjectVersion, workspace: Path, config: dict[str, Any], log) -> list[str]:
    """Copy the data files this version needs but doesn't ship (e.g. a GitHub repo without its dataset)
    from their verified dataset snapshots into the workspace, at the path the code reads them from."""
    placed: list[str] = []
    manifest = json.loads(version.manifest_json or "[]")
    for item in detect_inputs(Path(version.storage_path), manifest, config):
        if item["in_version"]:
            continue
        target = (workspace / item["path"]).resolve()
        if not target.is_relative_to(workspace) or target.exists():
            continue
        dataset, current = input_dataset(db, job.project_id, item["path"])
        if current is None:
            log(f"[datatrace] WARNING: {item['path']} is needed but was never provided - the script may fail to find it")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(current.storage_path, target)
        placed.append(item["path"])
        log(f"[datatrace] Provided {item['path']} from dataset v{current.version_number} (sha256 {current.content_hash[:12]})")
    return placed


# --------------------------------------------------------------------------- artifacts & models

def collect_artifacts(job_id: int, workspace: Path) -> list[dict[str, Any]]:
    source = workspace / "artifacts"
    if not source.is_dir():
        return []
    destination = ARTIFACTS_ROOT / str(job_id)
    items = []
    for path in sorted(source.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        relative = path.relative_to(workspace).as_posix()
        target = destination / path.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        items.append({"path": relative, "size": path.stat().st_size, "sha256": sha256_file(path), "stored_path": str(target.resolve()),
                      "kind": "model" if path.suffix.lower() in MODEL_EXTENSIONS else "results" if path.name == "results.json" else "file"})
    return items


def register_model(db, project: Project, job: ExecutionJob, run: TrainingRun, version: ProjectVersion, results: dict[str, Any], artifacts: list[dict[str, Any]], log) -> dict[str, Any] | None:
    info = results.get("model") or {}
    declared_path = str(info.get("path") or "").replace("\\", "/").removeprefix("/workspace/")
    model_artifact = next((a for a in artifacts if declared_path and a["path"] == declared_path), None) or next((a for a in artifacts if a["kind"] == "model"), None)
    if not info and not model_artifact:
        return None
    name = str(info.get("name") or f"{project.name} model")[:200]
    model = db.scalar(select(Model).where(Model.project_id == project.id, Model.name == name))
    if model is None:
        model = Model(project_id=project.id, name=name)
        db.add(model)
        db.flush()
    number = (db.scalar(select(func.max(ModelVersion.version_number)).where(ModelVersion.model_id == model.id)) or 0) + 1
    config = info.get("config") or info.get("params") or {}
    model_version = ModelVersion(
        model_id=model.id, run_id=run.id, version_number=number,
        artifact_path=model_artifact["stored_path"] if model_artifact else None,
        artifact_hash=model_artifact["sha256"] if model_artifact else None,
        metrics_json=json.dumps(results.get("metrics") or {}),
        model_type=str(info.get("type"))[:200] if info.get("type") else None,
        dataset_version_id=run.dataset_version_id,
        config_json=json.dumps({**(config if isinstance(config, dict) else {"value": config}), "project_version": version.version_number}, default=str),
    )
    db.add(model_version)
    db.flush()
    add_lineage(db, project.id, "training_run", run.id, "model_version", model_version.id, "produced")
    log(f"[datatrace] Registered model '{name}' v{number}" + (f" ({model_artifact['path']})" if model_artifact else ""))
    return {"model_id": model.id, "model_version_id": model_version.id, "name": name, "version_number": number,
            "type": model_version.model_type, "artifact": model_artifact["path"] if model_artifact else None}


# --------------------------------------------------------------------------- main job

def process_execution_job(job_id: int):
    db = SessionLocal()
    log_lines: list[str] = []
    container_logs = ""

    def log(message: str) -> None:
        log_lines.append(message)

    def persist_logs(current_container_logs: str | None = None) -> None:
        nonlocal container_logs
        if current_container_logs is not None:
            container_logs = current_container_logs
        job_ref = db.get(ExecutionJob, job_id)
        if job_ref is not None:
            job_ref.logs = ("\n".join(log_lines) + "\n" + container_logs)[-MAX_LOG_CHARS:]
            db.commit()

    try:
        job = db.get(ExecutionJob, job_id)
        if job is None:
            raise ValueError(f"ExecutionJob {job_id} not found")
        version = db.get(ProjectVersion, job.project_version_id) if job.project_version_id else None
        if version is None:
            raise ValueError("Execution is not linked to a project version")
        project = db.get(Project, job.project_id)

        job.status = "running"
        job.started_at = utcnow()
        job.commit_sha = version.commit_sha
        db.commit()
        log(f"[datatrace] Execution #{job.id} of project version V{version.version_number} ({version.content_hash[:12]})")

        if version.config_error:
            raise RuntimeError(f"Invalid project configuration: {version.config_error}")
        config = json.loads(version.config_json or "{}")

        # 1. Fresh workspace copied from the immutable snapshot
        workspace = (WORKSPACES_ROOT / str(job.id)).resolve()
        if workspace.exists():
            shutil.rmtree(workspace)
        shutil.copytree(version.storage_path, workspace)
        stale = workspace / "artifacts" / "results.json"
        if stale.exists():
            stale.unlink()  # only collect results produced by this execution
        log(f"[datatrace] Workspace prepared from snapshot ({version.file_count} files)")
        provided = provide_inputs(db, job, version, workspace, config, log)
        persist_logs()

        # 2. Execute in Docker
        result = run_project(workspace, config, log, on_progress=persist_logs)
        container_logs = result["logs"]
        job.exit_code = result["exit_code"]
        job.image_tag = result["image_tag"]
        job.duration_seconds = result["duration_seconds"]
        succeeded = result["exit_code"] == 0
        log(f"[datatrace] Container exited with code {result['exit_code']} after {result['duration_seconds']}s")

        # 3. Collect environment, results, artifacts
        env_file = workspace / ".datatrace" / "env.json"
        environment: dict[str, Any] = json.loads(env_file.read_text()) if env_file.is_file() else {}
        freeze_file = workspace / ".datatrace" / "pip_freeze.txt"
        environment["packages"] = [l.strip() for l in freeze_file.read_text(errors="replace").splitlines() if l.strip()] if freeze_file.is_file() else []
        environment.update({"image_tag": result["image_tag"], "image_cache_hit": result["cache_hit"], "requested_python": config.get("python_version"),
                            "entrypoint": config.get("entrypoint"), "requirements_file": config.get("requirements"), "network": bool(config.get("network")),
                            "limits": {"memory": "2g", "cpus": 2, "pids": 512, "timeout_seconds": config.get("timeout")}})
        job.environment_json = json.dumps(environment)

        results_file = workspace / "artifacts" / "results.json"
        raw_results: Any = {}
        if results_file.is_file():
            try:
                raw_results = json.loads(results_file.read_text(encoding="utf-8"))
            except json.JSONDecodeError as error:
                log(f"[datatrace] artifacts/results.json is not valid JSON: {error}")
        elif succeeded:
            log("[datatrace] No artifacts/results.json produced - no metrics collected")
        results = normalize_results(raw_results)
        job.results_json = json.dumps(raw_results if isinstance(raw_results, dict) else {}, default=str)
        artifacts = collect_artifacts(job.id, workspace)
        job.artifacts_json = json.dumps(artifacts)

        # 4. TrainingRun (created for failures too, so history is complete)
        run = TrainingRun(
            project_id=job.project_id,
            run_name=f"V{version.version_number} · execution #{job.id}",
            status="Completed" if succeeded else "Failed",
            start_time=job.started_at,
            end_time=utcnow(),
            git_commit=version.commit_sha or f"snapshot:{version.content_hash[:12]}",
            entrypoint=config.get("entrypoint"),
            project_version_id=version.id,
            execution_job_id=job.id,
        )
        db.add(run)
        db.flush()
        add_lineage(db, job.project_id, "project_version", version.id, "training_run", run.id, "executed_as")

        params = {**(config.get("params") or {}), **results["params"]}
        for key, value in params.items():
            run.parameters.append(RunParameter(key=key, value=json.dumps(value, default=str)))
        for key, value in results["metrics"].items():
            run.metrics.append(RunMetric(key=key, value=value))
        for key, values in results["history"].items():
            for step, value in enumerate(values):
                run.metrics.append(RunMetric(key=key, value=value, step=step))
        if results["metrics"]:
            log("[datatrace] Metrics: " + ", ".join(f"{k}={v:.4g}" for k, v in results["metrics"].items()))

        datasets = register_datasets(db, job, run, workspace, provided + (config.get("datasets") or []) + results["datasets"], log)
        model = register_model(db, project, job, run, version, results, artifacts, log) if succeeded else None
        job.results_json = json.dumps({"raw": raw_results if isinstance(raw_results, dict) else {}, "metrics": results["metrics"], "params": params,
                                       "model": model, "model_info": results["model"], "datasets": datasets}, default=str)

        job.run_id = run.id
        job.completed_at = utcnow()
        if succeeded:
            job.status = "completed"
        else:
            job.status = "failed"
            tail = "\n".join(container_logs.strip().splitlines()[-15:])
            job.error_message = ("Execution timed out" if result["timed_out"] else f"Process exited with code {result['exit_code']}") + (f"\n{tail}" if tail else "")
        db.commit()
        persist_logs()
        shutil.rmtree(workspace, ignore_errors=True)
        return {"job_id": job.id, "run_id": run.id, "status": job.status}

    except Exception as exc:
        db.rollback()
        log(f"[datatrace] ERROR: {exc}")
        job = db.get(ExecutionJob, job_id)
        if job:
            job.status = "failed"
            job.error_message = str(exc)[-4000:]
            job.completed_at = utcnow()
            if job.started_at:
                started = job.started_at if job.started_at.tzinfo else job.started_at.replace(tzinfo=timezone.utc)
                job.duration_seconds = round((job.completed_at - started).total_seconds(), 2)
            job.logs = ("\n".join(log_lines) + "\n" + container_logs + "\n" + traceback.format_exc(limit=3))[-MAX_LOG_CHARS:]
            db.commit()
        return {"job_id": job_id, "status": "failed", "error": str(exc)}
    finally:
        db.close()
