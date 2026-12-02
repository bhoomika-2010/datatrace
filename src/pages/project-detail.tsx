import { Link } from "@tanstack/react-router";
import { Database, FlaskConical, SquareStack, Tags } from "lucide-react";
import { PageHeader, StatCard, Workflow } from "@/components/page-kit";
import { Card, EmptyState, Loading } from "@/components/ui";
import { useDatasets, useModels, useProject, useTrainingRuns } from "@/hooks/use-datatrace";
import { ProjectVersionsPanel } from "@/components/project-versions";
import { useEffect } from "react";

export function ProjectDetailPage({ projectId }: { projectId: string }) {
  const projectQuery = useProject(projectId);
  useEffect(() => { localStorage.setItem("datatrace-project-id", projectId); }, [projectId]);
  const datasetsQuery = useDatasets(projectId);
  const runsQuery = useTrainingRuns(projectId);
  const modelsQuery = useModels(projectId);
  if (projectQuery.isLoading || datasetsQuery.isLoading || runsQuery.isLoading || modelsQuery.isLoading) return <Loading />;
  if (projectQuery.error || !projectQuery.data) return <EmptyState icon={<Database />} title="Project unavailable" body={projectQuery.error?.message ?? "Project not found"} />;
  if (datasetsQuery.error || runsQuery.error || modelsQuery.error) return <EmptyState icon={<Database />} title="Project data unavailable" body={(datasetsQuery.error ?? runsQuery.error ?? modelsQuery.error)?.message ?? "Could not load project data"} />;
  const project = projectQuery.data;
  const datasets = datasetsQuery.data ?? [];
  const runs = runsQuery.data ?? [];
  const models = modelsQuery.data ?? [];
  const currentDataset = datasets.find((dataset) => dataset.version !== "v0");
  const latestRun = runs[0];
  const latestModel = models[0];
  const workflowLabels = [currentDataset?.version ?? "-", latestRun ? `Run #${latestRun.id}` : "-", latestModel?.version ?? "-"];
  return <><PageHeader title={project.name} description={project.description} /><div className="mb-5 flex gap-5 border-b border-border text-sm">{[["Overview", `/projects/${project.id}`],["Datasets", "/datasets"],["Experiments", "/experiments"],["Lineage", "/lineage"],["Models", "/models"]].map(([label, to], i) => <Link key={label} to={to as never} className={`pb-3 ${i === 0 ? "border-b-2 border-primary font-medium text-primary" : "text-muted-foreground"}`}>{label}</Link>)}</div><div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4"><StatCard label="Current dataset" value={currentDataset?.version ?? "-"} detail={currentDataset?.name ?? "No datasets"} icon={<Database className="size-4" />} /><StatCard label="Total versions" value={String(datasets.reduce((total, dataset) => total + dataset.versions.length, 0))} detail="Across project datasets" icon={<Tags className="size-4" />} /><StatCard label="Training runs" value={String(runs.length)} detail="Tracked runs" icon={<FlaskConical className="size-4" />} /><StatCard label="Models" value={String(models.length)} detail="Registered artifacts" icon={<SquareStack className="size-4" />} /></div><Card className="mt-5 p-5"><h2 className="mb-4 font-semibold">Project workflow</h2><Workflow labels={workflowLabels} /></Card><div className="mt-5">
  <ProjectVersionsPanel projectId={projectId} />
</div><Card className="mt-5"><div className="border-b border-border p-4"><h2 className="font-semibold">Project details</h2></div><div className="grid gap-3 p-4 text-sm sm:grid-cols-2"><div><span className="text-muted-foreground">Repository</span><p className="mt-1 font-mono">{project.repository_url ?? "-"}</p></div><div><span className="text-muted-foreground">Last updated</span><p className="mt-1">{project.updated_at ?? "-"}</p></div></div></Card></>;
}