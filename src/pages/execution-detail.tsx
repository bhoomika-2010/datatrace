import { Link, useNavigate } from "@tanstack/react-router";
import { Box, Clock, Cpu, Database, Play, Terminal } from "lucide-react";
import { useEffect, useRef } from "react";
import { toast } from "sonner";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { PageHeader, StatCard } from "@/components/page-kit";
import { Button, EmptyState, Loading } from "@/components/ui";
import {
  Collapsible,
  ExecStatus,
  KeyValueTable,
  Section,
  SimpleTable,
  formatBytes,
  formatDate,
  formatMetric,
  formatSeconds,
  formatValue,
  td,
} from "@/components/version-kit";
import { useExecution, useRunVersion } from "@/hooks/use-datatrace";
import { useRunErrorHandler } from "@/hooks/use-run-error";
import { isActive } from "@/services/versions-api";

export function ExecutionDetailPage({
  projectId,
  executionId,
}: {
  projectId: string;
  executionId: string;
}) {
  const { data: e, isLoading, error } = useExecution(projectId, executionId);
  const rerun = useRunVersion(projectId);
  const onRunError = useRunErrorHandler(projectId);
  const navigate = useNavigate();
  const logRef = useRef<HTMLPreElement>(null);
  useEffect(() => {
    if (logRef.current && isActive(e?.status))
      logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [e?.logs, e?.status]);
  if (isLoading) return <Loading />;
  if (error || !e)
    return (
      <EmptyState
        icon={<Terminal />}
        title="Execution unavailable"
        body={error?.message ?? "Not found"}
      />
    );

  const run = e.run;
  const env = e.environment ?? {};
  const metrics = run?.metrics ?? e.results?.metrics ?? {};
  const params = run?.params ?? e.results?.params ?? {};
  const datasets = e.results?.datasets ?? [];
  const model = run?.models?.[0];
  const history = Object.entries(run?.history ?? {});

  function again() {
    if (!e?.project_version_id) return;
    rerun.mutate(e.project_version_id, {
      onSuccess: (job) =>
        navigate({
          to: "/projects/$projectId/executions/$executionId",
          params: { projectId, executionId: String(job.id) },
        }),
      onError: (err) => onRunError(err, e.project_version_id),
    });
  }

  return (
    <>
      <PageHeader
        title={`Execution #${e.id}`}
        description={`Project version V${e.version_number ?? "?"} · ${e.source_type === "github" ? e.source_url : e.source_url || "ZIP upload"}${e.commit_sha ? ` · ${e.commit_sha.slice(0, 10)}` : ""}`}
        action={
          <div className="flex gap-2">
            {e.project_version_id && (
              <Link
                to="/projects/$projectId/versions/$versionId"
                params={{ projectId, versionId: String(e.project_version_id) }}
              >
                <Button variant="secondary">View V{e.version_number}</Button>
              </Link>
            )}
            {e.run_id && (
              <Link to="/experiments/$runId" params={{ runId: String(e.run_id) }}>
                <Button variant="secondary">Run #{e.run_id}</Button>
              </Link>
            )}
            <Button
              onClick={again}
              disabled={!e.project_version_id || rerun.isPending || isActive(e.status)}
            >
              <Play className="size-4" />
              Run V{e.version_number} again
            </Button>
          </div>
        }
      />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Status"
          value={e.status}
          detail={
            e.exit_code != null
              ? `exit code ${e.exit_code}`
              : isActive(e.status)
                ? "in progress…"
                : "-"
          }
          icon={<Terminal className="size-4" />}
        />
        <StatCard
          label="Duration"
          value={formatSeconds(e.duration_seconds)}
          detail={`started ${formatDate(e.started_at)}`}
          icon={<Clock className="size-4" />}
        />
        <StatCard
          label="Python"
          value={env.python_version ?? env.requested_python ?? "-"}
          detail={
            env.package_count != null
              ? `${env.package_count} packages`
              : `${env.packages?.length ?? 0} packages installed`
          }
          icon={<Cpu className="size-4" />}
        />
        <StatCard
          label="Environment image"
          value={env.image_cache_hit == null ? "-" : env.image_cache_hit ? "cache hit" : "built"}
          detail={e.image_tag ?? "-"}
          icon={<Box className="size-4" />}
        />
      </div>

      {e.error_message && (
        <pre className="mt-5 max-h-56 overflow-auto whitespace-pre-wrap rounded-md border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive">
          {e.error_message}
        </pre>
      )}

      {Object.keys(metrics).length > 0 && (
        <div className="mt-5 grid gap-4 sm:grid-cols-3 xl:grid-cols-6">
          {Object.entries(metrics).map(([k, v]) => (
            <div key={k} className="rounded-lg border border-border bg-card p-4 shadow-card">
              <p className="text-xs uppercase text-muted-foreground">{k}</p>
              <p className="mt-2 font-mono text-xl font-semibold">{formatMetric(v)}</p>
            </div>
          ))}
        </div>
      )}

      {history.length > 0 && (
        <Section className="mt-5" title="Metric history">
          <div className="grid gap-4 md:grid-cols-2">
            {history.map(([key, points]) => (
              <div key={key}>
                <p className="mb-2 text-sm font-medium">{key}</p>
                <div className="h-48">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={points}>
                      <CartesianGrid strokeDasharray="3 3" className="stroke-border" />
                      <XAxis dataKey="step" fontSize={11} />
                      <YAxis fontSize={11} width={48} />
                      <Tooltip />
                      <Line
                        type="monotone"
                        dataKey="value"
                        stroke="var(--color-primary)"
                        dot={false}
                        strokeWidth={2}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>
            ))}
          </div>
        </Section>
      )}

      <div className="mt-5 grid gap-5 xl:grid-cols-3">
        <Section title="Parameters">
          <KeyValueTable
            rows={Object.entries(params).map(([k, v]) => [k, formatValue(v)])}
            empty="No parameters recorded."
          />
        </Section>
        <Section title="Dataset">
          {datasets.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              {isActive(e.status) ? "Collected after execution." : "No dataset detected."}
            </p>
          ) : (
            <div className="space-y-3">
              {datasets.map((d) => (
                <div key={d.dataset_version_id} className="text-sm">
                  <div className="flex items-center gap-2">
                    <Database className="size-4 text-primary" />
                    <Link
                      to="/datasets/$datasetId"
                      params={{ datasetId: String(d.dataset_id) }}
                      className="font-mono text-primary"
                    >
                      {d.name}
                    </Link>
                    <span className="font-semibold">v{d.version_number}</span>
                    {d.new_version && <span className="text-xs text-success">new version</span>}
                  </div>
                  <p className="mt-1 font-mono text-xs text-muted-foreground">
                    {d.rows?.toLocaleString() ?? "?"} rows · {d.columns ?? "?"} cols ·{" "}
                    {d.content_hash.slice(0, 16)}
                  </p>
                </div>
              ))}
            </div>
          )}
        </Section>
        <Section title="Model">
          {model ? (
            <KeyValueTable
              rows={[
                [
                  "name",
                  <Link
                    key="m"
                    to="/models/$modelId"
                    params={{ modelId: String(model.model_id) }}
                    className="text-primary"
                  >
                    {model.name} v{model.version_number}
                  </Link>,
                ],
                ["type", model.type ?? "-"],
                ["artifact hash", model.artifact_hash?.slice(0, 16) ?? "-"],
                ...Object.entries(model.config ?? {})
                  .filter(([k]) => k !== "features")
                  .map(([k, v]) => [k, formatValue(v)] as [string, string]),
              ]}
            />
          ) : (
            <p className="text-sm text-muted-foreground">
              {isActive(e.status)
                ? "Registered after execution."
                : "No model artifact or model info in results.json."}
            </p>
          )}
        </Section>
      </div>

      <Section
        className="mt-5"
        title={
          <span className="inline-flex items-center gap-2">
            Logs <ExecStatus status={e.status} />
          </span>
        }
      >
        <pre
          ref={logRef}
          className="max-h-[520px] overflow-auto whitespace-pre-wrap rounded-md bg-code p-4 font-mono text-xs leading-5 text-code-foreground"
        >
          {e.logs || (isActive(e.status) ? "Waiting for worker…" : "No logs.")}
        </pre>
      </Section>

      <div className="mt-5 grid gap-5 xl:grid-cols-2">
        <Section title={`Artifacts (${e.artifacts.length})`}>
          <SimpleTable
            headers={["Path", "Kind", "Size", "SHA-256"]}
            empty="No files written to artifacts/."
          >
            {e.artifacts.map((a) => (
              <tr key={a.path}>
                <td className={`${td} font-mono text-xs`}>{a.path}</td>
                <td className={td}>{a.kind}</td>
                <td className={td}>{formatBytes(a.size)}</td>
                <td className={`${td} font-mono text-xs text-muted-foreground`}>
                  {a.sha256.slice(0, 12)}
                </td>
              </tr>
            ))}
          </SimpleTable>
        </Section>
        <Section title="Environment">
          <KeyValueTable
            rows={[
              ["python", `${env.python_version ?? "-"} (${env.implementation ?? "?"})`],
              ["requested python", env.requested_python ?? "-"],
              ["platform", env.platform ?? "-"],
              ["entrypoint", env.entrypoint ?? "-"],
              ["requirements", env.requirements_file ?? "-"],
              ["image", `${env.image_tag ?? "-"}${env.image_cache_hit ? " (cached)" : ""}`],
              ["network", env.network ? "enabled" : "disabled"],
              [
                "limits",
                env.limits
                  ? `${env.limits.memory} RAM · ${env.limits.cpus} CPU · ${env.limits.pids} pids · ${env.limits.timeout_seconds}s`
                  : "-",
              ],
            ]}
          />
          {(env.packages?.length ?? 0) > 0 && (
            <div className="mt-4">
              <Collapsible title={`Installed packages (${env.packages!.length}) — pip freeze`}>
                <pre className="max-h-64 overflow-auto text-xs">{env.packages!.join("\n")}</pre>
              </Collapsible>
            </div>
          )}
        </Section>
      </div>
    </>
  );
}
