import { Link, useNavigate } from "@tanstack/react-router";
import { GitCompare, Github, Loader2, Play, Upload } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Button, Card } from "@/components/ui";
import {
  ChangeCounts,
  ExecStatus,
  Section,
  SimpleTable,
  formatBytes,
  formatDate,
  formatMetric,
  formatSeconds,
  td,
} from "@/components/version-kit";
import {
  useExecutions,
  useGitHubVersion,
  useProjectVersions,
  useRunVersion,
  useUploadVersion,
} from "@/hooks/use-datatrace";
import type { VersionUploadResult } from "@/services/versions-api";
import { useRunErrorHandler } from "@/hooks/use-run-error";

function primaryMetric(metrics: Record<string, number>): [string, number] | null {
  const keys = Object.keys(metrics);
  const key =
    ["accuracy", "f1", "roc_auc", "r2", "rmse", "loss"].find((k) => k in metrics) ?? keys[0];
  return key ? [key, metrics[key]!] : null;
}

export function UploadVersionCard({ projectId }: { projectId: string }) {
  const [source, setSource] = useState<"zip" | "github">("zip");
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState("");
  const [branch, setBranch] = useState("");
  const [message, setMessage] = useState("");
  const [runNow, setRunNow] = useState(true);
  const upload = useUploadVersion(projectId);
  const github = useGitHubVersion(projectId);
  const navigate = useNavigate();
  const pending = upload.isPending || github.isPending;

  function done(result: VersionUploadResult) {
    const v = result.version;
    if (result.duplicate)
      toast.info(
        `No changes detected — identical to V${v.version_number}. No new version created.`,
      );
    else toast.success(`Created V${v.version_number}: ${v.change_summary}`);
    if (v.config_error) toast.error(`V${v.version_number} cannot run: ${v.config_error}`);
    setMessage("");
    if (result.execution)
      navigate({
        to: "/projects/$projectId/executions/$executionId",
        params: { projectId, executionId: String(result.execution.id) },
      });
    else if (result.missing_inputs?.length && !v.config_error) {
      toast.warning(
        `V${v.version_number} needs data that isn't in the project: ${result.missing_inputs.join(", ")}. Upload it to run this version.`,
      );
      navigate({
        to: "/projects/$projectId/versions/$versionId",
        params: { projectId, versionId: String(v.id) },
      });
    }
  }
  function submit() {
    const onError = (e: Error) => toast.error(e.message);
    if (source === "zip" && file)
      upload.mutate({ file, message, run: runNow }, { onSuccess: done, onError });
    if (source === "github" && url.trim())
      github.mutate(
        { url: url.trim(), branch: branch.trim(), message, run: runNow },
        { onSuccess: done, onError },
      );
  }

  return (
    <Section
      title="Upload a project version"
      action={
        <div className="flex rounded-md border border-border p-0.5 text-sm">
          {(
            [
              ["zip", "ZIP upload", Upload],
              ["github", "GitHub", Github],
            ] as const
          ).map(([key, label, Icon]) => (
            <button
              key={key}
              type="button"
              onClick={() => setSource(key)}
              className={`inline-flex items-center gap-1.5 rounded px-2.5 py-1 ${source === key ? "bg-primary text-primary-foreground" : "text-muted-foreground"}`}
            >
              <Icon className="size-3.5" />
              {label}
            </button>
          ))}
        </div>
      }
    >
      <div className="grid gap-4 md:grid-cols-2">
        {source === "zip" ? (
          <label className="block text-sm font-medium">
            Project ZIP
            <input
              type="file"
              accept=".zip"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="mt-1.5 block w-full rounded-md border border-input bg-background p-2 text-sm file:mr-3 file:rounded file:border-0 file:bg-muted file:px-3 file:py-1"
            />
          </label>
        ) : (
          <div className="grid gap-3 sm:grid-cols-[1fr_140px]">
            <label className="block text-sm font-medium">
              Public GitHub repository
              <input
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="https://github.com/owner/repo"
                className="mt-1.5 h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
              />
            </label>
            <label className="block text-sm font-medium">
              Branch
              <input
                value={branch}
                onChange={(e) => setBranch(e.target.value)}
                placeholder="default"
                className="mt-1.5 h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
              />
            </label>
          </div>
        )}
        <label className="block text-sm font-medium">
          Version note <span className="font-normal text-muted-foreground">(optional)</span>
          <input
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="e.g. Switched to random forest"
            className="mt-1.5 h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
          />
        </label>
      </div>
      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-muted-foreground">
          Every upload becomes an immutable version. Include{" "}
          <code className="font-mono">datatrace.yaml</code> (python_version, entrypoint,
          requirements) or a <code className="font-mono">train.py</code>; write metrics to{" "}
          <code className="font-mono">artifacts/results.json</code>.
        </p>
        <div className="flex items-center gap-3">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={runNow} onChange={(e) => setRunNow(e.target.checked)} />
            Run after upload
          </label>
          <Button onClick={submit} disabled={pending || (source === "zip" ? !file : !url.trim())}>
            {pending ? (
              <>
                <Loader2 className="size-4 animate-spin" />
                {source === "github" ? "Cloning…" : "Uploading…"}
              </>
            ) : (
              <>
                <Upload className="size-4" />
                Create version
              </>
            )}
          </Button>
        </div>
      </div>
    </Section>
  );
}

