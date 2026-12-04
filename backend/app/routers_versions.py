"""Project versions (immutable source snapshots), version-specific executions and comparison."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .auth import get_current_user
from .database import get_db
from .models import DatasetVersion, ExecutionJob, Model, ModelVersion, Project, ProjectVersion, TrainingRun, User
from .services import input_dataset, project_for_user
from . import versioning as vs

router = APIRouter(prefix="/api", tags=["project-versions"])


class GitHubVersionCreate(BaseModel):
    url: str = Field(min_length=10, max_length=500)
    branch: str | None = Field(default=None, max_length=200)
    message: str = Field(default="", max_length=2000)


class ExecutionStart(BaseModel):
    pass


def owned(db: Session, project_id: int, user: User) -> Project:
    try:
        return project_for_user(db, project_id, user.id)
    except ValueError:
        raise HTTPException(404, "Project not found")


def owned_version(db: Session, project: Project, version_id: int) -> ProjectVersion:
    version = db.get(ProjectVersion, version_id)
    if version is None or version.project_id != project.id:
        raise HTTPException(404, "Project version not found")
    return version


# --------------------------------------------------------------------------- serialisation

def _loads(value: str | None, default: Any) -> Any:
    try:
        return json.loads(value) if value else default
    except json.JSONDecodeError:
        return default


def logs_text(value: str | None) -> str:
    if not value:
        return ""
    if value.startswith("["):
        parsed = _loads(value, None)
        if isinstance(parsed, list):
            return "\n".join(str(item) for item in parsed)
    return value


def run_summary(db: Session, run: TrainingRun | None) -> dict[str, Any] | None:
    if run is None:
        return None
    dataset_version = db.get(DatasetVersion, run.dataset_version_id) if run.dataset_version_id else None
    models = db.scalars(select(ModelVersion).where(ModelVersion.run_id == run.id)).all()
    return {
        "id": run.id,
        "run_name": run.run_name,
        "status": run.status,
        "metrics": {m.key: m.value for m in run.metrics if m.step is None},
        "history": _history(run),
        "params": {p.key: _loads(p.value, p.value) for p in run.parameters},
        "dataset_version": {"id": dataset_version.id, "dataset_id": dataset_version.dataset_id, "version_number": dataset_version.version_number,
                            "content_hash": dataset_version.content_hash, "rows": dataset_version.row_count, "columns": dataset_version.column_count} if dataset_version else None,
        "models": [{"id": mv.id, "model_id": mv.model_id, "name": (db.get(Model, mv.model_id).name if db.get(Model, mv.model_id) else ""), "version_number": mv.version_number,
                    "type": mv.model_type, "config": _loads(mv.config_json, {}), "artifact_path": mv.artifact_path, "artifact_hash": mv.artifact_hash} for mv in models],
    }


def _history(run: TrainingRun) -> dict[str, list[dict[str, Any]]]:
    history: dict[str, list[dict[str, Any]]] = {}
    for metric in run.metrics:
        if metric.step is not None:
            history.setdefault(metric.key, []).append({"step": metric.step, "value": metric.value})
    for values in history.values():
        values.sort(key=lambda item: item["step"])
    return history


def execution_out(db: Session, job: ExecutionJob, detail: bool = False) -> dict[str, Any]:
    version = db.get(ProjectVersion, job.project_version_id) if job.project_version_id else None
    run = db.get(TrainingRun, job.run_id) if job.run_id else None
    results = _loads(job.results_json, {})
    data = {
        "id": job.id,
        "project_id": job.project_id,
        "project_version_id": job.project_version_id,
        "version_number": version.version_number if version else None,
        "source_type": job.source_type,
        "source_url": job.source_url if job.source_type == "github" else Path(job.source_url or "").name,
        "status": job.status,
        "queue_job_id": job.queue_job_id,
        "error_message": job.error_message,
        "commit_sha": job.commit_sha,
        "run_id": job.run_id,
        "exit_code": job.exit_code,
        "duration_seconds": job.duration_seconds,
        "image_tag": job.image_tag,
        "metrics": (run_summary(db, run) or {}).get("metrics", {}) if run else results.get("metrics", {}),
        "created_at": job.created_at,
        "started_at": job.started_at,
        "completed_at": job.completed_at,
    }
    if detail:
        data.update({
            "logs": logs_text(job.logs),
            "environment": _loads(job.environment_json, {}),
            "artifacts": [{k: v for k, v in a.items() if k != "stored_path"} for a in _loads(job.artifacts_json, [])],
            "results": results,
            "run": run_summary(db, run),
        })
    return data


def version_out(db: Session, version: ProjectVersion, detail: bool = False) -> dict[str, Any]:
    executions = db.scalars(select(ExecutionJob).where(ExecutionJob.project_version_id == version.id).order_by(ExecutionJob.id.desc())).all()
    latest = executions[0] if executions else None
    latest_ok = next((e for e in executions if e.status == "completed"), None)
    changes = _loads(version.changes_json, {})
    config = _loads(version.config_json, {})
    data = {
        "id": version.id,
        "project_id": version.project_id,
        "version_number": version.version_number,
        "parent_version_id": version.parent_version_id,
        "source_type": version.source_type,
        "source_ref": version.source_ref,
        "commit_sha": version.commit_sha,
        "message": version.message,
        "content_hash": version.content_hash,
        "file_count": version.file_count,
        "total_size": version.total_size,
        "config": config,
        "config_error": version.config_error,
        "requirements_hash": version.requirements_hash,
        "dependency_count": len(vs.parse_requirements(version.requirements_text or "")),
        "change_summary": changes.get("summary", ""),
        "change_counts": {k: len(changes.get("files", {}).get(k, [])) for k in ("added", "modified", "deleted")},
        "dependency_change_count": sum(len(changes.get("dependencies", {}).get(k, [])) for k in ("added", "removed", "changed")),
        "execution_count": len(executions),
        "latest_execution": execution_out(db, latest) if latest else None,
        "latest_metrics": execution_out(db, latest_ok)["metrics"] if latest_ok else {},
        "created_at": version.created_at,
    }
    if detail:
        data.update({
            "manifest": _loads(version.manifest_json, []),
            "requirements_text": version.requirements_text,
            "dependencies": vs.parse_requirements(version.requirements_text or ""),
            "changes": changes,
            "data_files": vs.data_files(_loads(version.manifest_json, [])),
            "executions": [execution_out(db, e) for e in executions],
        })
    return data


# --------------------------------------------------------------------------- version creation

def create_version_from_directory(db: Session, project: Project, root: Path, source_type: str, source_ref: str, commit_sha: str | None, message: str) -> tuple[ProjectVersion, bool]:
    if commit_sha is None:
        commit_sha = vs.git_head(root)
    manifest = vs.build_manifest(root)
    if not manifest:
        raise vs.VersioningError("The uploaded project contains no files")
    content_hash = vs.manifest_hash(manifest)
    latest = db.scalar(select(ProjectVersion).where(ProjectVersion.project_id == project.id).order_by(ProjectVersion.version_number.desc()))
    if latest is not None and latest.content_hash == content_hash:
        return latest, True  # unchanged upload: reuse the existing version

    config, config_error = vs.detect_config(root)
    requirements_text = ""
    if config.get("requirements"):
        requirements_text = (root / config["requirements"]).read_text(encoding="utf-8", errors="replace")
    number = (db.scalar(select(func.max(ProjectVersion.version_number)).where(ProjectVersion.project_id == project.id)) or 0) + 1
    destination = (vs.VERSIONS_ROOT / str(project.id) / f"v{number}").resolve()
    if destination.exists():  # leftover from an aborted request; never reused by a committed version
        shutil.rmtree(destination)
    vs.copy_snapshot(root, manifest, destination)
    changes = vs.compute_changes(latest, manifest, requirements_text, config)
    version = ProjectVersion(
        project_id=project.id, version_number=number, parent_version_id=latest.id if latest else None,
        source_type=source_type, source_ref=source_ref[:1000], commit_sha=commit_sha, message=message,
        content_hash=content_hash, file_count=len(manifest), total_size=sum(m["size"] for m in manifest),
        storage_path=str(destination), manifest_json=json.dumps(manifest), config_json=json.dumps(config),
        config_error=config_error, requirements_text=requirements_text,
        requirements_hash=vs.hashlib.sha256(requirements_text.encode()).hexdigest() if requirements_text else None,
        changes_json=json.dumps(changes),
    )
    db.add(version)
    if source_type == "github" and not project.repository_url:
        project.repository_url = source_ref
    db.commit()
    db.refresh(version)
    return version, False


def version_from_zip(db: Session, project: Project, file: UploadFile, message: str) -> tuple[ProjectVersion, bool]:
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(400, "Only .zip uploads are supported")
    staging = vs.new_staging_dir()
    try:
        archive = staging / "upload.zip"
        vs.save_upload(file.file, archive)
        root = vs.safe_extract_zip(archive, staging / "src")
        return create_version_from_directory(db, project, root, "zip", Path(file.filename).name, None, message)
    except vs.VersioningError as error:
        raise HTTPException(400, str(error))
    finally:
        file.file.close()
        shutil.rmtree(staging, ignore_errors=True)


def version_from_github(db: Session, project: Project, url: str, branch: str | None, message: str) -> tuple[ProjectVersion, bool]:
    staging = vs.new_staging_dir()
    try:
        commit = vs.clone_github(url, staging / "src", branch)
        return create_version_from_directory(db, project, staging / "src", "github", vs.validate_github_url(url).removesuffix(".git"), commit, message)
    except vs.VersioningError as error:
        raise HTTPException(400, str(error))
    finally:
        shutil.rmtree(staging, ignore_errors=True, onerror=_force_remove)


def _force_remove(func_, path, _exc):  # git pack files are read-only on Windows
    import os
    import stat

    try:
        os.chmod(path, stat.S_IWRITE)
        func_(path)
    except OSError:
        pass


def version_inputs(db: Session, project: Project, version: ProjectVersion) -> list[dict[str, Any]]:
    """Data files this version needs, and where each one comes from:
    in_version (shipped in the snapshot), provided (an uploaded project dataset) or missing."""
    items = vs.detect_inputs(Path(version.storage_path), _loads(version.manifest_json, []), _loads(version.config_json, {}))
    for item in items:
        item["dataset"] = None
        if item["in_version"]:
            item["status"] = "in_version"
            continue
        dataset, current = input_dataset(db, project.id, item["path"])
        item["status"] = "provided" if current else "missing"
        if dataset is not None:
            item["dataset"] = {"id": dataset.id, "name": dataset.name, "version_id": current.id if current else None,
                               "version_number": current.version_number if current else None,
                               "content_hash": current.content_hash if current else None,
                               "rows": current.row_count if current else None, "file_size": current.file_size if current else None,
                               "created_at": current.created_at if current else None}
    return items


def missing_inputs(db: Session, project: Project, version: ProjectVersion) -> list[str]:
    return [item["path"] for item in version_inputs(db, project, version) if item["status"] == "missing"]


def start_execution(db: Session, project: Project, version: ProjectVersion, allow_missing: bool = False) -> ExecutionJob:
    from .execution.queue import enqueue_execution

    if version.config_error:
        raise HTTPException(400, f"Version V{version.version_number} cannot run: {version.config_error}")
    missing = [] if allow_missing else missing_inputs(db, project, version)
    if missing:
        raise HTTPException(409, {"message": f"V{version.version_number} needs data that is not in the project yet: {', '.join(missing)}. Upload it, then run.",
                                  "missing_inputs": missing})
    job = ExecutionJob(project_id=project.id, project_version_id=version.id, source_type=version.source_type,
                       source_url=version.source_ref, status="queued", commit_sha=version.commit_sha, logs="")
    db.add(job)
    db.commit()
    db.refresh(job)
    try:
        _mode, queue_id = enqueue_execution(job.id)
        job.queue_job_id = queue_id
        db.commit()
    except Exception as error:
        job.status = "failed"
        job.error_message = f"Could not queue execution: {error}"
        db.commit()
        raise HTTPException(503, "Could not queue execution job")
    db.refresh(job)
    return job


# --------------------------------------------------------------------------- endpoints

@router.get("/projects/{project_id}/versions")
def list_versions(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = owned(db, project_id, user)
    versions = db.scalars(select(ProjectVersion).where(ProjectVersion.project_id == project.id).order_by(ProjectVersion.version_number.desc())).all()
    return [version_out(db, v) for v in versions]


@router.post("/projects/{project_id}/versions/upload")
def upload_version(project_id: int, file: UploadFile = File(...), message: str = Form(default=""), run: bool = Form(default=False),
                   db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = owned(db, project_id, user)
    version, duplicate = version_from_zip(db, project, file, message)
    return _created(db, project, version, duplicate, run)


@router.post("/projects/{project_id}/versions/github")
def github_version(project_id: int, payload: GitHubVersionCreate, run: bool = False, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = owned(db, project_id, user)
    version, duplicate = version_from_github(db, project, payload.url, payload.branch, payload.message)
    return _created(db, project, version, duplicate, run)


def _created(db: Session, project: Project, version: ProjectVersion, duplicate: bool, run: bool) -> dict[str, Any]:
    """Response for a new/duplicate version. "Run after upload" is skipped (not failed) when the version
    needs data the project doesn't have yet; the client then asks the user for it."""
    missing = missing_inputs(db, project, version)
    # a configuration error still raises its usual 400 from start_execution
    execution = start_execution(db, project, version) if run and (version.config_error or not missing) else None
    return {"version": version_out(db, version, detail=True), "duplicate": duplicate,
            "execution": execution_out(db, execution) if execution else None, "missing_inputs": missing}


