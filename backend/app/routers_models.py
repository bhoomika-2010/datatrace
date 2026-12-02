import json
import secrets
import shutil
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from .auth import get_current_user
from .database import get_db
from .models import Dataset, DatasetVersion, Model, ModelVersion, Project, TrainingRun, User
from .schemas import ModelCreate, ModelOut, ModelVersionOut
from .services import add_lineage, fingerprint, project_for_user
from .versioning import ARTIFACTS_ROOT, STAGING_ROOT, STORAGE_ROOT, VersioningError, save_upload
router = APIRouter(prefix="/api", tags=["models"])
MODEL_STORE = ARTIFACTS_ROOT / "models"


def stored_artifact(v: ModelVersion) -> Path | None:
    """The artifact file if it is held in DataTrace storage (uploaded, or collected from an execution)."""
    if not v.artifact_path:
        return None
    path = Path(v.artifact_path).expanduser().resolve()
    try:
        path.relative_to(STORAGE_ROOT)
    except ValueError:
        return None  # a path on the client's machine, recorded for reference only
    return path if path.is_file() else None


def version_out(v, run_dataset: dict[int, int | None] | None = None, created: bool | None = None):
    dataset_version_id = v.dataset_version_id or (run_dataset or {}).get(v.run_id) if v.run_id else v.dataset_version_id
    return ModelVersionOut.model_validate({
        "id": v.id,
        "model_id": v.model_id,
        "run_id": v.run_id,
        "version_number": v.version_number,
        "artifact_path": v.artifact_path,
        "metrics_json": json.loads(v.metrics_json or "{}"),
        "created_at": v.created_at,
        "dataset_version_id": dataset_version_id,
        "model_type": v.model_type,
        "config_json": json.loads(v.config_json or "{}"),
        "artifact_hash": v.artifact_hash,
        "artifact_stored": stored_artifact(v) is not None,
        "created_version": created,
    })


def model_out(db, m, created_version_id: int | None = None, created: bool | None = None):
    versions = sorted(m.versions, key=lambda v: v.version_number)
    run_ids = [v.run_id for v in versions if v.run_id]
    run_dataset = {r.id: r.dataset_version_id for r in db.scalars(select(TrainingRun).where(TrainingRun.id.in_(run_ids)))} if run_ids else {}
    return ModelOut.model_validate({"id": m.id, "project_id": m.project_id, "name": m.name, "created_at": m.created_at,
                                    "versions": [version_out(v, run_dataset, created if v.id == created_version_id else None) for v in versions]})


def own(db, project_id, user):
    try: return project_for_user(db, project_id, user.id)
    except ValueError: raise HTTPException(404, "Project not found")


def owned_model(db, model_id, user) -> Model:
    model = db.get(Model, model_id)
    if not model or db.get(Project, model.project_id).user_id != user.id: raise HTTPException(404, "Model not found")
    return model


def register_version(db: Session, project_id: int, payload: ModelCreate, artifact_file: Path | None = None) -> tuple[Model, ModelVersion, bool]:
    """Create the next version of a model, or return the existing one when the same run already
    registered the same artifact (makes SDK retries safe)."""
    run = None
    if payload.run_id:
        run = db.get(TrainingRun, payload.run_id)
        if not run or run.project_id != project_id: raise HTTPException(404, "Run not found in this project")
    dataset_version_id = payload.dataset_version_id or (run.dataset_version_id if run else None)
    if dataset_version_id:
        dv = db.get(DatasetVersion, dataset_version_id)
        if not dv or db.get(Dataset, dv.dataset_id).project_id != project_id: raise HTTPException(404, "Dataset version not found in this project")
    artifact_hash = payload.artifact_hash
    if artifact_file is not None:
        artifact_hash = fingerprint(str(artifact_file))[0]
    model = db.scalar(select(Model).where(Model.project_id == project_id, Model.name == payload.name))
    if not model: model = Model(project_id=project_id, name=payload.name); db.add(model); db.flush()
    metrics = json.dumps(payload.metrics_json, sort_keys=True)
    for existing in model.versions:
        same_artifact = artifact_hash and existing.artifact_hash == artifact_hash
        same_record = not artifact_hash and not existing.artifact_hash and existing.artifact_path == payload.artifact_path and json.dumps(json.loads(existing.metrics_json or "{}"), sort_keys=True) == metrics
        if existing.run_id == payload.run_id and (same_artifact or (payload.run_id and same_record)):
            return model, existing, False
    number = (db.scalar(select(func.max(ModelVersion.version_number)).where(ModelVersion.model_id == model.id)) or 0) + 1
    artifact_path = payload.artifact_path
    if artifact_file is not None:
        destination = MODEL_STORE / str(model.id) / f"v{number}" / artifact_file.name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(artifact_file, destination)
        artifact_path = str(destination.resolve())
    version = ModelVersion(model_id=model.id, run_id=payload.run_id, version_number=number, artifact_path=artifact_path, artifact_hash=artifact_hash,
                           metrics_json=json.dumps(payload.metrics_json), model_type=payload.model_type, config_json=json.dumps(payload.config_json),
                           dataset_version_id=dataset_version_id)
    db.add(version); db.flush()
    if payload.run_id: add_lineage(db, project_id, "training_run", payload.run_id, "model_version", version.id, "produced")
    return model, version, True