export function VersionsTable({ projectId }: { projectId: string }) {
  const { data: versions = [], isLoading, error } = useProjectVersions(projectId);
  const run = useRunVersion(projectId);
  const onRunError = useRunErrorHandler(projectId);
  const navigate = useNavigate();
  const [base, setBase] = useState<number>();
  const [target, setTarget] = useState<number>();
  useEffect(() => {
    if (versions.length >= 2) {
      setTarget((t) => t ?? versions[0]!.id);
      setBase((b) => b ?? versions[1]!.id);
    }
  }, [versions]);

  function execute(versionId: number) {
    run.mutate(versionId, {
      onSuccess: (job) => {
        toast.success(`Execution #${job.id} queued for V${job.version_number}`);
        navigate({
          to: "/projects/$projectId/executions/$executionId",
          params: { projectId, executionId: String(job.id) },
        });
      },
      onError: (e) => onRunError(e, versionId),
    });
  }

  return (
    <Section
      title={`Project versions (${versions.length})`}
      action={
        versions.length >= 2 && (
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <select
              value={base ?? ""}
              onChange={(e) => setBase(Number(e.target.value))}
              className="h-8 rounded-md border border-input bg-background px-2"
            >
              {versions.map((v) => (
                <option key={v.id} value={v.id}>
                  V{v.version_number}
                </option>
              ))}
            </select>
            <span className="text-muted-foreground">vs</span>
            <select
              value={target ?? ""}
              onChange={(e) => setTarget(Number(e.target.value))}
              className="h-8 rounded-md border border-input bg-background px-2"
            >
              {versions.map((v) => (
                <option key={v.id} value={v.id}>
                  V{v.version_number}
                </option>
              ))}
            </select>
            <Button
              variant="secondary"
              className="h-8"
              disabled={!base || !target || base === target}
              onClick={() =>
                navigate({
                  to: "/projects/$projectId/compare",
                  params: { projectId },
                  search: { base, target },
                })
              }
            >
              <GitCompare className="size-4" />
              Compare
            </Button>
          </div>
        )
      }
    >
      {isLoading ? (
        <p className="text-sm text-muted-foreground">Loading versions…</p>
      ) : error ? (
        <p className="text-sm text-destructive">{error.message}</p>
      ) : (
        <SimpleTable
          headers={[
            "Version",
            "Source",
            "Changes",
            "Files",
            "Runs",
            "Latest execution",
            "Result",
            "",
          ]}
          empty="No versions yet — upload a ZIP or GitHub repository above."
        >
          {versions.map((v) => {
            const metric = primaryMetric(v.latest_metrics);
            return (
              <tr key={v.id}>
                <td className={td}>
                  <Link
                    to="/projects/$projectId/versions/$versionId"
                    params={{ projectId, versionId: String(v.id) }}
                    className="font-semibold text-primary"
                  >
                    V{v.version_number}
                  </Link>
                  <p className="text-xs text-muted-foreground">{formatDate(v.created_at)}</p>
                </td>
                <td className={td}>
                  <p className="max-w-56 truncate" title={v.source_ref}>
                    {v.source_type === "github" ? (
                      <Github className="mr-1 inline size-3.5" />
                    ) : (
                      <Upload className="mr-1 inline size-3.5" />
                    )}
                    {v.source_ref}
                  </p>
                  <p className="font-mono text-xs text-muted-foreground">
                    {v.commit_sha ? v.commit_sha.slice(0, 10) : v.content_hash.slice(0, 10)}
                  </p>
                  {v.message && (
                    <p className="max-w-56 truncate text-xs italic text-muted-foreground">
                      {v.message}
                    </p>
                  )}
                </td>
                <td className={td}>
                  {v.parent_version_id ? (
                    <ChangeCounts {...v.change_counts} />
                  ) : (
                    <span className="text-xs text-muted-foreground">initial</span>
                  )}
                  {v.dependency_change_count > 0 && (
                    <p className="text-xs text-warning">
                      {v.dependency_change_count} dependency change
                      {v.dependency_change_count > 1 ? "s" : ""}
                    </p>
                  )}
                </td>
                <td className={td}>
                  {v.file_count}
                  <p className="text-xs text-muted-foreground">{formatBytes(v.total_size)}</p>
                </td>
                <td className={td}>{v.execution_count}</td>
                <td className={td}>
                  {v.latest_execution ? (
                    <Link
                      to="/projects/$projectId/executions/$executionId"
                      params={{ projectId, executionId: String(v.latest_execution.id) }}
                      className="inline-flex flex-col gap-0.5"
                    >
                      <ExecStatus status={v.latest_execution.status} />
                      <span className="text-xs text-muted-foreground">
                        #{v.latest_execution.id} ·{" "}
                        {formatSeconds(v.latest_execution.duration_seconds)}
                      </span>
                    </Link>
                  ) : (
                    <ExecStatus status={null} />
                  )}
                </td>
                <td className={`${td} font-mono`}>
                  {metric ? (
                    <>
                      {formatMetric(metric[1])}
                      <p className="text-xs text-muted-foreground">{metric[0]}</p>
                    </>
                  ) : (
                    "-"
                  )}
                </td>
                <td className={`${td} text-right`}>
                  {v.config_error ? (
                    <span className="text-xs text-destructive" title={v.config_error}>
                      config error
                    </span>
                  ) : (
                    <Button className="h-8" onClick={() => execute(v.id)} disabled={run.isPending}>
                      <Play className="size-3.5" />
                      Run
                    </Button>
                  )}
                </td>
              </tr>
            );
          })}
        </SimpleTable>
      )}
    </Section>
  );
}

