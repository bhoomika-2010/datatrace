import { Link, useNavigate } from "@tanstack/react-router";
import { FileCode2, FolderGit2, Package, Play } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { PageHeader, StatCard } from "@/components/page-kit";
import { Badge, Button, Dialog, EmptyState, Loading } from "@/components/ui";
import {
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
import { useProjectVersion, useRunVersion, useVersionInputs } from "@/hooks/use-datatrace";
import { VersionInputsPanel } from "@/components/version-inputs";
import { useRunErrorHandler } from "@/hooks/use-run-error";
import { versionsApi } from "@/services/versions-api";
import { useQuery } from "@tanstack/react-query";

function FileViewer({
  projectId,
  versionId,
  path,
  onClose,
}: {
  projectId: string;
  versionId: string;
  path: string | null;
  onClose: () => void;
}) {
  const { data, isLoading } = useQuery({
    queryKey: ["version-file", versionId, path],
    queryFn: () => versionsApi.file(projectId, versionId, path!),
    enabled: Boolean(path),
  });
  return (
    <Dialog open={Boolean(path)} onClose={onClose} title={path ?? ""}>
      {isLoading ? (
        <p className="text-sm text-muted-foreground">Loading…</p>
      ) : data?.content != null ? (
        <pre className="max-h-[60vh] overflow-auto rounded-md bg-muted/50 p-3 text-xs">
          {data.content}
        </pre>
      ) : (
        <p className="text-sm text-muted-foreground">
          {data?.binary ? "Binary file — preview not available." : "File too large to preview."}
        </p>
      )}
    </Dialog>
  );
}

export function VersionDetailPage({
  projectId,
  versionId,
}: {
  projectId: string;
  versionId: string;
}) {
  const { data: v, isLoading, error } = useProjectVersion(projectId, versionId);
  const run = useRunVersion(projectId);
  const inputs = useVersionInputs(projectId, versionId);
  const onRunError = useRunErrorHandler(projectId);
  const navigate = useNavigate();
  const [openFile, setOpenFile] = useState<string | null>(null);
  if (isLoading) return <Loading />;
  if (error || !v)
    return (
      <EmptyState
        icon={<FolderGit2 />}
        title="Version unavailable"
        body={error?.message ?? "Not found"}
      />
    );
  const changes = v.changes;
  const changedPaths = new Map<string, string>([
    ...changes.files.added.map((f) => [f.path, "added"] as [string, string]),
    ...changes.files.modified.map((f) => [f.path, "modified"] as [string, string]),
  ]);

  const missingCount = (inputs.data ?? []).filter((i) => i.status === "missing").length;

  function execute(allowMissing = false) {
    run.mutate(
      { versionId: v!.id, allowMissing },
      {
        onSuccess: (job) =>
          navigate({
            to: "/projects/$projectId/executions/$executionId",
            params: { projectId, executionId: String(job.id) },
          }),
        onError: (e) => onRunError(e, v!.id),
      },
    );
  }

  return (
    <>
      <PageHeader
        title={`Version V${v.version_number}`}
        description={`${v.source_type === "github" ? "GitHub" : "ZIP"} · ${v.source_ref} · created ${formatDate(v.created_at)}${v.message ? ` · “${v.message}”` : ""}`}
        action={
          <div className="flex gap-2">
            <Link to="/projects/$projectId" params={{ projectId }}>
              <Button variant="secondary">Back to project</Button>
            </Link>
            {v.parent_version_id && (
              <Link
                to="/projects/$projectId/compare"
                params={{ projectId }}
                search={{ base: v.parent_version_id, target: v.id }}
              >
                <Button variant="secondary">Compare with V{changes.parent_version_number}</Button>
              </Link>
            )}
            <Button
              onClick={() => execute()}
              disabled={run.isPending || Boolean(v.config_error) || missingCount > 0}
              title={
                missingCount > 0
                  ? "Upload the missing input data first (see Input data below)"
                  : undefined
              }
            >
              <Play className="size-4" />
              Run V{v.version_number}
            </Button>
          </div>
        }
      />
      {v.config_error && (
        <div className="mb-5 rounded-md border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive">
          This version cannot be executed: {v.config_error}
        </div>
      )}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Files"
          value={String(v.file_count)}
          detail={formatBytes(v.total_size)}
          icon={<FileCode2 className="size-4" />}
        />
        <StatCard
          label="Dependencies"
          value={String(v.dependency_count)}
          detail={v.config.requirements ?? "no requirements file"}
          icon={<Package className="size-4" />}
        />
        <StatCard
          label="Executions"
          value={String(v.execution_count)}
          detail={v.latest_execution ? `latest: ${v.latest_execution.status}` : "not run yet"}
          icon={<Play className="size-4" />}
        />
        <StatCard
          label="Snapshot hash"
          value={v.content_hash.slice(0, 10)}
          detail={v.commit_sha ? `commit ${v.commit_sha.slice(0, 10)}` : "content-addressed"}
          icon={<FolderGit2 className="size-4" />}
        />
      </div>

      <VersionInputsPanel
        projectId={projectId}
        versionId={versionId}
        running={run.isPending}
        onRunAnyway={() => execute(true)}
      />

      <div className="mt-5 grid gap-5 xl:grid-cols-2">
        <Section
          title={
            changes.parent_version_number
              ? `Changes since V${changes.parent_version_number}`
              : "Initial version"
          }
        >
          <p className="mb-3 text-sm">{changes.summary}</p>
          {changes.parent_version_number && (
            <div className="space-y-1 font-mono text-xs">
              {changes.files.added.map((f) => (
                <p key={f.path} className="text-success">
                  + {f.path}
                </p>
              ))}
              {changes.files.modified.map((f) => (
                <p key={f.path} className="text-primary">
                  ~ {f.path}{" "}
                  <span className="text-muted-foreground">
                    ({formatBytes(f.old_size)} → {formatBytes(f.new_size)})
                  </span>
                </p>
              ))}
              {changes.files.deleted.map((f) => (
                <p key={f.path} className="text-destructive">
                  − {f.path}
                </p>
              ))}
              {changes.dependencies.added.map((d) => (
                <p key={d.name} className="text-success">
                  + dependency {d.name} {d.spec}
                </p>
              ))}
              {changes.dependencies.removed.map((d) => (
                <p key={d.name} className="text-destructive">
                  − dependency {d.name} {d.spec}
                </p>
              ))}
              {changes.dependencies.changed.map((d) => (
                <p key={d.name} className="text-warning">
                  ~ dependency {d.name}: {d.from} → {d.to}
                </p>
              ))}
              {changes.config.map((c) => (
                <p key={c.key} className="text-warning">
                  ~ config {c.key}: {formatValue(c.from)} → {formatValue(c.to)}
                </p>
              ))}
            </div>
          )}
        </Section>
        <Section title="Execution configuration">
          <KeyValueTable
            rows={[
              ["source", v.config.source],
              ["python_version", v.config.python_version],
              ["entrypoint", v.config.entrypoint ?? "-"],
              ["requirements", v.config.requirements ?? "-"],
              ["network", v.config.network ? "enabled" : "disabled"],
              ["timeout", `${v.config.timeout}s`],
              ...Object.entries(v.config.params ?? {}).map(
                ([k, val]) => [`param: ${k}`, formatValue(val)] as [string, string],
              ),
            ]}
          />
        </Section>
      </div>

      <Section className="mt-5" title={`Executions of V${v.version_number}`}>
        <SimpleTable
          headers={["Execution", "Status", "Duration", "Metrics", "Started"]}
          empty="Not executed yet."
        >
          {v.executions.map((e) => (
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
                <ExecStatus status={e.status} />
              </td>
              <td className={td}>{formatSeconds(e.duration_seconds)}</td>
              <td className={`${td} font-mono text-xs`}>
                {Object.entries(e.metrics).map(([k, val]) => (
                  <span key={k} className="mr-3 whitespace-nowrap">
                    {k}={formatMetric(val)}
                  </span>
                ))}
              </td>
              <td className={`${td} text-muted-foreground`}>
                {formatDate(e.started_at ?? e.created_at)}
              </td>
            </tr>
          ))}
        </SimpleTable>
      </Section>

      <div className="mt-5 grid gap-5 xl:grid-cols-[2fr_1fr]">
        <Section title={`Source snapshot (${v.manifest.length} files)`}>
          <SimpleTable headers={["Path", "Size", "SHA-256", ""]}>
            {v.manifest.map((f) => (
              <tr key={f.path}>
                <td className={`${td} font-mono text-xs`}>
                  <button
                    className="text-left text-primary hover:underline"
                    onClick={() => setOpenFile(f.path)}
                  >
                    {f.path}
                  </button>
                </td>
                <td className={`${td} whitespace-nowrap text-xs`}>{formatBytes(f.size)}</td>
                <td className={`${td} font-mono text-xs text-muted-foreground`}>
                  {f.sha256?.slice(0, 12)}
                </td>
                <td className={td}>
                  {changedPaths.has(f.path) && (
                    <Badge tone={changedPaths.get(f.path) === "added" ? "success" : "info"}>
                      {changedPaths.get(f.path)}
                    </Badge>
                  )}
                </td>
              </tr>
            ))}
          </SimpleTable>
        </Section>
        <div className="space-y-5">
          <Section title="Dependencies">
            <KeyValueTable
              rows={Object.entries(v.dependencies)}
              empty="No requirements declared."
            />
          </Section>
          <Section title="Data files in snapshot">
            {v.data_files.length === 0 ? (
              <p className="text-sm text-muted-foreground">No data files bundled.</p>
            ) : (
              <div className="space-y-2 text-sm">
                {v.data_files.map((d) => (
                  <div key={d.path}>
                    <p className="font-mono">{d.path}</p>
                    <p className="font-mono text-xs text-muted-foreground">
                      {formatBytes(d.size)} · {d.sha256?.slice(0, 16)}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </Section>
        </div>
      </div>
      <FileViewer
        projectId={projectId}
        versionId={versionId}
        path={openFile}
        onClose={() => setOpenFile(null)}
      />
    </>
  );
}
