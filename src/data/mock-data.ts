import type { Dataset, Model, Project, Run } from "@/types/datatrace";

export const projects: Project[] = [
  { id: "churn", name: "Customer Churn Prediction", description: "Predict customer churn using behavioral and account signals.", repository: "local-sdk/customer-churn", datasets: 3, runs: 24, models: 8, lastActivity: "12 min ago", status: "Active" },
  { id: "fraud", name: "Transaction Fraud Detection", description: "Anomaly detection for card transactions.", repository: "github.com/acme/fraud-model", datasets: 5, runs: 41, models: 12, lastActivity: "Yesterday", status: "Active" },
  { id: "forecast", name: "Demand Forecasting", description: "Weekly SKU demand forecasts for operations.", repository: "local-sdk/demand-forecast", datasets: 2, runs: 16, models: 4, lastActivity: "Sep 17", status: "Archived" },
];

export const datasets: Dataset[] = [
  { id: "customers", name: "customers.csv", version: "v3", rows: 48291, columns: 24, size: "18.4 MB", updatedAt: "Sep 20, 2026", status: "Ready", versions: [
    { version: "v1", hash: "8a1f2c9", rows: 42180, columns: 21, size: "15.1 MB", createdAt: "Sep 4, 2026", change: "Initial customer export" },
    { version: "v2", hash: "c42da71", rows: 46302, columns: 22, size: "16.8 MB", createdAt: "Sep 12, 2026", change: "Added tenure and support ticket history" },
    { version: "v3", hash: "f91b3e6", rows: 48291, columns: 24, size: "18.4 MB", createdAt: "Sep 19, 2026", change: "Added engagement score; normalized plan types" },
  ]},
  { id: "transactions", name: "transactions.parquet", version: "v5", rows: 1840292, columns: 18, size: "284 MB", updatedAt: "Sep 18, 2026", status: "Ready", versions: [] },
  { id: "support", name: "support_events.jsonl", version: "v2", rows: 128441, columns: 12, size: "42.7 MB", updatedAt: "Sep 15, 2026", status: "Ready", versions: [] },
];

export const runs: Run[] = [
  { id: "18", dataset: "customers.csv", datasetVersion: "v3", codeVersion: "abc123", model: "Random Forest", accuracy: 92.4, precision: 91.7, recall: 90.2, f1: 90.9, rocAuc: 94.1, duration: "4m 18s", status: "Completed", date: "Sep 20, 14:32" },
  { id: "17", dataset: "customers.csv", datasetVersion: "v3", codeVersion: "8fd221", model: "XGBoost", accuracy: 91.8, precision: 90.4, recall: 89.8, f1: 90.1, rocAuc: 93.5, duration: "6m 42s", status: "Completed", date: "Sep 20, 11:05" },
  { id: "16", dataset: "customers.csv", datasetVersion: "v2", codeVersion: "65eaf0", model: "Random Forest", accuracy: 90.7, precision: 89.6, recall: 88.9, f1: 89.2, rocAuc: 92.1, duration: "4m 03s", status: "Completed", date: "Sep 19, 16:21" },
  { id: "15", dataset: "customers.csv", datasetVersion: "v2", codeVersion: "65eaf0", model: "Logistic Regression", accuracy: 86.3, precision: 84.9, recall: 85.5, f1: 85.2, rocAuc: 88.4, duration: "1m 12s", status: "Completed", date: "Sep 19, 13:12" },
  { id: "14", dataset: "customers.csv", datasetVersion: "v1", codeVersion: "31cdaa", model: "XGBoost", accuracy: 88.9, precision: 87.8, recall: 86.5, f1: 87.1, rocAuc: 90.7, duration: "5m 48s", status: "Completed", date: "Sep 18, 09:44" },
];

export const models: Model[] = [
  { id: "8", name: "churn-random-forest", version: "v8", run: "#18", datasetVersion: "v3", accuracy: 92.4, status: "Active", createdAt: "Sep 20, 2026", versions: [], latest: null },
  { id: "7", name: "churn-xgboost", version: "v7", run: "#17", datasetVersion: "v3", accuracy: 91.8, status: "Ready", createdAt: "Sep 20, 2026", versions: [], latest: null },
  { id: "6", name: "churn-random-forest", version: "v6", run: "#16", datasetVersion: "v2", accuracy: 90.7, status: "Archived", createdAt: "Sep 19, 2026", versions: [], latest: null },
];

export const performance = runs.slice().reverse().map((r) => ({ run: `#${r.id}`, accuracy: r.accuracy, f1: r.f1 }));
export const datasetActivity = [{ date: "Sep 4", versions: 1 }, { date: "Sep 8", versions: 2 }, { date: "Sep 12", versions: 4 }, { date: "Sep 16", versions: 6 }, { date: "Sep 20", versions: 8 }];