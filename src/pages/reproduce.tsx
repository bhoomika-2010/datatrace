import { Link, useParams } from "@tanstack/react-router";
import { Check, Database, Loader2, Play, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { PageHeader } from "@/components/page-kit";
import { Button, Card, EmptyState, Loading } from "@/components/ui";
import {
  ExecStatus,
  MetricDelta,
  SimpleTable,
  formatMetric,
  formatSeconds,
  td,
} from "@/components/version-kit";
import { useExecution, useRunVersion, useTrainingRun } from "@/hooks/use-datatrace";
import { useRunErrorHandler } from "@/hooks/use-run-error";
import { isActive, versionsApi } from "@/services/versions-api";
import { useQuery } from "@tanstack/react-query";

export function ReproducePage() {
  const { runId } = useParams({ from: "/experiments/$runId/reproduce" });
  const { data: run, isLoading, error } = useTrainingRun(runId);
  const original = useQuery({
    queryKey: ["run-execution", runId],
    queryFn: () => versionsApi.executionForRun(runId),
    enabled: Boolean(run?.executionJobId),
    retry: false,
  });
  const projectId = run?.projectId ?? "";
  const rerun = useRunVersion(projectId);
  const onRunError = useRunErrorHandler(projectId);
  const [executionId, setExecutionId] = useState<string>();
  const repro = useExecution(projectId, executionId);

  if (isLoading || (run?.executionJobId && original.isLoading)) return <Loading />;
  if (error || !run)
    return (
      <EmptyState
        icon={<Database />}
        title="Run unavailable"
        body={error?.message ?? "Training run not found"}
      />
    );
  const source = original.data;
  const reproducible = Boolean(run.projectVersionId && source);

  function start() {
    if (!run?.projectVersionId) return;
    rerun.mutate(run.projectVersionId, {
      onSuccess: (job) => setExecutionId(String(job.id)),
      onError: (e) => onRunError(e, run?.projectVersionId),
    });
  }

  const before = source?.run?.metrics ?? {};
  const after = repro.data?.run?.metrics ?? {};
  const keys = [...new Set([...Object.keys(before), ...Object.keys(after)])].sort();
  const done = repro.data && !isActive(repro.data.status);
  const identical =
    done &&
    keys.length > 0 &&
    keys.every(
      (k) => before[k] != null && after[k] != null && Math.abs(before[k]! - after[k]!) < 1e-9,
    );
  const manifest: [string, string, boolean][] = [
    [
      "Source snapshot",
      run.projectVersionId
        ? `project version V${source?.version_number ?? "?"} · ${run.git_commit ?? ""}`
        : (run.git_commit ?? "-"),
      Boolean(run.projectVersionId),
    ],
    [
      "Dataset",
      source?.run?.dataset_version
        ? `v${source.run.dataset_version.version_number} · ${source.run.dataset_version.content_hash.slice(0, 12)}`
        : run.datasetVersion,
      Boolean(source?.run?.dataset_version || run.datasetVersion !== "-"),
    ],
    ["Parameters", `${run.parameters?.length ?? 0} recorded`, Boolean(run.parameters?.length)],
    [
      "Environment",
      source?.environment?.python_version
        ? `Python ${source.environment.python_version} · ${source.environment.packages?.length ?? 0} pinned packages`
        : "-",
      Boolean(source?.environment?.python_version),
    ],
    ["Container image", source?.image_tag ?? "-", Boolean(source?.image_tag)],
  ];

  return (
    <>
      <PageHeader
        title={`Reproduce Run #${run.id}`}
        description="Re-execute the exact project version (code, data, dependencies) and verify the results match."
      />
      <div className="grid gap-5 xl:grid-cols-[1fr_1.4fr]">
        <Card className="p-5">
          <h2 className="font-semibold">Recovery manifest</h2>
          <div className="mt-4 space-y-2">
            {manifest.map(([label, value, ok]) => (
              <div
                key={label}
                className="flex items-start gap-3 rounded-md border border-border p-3 text-sm"
              >
                <span
                  className={`mt-0.5 grid size-5 shrink-0 place-items-center rounded-full ${ok ? "bg-success/10 text-success" : "bg-muted text-muted-foreground"}`}
                >
                  {ok ? <Check className="size-3.5" /> : <X className="size-3.5" />}
                </span>
                <div className="min-w-0">
                  <p className="font-medium">{label}</p>
                  <p className="break-all font-mono text-xs text-muted-foreground">{value}</p>
                </div>
              </div>
            ))}
          </div>
          {reproducible ? (
            <Button
              className="mt-5"
              onClick={start}
              disabled={rerun.isPending || isActive(repro.data?.status)}
            >
              <Play className="size-4" />
              Re-execute V{source?.version_number}
            </Button>
          ) : (
            <p className="mt-5 rounded-md bg-muted/50 p-3 text-sm text-muted-foreground">
              This run was logged through the SDK, so DataTrace has its metadata but not an
              executable snapshot. Upload the project as a version to make it one-click
              reproducible.
            </p>
          )}
        </Card>
        <Card className="p-5">
          <h2 className="font-semibold">Reproduction</h2>
          {!executionId ? (
            <p className="mt-4 text-sm text-muted-foreground">
              {reproducible
                ? "Start a re-execution to compare its results with the original run."
                : "Not available for this run."}
            </p>
          ) : (
            <div className="mt-4 space-y-4">
              <div className="flex items-center gap-3 text-sm">
                {isActive(repro.data?.status) ? (
                  <Loader2 className="size-4 animate-spin text-primary" />
                ) : null}
                <Link
                  to="/projects/$projectId/executions/$executionId"
                  params={{ projectId, executionId }}
                  className="text-primary"
                >
                  Execution #{executionId}
                </Link>
                <ExecStatus status={repro.data?.status ?? "queued"} />
                <span className="text-muted-foreground">
                  {formatSeconds(repro.data?.duration_seconds)}
                </span>
              </div>
              {done &&
                (repro.data?.status === "completed" ? (
                  <div
                    className={`rounded-md p-3 text-sm ${identical ? "bg-success/10 text-success" : "bg-warning/10 text-warning"}`}
                  >
                    {identical
                      ? "Reproduced: every metric matches the original run exactly."
                      : "Execution finished, but some metrics differ from the original (non-deterministic code or seeds?)."}
                  </div>
                ) : (
                  <div className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
                    {repro.data?.error_message ?? "Execution failed"}
                  </div>
                ))}
              <SimpleTable
                headers={["Metric", `Original (run #${run.id})`, "Reproduction", "Δ"]}
                empty="Waiting for results…"
              >
                {keys.map((k) => (
                  <tr key={k}>
                    <td className={td}>{k}</td>
                    <td className={`${td} font-mono`}>{formatMetric(before[k])}</td>
                    <td className={`${td} font-mono`}>{formatMetric(after[k])}</td>
                    <td className={td}>
                      <MetricDelta
                        name={k}
                        delta={
                          before[k] != null && after[k] != null ? after[k]! - before[k]! : null
                        }
                      />
                    </td>
                  </tr>
                ))}
              </SimpleTable>
            </div>
          )}
        </Card>
      </div>
    </>
  );
}
