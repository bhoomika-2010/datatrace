import type {
  Dataset,
  DatasetVersion,
  Model,
  ModelVersionInfo,
  Project,
  Run,
} from "@/types/datatrace";

export const API_URL =
  import.meta.env["VITE_API_URL"] ?? "http://localhost:8000";

export type User = {
  id: number;
  name: string;
  email: string;
  created_at: string;
};

export type ApiKey = {
  id: number;
  project_id: number;
  name: string;
  created_at: string;
  revoked_at: string | null;
  key?: string;
};

export type ExecutionJob = {
  id: number;
  project_id: number;
  source_type: "github" | "zip";
  source_url: string;
  status: string;
  queue_job_id: string | null;
  error_message: string | null;
  commit_sha: string | null;
  run_id: number | null;
  logs: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
};

export type LineageNodeType = "project_version" | "dataset_version" | "training_run" | "model_version";
export type LineageNode = {
  id: string;
  type: LineageNodeType;
  entity_id: number;
  title: string;
  subtitle: string;
  status: string | null;
  created_at: string | null;
  metrics: Record<string, number>;
  details: Record<string, unknown>;
  dataset_id?: number;
  model_id?: number;
  execution_id?: number | null;
  duration_seconds?: number | null;
};
export type LineageEdge = { id: string; source: string; target: string; relationship: string; kind: "flow" | "history" };
export type Lineage = { project: { id: number; name: string }; nodes: LineageNode[]; edges: LineageEdge[] };
export type DatasetCompare = {
  base_version_id: number;
  compare_version_id: number;
  added_rows: number;
  removed_rows: number;
  changed_columns: number;
  schema_changes: { name?: string; change?: string; type?: string }[];
  modified_rows?: number;
  unchanged_rows?: number;
  key_column?: string | null;
  row_level?: boolean;
  sample_changes?: { key: string; type: "added" | "removed" | "modified"; changes?: Record<string, { from: string; to: string }> }[];
  metadata?: { field: string; label: string; base: string | number | null; compare: string | number | null; changed: boolean; delta: number | null }[];
};

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round((bytes / 1024) * 10) / 10} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${Math.round((bytes / (1024 * 1024)) * 10) / 10} MB`;
  return `${Math.round((bytes / (1024 * 1024 * 1024)) * 10) / 10} GB`;
}

function mapDatasetVersion(
  version: Record<string, any>
): DatasetVersion {
  return {
    id: version["id"],
    version: `v${version["version_number"]}`,
    hash: version["content_hash"],
    rows: version["row_count"] ?? 0,
    columns: version["column_count"] ?? 0,
    size: formatFileSize(version["file_size"] ?? 0),
    createdAt: version["created_at"],
    change: version["change_summary"] ?? "",
    snapshotAvailable: Boolean(version["snapshot_available"]),
  } as DatasetVersion;
}

function mapDataset(
  dataset: Record<string, any>
): Dataset {
  const current = dataset["current_version"]
    ? mapDatasetVersion(dataset["current_version"])
    : undefined;

  return {
    id: String(dataset["id"]),
    name: dataset["name"],
    path: dataset["path"] ?? "",
    version: current?.version ?? "v0",
    currentVersionId: dataset["current_version_id"] ?? null,
    rows: current?.rows ?? 0,
    columns: current?.columns ?? 0,
    size: current?.size ?? "0 MB",
    updatedAt: current?.createdAt ?? dataset["created_at"],
    status: "Ready",
    versions: (dataset["versions"] ?? []).map(mapDatasetVersion),
  };
}

function mapRun(
  run: Record<string, any>
): Run {
  const metrics = (run["metrics"] ?? []).map((item: any) => ({
    key: item["key"],
    value: Number(item["value"]),
    step: item["step"] ?? null,
  }));
  // Ratio metrics (0..1) are displayed as percentages; legacy values already in % are kept.
  const metric = (key: string) => {
    const value = metrics.find((item: { key: string; step: number | null }) => item.key === key && item.step == null)?.value;
    if (value == null) return 0;
    return Math.round((value <= 1 ? value * 100 : value) * 10) / 10;
  };

  return {
    id: String(run["id"]),
    dataset: "Dataset",
    datasetVersion: run["dataset_version_id"]
      ? String(run["dataset_version_id"])
      : "-",
    run_name: run["run_name"] ?? "-",
    codeVersion: run["git_commit"] ?? "-",
    model: run["run_name"],
    accuracy: metric("accuracy"),
    precision: metric("precision"),
    recall: metric("recall"),
    f1: metric("f1"),
    rocAuc: metric("roc_auc"),
    duration: "-",
    status: run["status"],
    date: run["start_time"] ?? run["created_at"] ?? "-",
    parameters: (run["parameters"] ?? []).map((item: any) => ({
      key: item["key"],
      value: String(item["value"]),
    })),
    metrics,
    start_time: run["start_time"] ?? null,
    end_time: run["end_time"] ?? null,
    git_commit: run["git_commit"] ?? null,
    entrypoint: run["entrypoint"] ?? null,
    projectId: String(run["project_id"]),
    projectVersionId: run["project_version_id"] ?? null,
    executionJobId: run["execution_job_id"] ?? null,
  };
}

function mapModelVersion(version: Record<string, any>): ModelVersionInfo {
  return {
    id: version["id"],
    versionNumber: version["version_number"],
    runId: version["run_id"] ?? null,
    datasetVersionId: version["dataset_version_id"] ?? null,
    modelType: version["model_type"] ?? null,
    artifactPath: version["artifact_path"] ?? null,
    artifactHash: version["artifact_hash"] ?? null,
    artifactStored: Boolean(version["artifact_stored"]),
    metrics: Object.fromEntries(Object.entries(version["metrics_json"] ?? {}).filter(([, value]) => typeof value === "number")) as Record<string, number>,
    config: version["config_json"] ?? {},
    createdAt: version["created_at"],
  };
}

function mapModel(
  model: Record<string, any>
): Model {
  const versions: ModelVersionInfo[] = (model["versions"] ?? []).map(mapModelVersion).sort((a: ModelVersionInfo, b: ModelVersionInfo) => a.versionNumber - b.versionNumber);
  const latest = versions[versions.length - 1] ?? null;
  const metrics: Record<string, number> = latest?.metrics ?? {};
  const accuracy = metrics["accuracy"] ?? 0;

  return {
    id: String(model["id"]),
    name: model["name"],
    version: `v${latest?.versionNumber ?? 1}`,
    run: latest?.runId ? `#${latest.runId}` : "-",
    datasetVersion: latest?.datasetVersionId ? `#${latest.datasetVersionId}` : "-",
    accuracy: accuracy * (accuracy <= 1 ? 100 : 1),
    status: "Ready",
    createdAt: model["created_at"],
    artifactPath: latest?.artifactPath ?? null,
    metrics,
    runId: latest?.runId ?? null,
    versions,
    latest,
  };
}