@router.get("/projects/{project_id}/versions/compare")
def compare_versions(project_id: int, base: int, target: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = owned(db, project_id, user)
    a, b = owned_version(db, project, base), owned_version(db, project, target)
    manifest_a, manifest_b = _loads(a.manifest_json, []), _loads(b.manifest_json, [])
    files = vs.manifest_diff(manifest_a, manifest_b)
    for item in files["modified"]:
        item["diff"] = vs.text_diff(Path(a.storage_path) / item["path"], Path(b.storage_path) / item["path"], item["path"])

    def data_side(version: ProjectVersion, manifest: list[dict[str, Any]]) -> dict[str, Any]:
        job = db.scalar(select(ExecutionJob).where(ExecutionJob.project_version_id == version.id, ExecutionJob.status == "completed").order_by(ExecutionJob.id.desc()))
        if job is None:
            job = db.scalar(select(ExecutionJob).where(ExecutionJob.project_version_id == version.id).order_by(ExecutionJob.id.desc()))
        detail = execution_out(db, job, detail=True) if job else None
        if detail:
            detail.pop("logs", None)
            detail["environment"] = {k: v for k, v in detail["environment"].items() if k != "packages"} | {"package_count": len(detail["environment"].get("packages", []))}
        return {"version": version_out(db, version), "data_files": vs.data_files(manifest), "execution": detail,
                "execution_history": [execution_out(db, e) for e in db.scalars(select(ExecutionJob).where(ExecutionJob.project_version_id == version.id).order_by(ExecutionJob.id.desc())).all()]}

    side_a, side_b = data_side(a, manifest_a), data_side(b, manifest_b)
    data_a = {d["path"]: d for d in side_a["data_files"]}
    data_b = {d["path"]: d for d in side_b["data_files"]}
    dataset_changes = [{"path": p, "status": "added" if p not in data_a else "deleted" if p not in data_b else "modified" if data_a[p]["sha256"] != data_b[p]["sha256"] else "unchanged",
                        "base_hash": data_a.get(p, {}).get("sha256"), "target_hash": data_b.get(p, {}).get("sha256"),
                        "base_size": data_a.get(p, {}).get("size"), "target_size": data_b.get(p, {}).get("size")} for p in sorted(data_a.keys() | data_b.keys())]

    metrics_a = ((side_a["execution"] or {}).get("run") or {}).get("metrics", {})
    metrics_b = ((side_b["execution"] or {}).get("run") or {}).get("metrics", {})
    metric_rows = [{"key": k, "base": metrics_a.get(k), "target": metrics_b.get(k),
                    "delta": (metrics_b[k] - metrics_a[k]) if k in metrics_a and k in metrics_b else None} for k in sorted(metrics_a.keys() | metrics_b.keys())]
    params_a = ((side_a["execution"] or {}).get("run") or {}).get("params", {})
    params_b = ((side_b["execution"] or {}).get("run") or {}).get("params", {})
    param_rows = [{"key": k, "base": params_a.get(k), "target": params_b.get(k), "changed": params_a.get(k) != params_b.get(k)} for k in sorted(params_a.keys() | params_b.keys())]

    return {
        "base": side_a,
        "target": side_b,
        "files": files,
        "dependencies": vs.dependency_diff(a.requirements_text or "", b.requirements_text or ""),
        "config": vs.config_diff(_loads(a.config_json, {}), _loads(b.config_json, {})),
        "datasets": dataset_changes,
        "metrics": metric_rows,
        "params": param_rows,
    }


@router.get("/projects/{project_id}/versions/{version_id}")
def get_version(project_id: int, version_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = owned(db, project_id, user)
    return version_out(db, owned_version(db, project, version_id), detail=True)


@router.get("/projects/{project_id}/versions/{version_id}/files")
def get_version_file(project_id: int, version_id: int, path: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = owned(db, project_id, user)
    version = owned_version(db, project, version_id)
    if path not in {m["path"] for m in _loads(version.manifest_json, [])}:
        raise HTTPException(404, "File not found in this version")
    root = Path(version.storage_path).resolve()
    target = (root / path).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise HTTPException(404, "File not found in this version")
    if target.stat().st_size > 512 * 1024:
        return {"path": path, "content": None, "truncated": True, "binary": False}
    try:
        return {"path": path, "content": target.read_text(encoding="utf-8"), "truncated": False, "binary": False}
    except UnicodeDecodeError:
        return {"path": path, "content": None, "truncated": False, "binary": True}


@router.post("/projects/{project_id}/versions/{version_id}/executions")
def execute_version(project_id: int, version_id: int, allow_missing: bool = False, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = owned(db, project_id, user)
    version = owned_version(db, project, version_id)
    return execution_out(db, start_execution(db, project, version, allow_missing=allow_missing))


@router.get("/projects/{project_id}/versions/{version_id}/inputs")
def get_version_inputs(project_id: int, version_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = owned(db, project_id, user)
    return version_inputs(db, project, owned_version(db, project, version_id))


@router.post("/projects/{project_id}/versions/{version_id}/inputs")
def provide_version_input(project_id: int, version_id: int, path: str = Form(...), file: UploadFile = File(...),
                          db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Upload the data file a version needs. It is stored as a fingerprinted version of the project dataset
    named after the path, and copied into the workspace at that path before every run."""
    from .routers_data import upload_dataset

    project = owned(db, project_id, user)
    version = owned_version(db, project, version_id)
    clean = vs.clean_input_path(path)
    if clean is None:
        raise HTTPException(400, "Path must be a relative data file inside the project (e.g. data/train.csv)")
    if clean in {m["path"] for m in _loads(version.manifest_json, [])}:
        raise HTTPException(400, f"{clean} is already part of V{version.version_number}")
    upload_dataset(project.id, file, name=clean, change_summary=f"Provided as {clean} for V{version.version_number}", db=db, user=user)
    return version_inputs(db, project, version)


@router.get("/projects/{project_id}/executions")
def list_executions(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = owned(db, project_id, user)
    jobs = db.scalars(select(ExecutionJob).where(ExecutionJob.project_id == project.id).order_by(ExecutionJob.id.desc())).all()
    return [execution_out(db, j) for j in jobs]


@router.get("/projects/{project_id}/executions/{execution_id}")
def get_execution(project_id: int, execution_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = owned(db, project_id, user)
    job = db.get(ExecutionJob, execution_id)
    if job is None or job.project_id != project.id:
        raise HTTPException(404, "Execution not found")
    return execution_out(db, job, detail=True)


@router.get("/runs/{run_id}/execution")
def execution_for_run(run_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    run = db.get(TrainingRun, run_id)
    if run is None or db.get(Project, run.project_id).user_id != user.id:
        raise HTTPException(404, "Run not found")
    job = db.scalar(select(ExecutionJob).where(ExecutionJob.run_id == run.id))
    if job is None:
        raise HTTPException(404, "Run was not produced by a DataTrace execution")
    return execution_out(db, job, detail=True)
