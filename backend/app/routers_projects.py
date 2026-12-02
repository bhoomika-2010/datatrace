from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy import select
from sqlalchemy.orm import Session
from .auth import get_current_user
from .database import get_db
from .models import Project, User
from .schemas import APIKeyCreate, APIKeyOut, ProjectCreate, ProjectOut, ProjectUpdate
from .services import make_api_key, project_for_user
from .schemas import ExecutionJobCreate
router = APIRouter(prefix="/api", tags=["projects"])

def owned(db, project_id, user):
    try: return project_for_user(db, project_id, user.id)
    except ValueError: raise HTTPException(404, "Project not found")

@router.get("/projects", response_model=list[ProjectOut])
def projects(db: Session = Depends(get_db), user: User = Depends(get_current_user)): return list(db.scalars(select(Project).where(Project.user_id == user.id).order_by(Project.created_at.desc())))
@router.post("/projects", response_model=ProjectOut)
def create(payload: ProjectCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = Project(user_id=user.id, **payload.model_dump()); db.add(item); db.commit(); db.refresh(item); return item
@router.get("/projects/{project_id}", response_model=ProjectOut)
def get(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)): return owned(db, project_id, user)
@router.patch("/projects/{project_id}", response_model=ProjectOut)
def update(project_id: int, payload: ProjectUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = owned(db, project_id, user)
    for key, value in payload.model_dump(exclude_unset=True).items(): setattr(item, key, value)
    db.commit(); db.refresh(item); return item
@router.delete("/projects/{project_id}")
def delete(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = owned(db, project_id, user); db.delete(item); db.commit(); return {"ok": True}
@router.post("/projects/{project_id}/api-keys", response_model=APIKeyOut)
def create_key(project_id: int, payload: APIKeyCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = owned(db, project_id, user); key, raw = make_api_key(db, project, payload.name); db.commit(); db.refresh(key)
    return APIKeyOut.model_validate(key).model_copy(update={"key": raw})
@router.get("/projects/{project_id}/api-keys", response_model=list[APIKeyOut])
def keys(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = owned(db, project_id, user); return list(project.api_keys)


# Legacy one-shot endpoints: every upload now becomes a ProjectVersion, then runs it.
@router.post("/projects/{project_id}/executions")
def create_execution(project_id: int, payload: ExecutionJobCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from .routers_versions import execution_out, start_execution, version_from_github
    project = owned(db, project_id, user)
    version, _ = version_from_github(db, project, str(payload.source_url), None, "")
    return execution_out(db, start_execution(db, project, version))


@router.post("/projects/{project_id}/executions/upload")
def upload_execution(project_id: int, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from .routers_versions import execution_out, start_execution, version_from_zip
    project = owned(db, project_id, user)
    version, _ = version_from_zip(db, project, file, "")
    return execution_out(db, start_execution(db, project, version))
