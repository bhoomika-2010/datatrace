import { Link, useNavigate } from "@tanstack/react-router";
import { GitBranch } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { connectedTo, LineageGraph } from "@/components/lineage-graph";
import { PageHeader } from "@/components/page-kit";
import { Card, EmptyState, Loading } from "@/components/ui";
import { currentProjectId, useLineage, useProjects } from "@/hooks/use-datatrace";
import type { Lineage } from "@/services/api";

/** Keep only the runs matching the filters plus everything upstream/downstream of them. */
function filterLineage(data: Lineage, versionId: string, status: string): Lineage {
  if (versionId === "all" && status === "all") return data;
  const flow = data.edges.filter((e) => e.kind === "flow");
  const runs = data.nodes
    .filter((n) => n.type === "training_run")
    .filter((run) => {
      if (status !== "all" && run.status !== status) return false;
      if (versionId !== "all" && !flow.some((e) => e.source === versionId && e.target === run.id))
        return false;
      return true;
    });
  const keep = new Set<string>(versionId !== "all" ? [versionId] : []);
  for (const run of runs) for (const id of connectedTo(run.id, data.edges)) keep.add(id);
  return {
    ...data,
    nodes: data.nodes.filter((n) => keep.has(n.id)),
    edges: data.edges.filter((e) => keep.has(e.source) && keep.has(e.target)),
  };
}

export function LineagePage({ projectId: requested }: { projectId?: string | undefined }) {
  const navigate = useNavigate();
  const projects = useProjects();
  const projectId = requested ?? currentProjectId();
  const { data, isLoading, error } = useLineage(projectId);
  useEffect(() => {
    if (requested) localStorage.setItem("datatrace-project-id", requested);
  }, [requested]);
  const [versionId, setVersionId] = useState("all");
  const [status, setStatus] = useState("all");
  const [showHistory, setShowHistory] = useState(true);

  const filtered = useMemo(
    () => (data ? filterLineage(data, versionId, status) : undefined),
    [data, versionId, status],
  );
  const versions = (data?.nodes ?? [])
    .filter((n) => n.type === "project_version")
    .sort((a, b) => a.entity_id - b.entity_id);
  const statuses = [
    ...new Set(
      (data?.nodes ?? []).filter((n) => n.type === "training_run").map((n) => n.status ?? ""),
    ),
  ].filter(Boolean);
  const counts = (type: string) => (filtered?.nodes ?? []).filter((n) => n.type === type).length;

  function selectProject(id: string) {
    localStorage.setItem("datatrace-project-id", id);
    setVersionId("all");
    setStatus("all");
    navigate({ to: "/lineage", search: { project: Number(id) } });
  }

  const select = "h-9 rounded-md border border-input bg-background px-2 text-sm";
  return (
    <>
      <PageHeader
        title="Lineage"
        description="How each model was produced: which code version and dataset version went into which training run, and what it produced."
      />
      <Card className="mb-4 flex flex-wrap items-end gap-3 p-3">
        <label className="text-xs font-medium text-muted-foreground">
          Project
          <select
            className={`${select} mt-1 block min-w-56 text-foreground`}
            value={projectId}
            onChange={(e) => selectProject(e.target.value)}
          >
            {(projects.data ?? []).map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
            {!projects.data?.some((p) => p.id === projectId) && (
              <option value={projectId}>Project #{projectId}</option>
            )}
          </select>
        </label>
        <label className="text-xs font-medium text-muted-foreground">
          Project version
          <select
            className={`${select} mt-1 block text-foreground`}
            value={versionId}
            onChange={(e) => setVersionId(e.target.value)}
            disabled={versions.length === 0}
          >
            <option value="all">All versions</option>
            {versions.map((v) => (
              <option key={v.id} value={v.id}>
                {v.title.replace("Project ", "")}
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs font-medium text-muted-foreground">
          Run status
          <select
            className={`${select} mt-1 block text-foreground`}
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            disabled={statuses.length === 0}
          >
            <option value="all">All runs</option>
            {statuses.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>
        <label className="flex h-9 items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={showHistory}
            onChange={(e) => setShowHistory(e.target.checked)}
          />
          Show version history
        </label>
        {filtered && (
          <p className="ml-auto text-xs text-muted-foreground">
            {counts("project_version")} project versions · {counts("dataset_version")} dataset
            versions · {counts("training_run")} runs · {counts("model_version")} models
          </p>
        )}
      </Card>

      {isLoading ? (
        <Loading />
      ) : error ? (
        <EmptyState icon={<GitBranch />} title="Lineage unavailable" body={error.message} />
      ) : !data || data.nodes.length === 0 ? (
        <EmptyState
          icon={<GitBranch />}
          title={`No lineage for ${data?.project.name ?? "this project"} yet`}
          body="Lineage appears as soon as the project has activity: upload a project version (ZIP or GitHub) and run it, or log a run with a dataset through the SDK. Each run then links its code version and dataset version to the models it produces."
        />
      ) : filtered && filtered.nodes.length === 0 ? (
        <EmptyState
          icon={<GitBranch />}
          title="Nothing matches these filters"
          body="Try another project version or run status."
        />
      ) : (
        <>
          <LineageGraph
            data={filtered!}
            projectId={projectId}
            showHistory={showHistory}
            height={600}
          />
          <p className="mt-2 text-xs text-muted-foreground">
            Showing lineage for{" "}
            <Link to="/projects/$projectId" params={{ projectId }} className="text-primary">
              {data.project.name}
            </Link>{" "}
            only. Arrows point from inputs to what they produced.
          </p>
        </>
      )}
    </>
  );
}
