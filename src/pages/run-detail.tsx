import { useEffect } from "react";
import { Link, useParams } from "@tanstack/react-router";
import { Code2, Database, Play, SquareStack } from "lucide-react";
import { LineageGraph } from "@/components/lineage-graph";
import { PageHeader, StatCard, StatusBadge } from "@/components/page-kit";
import { Button, Card, EmptyState, Loading } from "@/components/ui";
import { useLineage, useTrainingRun } from "@/hooks/use-datatrace";
import { connectedTo } from "@/components/lineage-graph";

function formatDate(value?: string | null): string { return value ? new Date(value).toLocaleString() : "-"; }
function formatDuration(start?: string | null, end?: string | null): string {
  if (!start || !end) return "-";
  const seconds = Math.max(0, Math.round((new Date(end).getTime() - new Date(start).getTime()) / 1000));
  return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
}
function metricValue(metrics: { key: string; value: number; step?: number | null }[], key: string): string { const metric = metrics.find((item) => item.key === key && item.step == null); if (metric == null) return "-"; return metric.value <= 1 ? `${(metric.value * 100).toFixed(1)}%` : Number.isInteger(metric.value) ? String(metric.value) : metric.value.toFixed(metric.value > 1 && metric.value <= 100 ? 1 : 4); }

export function RunDetailPage() {
  const { runId } = useParams({ from: "/experiments/$runId" });
  const { data: run, isLoading, error } = useTrainingRun(runId);
  const lineage = useLineage(run?.projectId ?? "");
  useEffect(() => { if (run?.projectId) localStorage.setItem("datatrace-project-id", run.projectId); }, [run?.projectId]);
  if (isLoading) return <Loading />;
  if (error || !run) return <EmptyState icon={<Database />} title="Run unavailable" body={error?.message ?? "Training run not found"} />;

  const duration = formatDuration(run.start_time, run.end_time);
  const metrics = run.metrics ?? [];
  const parameters = run.parameters ?? [];
  const known = [["Accuracy", "accuracy"], ["Precision", "precision"], ["Recall", "recall"], ["F1 score", "f1"], ["ROC-AUC", "roc_auc"]] as [string, string][];
  const extra = [...new Set(metrics.filter((m) => m.step == null).map((m) => m.key))].filter((k) => !known.some(([, key]) => key === k)).map((k) => [k, k] as [string, string]);
  const metricCards = [...known.filter(([, key]) => metrics.some((m) => m.key === key) || ["accuracy", "precision", "recall", "f1"].includes(key)), ...extra];
  return <>
    <PageHeader title={`Run #${run.id}`} description={`${run.status} ${formatDate(run.start_time)}${duration !== "-" ? ` · ${duration}` : ""}`} action={<div className="flex gap-2">{run.executionJobId && <Link to="/projects/$projectId/executions/$executionId" params={{ projectId: run.projectId ?? "1", executionId: String(run.executionJobId) }}><Button variant="secondary">Execution #{run.executionJobId} · logs & artifacts</Button></Link>}<Link to="/experiments/$runId/reproduce" params={{ runId }}><Button><Play className="size-4" />Reproduce run</Button></Link></div>} />
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">{metricCards.map(([label, key]) => <StatCard key={label} label={label} value={metricValue(metrics, key)} detail="recorded metric" icon={<span className="text-xs">↗</span>} />)}</div>
    <div className="mt-5 grid gap-5 xl:grid-cols-2">
      <Card><div className="border-b border-border p-4"><h2 className="font-semibold">Run configuration</h2></div><div className="grid gap-5 p-5 sm:grid-cols-2"><div><h3 className="mb-3 text-xs font-semibold uppercase text-muted-foreground">Inputs</h3><dl className="space-y-3 text-sm"><div className="flex gap-3"><Database className="size-4 text-primary" /><span>Dataset version <b className="font-mono">{run.datasetVersion}</b></span></div><div className="flex gap-3"><Code2 className="size-4 text-primary" /><span>Commit <b className="font-mono">{run.git_commit ?? "-"}</b></span></div><div className="flex gap-3"><SquareStack className="size-4 text-primary" /><span>Run name <b>{run.run_name ?? "-"}</b></span></div></dl></div><div><h3 className="mb-3 text-xs font-semibold uppercase text-muted-foreground">Parameters</h3>{parameters.length === 0 ? <p className="text-sm text-muted-foreground">No parameters recorded.</p> : <dl className="grid grid-cols-2 gap-2 font-mono text-sm">{parameters.map((parameter) => <div className="contents" key={parameter.key}><dt className="text-muted-foreground">{parameter.key}</dt><dd>{parameter.value}</dd></div>)}</dl>}</div></div></Card>
      <Card><div className="border-b border-border p-4"><h2 className="font-semibold">Run metadata</h2></div><dl className="grid gap-4 p-5 text-sm sm:grid-cols-2"><div><dt className="text-muted-foreground">Status</dt><dd className="mt-1"><StatusBadge status={run.status} /></dd></div><div><dt className="text-muted-foreground">Start time</dt><dd className="mt-1">{formatDate(run.start_time)}</dd></div><div><dt className="text-muted-foreground">End time</dt><dd className="mt-1">{formatDate(run.end_time)}</dd></div><div><dt className="text-muted-foreground">Duration</dt><dd className="mt-1">{duration}</dd></div><div className="sm:col-span-2"><dt className="text-muted-foreground">Entrypoint</dt><dd className="mt-1 font-mono">{run.entrypoint ?? "-"}</dd></div></dl></Card>
    </div>
    <div className="mt-5"><div className="mb-3 flex items-center justify-between"><h2 className="font-semibold">Lineage</h2><Link to="/lineage" search={{ project: run.projectId ? Number(run.projectId) : undefined }} className="text-sm text-primary">Open full project graph</Link></div>{(() => { const data = lineage.data; const focus = `training_run:${run.id}`; if (!data || !data.nodes.some((n) => n.id === focus)) return <p className="text-sm text-muted-foreground">{lineage.isLoading ? "Loading lineage…" : "No lineage recorded for this run."}</p>; const keep = connectedTo(focus, data.edges); const sub = { ...data, nodes: data.nodes.filter((n) => keep.has(n.id)), edges: data.edges.filter((e) => keep.has(e.source) && keep.has(e.target)) }; return <LineageGraph data={sub} projectId={run.projectId ?? ""} initialSelected={focus} height={320} />; })()}</div>
  </>;
}