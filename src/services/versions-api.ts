import { API_URL, apiError, authHeaders, request } from "@/services/api";

export type FileEntry = { path: string; size: number; sha256?: string };
export type FileChanges = {
  added: { path: string; size: number }[];
  modified: { path: string; old_size: number; new_size: number; diff?: string | null }[];
  deleted: { path: string; size: number }[];
  unchanged: number;
};
export type DependencyChanges = {
  added: { name: string; spec: string }[];
  removed: { name: string; spec: string }[];
  changed: { name: string; from: string; to: string }[];
  unchanged: number;
};
export type ConfigChange = { key: string; from: unknown; to: unknown };

export type ExecutionSummary = {
  id: number;
  project_id: number;
  project_version_id: number | null;
  version_number: number | null;
  source_type: string;
  source_url: string;
  status: "queued" | "running" | "completed" | "failed" | string;
  queue_job_id: string | null;
  error_message: string | null;
  commit_sha: string | null;
  run_id: number | null;
  exit_code: number | null;
  duration_seconds: number | null;
  image_tag: string | null;
  metrics: Record<string, number>;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
};

export type RunSummary = {
  id: number;
  run_name: string;
  status: string;
  metrics: Record<string, number>;
  history: Record<string, { step: number; value: number }[]>;
  params: Record<string, unknown>;
  dataset_version: {
    id: number;
    dataset_id: number;
    version_number: number;
    content_hash: string;
    rows: number | null;
    columns: number | null;
  } | null;
  models: {
    id: number;
    model_id: number;
    name: string;
    version_number: number;
    type: string | null;
    config: Record<string, unknown>;
    artifact_path: string | null;
    artifact_hash: string | null;
  }[];
};

export type ExecutionDetail = ExecutionSummary & {
  logs: string;
  environment: {
    python_version?: string;
    implementation?: string;
    platform?: string;
    packages?: string[];
    package_count?: number;
    image_tag?: string;
    image_cache_hit?: boolean;
    requested_python?: string;
    entrypoint?: string;
    requirements_file?: string | null;
    network?: boolean;
    limits?: { memory: string; cpus: number; pids: number; timeout_seconds: number };
  };
  artifacts: { path: string; size: number; sha256: string; kind: string }[];
  results: {
    metrics?: Record<string, number>;
    params?: Record<string, unknown>;
    model_info?: Record<string, unknown> | null;
    datasets?: {
      name: string;
      dataset_id: number;
      dataset_version_id: number;
      version_number: number;
      content_hash: string;
      rows: number | null;
      columns: number | null;
      new_version: boolean;
    }[];
  };
  run: RunSummary | null;
};

export type VersionConfig = {
  python_version: string;
  entrypoint: string | null;
  requirements: string | null;
  network: boolean;
  timeout: number;
  params: Record<string, unknown>;
  source: string;
  datasets?: string[];
};

export type ProjectVersion = {
  id: number;
  project_id: number;
  version_number: number;
  parent_version_id: number | null;
  source_type: "zip" | "github" | string;
  source_ref: string;
  commit_sha: string | null;
  message: string;
  content_hash: string;
  file_count: number;
  total_size: number;
  config: VersionConfig;
  config_error: string | null;
  requirements_hash: string | null;
  dependency_count: number;
  change_summary: string;
  change_counts: { added: number; modified: number; deleted: number };
  dependency_change_count: number;
  execution_count: number;
  latest_execution: ExecutionSummary | null;
  latest_metrics: Record<string, number>;
  created_at: string;
};

export type ProjectVersionDetail = ProjectVersion & {
  manifest: FileEntry[];
  requirements_text: string;
  dependencies: Record<string, string>;
  changes: {
    parent_version_number: number | null;
    files: FileChanges;
    dependencies: DependencyChanges;
    config: ConfigChange[];
    summary: string;
  };
  data_files: FileEntry[];
  executions: ExecutionSummary[];
};

export type VersionUploadResult = {
  version: ProjectVersionDetail;
  duplicate: boolean;
  execution: ExecutionSummary | null;
  /** Data files the version needs that the project doesn't have yet ("Run after upload" is skipped). */
  missing_inputs?: string[];
};

/** A data file a version's code reads (or datatrace.yaml declares), and where it comes from. */
export type VersionInput = {
  path: string;
  source: "declared" | "detected";
  in_version: boolean;
  status: "in_version" | "provided" | "missing";
  dataset: {
    id: number;
    name: string;
    version_id: number | null;
    version_number: number | null;
    content_hash: string | null;
    rows: number | null;
    file_size: number | null;
    created_at: string | null;
  } | null;
};

type CompareSide = {
  version: ProjectVersion;
  data_files: FileEntry[];
  execution: Omit<ExecutionDetail, "logs"> | null;
  execution_history: ExecutionSummary[];
};

