import { Link } from "@tanstack/react-router";
import { ArrowRight, Database, Download, GitCompare, RotateCcw } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { PageHeader } from "@/components/page-kit";
import { Badge, Button, Card, Dialog, EmptyState, Loading } from "@/components/ui";
import { useDataset, useRestoreDataset } from "@/hooks/use-datatrace";
import { downloadFile } from "@/services/api";

export function DatasetDetailPage({ datasetId }: { datasetId: string }) {
  const { data: dataset, isLoading, error } = useDataset(datasetId);
  const restore = useRestoreDataset(datasetId);
  const [version, setVersion] = useState<number | null>(null);

  if (isLoading) return <Loading />;
  if (error || !dataset) return <EmptyState icon={<Database />} title="Dataset unavailable" body={error?.message ?? "Dataset not found"} />;

  const currentVersion = dataset.versions.find((item) => item.id === dataset.currentVersionId);
  async function confirmRestore() {
    if (version == null) return;
    try { const result = await restore.mutateAsync(version) as { version_number: number; restored_to: string }; setVersion(null); toast.success(`Restored v${result.version_number} to ${result.restored_to}`); }
    catch (restoreError) { toast.error(restoreError instanceof Error ? restoreError.message : "Restore failed"); }
  }

  return <>
    <PageHeader title={dataset.name} description={`Current version ${dataset.version}`} action={<Link to="/datasets/$datasetId/compare" params={{ datasetId }}><Button variant="secondary"><GitCompare className="size-4" />Compare versions</Button></Link>} />
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">{[["Rows", dataset.rows.toLocaleString()], ["Columns", String(dataset.columns)], ["File size", dataset.size], ["Hash", currentVersion ? `${currentVersion.hash.slice(0, 16)}…` : "-"], ["Created", dataset.updatedAt]].map(([label, value]) => <Card className="p-4" key={label}><p className="text-xs text-muted-foreground">{label}</p><p className="mt-2 font-mono text-sm font-semibold">{value}</p></Card>)}</div>
    <Card className="mt-5"><div className="border-b border-border p-4"><h2 className="font-semibold">Version history</h2><p className="text-xs text-muted-foreground">Each version is a SHA-256-identified snapshot stored by DataTrace</p></div><div className="flex items-center gap-2 overflow-x-auto p-5">{dataset.versions.map((item, index) => <div className="contents" key={item.id ?? item.version}><div className={`min-w-64 rounded-md border p-4 ${item.id === dataset.currentVersionId ? "border-primary bg-primary/5" : "border-border"}`}><div className="flex justify-between"><span className="font-mono font-semibold">{item.version}</span>{item.id === dataset.currentVersionId && <Badge tone="info">Current</Badge>}</div><p className="mt-3 text-sm">{item.change}</p>{!item.snapshotAvailable && <p className="mt-1 text-xs text-warning">No snapshot stored (hash only)</p>}<div className="mt-3 space-y-1 font-mono text-xs text-muted-foreground"><p className="truncate" title={item.hash}>{item.hash.slice(0, 16)}… · {item.rows.toLocaleString()} rows</p><p>{item.size} · {item.createdAt}</p></div><div className="mt-4 flex gap-1">{item.id !== undefined && <Button variant="ghost" title={item.snapshotAvailable ? "Download this version's snapshot" : "No snapshot stored for this version"} disabled={!item.snapshotAvailable} onClick={() => downloadFile(`/api/datasets/${datasetId}/versions/${item.id}/snapshot`, dataset.name.split("/").pop() ?? "dataset").catch((e: Error) => toast.error(e.message))}><Download className="size-4" /></Button>}<Link to="/datasets/$datasetId/compare" params={{ datasetId }}><Button variant="ghost"><GitCompare className="size-4" /></Button></Link>{item.id !== dataset.currentVersionId && item.id !== undefined && <Button variant="ghost" title="Restore this version" disabled={!item.snapshotAvailable} onClick={() => { if (item.id !== undefined) setVersion(item.id); }}><RotateCcw className="size-4" /></Button>}</div></div>{index < dataset.versions.length - 1 && <ArrowRight className="size-5 min-w-5 text-muted-foreground" />}</div>)}</div></Card>
    <Dialog open={version != null} onClose={() => setVersion(null)} title="Restore dataset version">{dataset.path ? <><p className="text-sm text-muted-foreground">The stored snapshot of <span className="font-mono">{dataset.versions.find((v) => v.id === version)?.version}</span> will be verified against its SHA-256 hash and written to <span className="break-all font-mono">{dataset.path}</span>, replacing the file there. It then becomes the current version.</p><Button className="mt-5 w-full" onClick={confirmRestore} disabled={restore.isPending}>{restore.isPending ? "Restoring…" : "Restore file"}</Button></> : <><p className="text-sm text-muted-foreground">This dataset was captured from a project execution or uploaded, so it has no file location on the server to restore into. Download this version's verified snapshot instead and put it where you need it.</p><Button className="mt-5 w-full" onClick={() => version != null && downloadFile(`/api/datasets/${datasetId}/versions/${version}/snapshot`, dataset.name.split("/").pop() ?? "dataset").then(() => setVersion(null)).catch((e: Error) => toast.error(e.message))}><Download className="size-4" />Download snapshot</Button></>}</Dialog>
  </>;
}