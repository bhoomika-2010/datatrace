import hashlib
import json
import os
import secrets
import shutil
from pathlib import Path
from typing import Any
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from .config import get_settings
from .models import APIKey, Dataset, DatasetVersion, LineageEdge, Project

def project_for_user(db: Session, project_id: int, user_id: int) -> Project:
    project = db.scalar(select(Project).where(Project.id == project_id, Project.user_id == user_id))
    if project is None: raise ValueError("Project not found")
    return project

def make_api_key(db: Session, project: Project, name: str) -> tuple[APIKey, str]:
    raw = "dt_live_" + secrets.token_urlsafe(24)
    key = APIKey(project_id=project.id, key_hash=hashlib.sha256(raw.encode()).hexdigest(), name=name)
    db.add(key); db.flush()
    return key, raw

def verify_api_key(db: Session, raw: str) -> APIKey | None:
    digest = hashlib.sha256(raw.encode()).hexdigest()
    return db.scalar(select(APIKey).where(APIKey.key_hash == digest, APIKey.revoked_at.is_(None)))

def fingerprint(path: str) -> tuple[str, int]:
    digest = hashlib.sha256(); size = 0
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk); size += len(chunk)
    return digest.hexdigest(), size

def data_root() -> Path:
    """Dataset snapshot root. A relative DATA_STORAGE_PATH is anchored at the backend
    directory (not the process cwd) so snapshots stay findable however the server is started."""
    root = Path(get_settings().data_storage_path).expanduser()
    if not root.is_absolute():
        root = Path(__file__).resolve().parent.parent / root
    return root.resolve()

def profile_csv(path: Path) -> dict[str, Any]:
    """Row/column counts and inferred column types of a CSV/TSV file (types sampled from the first 500 rows)."""
    import csv
    path = Path(path)
    if path.suffix.lower() not in {".csv", ".tsv"}:
        return {"row_count": None, "column_count": None, "schema_json": {}}
    delimiter = "	" if path.suffix.lower() == ".tsv" else ","
    try:
        with path.open(newline="", encoding="utf-8", errors="replace") as handle:
            reader = csv.reader(handle, delimiter=delimiter)
            header = next(reader, [])
            types: dict[str, str] = {name: "int" for name in header}
            rows = 0
            for row in reader:
                rows += 1
                if rows <= 500:
                    for name, value in zip(header, row):
                        if value == "" or types.get(name) == "string":
                            continue
                        try:
                            int(value)
                        except ValueError:
                            try:
                                float(value); types[name] = "float"
                            except ValueError:
                                types[name] = "string"
        return {"row_count": rows, "column_count": len(header), "schema_json": {"columns": [{"name": n, "type": types.get(n, "string")} for n in header]}}
    except Exception:
        return {"row_count": None, "column_count": None, "schema_json": {}}

def snapshot_is_valid(version: DatasetVersion) -> bool:
    """True when the version's snapshot file exists inside the storage root and matches its recorded SHA-256."""
    if not version.storage_path:
        return False
    snapshot = Path(version.storage_path).expanduser().resolve()
    try:
        snapshot.relative_to(data_root())
    except ValueError:
        return False
    return snapshot.is_file() and fingerprint(str(snapshot))[0] == version.content_hash

def write_snapshot(source: Path, destination: Path, expected_hash: str) -> None:
    """Copy via a temp file in the same directory, verify the hash, then atomically move into place."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_name(f".{destination.name}.{secrets.token_hex(4)}.tmp")
    try:
        shutil.copy2(source, temp)
        if fingerprint(str(temp))[0] != expected_hash:
            raise OSError("snapshot hash mismatch (the source file changed while it was being copied)")
        os.replace(temp, destination)
    finally:
        temp.unlink(missing_ok=True)

def create_dataset_version(db: Session, dataset: Dataset, payload: dict[str, Any], source_path: str | None = None) -> DatasetVersion:
    """Register dataset content. Identical content (same SHA-256) reuses the existing version and its
    snapshot; new content gets the next version number and a verified physical snapshot."""
    content_hash = payload.get("content_hash")
    file_size = payload.get("file_size")
    source = None
    if source_path:
        source = Path(source_path).expanduser()
        if not source.is_file():
            raise FileNotFoundError(f"Dataset source file does not exist: {source}")
        content_hash, file_size = fingerprint(str(source))
        if payload.get("row_count") is None and not payload.get("schema_json"):
            payload = {**payload, **{k: v for k, v in profile_csv(source).items() if v not in (None, {})}}
    if not content_hash: raise ValueError("content_hash or source_path is required")
    existing = db.scalar(select(DatasetVersion).where(DatasetVersion.dataset_id == dataset.id, DatasetVersion.content_hash == content_hash))
    if existing:
        if source is not None and not snapshot_is_valid(existing):  # repair a missing/corrupt snapshot
            destination = storage_path(dataset.id, existing.version_number, source.name)
            write_snapshot(source, destination, content_hash)
            existing.storage_path = str(destination.resolve())
        dataset.current_version_id = existing.id  # the registered content is this version again
        return existing
    parent = db.get(DatasetVersion, dataset.current_version_id) if dataset.current_version_id else None
    highest_version = db.scalar(select(func.max(DatasetVersion.version_number)).where(DatasetVersion.dataset_id == dataset.id))
    version_number = (highest_version or 0) + 1
    snapshot_path = ""
    if source is not None:
        destination = storage_path(dataset.id, version_number, source.name)
        write_snapshot(source, destination, content_hash)
        snapshot_path = str(destination.resolve())
    version = DatasetVersion(dataset_id=dataset.id, version_number=version_number, content_hash=content_hash, row_count=payload.get("row_count"), column_count=payload.get("column_count"), file_size=file_size, schema_json=json.dumps(payload.get("schema_json") or {}), parent_version_id=parent.id if parent else None, storage_path=snapshot_path, change_summary=payload.get("change_summary", ""))
    db.add(version); db.flush(); dataset.current_version_id = version.id
    return version

def input_dataset(db: Session, project_id: int, path: str) -> tuple[Dataset | None, DatasetVersion | None]:
    """The project dataset that supplies the input file at `path` (datasets are named by their project path),
    and its current version if that version's snapshot exists and matches its fingerprint."""
    dataset = db.scalar(select(Dataset).where(Dataset.project_id == project_id, Dataset.name == path))
    if dataset is None or not dataset.current_version_id:
        return dataset, None
    version = db.get(DatasetVersion, dataset.current_version_id)
    return dataset, version if version is not None and snapshot_is_valid(version) else None

def add_lineage(db: Session, project_id: int, source_type: str, source_id: int, target_type: str, target_id: int, relationship: str) -> None:
    exists = db.scalar(select(LineageEdge).where(LineageEdge.project_id == project_id, LineageEdge.source_type == source_type, LineageEdge.source_id == source_id, LineageEdge.target_type == target_type, LineageEdge.target_id == target_id, LineageEdge.relationship == relationship))
    if not exists: db.add(LineageEdge(project_id=project_id, source_type=source_type, source_id=source_id, target_type=target_type, target_id=target_id, relationship=relationship))

def storage_path(dataset_id: int, version_number: int, name: str) -> Path:
    root = data_root(); root.mkdir(parents=True, exist_ok=True)
    path = root / str(dataset_id); path.mkdir(parents=True, exist_ok=True)
    return path / f"v{version_number}_{Path(name).name}"