export type VersionComparison = {
  base: CompareSide;
  target: CompareSide;
  files: FileChanges;
  dependencies: DependencyChanges;
  config: ConfigChange[];
  datasets: {
    path: string;
    status: "added" | "deleted" | "modified" | "unchanged";
    base_hash: string | null;
    target_hash: string | null;
    base_size: number | null;
    target_size: number | null;
  }[];
  metrics: { key: string; base: number | null; target: number | null; delta: number | null }[];
  params: { key: string; base: unknown; target: unknown; changed: boolean }[];
};

export const versionsApi = {
  list: (projectId: string | number) =>
    request<ProjectVersion[]>(`/api/projects/${projectId}/versions`),
  get: (projectId: string | number, versionId: string | number) =>
    request<ProjectVersionDetail>(`/api/projects/${projectId}/versions/${versionId}`),
  file: (projectId: string | number, versionId: string | number, path: string) =>
    request<{ path: string; content: string | null; truncated: boolean; binary: boolean }>(
      `/api/projects/${projectId}/versions/${versionId}/files?path=${encodeURIComponent(path)}`,
    ),
  uploadZip: async (
    projectId: string | number,
    file: File,
    message: string,
    run: boolean,
  ): Promise<VersionUploadResult> => {
    const form = new FormData();
    form.append("file", file);
    form.append("message", message);
    form.append("run", String(run));
    const response = await fetch(`${API_URL}/api/projects/${projectId}/versions/upload`, {
      method: "POST",
      headers: authHeaders(),
      body: form,
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw apiError(response.status, body.detail ?? `Upload failed (${response.status})`);
    }
    return response.json();
  },
  inputs: (projectId: string | number, versionId: string | number) =>
    request<VersionInput[]>(`/api/projects/${projectId}/versions/${versionId}/inputs`),
  provideInput: async (
    projectId: string | number,
    versionId: string | number,
    path: string,
    file: File,
  ): Promise<VersionInput[]> => {
    const form = new FormData();
    form.append("path", path);
    form.append("file", file);
    const response = await fetch(`${API_URL}/api/projects/${projectId}/versions/${versionId}/inputs`, {
      method: "POST",
      headers: authHeaders(),
      body: form,
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw apiError(response.status, body.detail ?? `Upload failed (${response.status})`);
    }
    return response.json();
  },
  fromGitHub: (
    projectId: string | number,
    body: { url: string; branch?: string | undefined; message?: string | undefined },
    run: boolean,
  ) =>
    request<VersionUploadResult>(`/api/projects/${projectId}/versions/github?run=${run}`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  execute: (projectId: string | number, versionId: string | number, allowMissing = false) =>
    request<ExecutionSummary>(
      `/api/projects/${projectId}/versions/${versionId}/executions${allowMissing ? "?allow_missing=true" : ""}`,
      { method: "POST" },
    ),
  executions: (projectId: string | number) =>
    request<ExecutionSummary[]>(`/api/projects/${projectId}/executions`),
  execution: (projectId: string | number, executionId: string | number) =>
    request<ExecutionDetail>(`/api/projects/${projectId}/executions/${executionId}`),
  executionForRun: (runId: string | number) =>
    request<ExecutionDetail>(`/api/runs/${runId}/execution`),
  compare: (projectId: string | number, base: number, target: number) =>
    request<VersionComparison>(
      `/api/projects/${projectId}/versions/compare?base=${base}&target=${target}`,
    ),
};

export const isActive = (status?: string) => status === "queued" || status === "running";

// ---------------------------------------------------------------- dashboard
export type HeadlineMetric = { key: string; value: number };
export type DashboardLink =
  | { type: "project"; project_id: number }
  | { type: "version"; project_id: number; version_id: number }
  | { type: "execution"; project_id: number; execution_id: number; metric?: HeadlineMetric }
  | { type: "run"; run_id: number; metric?: HeadlineMetric }
  | { type: "dataset"; dataset_id: number }
  | { type: "model"; model_id: number; metric?: HeadlineMetric };
export type DashboardData = {
  user: { name: string };
  summary: { projects: number; runs_total: number; runs_this_week: number; succeeded: number; succeeded_this_week: number; failed: number; failed_this_week: number; running: number };
  projects: {
    id: number;
    name: string;
    description: string;
    created_at: string;
    last_activity: string;
    version_count: number;
    run_count: number;
    latest_version: { id: number; version_number: number; created_at: string; message: string; runnable: boolean } | null;
    latest_status: { status: string; at: string | null; version_number: number | null; execution_id: number | null; run_id: number | null; error: string | null } | null;
    latest_result: (HeadlineMetric & { run_id: number; version_number: number | null; at: string | null }) | null;
  }[];
  activity: { id: string; kind: string; at: string; project_id: number; project_name: string; title: string; detail: string; status: string; link: DashboardLink | null }[];
  attention: { project_id: number; project_name: string; execution_id: number; version_number: number | null; at: string | null; error: string }[];
};
export const dashboardApi = { get: () => request<DashboardData>("/api/dashboard") };