/** Download an authenticated file endpoint (dataset snapshot, model artifact) through the browser. */
export async function downloadFile(path: string, fallbackName: string): Promise<void> {
  const response = await fetch(`${API_URL}${path}`, { headers: authHeaders(), cache: "no-store" });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail ?? `Download failed (${response.status})`);
  }
  const disposition = response.headers.get("content-disposition") ?? "";
  const name = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(disposition)?.[1] ?? fallbackName;
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = decodeURIComponent(name);
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function authHeaders(): Record<string, string> {
  const token = localStorage.getItem("datatrace-token");

  return token
    ? {
        Authorization: `Bearer ${token}`,
      }
    : {};
}

/** Error from the API. `detail` keeps structured details, e.g. `{ message, missing_inputs }` on a 409 from Run. */
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public detail: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function apiError(status: number, detail: unknown): ApiError {
  const message =
    typeof detail === "string"
      ? detail
      : detail && typeof detail === "object" && typeof (detail as { message?: unknown }).message === "string"
        ? (detail as { message: string }).message
        : `Request failed (${status})`;
  return new ApiError(message, status, detail);
}

/** The data files a Run was refused for (409 from the server), if that is what this error is. */
export function missingInputsOf(error: unknown): string[] {
  if (!(error instanceof ApiError) || error.status !== 409) return [];
  const missing = (error.detail as { missing_inputs?: unknown } | null)?.missing_inputs;
  return Array.isArray(missing) ? missing.map(String) : [];
}

export async function request<T>(
  path: string,
  init: RequestInit = {}
): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(),
      ...(init.headers ?? {}),
    },
  });

  if (!response.ok) {
    const body = await response
      .json()
      .catch(() => ({}));

    throw apiError(response.status, body.detail);
  }

  return response.json() as Promise<T>;
}

