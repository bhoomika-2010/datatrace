from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl

class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8)
class UserLogin(BaseModel):
    email: EmailStr
    password: str
class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int; name: str; email: EmailStr; created_at: datetime
class Token(BaseModel): access_token: str; token_type: str = "bearer"; user: UserOut

class ProjectCreate(BaseModel): name: str = Field(min_length=1, max_length=200); description: str = ""; repository_url: str | None = None
class ProjectUpdate(BaseModel): name: str | None = None; description: str | None = None; repository_url: str | None = None
class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int; name: str; description: str; repository_url: str | None; created_at: datetime; updated_at: datetime

class DatasetCreate(BaseModel): name: str; path: str = ""; content_hash: str | None = None; row_count: int | None = None; column_count: int | None = None; file_size: int | None = None; schema_json: dict[str, Any] = {}; change_summary: str = ""
class DatasetVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int; dataset_id: int; version_number: int; content_hash: str; row_count: int | None; column_count: int | None; file_size: int | None; schema_json: dict[str, Any]; parent_version_id: int | None; storage_path: str; change_summary: str; created_at: datetime; snapshot_available: bool = False
class DatasetOut(BaseModel):
    id: int; project_id: int; name: str; path: str; current_version_id: int | None; created_at: datetime; current_version: DatasetVersionOut | None = None
class DatasetDetail(DatasetOut): versions: list[DatasetVersionOut]; registered_version_id: int | None = None; new_version: bool | None = None
class RestoreRequest(BaseModel): version_id: int
class CompareRequest(BaseModel): base_version_id: int; compare_version_id: int
class CompareOut(BaseModel): base_version_id: int; compare_version_id: int; added_rows: int; removed_rows: int; changed_columns: int; schema_changes: list[dict[str, Any]] = []; modified_rows: int = 0; unchanged_rows: int = 0; key_column: str | None = None; row_level: bool = False; sample_changes: list[dict[str, Any]] = []; metadata: list[dict[str, Any]] = []

class RunCreate(BaseModel): run_name: str = "Training run"; dataset_version_id: int | None = None; git_commit: str | None = None; entrypoint: str | None = None; start_time: datetime | None = None
class ParameterCreate(BaseModel): key: str; value: Any
class MetricCreate(BaseModel): key: str; value: float; step: int | None = None; timestamp: datetime | None = None
class RunOut(BaseModel):
    id: int; project_id: int; dataset_version_id: int | None; run_name: str; status: str; start_time: datetime; end_time: datetime | None; git_commit: str | None; entrypoint: str | None; created_at: datetime; project_version_id: int | None = None; execution_job_id: int | None = None; parameters: list[dict[str, Any]] = []; metrics: list[dict[str, Any]] = []
class RunComplete(BaseModel): status: str = "Completed"

class APIKeyCreate(BaseModel): name: str = "default"
class APIKeyOut(BaseModel):
    id: int
    name: str
    created_at: datetime
    revoked_at: datetime | None = None
    key: str | None = None

    model_config = ConfigDict(from_attributes=True)
class ModelCreate(BaseModel): name: str = Field(min_length=1, max_length=200); run_id: int | None = None; dataset_version_id: int | None = None; artifact_path: str | None = None; artifact_hash: str | None = None; model_type: str | None = None; config_json: dict[str, Any] = {}; metrics_json: dict[str, Any] = {}
class ModelVersionOut(BaseModel): id: int; model_id: int; run_id: int | None; version_number: int; artifact_path: str | None; metrics_json: dict[str, Any]; created_at: datetime; dataset_version_id: int | None = None; model_type: str | None = None; config_json: dict[str, Any] = {}; artifact_hash: str | None = None; artifact_stored: bool = False; created_version: bool | None = None
class ModelOut(BaseModel): id: int; project_id: int; name: str; created_at: datetime; versions: list[ModelVersionOut] = []
class LineageNode(BaseModel): id: str; type: str; title: str; subtitle: str = ""
class LineageEdgeOut(BaseModel): id: int; source: str; target: str; relationship: str
class LineageOut(BaseModel): nodes: list[LineageNode]; edges: list[LineageEdgeOut]


from typing import Literal
from pydantic import HttpUrl

class ExecutionJobCreate(BaseModel):
    source_type: Literal["github"] = "github"
    source_url: HttpUrl

class ExecutionJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    source_type: str
    source_url: str
    status: str
    queue_job_id: str | None
    error_message: str | None
    commit_sha: str | None
    run_id: int | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None