export function ExecutionHistory({ projectId, limit }: { projectId: string; limit?: number }) {
  const { data: executions = [], isLoading } = useExecutions(projectId);
  const rows = limit ? executions.slice(0, limit) : executions;
  return (
    <Section title={`Execution history (${executions.length})`}>
      {isLoading ? (
        <p className="text-sm text-muted-foreground">Loading…</p>
      ) : (
        <SimpleTable
          headers={["Execution", "Version", "Status", "Duration", "Metrics", "Started", "Run"]}
          empty="No executions yet."
        >
          {rows.map((e) => (
            <tr key={e.id}>
              <td className={td}>
                <Link
                  to="/projects/$projectId/executions/$executionId"
                  params={{ projectId, executionId: String(e.id) }}
                  className="font-semibold text-primary"
                >
                  #{e.id}
                </Link>
              </td>
              <td className={td}>
                {e.project_version_id ? (
                  <Link
                    to="/projects/$projectId/versions/$versionId"
                    params={{ projectId, versionId: String(e.project_version_id) }}
                    className="text-primary"
                  >
                    V{e.version_number}
                  </Link>
                ) : (
                  <span className="text-muted-foreground">legacy</span>
                )}
              </td>
              <td className={td}>
                <ExecStatus status={e.status} />
              </td>
              <td className={td}>{formatSeconds(e.duration_seconds)}</td>
              <td className={`${td} font-mono text-xs`}>
                {Object.entries(e.metrics)
                  .slice(0, 3)
                  .map(([k, v]) => (
                    <span key={k} className="mr-3 whitespace-nowrap">
                      {k}={formatMetric(v)}
                    </span>
                  ))}
                {Object.keys(e.metrics).length === 0 && "-"}
              </td>
              <td className={`${td} text-muted-foreground`}>
                {formatDate(e.started_at ?? e.created_at)}
              </td>
              <td className={td}>
                {e.run_id ? (
                  <Link
                    to="/experiments/$runId"
                    params={{ runId: String(e.run_id) }}
                    className="text-primary"
                  >
                    Run #{e.run_id}
                  </Link>
                ) : (
                  "-"
                )}
              </td>
            </tr>
          ))}
        </SimpleTable>
      )}
    </Section>
  );
}

export function ProjectVersionsPanel({ projectId }: { projectId: string }) {
  return (
    <div className="space-y-5">
      <UploadVersionCard projectId={projectId} />
      <VersionsTable projectId={projectId} />
      <ExecutionHistory projectId={projectId} limit={10} />
      <Card className="p-4 text-xs text-muted-foreground">
        Workflow: upload → immutable version (file hashes, dependencies, config) → execute in Docker
        → metrics, params, datasets, model and environment captured → upload a modified project →
        compare versions.
      </Card>
    </div>
  );
}
