import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/services/api";
import { dashboardApi, isActive, versionsApi } from "@/services/versions-api";

export const currentProjectId = () => localStorage.getItem("datatrace-project-id") ?? "1";
export function useProjects() { return useQuery({ queryKey: ["projects"], queryFn: api.projects }); }
export function useProject(id?: string) { return useQuery({ queryKey: ["project", id], queryFn: () => api.project(id!), enabled: Boolean(id) }); }
export function useDatasets(projectId = currentProjectId()) { return useQuery({ queryKey: ["datasets", projectId], queryFn: () => api.datasets(projectId) }); }
export function useDataset(id?: string) { return useQuery({ queryKey: ["dataset", id], queryFn: () => api.dataset(id!), enabled: Boolean(id) }); }
export function useDatasetVersions(id?: string) { return useQuery({ queryKey: ["dataset-versions", id], queryFn: () => api.versions(id!), enabled: Boolean(id) }); }
export function useTrainingRuns(projectId = currentProjectId()) { return useQuery({ queryKey: ["runs", projectId], queryFn: () => api.runs(projectId) }); }
export function useTrainingRun(id?: string) { return useQuery({ queryKey: ["run", id], queryFn: () => api.run(id!), enabled: Boolean(id) }); }
export function useModels(projectId = currentProjectId()) { return useQuery({ queryKey: ["models", projectId], queryFn: () => api.models(projectId) }); }
export function useModel(id?: string) { return useQuery({ queryKey: ["model", id], queryFn: () => api.model(id!), enabled: Boolean(id) }); }
export function useLineage(projectId = currentProjectId()) { return useQuery({ queryKey: ["lineage", projectId], queryFn: () => api.lineage(projectId), enabled: Boolean(projectId) }); }
export function useApiKeys(projectId = currentProjectId()) { return useQuery({ queryKey: ["api-keys", projectId], queryFn: () => api.apiKeys(projectId) }); }
export function useCreateProject() { const client = useQueryClient(); return useMutation({ mutationFn: api.createProject, onSuccess: () => { client.invalidateQueries({ queryKey: ["projects"] }); client.invalidateQueries({ queryKey: ["dashboard"] }); } }); }
export function useCreateApiKey(projectId = currentProjectId()) { const client = useQueryClient(); return useMutation({ mutationFn: () => api.createApiKey(projectId), onSuccess: () => client.invalidateQueries({ queryKey: ["api-keys", projectId] }) }); }
export function useRestoreDataset(id: string) { const client = useQueryClient(); return useMutation({ mutationFn: (version_id: number) => api.restoreDataset(id, version_id), onSuccess: () => client.invalidateQueries({ queryKey: ["dataset", id] }) }); }
export function useStartGitHubExecution(projectId: string) {
  const client = useQueryClient();

  return useMutation({
    mutationFn: (repositoryUrl: string) =>
      api.startGitHubExecution(projectId, repositoryUrl),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["executions", projectId] });
    },
  });
}

export function useUploadZipExecution(projectId: string) {
  const client = useQueryClient();

  return useMutation({
    mutationFn: (file: File) =>
      api.uploadZipExecution(projectId, file),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["executions", projectId] });
    },
  });
}

export function useExecutionJob(
  projectId: string,
  executionId?: string
) {
  return useQuery({
    queryKey: ["execution", projectId, executionId],
    queryFn: () => api.executionJob(projectId, executionId!),
    enabled: Boolean(projectId && executionId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;

      return status === "completed" || status === "failed"
        ? false
        : 3000;
    },
  });
}
// ---------------------------------------------------------------- project versions & executions

