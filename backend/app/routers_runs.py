import json
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from .auth import get_current_user
from .database import get_db
from .models import DatasetVersion, Project, RunMetric, RunParameter, TrainingRun, User
from .schemas import MetricCreate, ParameterCreate, RunComplete, RunCreate, RunOut
from .services import add_lineage, project_for_user
router = APIRouter(prefix="/api", tags=["runs"])

def own_run(db, run_id, user):
    run = db.get(TrainingRun, run_id)
    if not run or db.get(Project, run.project_id).user_id != user.id: raise HTTPException(404, "Run not found")
    return run

def owned_dataset_version(db, version_id, project_id):
    from .models import Dataset
    version = db.get(DatasetVersion, version_id)
    dataset = db.get(Dataset, version.dataset_id) if version else None
    if not version or not dataset or dataset.project_id != project_id: raise HTTPException(404, "Dataset version not found")
    return version

def output(run):
    return RunOut.model_validate({"id": run.id, "project_id": run.project_id, "dataset_version_id": run.dataset_version_id, "run_name": run.run_name, "status": run.status, "start_time": run.start_time, "end_time": run.end_time, "git_commit": run.git_commit, "entrypoint": run.entrypoint, "created_at": run.created_at, "project_version_id": run.project_version_id, "execution_job_id": run.execution_job_id, "parameters": [{"key": p.key, "value": p.value} for p in run.parameters], "metrics": [{"key": m.key, "value": m.value, "step": m.step, "timestamp": m.timestamp} for m in run.metrics]})

@router.post("/projects/{project_id}/runs", response_model=RunOut)
def start(project_id: int, payload: RunCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try: project_for_user(db, project_id, user.id)
    except ValueError: raise HTTPException(404, "Project not found")
    if payload.dataset_version_id: owned_dataset_version(db, payload.dataset_version_id, project_id)
    run = TrainingRun(project_id=project_id, **payload.model_dump(exclude={"start_time"}), start_time=payload.start_time or datetime.now(timezone.utc)); db.add(run); db.flush()
    if run.dataset_version_id: add_lineage(db, project_id, "dataset_version", run.dataset_version_id, "training_run", run.id, "used_by")
    db.commit(); db.refresh(run); return output(run)
@router.get("/projects/{project_id}/runs", response_model=list[RunOut])
def list_runs(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try: project_for_user(db, project_id, user.id)
    except ValueError: raise HTTPException(404, "Project not found")
    return [output(run) for run in db.scalars(select(TrainingRun).where(TrainingRun.project_id == project_id).order_by(TrainingRun.created_at.desc()))]
@router.get("/runs/{run_id}", response_model=RunOut)
def get_run(run_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)): return output(own_run(db, run_id, user))
@router.patch("/runs/{run_id}", response_model=RunOut)
def update_run(run_id: int, payload: dict, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    run = own_run(db, run_id, user)
    if "dataset_version_id" in payload:
        run.dataset_version_id = owned_dataset_version(db, int(payload["dataset_version_id"]), run.project_id).id
        add_lineage(db, run.project_id, "dataset_version", run.dataset_version_id, "training_run", run.id, "used_by")
    db.commit(); db.refresh(run); return output(run)
@router.post("/runs/{run_id}/parameters", response_model=RunOut)
def parameter(run_id: int, payload: ParameterCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    run = own_run(db, run_id, user); run.parameters.append(RunParameter(key=payload.key, value=json.dumps(payload.value))); db.commit(); db.refresh(run); return output(run)
@router.post("/runs/{run_id}/metrics", response_model=RunOut)
def metric(run_id: int, payload: MetricCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    run = own_run(db, run_id, user); run.metrics.append(RunMetric(key=payload.key, value=payload.value, step=payload.step, timestamp=payload.timestamp or datetime.now(timezone.utc))); db.commit(); db.refresh(run); return output(run)
@router.post("/runs/{run_id}/complete", response_model=RunOut)
def complete(run_id: int, payload: RunComplete, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    run = own_run(db, run_id, user); run.status = payload.status; run.end_time = datetime.now(timezone.utc); db.commit(); db.refresh(run); return output(run)
