from pathlib import Path
import csv
import os
from datatrace import DataTrace

SERVER_URL = "http://localhost:8000"
API_KEY = os.getenv("DATATRACE_API_KEY")  # create one on the Integrate page; never commit a real key
PROJECT_ID = int(os.getenv("DATATRACE_PROJECT_ID", "1"))
DATASET = Path(__file__).with_name("recovery_test.csv")

def main():
    client = DataTrace(api_key=API_KEY, server_url=SERVER_URL)
    run = client.start_run(PROJECT_ID, run_name="Customer churn example", entrypoint=__file__)
    with DATASET.open() as handle:
        rows = list(csv.DictReader(handle))
    run.log_dataset(str(DATASET), row_count=len(rows), column_count=len(rows[0]) if rows else 0)
    run.log_param("algorithm", "demo classifier")
    run.log_param("n_estimators", 200)
    run.log_metric("accuracy", 0.924)
    run.log_metric("precision", 0.917)
    run.log_metric("recall", 0.902)
    run.log_metric("f1", 0.909)
    run.end()
    print(f"Tracked run #{run.id}")

if __name__ == "__main__": main()