export const api = {
  signup: (
    body: {
      name: string;
      email: string;
      password: string;
    }
  ) =>
    request<{
      access_token: string;
      user: User;
    }>("/api/auth/signup", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  login: (
    body: {
      email: string;
      password: string;
    }
  ) =>
    request<{
      access_token: string;
      user: User;
    }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  me: () =>
    request<User>("/api/auth/me"),

  projects: async () => {
    const projects = await request<Record<string, any>[]>("/api/projects");
    // Keep the "current project" pointing at a project this user actually owns.
    const stored = localStorage.getItem("datatrace-project-id");
    if (projects.length && !projects.some((p) => String(p["id"]) === stored)) localStorage.setItem("datatrace-project-id", String(projects[0]!["id"]));
    return Promise.all(projects.map(async (p) => {
      const projectId = p["id"];
      const [datasets, runs, models] = await Promise.all([
        request<Record<string, any>[]>(`/api/projects/${projectId}/datasets`),
        request<Record<string, any>[]>(`/api/projects/${projectId}/runs`),
        request<Record<string, any>[]>(`/api/projects/${projectId}/models`),
      ]);
      return {
        ...p,
        id: String(projectId),
        name: p["name"],
        description: p["description"] ?? "",
        repository: p["repository_url"] ?? "",
        datasets: datasets.length,
        runs: runs.length,
        models: models.length,
        lastActivity: p["updated_at"],
        status: "Active" as const,
        createdAt: p["created_at"],
        updatedAt: p["updated_at"],
      };
    }));
  },

  project: (id: string | number) =>
    request<Project & { repository_url?: string; updated_at?: string }>(`/api/projects/${id}`),

  createProject: (
    body: {
      name: string;
      description?: string;
      repository_url?: string;
    }
  ) =>
    request<Project>("/api/projects", {
      method: "POST",
      body: JSON.stringify(body),
    }),

      startGitHubExecution: (
    projectId: string | number,
    repositoryUrl: string
  ) =>
    request<ExecutionJob>(
      `/api/projects/${projectId}/executions`,
      {
        method: "POST",
        body: JSON.stringify({
          source_type: "github",
          source_url: repositoryUrl,
        }),
      }
    ),

  uploadZipExecution: async (
    projectId: string | number,
    file: File
  ): Promise<ExecutionJob> => {
    const formData = new FormData();
    formData.append("file", file);

    const response = await fetch(
      `${API_URL}/api/projects/${projectId}/executions/upload`,
      {
        method: "POST",
        headers: authHeaders(),
        body: formData,
      }
    );

    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(
        body.detail ?? `Upload failed (${response.status})`
      );
    }

    return response.json();
  },

  executionJob: (
    projectId: string | number,
    executionId: string | number
  ) =>
    request<ExecutionJob>(
      `/api/projects/${projectId}/executions/${executionId}`
    ),

  datasets: async (
    projectId: string | number
  ) => {
    const datasets = await request<Record<string, any>[]>(
      `/api/projects/${projectId}/datasets`
    );

    const datasetsWithVersions = await Promise.all(
      datasets.map(async (dataset) => ({
        ...dataset,
        versions: await request<Record<string, any>[]>(
          `/api/datasets/${dataset["id"]}/versions`
        ),
      }))
    );

    return datasetsWithVersions.map(mapDataset);
  },

  dataset: async (
    id: string | number
  ) => {
    const data =
      await request<Record<string, any>>(
        `/api/datasets/${id}`
      );

    return mapDataset(data) as Dataset & {
      versions: DatasetVersion[];
    };
  },

  versions: async (
    id: string | number
  ) =>
    (
      await request<Record<string, any>[]>(
        `/api/datasets/${id}/versions`
      )
    ).map(mapDatasetVersion),

  compare: (
    id: string | number,
    body: {
      base_version_id: number;
      compare_version_id: number;
    }
  ) =>
    request<DatasetCompare>(
      `/api/datasets/${id}/compare`,
      {
        method: "POST",
        body: JSON.stringify(body),
      }
    ),

  restoreDataset: (
    id: string | number,
    version_id: number
  ) =>
    request(
      `/api/datasets/${id}/restore`,
      {
        method: "POST",
        body: JSON.stringify({
          version_id,
        }),
      }
    ),

  runs: async (
    projectId: string | number
  ) =>
    (
      await request<Record<string, any>[]>(
        `/api/projects/${projectId}/runs`
      )
    ).map(mapRun),

  run: async (
    id: string | number
  ) =>
    mapRun(
      await request<Record<string, any>>(
        `/api/runs/${id}`
      )
    ),

  models: async (
    projectId: string | number
  ) =>
    (
      await request<Record<string, any>[]>(
        `/api/projects/${projectId}/models`
      )
    ).map(mapModel),

  model: async (
    id: string | number
  ) =>
    mapModel(
      await request<Record<string, any>>(
        `/api/models/${id}`
      )
    ),

  lineage: (
    projectId: string | number
  ) =>
    request<Lineage>(
      `/api/projects/${projectId}/lineage`
    ),

  apiKeys: (
    projectId: string | number
  ) =>
    request<ApiKey[]>(
      `/api/projects/${projectId}/api-keys`
    ),

  createApiKey: (
    projectId: string | number,
    name = "default"
  ) =>
    request<ApiKey>(
      `/api/projects/${projectId}/api-keys`,
      {
        method: "POST",
        body: JSON.stringify({ name }),
      }
    ),
};