export function useProjectVersions(projectId: string) {
  return useQuery({
    queryKey: ["project-versions", projectId],
    queryFn: () => versionsApi.list(projectId),
    refetchInterval: (query) => (query.state.data?.some((v) => isActive(v.latest_execution?.status)) ? 3000 : false),
  });
}
export function useProjectVersion(projectId: string, versionId?: string) {
  return useQuery({
    queryKey: ["project-version", projectId, versionId],
    queryFn: () => versionsApi.get(projectId, versionId!),
    enabled: Boolean(versionId),
    refetchInterval: (query) => (query.state.data?.executions.some((e) => isActive(e.status)) ? 3000 : false),
  });
}
export function useExecutions(projectId: string) {
  return useQuery({
    queryKey: ["executions", projectId],
    queryFn: () => versionsApi.executions(projectId),
    refetchInterval: (query) => (query.state.data?.some((e) => isActive(e.status)) ? 3000 : false),
  });
}
export function useExecution(projectId: string, executionId?: string) {
  const client = useQueryClient();
  return useQuery({
    queryKey: ["execution-detail", projectId, executionId],
    queryFn: async () => {
      const data = await versionsApi.execution(projectId, executionId!);
      if (!isActive(data.status)) {
        client.invalidateQueries({ queryKey: ["project-versions", projectId] });
        client.invalidateQueries({ queryKey: ["executions", projectId] });
      }
      return data;
    },
    enabled: Boolean(executionId),
    refetchInterval: (query) => (isActive(query.state.data?.status) || !query.state.data ? 2000 : false),
  });
}
export function useVersionComparison(projectId: string, base?: number, target?: number) {
  return useQuery({
    queryKey: ["version-compare", projectId, base, target],
    queryFn: () => versionsApi.compare(projectId, base!, target!),
    enabled: Boolean(base && target && base !== target),
  });
}
function useInvalidateProject(projectId: string) {
  const client = useQueryClient();
  return () => {
    for (const key of ["project-versions", "executions", "runs", "datasets", "models", "lineage"]) client.invalidateQueries({ queryKey: [key, projectId] });
    client.invalidateQueries({ queryKey: ["dashboard"] });
    client.invalidateQueries({ queryKey: ["project-version", projectId] });
  };
}
export function useUploadVersion(projectId: string) {
  const invalidate = useInvalidateProject(projectId);
  return useMutation({
    mutationFn: (input: { file: File; message: string; run: boolean }) => versionsApi.uploadZip(projectId, input.file, input.message, input.run),
    onSuccess: invalidate,
  });
}
export function useGitHubVersion(projectId: string) {
  const invalidate = useInvalidateProject(projectId);
  return useMutation({
    mutationFn: (input: { url: string; branch?: string; message?: string; run: boolean }) =>
      versionsApi.fromGitHub(projectId, { url: input.url, branch: input.branch || undefined, message: input.message }, input.run),
    onSuccess: invalidate,
  });
}
export function useRunVersion(projectId: string) {
  const invalidate = useInvalidateProject(projectId);
  return useMutation({
    mutationFn: (input: number | { versionId: number; allowMissing: boolean }) =>
      typeof input === "number" ? versionsApi.execute(projectId, input) : versionsApi.execute(projectId, input.versionId, input.allowMissing),
    onSuccess: invalidate,
  });
}
export function useVersionInputs(projectId: string, versionId?: string) {
  return useQuery({
    queryKey: ["version-inputs", projectId, versionId],
    queryFn: () => versionsApi.inputs(projectId, versionId!),
    enabled: Boolean(versionId),
  });
}
export function useProvideInput(projectId: string, versionId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { path: string; file: File }) => versionsApi.provideInput(projectId, versionId, input.path, input.file),
    onSuccess: (inputs) => {
      client.setQueryData(["version-inputs", projectId, versionId], inputs);
      client.invalidateQueries({ queryKey: ["version-inputs", projectId] });
      client.invalidateQueries({ queryKey: ["datasets", projectId] });
      client.invalidateQueries({ queryKey: ["lineage", projectId] });
    },
  });
}

export function useDashboard() {
  return useQuery({
    queryKey: ["dashboard"],
    queryFn: dashboardApi.get,
    refetchInterval: (query) => ((query.state.data?.summary.running ?? 0) > 0 ? 4000 : false),
  });
}
export function useMe() {
  return useQuery({ queryKey: ["me"], queryFn: api.me, staleTime: 5 * 60 * 1000, retry: false });
}