@router.get("/projects/{project_id}/models", response_model=list[ModelOut])
def list_models(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    own(db, project_id, user); return [model_out(db, m) for m in db.scalars(select(Model).where(Model.project_id == project_id))]


@router.post("/projects/{project_id}/models", response_model=ModelOut)
def create(project_id: int, payload: ModelCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    own(db, project_id, user)
    model, version, created = register_version(db, project_id, payload)
    db.commit(); db.refresh(model); return model_out(db, model, version.id, created)


@router.post("/projects/{project_id}/models/upload", response_model=ModelOut)
def upload(project_id: int, file: UploadFile = File(...), name: str = Form(...), run_id: int | None = Form(None), dataset_version_id: int | None = Form(None),
           model_type: str | None = Form(None), metrics: str = Form("{}"), config: str = Form("{}"), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Register a model version together with its artifact file, stored in DataTrace storage."""
    own(db, project_id, user)
    try:
        payload = ModelCreate(name=name, run_id=run_id, dataset_version_id=dataset_version_id, model_type=model_type or None,
                              metrics_json=json.loads(metrics or "{}"), config_json=json.loads(config or "{}"))
    except (ValueError, TypeError) as error:
        raise HTTPException(422, f"Invalid model metadata: {error}")
    staging = STAGING_ROOT / f"model-{secrets.token_hex(8)}"
    staging.mkdir(parents=True, exist_ok=True)
    try:
        artifact = staging / (Path(file.filename or "").name or "model.bin")
        save_upload(file.file, artifact)
        model, version, created = register_version(db, project_id, payload, artifact)
        db.commit()
    except VersioningError as error:
        db.rollback(); raise HTTPException(413, str(error))
    except OSError as error:
        db.rollback(); raise HTTPException(400, f"Could not store model artifact: {error}")
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    db.refresh(model); return model_out(db, model, version.id, created)


@router.get("/models/{model_id}", response_model=ModelOut)
def get(model_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return model_out(db, owned_model(db, model_id, user))


@router.get("/models/{model_id}/versions/{version_id}", response_model=ModelVersionOut)
def get_version(model_id: int, version_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    model = owned_model(db, model_id, user)
    version = db.get(ModelVersion, version_id)
    if not version or version.model_id != model.id: raise HTTPException(404, "Model version not found")
    run = db.get(TrainingRun, version.run_id) if version.run_id else None
    return version_out(version, {run.id: run.dataset_version_id} if run else None)


@router.get("/models/{model_id}/versions/{version_id}/artifact")
def download_artifact(model_id: int, version_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    model = owned_model(db, model_id, user)
    version = db.get(ModelVersion, version_id)
    if not version or version.model_id != model.id: raise HTTPException(404, "Model version not found")
    path = stored_artifact(version)
    if path is None: raise HTTPException(404, "No artifact file is stored for this model version")
    if version.artifact_hash and fingerprint(str(path))[0] != version.artifact_hash:
        raise HTTPException(409, "Stored artifact is corrupt: its SHA-256 no longer matches the recorded hash")
    return FileResponse(path, filename=path.name, headers={"X-Content-SHA256": version.artifact_hash or ""})
