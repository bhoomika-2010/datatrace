import json
from sqlalchemy import select
from app.auth import hash_password
from app.database import Base, SessionLocal, engine
from app.models import Dataset, Model, ModelVersion, Project, RunMetric, RunParameter, TrainingRun, User
from app.services import add_lineage, make_api_key, create_dataset_version

def seed():
    Base.metadata.create_all(bind=engine); db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == "demo@datatrace.com"))
        if user: print("Demo data already exists"); return
        user = User(name="Demo User", email="demo@datatrace.com", password_hash=hash_password("datatrace-demo")); db.add(user); db.flush()
        project = Project(user_id=user.id, name="Customer Churn Prediction", description="Predict customer churn using behavioral and account signals.", repository_url="local-sdk/customer-churn"); db.add(project); db.flush(); make_api_key(db, project, "demo")
        dataset = Dataset(project_id=project.id, name="customers.csv", path="examples/customer_churn/customers.csv"); db.add(dataset); db.flush()
        for number, digest, rows, cols, summary in [(1,"8a1f2c9",42180,21,"Initial customer export"),(2,"c42da71",46302,22,"Added tenure and support ticket history"),(3,"f91b3e6",48291,24,"Added engagement score; normalized plan types")]:
            create_dataset_version(db, dataset, {"content_hash": digest, "row_count": rows, "column_count": cols, "file_size": 1000000+number, "schema_json": {}, "change_summary": summary})
        for number, dataset_version_id, model_name, accuracy in [(1,1,"Logistic Regression",86.3),(2,2,"XGBoost",90.7),(18,3,"Random Forest",92.4)]:
            run = TrainingRun(id=number, project_id=project.id, dataset_version_id=dataset_version_id, run_name=f"Run #{number}", status="Completed", git_commit="abc123", entrypoint="train.py"); db.add(run); db.flush(); run.parameters.append(RunParameter(key="n_estimators", value="200")); run.metrics.append(RunMetric(key="accuracy", value=accuracy)); run.metrics.append(RunMetric(key="f1", value=90.9 if number == 18 else accuracy-1)); add_lineage(db, project.id, "dataset_version", dataset_version_id, "training_run", run.id, "used_by")
            model = db.scalar(select(Model).where(Model.project_id == project.id, Model.name == model_name)) or Model(project_id=project.id, name=model_name); db.add(model); db.flush(); version = ModelVersion(model_id=model.id, run_id=run.id, version_number=1 if number == 1 else 8 if number == 18 else 6, metrics_json=json.dumps({"accuracy": accuracy})); db.add(version); db.flush(); add_lineage(db, project.id, "training_run", run.id, "model_version", version.id, "produced")
        db.commit(); print("Seeded demo@datatrace.com / datatrace-demo")
    finally: db.close()
if __name__ == "__main__": seed()
