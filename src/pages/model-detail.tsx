import { Link, useParams } from "@tanstack/react-router";
import { Download, SquareStack } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { PageHeader, Workflow } from "@/components/page-kit";
import { Badge, Button, Card, EmptyState, Loading } from "@/components/ui";
import { useModel } from "@/hooks/use-datatrace";
import { metricLabel, metricText } from "@/pages/dashboard";
import { downloadFile } from "@/services/api";

export function ModelDetailPage() {
  const { modelId } = useParams({ from: "/models/$modelId" });
  const { data: model, isLoading, error } = useModel(modelId);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  if (isLoading) return <Loading />;
  if (error || !model) return <EmptyState icon={<SquareStack />} title="Model not found" body={error?.message ?? "No model registered for this ID."} />;
  const selected = model.versions.find((v) => v.id === selectedId) ?? model.latest;
  if (!selected) return <EmptyState icon={<SquareStack />} title="No versions" body="This model has no registered versions yet." />;
  const metrics = Object.entries(selected.metrics);
  const config = Object.entries(selected.config);
  const download = () => downloadFile(`/api/models/${model.id}/versions/${selected.id}/artifact`, `model-v${selected.versionNumber}`).catch((e: Error) => toast.error(e.message));

  return <>
    <PageHeader title={model.name} description={`${model.versions.length} registered version${model.versions.length === 1 ? "" : "s"} · latest ${model.version}`} action={selected.artifactStored ? <Button variant="secondary" onClick={download}><Download className="size-4" />Download v{selected.versionNumber} artifact</Button> : undefined} />
    <Card className="p-5"><Workflow labels={[selected.datasetVersionId ? `Dataset version #${selected.datasetVersionId}` : "Dataset version -", "Training", selected.runId ? `Training Run #${selected.runId}` : "Training run -", `${model.name} v${selected.versionNumber}`]} /></Card>

    <Card className="mt-5 overflow-hidden">
      <div className="border-b border-border p-4"><h2 className="font-semibold">Version history</h2><p className="text-xs text-muted-foreground">Select a version to see its details</p></div>
      <div className="overflow-x-auto"><table className="w-full min-w-[720px] text-left text-sm">
        <thead className="bg-muted/50 text-xs uppercase text-muted-foreground"><tr>{["Version", "Type", "Training run", "Dataset version", "Metrics", "Artifact", "Registered"].map((h) => <th key={h} className="px-4 py-2 font-medium">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-border">{[...model.versions].reverse().map((v) => <tr key={v.id} onClick={() => setSelectedId(v.id)} className={`cursor-pointer ${v.id === selected.id ? "bg-primary/5" : "hover:bg-muted/40"}`}>
          <td className="px-4 py-2 font-mono font-semibold">v{v.versionNumber} {v.id === model.latest?.id && <Badge tone="info">Latest</Badge>}</td>
          <td className="px-4 py-2">{v.modelType ?? "-"}</td>
          <td className="px-4 py-2">{v.runId ? <Link to="/experiments/$runId" params={{ runId: String(v.runId) }} className="text-primary" onClick={(e) => e.stopPropagation()}>Run #{v.runId}</Link> : "-"}</td>
          <td className="px-4 py-2 font-mono">{v.datasetVersionId ? `#${v.datasetVersionId}` : "-"}</td>
          <td className="px-4 py-2 text-xs">{Object.entries(v.metrics).slice(0, 3).map(([key, value]) => <span key={key} className="mr-3">{metricLabel(key)} <span className="font-mono">{metricText({ key, value })}</span></span>)}{Object.keys(v.metrics).length === 0 && "-"}</td>
          <td className="px-4 py-2">{v.artifactStored ? <Badge tone="success">stored</Badge> : v.artifactPath ? <Badge>path only</Badge> : "-"}</td>
          <td className="px-4 py-2 text-muted-foreground">{new Date(v.createdAt).toLocaleString()}</td>
        </tr>)}</tbody>
      </table></div>
    </Card>

    <div className="mt-5 grid gap-5 lg:grid-cols-2">
      <Card><div className="border-b border-border p-4"><h2 className="font-semibold">v{selected.versionNumber} metrics</h2></div><div className="grid gap-3 p-4 sm:grid-cols-2">{metrics.length === 0 ? <p className="text-sm text-muted-foreground">No metrics recorded for this version.</p> : metrics.map(([key, value]) => <div key={key} className="rounded-md border border-border p-3"><p className="text-xs text-muted-foreground">{metricLabel(key)}</p><p className="mt-1 font-mono text-lg font-semibold">{metricText({ key, value })}</p></div>)}</div></Card>
      <Card><div className="border-b border-border p-4"><h2 className="font-semibold">v{selected.versionNumber} metadata</h2></div><dl className="grid gap-3 p-4 text-sm">
        <div><dt className="text-muted-foreground">Model type</dt><dd className="mt-1">{selected.modelType ?? "-"}</dd></div>
        <div><dt className="text-muted-foreground">Artifact</dt><dd className="mt-1 break-all font-mono text-xs">{selected.artifactPath ?? "-"}{selected.artifactPath && !selected.artifactStored && <span className="ml-2 font-sans text-muted-foreground">(recorded path, file not stored in DataTrace)</span>}</dd></div>
        <div><dt className="text-muted-foreground">Artifact SHA-256</dt><dd className="mt-1 break-all font-mono text-xs">{selected.artifactHash ?? "-"}</dd></div>
        <div><dt className="text-muted-foreground">Configuration</dt><dd className="mt-1 font-mono text-xs">{config.length === 0 ? "-" : config.map(([key, value]) => <span key={key} className="mr-3 inline-block">{key}={typeof value === "object" ? JSON.stringify(value) : String(value)}</span>)}</dd></div>
        <div><dt className="text-muted-foreground">Registered</dt><dd className="mt-1">{new Date(selected.createdAt).toLocaleString()}</dd></div>
      </dl></Card>
    </div>
  </>;
}
