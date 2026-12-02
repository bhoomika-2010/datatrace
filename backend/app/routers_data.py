import json
import os
import secrets
import shutil
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from .auth import get_current_user
from .database import get_db
from .models import Dataset, DatasetVersion, Project, User
from .schemas import CompareOut, CompareRequest, DatasetCreate, DatasetDetail, DatasetOut, DatasetVersionOut, RestoreRequest
from .services import create_dataset_version, data_root, fingerprint, project_for_user, snapshot_is_valid
from .versioning import STAGING_ROOT, VersioningError, save_upload
router = APIRouter(prefix="/api", tags=["datasets"])

def own_project(db, project_id, user):
    try: return project_for_user(db, project_id, user.id)
    except ValueError: raise HTTPException(404, "Project not found")

def to_version(v):
    return DatasetVersionOut.model_validate({"id": v.id, "dataset_id": v.dataset_id, "version_number": v.version_number, "content_hash": v.content_hash, "row_count": v.row_count, "column_count": v.column_count, "file_size": v.file_size, "schema_json": json.loads(v.schema_json or "{}"), "parent_version_id": v.parent_version_id, "storage_path": v.storage_path, "snapshot_available": bool(v.storage_path) and Path(v.storage_path).is_file(), "change_summary": v.change_summary, "created_at": v.created_at})

def to_dataset(d): return DatasetOut.model_validate({"id": d.id, "project_id": d.project_id, "name": d.name, "path": d.path, "current_version_id": d.current_version_id, "created_at": d.created_at, "current_version": to_version(d.current_version) if d.current_version else None})

