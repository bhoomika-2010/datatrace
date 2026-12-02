from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .config import get_settings
from .database import Base, engine
from . import models
from .routers_auth import router as auth_router
from .routers_projects import router as projects_router
from .routers_data import router as data_router
from .routers_runs import router as runs_router
from .routers_models import router as models_router
from .routers_lineage import router as lineage_router
from .routers_versions import router as versions_router
from .routers_dashboard import router as dashboard_router
from .migrate import ensure_schema, reap_stale_jobs

settings = get_settings()
app = FastAPI(title="DataTrace API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True, allow_methods=["*"], allow_headers=["*"], expose_headers=["Content-Disposition", "X-Content-SHA256"])
app.include_router(auth_router); app.include_router(projects_router); app.include_router(data_router); app.include_router(runs_router); app.include_router(models_router); app.include_router(lineage_router); app.include_router(versions_router); app.include_router(dashboard_router)

@app.on_event("startup")
def startup():
    ensure_schema()
    reap_stale_jobs()

@app.get("/api/health")
def health(): return {"status": "ok"}
