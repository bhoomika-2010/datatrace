"""Project lineage graph.

Built from the actual foreign keys (TrainingRun.project_version_id,
TrainingRun.dataset_version_id, ModelVersion.run_id, parent_version_id) plus the
recorded LineageEdge rows. Every node is verified to belong to the requested
project, and every entity appears exactly once.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import get_current_user
from .database import get_db
from .models import Dataset, DatasetVersion, ExecutionJob, LineageEdge, Model, ModelVersion, ProjectVersion, TrainingRun, User
from .services import project_for_user

router = APIRouter(prefix="/api", tags=["lineage"])


def _loads(value: str | None, default: Any) -> Any:
    try:
        return json.loads(value) if value else default
    except json.JSONDecodeError:
        return default


def _iso(value) -> str | None:
    return value.isoformat() if value else None


@router.get("/projects/{project_id}/lineage")
def lineage(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        project = project_for_user(db, project_id, user.id)
    except ValueError:
        raise HTTPException(404, "Project not found")

    nodes: dict[str, dict[str, Any]] = {}
    edges: dict[tuple[str, str, str], dict[str, Any]] = {}

    def add_edge(source: str, target: str, relationship: str, kind: str = "flow") -> None:
        if source in nodes and target in nodes and source != target:
            edges.setdefault((source, target, relationship), {"id": f"{source}->{target}:{relationship}", "source": source, "target": target, "relationship": relationship, "kind": kind})

    # ---- project versions
    versions = db.scalars(select(ProjectVersion).where(ProjectVersion.project_id == project.id)).all()
    for v in versions:
        config = _loads(v.config_json, {})
        nodes[f"project_version:{v.id}"] = {
            "id": f"project_version:{v.id}", "type": "project_version", "entity_id": v.id,
            "title": f"Project V{v.version_number}", "subtitle": v.message or (v.source_ref.rsplit("/", 1)[-1] if v.source_ref else v.source_type),
            "status": None, "created_at": _iso(v.created_at), "metrics": {},
            "details": {"Version": f"V{v.version_number}", "Source": v.source_type.upper(), "Origin": v.source_ref, "Commit": v.commit_sha or "—",
                        "Files": v.file_count, "Entrypoint": config.get("entrypoint") or "—", "Python": config.get("python_version") or "—",
                        "Snapshot hash": v.content_hash, "Note": v.message or "—"},
        }
    for v in versions:
        if v.parent_version_id:
            add_edge(f"project_version:{v.parent_version_id}", f"project_version:{v.id}", "next version", "history")

    # ---- dataset versions (only datasets of this project)
    datasets = {d.id: d for d in db.scalars(select(Dataset).where(Dataset.project_id == project.id))}
    dataset_versions = db.scalars(select(DatasetVersion).where(DatasetVersion.dataset_id.in_(datasets.keys()))).all() if datasets else []
    for dv in dataset_versions:
        dataset = datasets[dv.dataset_id]
        name = Path(dataset.name).name or dataset.name
        nodes[f"dataset_version:{dv.id}"] = {
            "id": f"dataset_version:{dv.id}", "type": "dataset_version", "entity_id": dv.id, "dataset_id": dataset.id,
            "title": f"{name} v{dv.version_number}",
            "subtitle": " · ".join(x for x in [f"{dv.row_count:,} rows" if dv.row_count is not None else "", f"{dv.column_count} cols" if dv.column_count is not None else ""] if x) or dv.change_summary or "",
            "status": None, "created_at": _iso(dv.created_at), "metrics": {},
            "details": {"Dataset": dataset.name, "Version": f"v{dv.version_number}", "Rows": dv.row_count if dv.row_count is not None else "—",
                        "Columns": dv.column_count if dv.column_count is not None else "—", "Change": dv.change_summary or "—", "Content hash": dv.content_hash},
        }
    for dv in dataset_versions:
        if dv.parent_version_id:
            add_edge(f"dataset_version:{dv.parent_version_id}", f"dataset_version:{dv.id}", "next version", "history")

    # ---- training runs
    runs = db.scalars(select(TrainingRun).where(TrainingRun.project_id == project.id)).all()
    jobs = {j.run_id: j for j in db.scalars(select(ExecutionJob).where(ExecutionJob.project_id == project.id, ExecutionJob.run_id.is_not(None)))}
    for run in runs:
        job = jobs.get(run.id)
        metrics = {m.key: m.value for m in run.metrics if m.step is None}
        version = next((v for v in versions if v.id == run.project_version_id), None)
        nodes[f"training_run:{run.id}"] = {
            "id": f"training_run:{run.id}", "type": "training_run", "entity_id": run.id,
            "title": f"Run #{run.id}", "subtitle": f"V{version.version_number} · execution #{job.id}" if version and job else run.run_name,
            "status": run.status, "created_at": _iso(run.start_time or run.created_at), "metrics": metrics,
            "execution_id": job.id if job else None,
            "duration_seconds": job.duration_seconds if job else (round((run.end_time - run.start_time).total_seconds(), 2) if run.end_time and run.start_time else None),
            "details": {"Name": run.run_name, "Status": run.status, "Entrypoint": run.entrypoint or "—", "Code version": run.git_commit or "—",
                        **{f"param: {p.key}": _loads(p.value, p.value) for p in run.parameters}},
        }
        if run.project_version_id:
            add_edge(f"project_version:{run.project_version_id}", f"training_run:{run.id}", "code")
        if run.dataset_version_id:
            add_edge(f"dataset_version:{run.dataset_version_id}", f"training_run:{run.id}", "trained on")

    # ---- models (only models of this project)
    models = {m.id: m for m in db.scalars(select(Model).where(Model.project_id == project.id))}
    model_versions = db.scalars(select(ModelVersion).where(ModelVersion.model_id.in_(models.keys()))).all() if models else []
    for mv in model_versions:
        model = models[mv.model_id]
        artifact = Path(mv.artifact_path).name if mv.artifact_path else None
        nodes[f"model_version:{mv.id}"] = {
            "id": f"model_version:{mv.id}", "type": "model_version", "entity_id": mv.id, "model_id": model.id,
            "title": f"{model.name} v{mv.version_number}", "subtitle": " · ".join(x for x in [mv.model_type or "", artifact or ""] if x) or "model",
            "status": None, "created_at": _iso(mv.created_at), "metrics": _loads(mv.metrics_json, {}),
            "details": {"Model": model.name, "Version": f"v{mv.version_number}", "Type": mv.model_type or "—", "Artifact file": artifact or "—",
                        "Artifact hash": mv.artifact_hash or "—",
                        **{f"config: {k}": v for k, v in _loads(mv.config_json, {}).items() if k != "features"}},
        }
        if mv.run_id:
            add_edge(f"training_run:{mv.run_id}", f"model_version:{mv.id}", "produced")

    # ---- recorded lineage edges (e.g. a run using several datasets); only if both ends belong here
    names = {"used_by": "trained on", "executed_as": "code", "produced": "produced"}
    for edge in db.scalars(select(LineageEdge).where(LineageEdge.project_id == project.id)):
        add_edge(f"{edge.source_type}:{edge.source_id}", f"{edge.target_type}:{edge.target_id}", names.get(edge.relationship, edge.relationship))

    return {"project": {"id": project.id, "name": project.name}, "nodes": list(nodes.values()), "edges": list(edges.values())}
