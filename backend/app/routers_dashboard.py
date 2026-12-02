"""Workspace dashboard: one aggregated, user-scoped payload.

Everything is derived from stored records (projects, project versions,
executions, training runs, dataset versions, model versions); nothing is
synthesised. Only projects owned by the authenticated user are included.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import get_current_user
from .database import get_db
from .models import Dataset, DatasetVersion, ExecutionJob, Model, ModelVersion, Project, ProjectVersion, TrainingRun, User

router = APIRouter(prefix="/api", tags=["dashboard"])

# Preferred order when choosing a project's headline metric; otherwise the first reported one.
METRIC_PRIORITY = ["accuracy", "f1", "f1_score", "roc_auc", "auc", "r2", "rmse", "mae", "mse", "precision", "recall", "loss"]
SUCCESS = {"completed", "success", "succeeded", "finished"}
FAILURE = {"failed", "error", "crashed"}


def utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def iso(value: datetime | None) -> str | None:
    value = utc(value)
    return value.isoformat() if value else None


def outcome(status: str | None) -> str:
    s = (status or "").lower()
    return "succeeded" if s in SUCCESS else "failed" if s in FAILURE else "running" if s in {"running", "queued"} else s or "unknown"


def headline(metrics: dict[str, float]) -> dict[str, Any] | None:
    if not metrics:
        return None
    lowered = {k.lower(): k for k in metrics}
    key = next((lowered[k] for k in METRIC_PRIORITY if k in lowered), next(iter(metrics)))
    return {"key": key, "value": metrics[key]}


def run_metrics(run: TrainingRun) -> dict[str, float]:
    return {m.key: m.value for m in run.metrics if m.step is None}


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    now = datetime.now(timezone.utc)
    week_ago = now - timedelta(days=7)
    projects = db.scalars(select(Project).where(Project.user_id == user.id)).all()
    project_ids = [p.id for p in projects]
    names = {p.id: p.name for p in projects}

    if project_ids:
        versions = db.scalars(select(ProjectVersion).where(ProjectVersion.project_id.in_(project_ids))).all()
        jobs = db.scalars(select(ExecutionJob).where(ExecutionJob.project_id.in_(project_ids))).all()
        runs = db.scalars(select(TrainingRun).where(TrainingRun.project_id.in_(project_ids))).all()
        datasets = {d.id: d for d in db.scalars(select(Dataset).where(Dataset.project_id.in_(project_ids)))}
        dataset_versions = db.scalars(select(DatasetVersion).where(DatasetVersion.dataset_id.in_(list(datasets)))).all() if datasets else []
        models = {m.id: m for m in db.scalars(select(Model).where(Model.project_id.in_(project_ids)))}
        model_versions = db.scalars(select(ModelVersion).where(ModelVersion.model_id.in_(list(models)))).all() if models else []
    else:
        versions, jobs, runs, dataset_versions, model_versions, datasets, models = [], [], [], [], [], {}, {}

    version_by_id = {v.id: v for v in versions}
    run_by_id = {r.id: r for r in runs}
    job_by_run = {j.run_id: j for j in jobs if j.run_id}

    # ---------------------------------------------------------------- summary
    def run_time(r: TrainingRun) -> datetime | None:
        return utc(r.start_time or r.created_at)

    recent_runs = [r for r in runs if (run_time(r) or now) >= week_ago]
    active_jobs = [j for j in jobs if j.status in ("queued", "running")]
    summary = {
        "projects": len(projects),
        "runs_total": len(runs),
        "runs_this_week": len(recent_runs),
        "succeeded": sum(outcome(r.status) == "succeeded" for r in runs),
        "succeeded_this_week": sum(outcome(r.status) == "succeeded" for r in recent_runs),
        "failed": sum(outcome(r.status) == "failed" for r in runs),
        "failed_this_week": sum(outcome(r.status) == "failed" for r in recent_runs),
        "running": len(active_jobs),
    }

    # ---------------------------------------------------------------- project cards
    cards = []
    for project in projects:
        p_versions = sorted((v for v in versions if v.project_id == project.id), key=lambda v: v.version_number)
        p_runs = sorted((r for r in runs if r.project_id == project.id), key=lambda r: run_time(r) or now)
        p_jobs = sorted((j for j in jobs if j.project_id == project.id), key=lambda j: j.id)
        latest_version = p_versions[-1] if p_versions else None
        latest_job = p_jobs[-1] if p_jobs else None
        latest_run = p_runs[-1] if p_runs else None
        last_success = next((r for r in reversed(p_runs) if outcome(r.status) == "succeeded" and run_metrics(r)), None)

        if latest_job and (latest_run is None or latest_job.run_id != latest_run.id and utc(latest_job.created_at) >= (run_time(latest_run) or now)):
            latest_status = {"status": outcome(latest_job.status), "at": iso(latest_job.completed_at or latest_job.started_at or latest_job.created_at),
                             "version_number": version_by_id[latest_job.project_version_id].version_number if latest_job.project_version_id in version_by_id else None,
                             "execution_id": latest_job.id, "run_id": latest_job.run_id, "error": (latest_job.error_message or "").splitlines()[0][:200] if latest_job.error_message else None}
        elif latest_run:
            job = job_by_run.get(latest_run.id)
            v = version_by_id.get(latest_run.project_version_id) if latest_run.project_version_id else None
            latest_status = {"status": outcome(latest_run.status), "at": iso(latest_run.end_time or run_time(latest_run)), "version_number": v.version_number if v else None,
                             "execution_id": job.id if job else None, "run_id": latest_run.id,
                             "error": (job.error_message or "").splitlines()[0][:200] if job and job.error_message else None}
        else:
            latest_status = None

        result = None
        if last_success:
            v = version_by_id.get(last_success.project_version_id) if last_success.project_version_id else None
            result = {**headline(run_metrics(last_success)), "run_id": last_success.id, "version_number": v.version_number if v else None, "at": iso(run_time(last_success))}

        timestamps = [utc(project.created_at), utc(project.updated_at)]
        timestamps += [utc(v.created_at) for v in p_versions]
        timestamps += [utc(j.completed_at or j.started_at or j.created_at) for j in p_jobs]
        timestamps += [run_time(r) for r in p_runs]
        cards.append({
            "id": project.id, "name": project.name, "description": project.description or "",
            "created_at": iso(project.created_at),
            "last_activity": iso(max(t for t in timestamps if t)),
            "version_count": len(p_versions), "run_count": len(p_runs),
            "latest_version": {"id": latest_version.id, "version_number": latest_version.version_number, "created_at": iso(latest_version.created_at),
                               "message": latest_version.message, "runnable": latest_version.config_error is None} if latest_version else None,
            "latest_status": latest_status,
            "latest_result": result,
        })
    cards.sort(key=lambda c: c["last_activity"] or "", reverse=True)

    # ---------------------------------------------------------------- activity feed
    events: list[dict[str, Any]] = []

    def event(kind: str, at: datetime | None, project_id: int, title: str, detail: str = "", status: str = "info", link: dict[str, Any] | None = None) -> None:
        if at is None:
            return
        events.append({"id": f"{kind}:{len(events)}", "kind": kind, "at": iso(at), "project_id": project_id, "project_name": names.get(project_id, ""),
                       "title": title, "detail": detail, "status": status, "link": link or {"type": "project", "project_id": project_id}})

    for p in projects:
        event("project_created", p.created_at, p.id, "Project created")
    for v in versions:
        source = "GitHub" if v.source_type == "github" else "ZIP upload"
        change = "" if v.parent_version_id is None else (_change_text(v) or "")
        event("version_created", v.created_at, v.project_id, f"New project version · Version {v.version_number}",
              " · ".join(x for x in [source, change, v.message] if x), "info", {"type": "version", "project_id": v.project_id, "version_id": v.id})
    for j in jobs:
        v = version_by_id.get(j.project_version_id) if j.project_version_id else None
        label = f"Version {v.version_number}" if v else "Experiment"
        link = {"type": "execution", "project_id": j.project_id, "execution_id": j.id} if j.project_version_id else ({"type": "run", "run_id": j.run_id} if j.run_id else None)
        if j.status in ("queued", "running"):
            event("execution_started", j.started_at or j.created_at, j.project_id, f"Experiment {'started' if j.status == 'running' else 'queued'} · {label}", "", "running", link)
        elif j.status == "completed":
            run = run_by_id.get(j.run_id) if j.run_id else None
            metric = headline(run_metrics(run)) if run else None
            if link and metric:
                link = {**link, "metric": metric}
            event("execution_succeeded", j.completed_at or j.created_at, j.project_id, f"Experiment completed successfully · {label}", "", "succeeded", link)
        elif j.status == "failed":
            first_line = (j.error_message or "").strip().splitlines()[0][:160] if j.error_message else ""
            event("execution_failed", j.completed_at or j.created_at, j.project_id, f"Experiment failed · {label}", first_line, "failed", link)
    for r in runs:  # runs logged through the SDK (no execution job)
        if r.id in job_by_run:
            continue
        metric = headline(run_metrics(r))
        state = outcome(r.status)
        verb = "completed successfully" if state == "succeeded" else "failed" if state == "failed" else "logged"
        event("run_logged", r.end_time or run_time(r), r.project_id, f"Experiment {verb} · {r.run_name}", "Logged with the Python SDK", state,
              {"type": "run", "run_id": r.id, **({"metric": metric} if metric else {})})
    for dv in dataset_versions:
        d = datasets[dv.dataset_id]
        rows = f"{dv.row_count:,} rows" if dv.row_count is not None else ""
        title = "New dataset" if dv.version_number == 1 else "New dataset version"
        event("dataset_version_created", dv.created_at, d.project_id, f"{title} · {Path(d.name).name} v{dv.version_number}",
              " · ".join(x for x in [rows, dv.change_summary if dv.version_number > 1 else ""] if x), "info", {"type": "dataset", "dataset_id": d.id})
    for mv in model_versions:
        m = models[mv.model_id]
        title = f"Model registered · {m.name}" if mv.version_number == 1 else f"New model version · {m.name} v{mv.version_number}"
        metric = headline({k: float(v) for k, v in _json(mv.metrics_json).items() if isinstance(v, (int, float))})
        event("model_registered", mv.created_at, m.project_id, title, mv.model_type or "", "info",
              {"type": "model", "model_id": m.id, **({"metric": metric} if metric else {})})

    events.sort(key=lambda e: e["at"] or "", reverse=True)

    # ---------------------------------------------------------------- needs attention
    failures = []
    for j in sorted((j for j in jobs if j.status == "failed" and j.project_version_id), key=lambda j: j.id, reverse=True):
        v = version_by_id.get(j.project_version_id)
        later_success = any(o.project_id == j.project_id and o.status == "completed" and o.id > j.id for o in jobs)
        if later_success:
            continue  # a newer run of the project succeeded; not actionable any more
        failures.append({"project_id": j.project_id, "project_name": names.get(j.project_id, ""), "execution_id": j.id,
                         "version_number": v.version_number if v else None, "at": iso(j.completed_at or j.created_at),
                         "error": (j.error_message or "Execution failed").strip().splitlines()[0][:200]})

    return {"user": {"name": user.name}, "summary": summary, "projects": cards, "activity": events[:40], "attention": failures[:5]}


def _json(value: str | None) -> dict:
    import json

    try:
        data = json.loads(value or "{}")
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def _change_text(version: ProjectVersion) -> str:
    changes = _json(version.changes_json)
    files = changes.get("files", {})
    parts = [f"{len(files.get(k, []))} {k}" for k in ("added", "modified", "deleted") if files.get(k)]
    return ("files: " + ", ".join(parts)) if parts else ""