@router.get("/projects/{project_id}/datasets", response_model=list[DatasetOut])
def list_datasets(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    own_project(db, project_id, user); return [to_dataset(d) for d in db.scalars(select(Dataset).where(Dataset.project_id == project_id))]
@router.post("/projects/{project_id}/datasets", response_model=DatasetDetail)
def create_dataset(project_id: int, payload: DatasetCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    own_project(db, project_id, user); dataset = db.scalar(select(Dataset).where(Dataset.project_id == project_id, Dataset.name == payload.name))
    if not dataset: dataset = Dataset(project_id=project_id, name=payload.name, path=payload.path); db.add(dataset); db.flush()
    source_path = payload.path or None
    try:
        create_dataset_version(db, dataset, payload.model_dump(), source_path=source_path)
    except FileNotFoundError as error:
        db.rollback(); raise HTTPException(status_code=400, detail=str(error))
    except (OSError, ValueError) as error:
        db.rollback(); raise HTTPException(status_code=400, detail=f"Could not snapshot dataset: {error}")
    db.commit(); db.refresh(dataset)
    return DatasetDetail.model_validate({**to_dataset(dataset).model_dump(), "versions": [to_version(v) for v in dataset.versions]})

@router.post("/projects/{project_id}/datasets/upload", response_model=DatasetDetail)
def upload_dataset(project_id: int, file: UploadFile = File(...), name: str = Form(""), change_summary: str = Form(""), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Register a dataset by uploading its content (used by the SDK; works when client and server are on different machines)."""
    own_project(db, project_id, user)
    dataset_name = (name or Path(file.filename or "dataset").name).strip()[:255]
    if not dataset_name: raise HTTPException(400, "Dataset name is required")
    staging = STAGING_ROOT / f"dataset-{secrets.token_hex(8)}"
    staging.mkdir(parents=True, exist_ok=True)
    try:
        source = staging / (Path(file.filename or "").name or Path(dataset_name).name)
        save_upload(file.file, source)
        dataset = db.scalar(select(Dataset).where(Dataset.project_id == project_id, Dataset.name == dataset_name))
        if not dataset: dataset = Dataset(project_id=project_id, name=dataset_name, path=""); db.add(dataset); db.flush()
        before = {v.id for v in dataset.versions}
        version = create_dataset_version(db, dataset, {"change_summary": change_summary or "Uploaded with the SDK"}, source_path=str(source))
        db.commit(); db.refresh(dataset)
    except VersioningError as error:
        db.rollback(); raise HTTPException(413, str(error))
    except OSError as error:
        db.rollback(); raise HTTPException(400, f"Could not snapshot dataset: {error}")
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    detail = DatasetDetail.model_validate({**to_dataset(dataset).model_dump(), "versions": [to_version(v) for v in dataset.versions]})
    return detail.model_copy(update={"registered_version_id": version.id, "new_version": version.id not in before})
@router.get("/datasets/{dataset_id}", response_model=DatasetDetail)
def get_dataset(dataset_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    d = db.get(Dataset, dataset_id)
    if not d or not db.get(Project, d.project_id) or db.get(Project, d.project_id).user_id != user.id: raise HTTPException(404, "Dataset not found")
    return DatasetDetail.model_validate({**to_dataset(d).model_dump(), "versions": [to_version(v) for v in d.versions]})
@router.get("/datasets/{dataset_id}/versions", response_model=list[DatasetVersionOut])
def versions(dataset_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    d = get_dataset(dataset_id, db, user); return d.versions
@router.get("/datasets/{dataset_id}/versions/{version_id}", response_model=DatasetVersionOut)
def version(dataset_id: int, version_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    get_dataset(dataset_id, db, user); v = db.get(DatasetVersion, version_id)
    if not v or v.dataset_id != dataset_id: raise HTTPException(404, "Version not found")
    return to_version(v)
@router.post("/datasets/{dataset_id}/compare", response_model=CompareOut)
def compare(dataset_id: int, payload: CompareRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    get_dataset(dataset_id, db, user); base, current = db.get(DatasetVersion, payload.base_version_id), db.get(DatasetVersion, payload.compare_version_id)
    if not base or not current or base.dataset_id != dataset_id or current.dataset_id != dataset_id: raise HTTPException(404, "Version not found")
    metadata = metadata_diff(base, current)
    detailed = row_level_diff(base.storage_path, current.storage_path)
    if detailed is not None:
        return CompareOut(base_version_id=base.id, compare_version_id=current.id, metadata=metadata, **detailed)
    # No comparable snapshots (missing, or not CSV/TSV): fall back to the recorded metadata only.
    schema = schema_json_diff(base.schema_json, current.schema_json)
    return CompareOut(base_version_id=base.id, compare_version_id=current.id, metadata=metadata, added_rows=max(0, (current.row_count or 0)-(base.row_count or 0)), removed_rows=max(0, (base.row_count or 0)-(current.row_count or 0)), changed_columns=len(schema), schema_changes=schema, row_level=False)

def metadata_diff(base, current):
    fields = [("content_hash", "Hash"), ("row_count", "Rows"), ("column_count", "Columns"), ("file_size", "File size (bytes)"), ("created_at", "Created")]
    out = []
    for attr, label in fields:
        a, b = getattr(base, attr), getattr(current, attr)
        a = a.isoformat() if hasattr(a, "isoformat") else a
        b = b.isoformat() if hasattr(b, "isoformat") else b
        delta = b - a if isinstance(a, int) and isinstance(b, int) else None
        out.append({"field": attr, "label": label, "base": a, "compare": b, "changed": a != b, "delta": delta})
    return out

def schema_json_diff(base_json: str, compare_json: str):
    def cols(raw):
        data = json.loads(raw or "{}")
        return {c.get("name"): c.get("type") for c in (data.get("columns") or []) if isinstance(c, dict)}
    a, b = cols(base_json), cols(compare_json)
    changes = [{"name": n, "change": "added", "type": t} for n, t in b.items() if n not in a]
    changes += [{"name": n, "change": "removed", "type": t} for n, t in a.items() if n not in b]
    changes += [{"name": n, "change": f"type {a[n]} -> {b[n]}", "type": b[n]} for n in a if n in b and a[n] != b[n]]
    return changes

def _read_table(path: str):
    import csv
    file = Path(path)
    if not path or not file.is_file() or file.suffix.lower() not in {".csv", ".tsv"} or file.stat().st_size > 100 * 1024 * 1024:
        return None
    with file.open(newline="", encoding="utf-8", errors="replace") as handle:
        reader = csv.reader(handle, delimiter="	" if file.suffix.lower() == ".tsv" else ",")
        header = next(reader, [])
        return header, [row for row in reader]

def _column_type(rows, index):
    kind = "int"
    for row in rows[:500]:
        value = row[index] if index < len(row) else ""
        if value == "": continue
        try: int(value)
        except ValueError:
            try: float(value); kind = "float"
            except ValueError: return "string"
    return kind

def row_level_diff(base_path: str, target_path: str):
    """Actual row/column diff of two CSV snapshots. Uses the first column as a key when it is unique in both."""
    from collections import Counter
    a, b = _read_table(base_path), _read_table(target_path)
    if a is None or b is None: return None
    (head_a, rows_a), (head_b, rows_b) = a, b
    schema = [{"name": c, "change": "added", "type": _column_type(rows_b, head_b.index(c))} for c in head_b if c not in head_a]
    schema += [{"name": c, "change": "removed", "type": _column_type(rows_a, head_a.index(c))} for c in head_a if c not in head_b]
    for c in head_a:
        if c in head_b:
            ta, tb = _column_type(rows_a, head_a.index(c)), _column_type(rows_b, head_b.index(c))
            if ta != tb: schema.append({"name": c, "change": f"type {ta} -> {tb}", "type": tb})
    common = [c for c in head_a if c in head_b]
    ia, ib = [head_a.index(c) for c in common], [head_b.index(c) for c in common]
    project = lambda row, idx: tuple(row[i] if i < len(row) else "" for i in idx)
    key = head_a[0] if head_a and head_b and head_a[0] == head_b[0] else None
    if key and len({r[0] for r in rows_a if r}) == len(rows_a) and len({r[0] for r in rows_b if r}) == len(rows_b):
        map_a = {r[0]: project(r, ia) for r in rows_a if r}; map_b = {r[0]: project(r, ib) for r in rows_b if r}
        added = [k for k in map_b if k not in map_a]; removed = [k for k in map_a if k not in map_b]
        modified = [k for k in map_a if k in map_b and map_a[k] != map_b[k]]
        samples = []
        for k in modified[:20]:
            diffs = {c: {"from": x, "to": y} for c, x, y in zip(common, map_a[k], map_b[k]) if x != y}
            samples.append({"key": k, "type": "modified", "changes": diffs})
        samples += [{"key": k, "type": "added"} for k in added[:10]] + [{"key": k, "type": "removed"} for k in removed[:10]]
        return dict(added_rows=len(added), removed_rows=len(removed), modified_rows=len(modified), unchanged_rows=len(map_a) - len(removed) - len(modified),
                    changed_columns=len(schema), schema_changes=schema, key_column=key, row_level=True, sample_changes=samples)
    ca, cb = Counter(project(r, ia) for r in rows_a), Counter(project(r, ib) for r in rows_b)
    return dict(added_rows=sum((cb - ca).values()), removed_rows=sum((ca - cb).values()), modified_rows=0, unchanged_rows=sum((ca & cb).values()),
                changed_columns=len(schema), schema_changes=schema, key_column=None, row_level=True, sample_changes=[])

def verified_snapshot(v: DatasetVersion) -> Path:
    if not v.storage_path:
        raise HTTPException(404, "No snapshot was stored for this version (it was registered by hash only)")
    snapshot = Path(v.storage_path).expanduser().resolve()
    try:
        snapshot.relative_to(data_root())
    except ValueError:
        raise HTTPException(400, "Dataset snapshot path is outside configured storage")
    if not snapshot.is_file():
        raise HTTPException(404, "Dataset snapshot file is missing from storage")
    if not snapshot_is_valid(v):
        raise HTTPException(409, "Dataset snapshot is corrupt: its SHA-256 no longer matches the recorded hash")
    return snapshot

@router.get("/datasets/{dataset_id}/versions/{version_id}/snapshot")
def download_snapshot(dataset_id: int, version_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    get_dataset(dataset_id, db, user); v = db.get(DatasetVersion, version_id)
    if not v or v.dataset_id != dataset_id: raise HTTPException(404, "Version not found")
    snapshot = verified_snapshot(v)
    filename = Path(db.get(Dataset, dataset_id).name).name
    return FileResponse(snapshot, filename=filename, headers={"X-Content-SHA256": v.content_hash})

@router.post("/datasets/{dataset_id}/restore")
def restore(dataset_id: int, payload: RestoreRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Write the selected version's snapshot back to the dataset's registered file location,
    then, only after the file is in place and verified, make it the current version."""
    get_dataset(dataset_id, db, user); d = db.get(Dataset, dataset_id); v = db.get(DatasetVersion, payload.version_id)
    if not v or v.dataset_id != dataset_id: raise HTTPException(404, "Version not found")
    snapshot = verified_snapshot(v)
    if not d.path:
        raise HTTPException(400, "This dataset has no registered file location on the server (it was captured from a project execution or uploaded). Download the snapshot instead.")
    target = Path(d.path).expanduser()
    temp = target.with_name(f".{target.name}.{secrets.token_hex(4)}.restore")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(snapshot, temp)
        if fingerprint(str(temp))[0] != v.content_hash:
            raise OSError("restored copy failed hash verification")
        os.replace(temp, target)
    except OSError as error:
        raise HTTPException(400, f"Could not restore dataset snapshot: {error}")
    finally:
        temp.unlink(missing_ok=True)
    d.current_version_id = v.id; db.commit()
    return {"ok": True, "current_version_id": v.id, "version_number": v.version_number, "restored_to": str(target.resolve()), "content_hash": v.content_hash}
