import { Link } from "@tanstack/react-router";
import { SquareStack } from "lucide-react";
import { PageHeader, TableShell } from "@/components/page-kit";
import { EmptyState, Loading } from "@/components/ui";
import { useModels } from "@/hooks/use-datatrace";
import { metricLabel, metricText } from "@/pages/dashboard";
import type { ModelVersionInfo } from "@/types/datatrace";

const PRIORITY = ["accuracy", "f1", "f1_score", "roc_auc", "auc", "r2", "rmse", "mae", "mse", "precision", "recall", "loss"];

/** The most meaningful metric a version reports (not always accuracy). */
export function headlineMetric(version: ModelVersionInfo | null): { key: string; value: number } | null {
  if (!version) return null;
  const keys = Object.keys(version.metrics);
  const key = PRIORITY.find((k) => keys.some((x) => x.toLowerCase() === k)) ?? keys[0];
  const match = keys.find((x) => x.toLowerCase() === key?.toLowerCase());
  return match ? { key: match, value: version.metrics[match]! } : null;
}

export function ModelsPage() {
  const { data, isLoading, error } = useModels();
  const header = <PageHeader title="Model registry" description="Versioned models linked to the training run and dataset version that produced them." />;
  if (isLoading) return <Loading />;
  if (error) return <EmptyState icon={<SquareStack />} title="Models unavailable" body={error.message} />;
  if (!data || data.length === 0) return <>{header}<EmptyState icon={<SquareStack />} title="No models registered yet" body="Models appear when an execution writes a model artifact or you call run.log_model() from the SDK." /></>;
  return <>{header}<TableShell totalCount={data.length} headers={["Model", "Latest version", "Versions", "Type", "Training run", "Dataset version", "Latest result", "Registered"]}>{data.map((m) => {
    const metric = headlineMetric(m.latest);
    return <tr key={m.id}>
      <td className="px-4 py-3"><Link to="/models/$modelId" params={{ modelId: String(m.id) }} className="font-medium text-primary">{m.name}</Link></td>
      <td className="px-4 py-3 font-mono">{m.version}</td>
      <td className="px-4 py-3">{m.versions.length}</td>
      <td className="px-4 py-3">{m.latest?.modelType ?? "-"}</td>
      <td className="px-4 py-3">{m.latest?.runId ? <Link to="/experiments/$runId" params={{ runId: String(m.latest.runId) }} className="text-primary">Run #{m.latest.runId}</Link> : "-"}</td>
      <td className="px-4 py-3 font-mono">{m.datasetVersion}</td>
      <td className="px-4 py-3">{metric ? <>{metricLabel(metric.key)} <span className="font-mono">{metricText(metric)}</span></> : "-"}</td>
      <td className="px-4 py-3 text-muted-foreground">{m.latest ? new Date(m.latest.createdAt).toLocaleString() : "-"}</td>
    </tr>;
  })}</TableShell></>;
}
