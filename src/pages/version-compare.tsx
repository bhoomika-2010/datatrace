import { Link, useNavigate } from "@tanstack/react-router";
import { ArrowRight, GitCompare } from "lucide-react";
import { PageHeader } from "@/components/page-kit";
import { Badge, Card, EmptyState, Loading } from "@/components/ui";
import {
  ChangeCounts,
  Collapsible,
  DiffView,
  ExecStatus,
  MetricDelta,
  Section,
  SimpleTable,
  formatBytes,
  formatMetric,
  formatSeconds,
  formatValue,
  td,
} from "@/components/version-kit";
import { useProjectVersions, useVersionComparison } from "@/hooks/use-datatrace";
import type { VersionComparison } from "@/services/versions-api";

function Headline({ c }: { c: VersionComparison }) {
  const a = c.base.version.version_number,
    b = c.target.version.version_number;
  const metric =
    c.metrics.find((m) => m.key === "accuracy") ?? c.metrics.find((m) => m.delta != null);
  const fileCount = c.files.added.length + c.files.modified.length + c.files.deleted.length;
  const depCount =
    c.dependencies.added.length + c.dependencies.removed.length + c.dependencies.changed.length;
  const dataChanged = c.datasets.filter((d) => d.status !== "unchanged").length;
  const paramChanged = c.params.filter((p) => p.changed).length;
  const modelA = c.base.execution?.run?.models?.[0]?.type,
    modelB = c.target.execution?.run?.models?.[0]?.type;
  const items = [
    `${fileCount} source file${fileCount === 1 ? "" : "s"} changed`,
    `${depCount} dependency change${depCount === 1 ? "" : "s"}`,
    `${dataChanged} dataset${dataChanged === 1 ? "" : "s"} changed`,
    `${paramChanged} parameter${paramChanged === 1 ? "" : "s"} changed`,
    ...(modelA && modelB && modelA !== modelB ? [`model ${modelA} → ${modelB}`] : []),
  ];
  return (
    <Card className="p-5">
      <p className="text-xs font-semibold uppercase text-primary">Summary</p>
      <p className="mt-2 text-lg">
        From <b>V{a}</b> to <b>V{b}</b>: {items.join(" · ")}.
      </p>
      {metric && metric.base != null && metric.target != null ? (
        <p className="mt-2 text-sm">
          Impact: <b>{metric.key}</b> went from{" "}
          <span className="font-mono">{formatMetric(metric.base)}</span> to{" "}
          <span className="font-mono">{formatMetric(metric.target)}</span> (
          <MetricDelta name={metric.key} delta={metric.delta} />
          ).
        </p>
      ) : (
        <p className="mt-2 text-sm text-muted-foreground">
          Run both versions to compare their results.
        </p>
      )}
    </Card>
  );
}

export function VersionComparePage({
  projectId,
  base,
  target,
}: {
  projectId: string;
  base?: number | undefined;
  target?: number | undefined;
}) {
  const navigate = useNavigate();
  const versionsQuery = useProjectVersions(projectId);
  const versions = versionsQuery.data ?? [];
  const baseId = base ?? versions[1]?.id;
  const targetId = target ?? versions[0]?.id;
  const { data: c, isLoading, error } = useVersionComparison(projectId, baseId, targetId);
  const select = (key: "base" | "target", value: number) =>
    navigate({
      to: "/projects/$projectId/compare",
      params: { projectId },
      search: {
        base: key === "base" ? value : baseId,
        target: key === "target" ? value : targetId,
      },
    });

  if (versionsQuery.isLoading) return <Loading />;
  if (versions.length < 2)
    return (
      <EmptyState
        icon={<GitCompare />}
        title="Not enough versions"
        body="Upload at least two versions of the project to compare them."
      />
    );

  const sides = c ? [c.base, c.target] : [];
  return (
    <>
      <PageHeader
        title="Compare project versions"
        description="What changed between the versions, and what impact did it have on the ML results?"
        action={
          <Link to="/projects/$projectId" params={{ projectId }} className="text-sm text-primary">
            Back to project
          </Link>
        }
      />
      <Card className="mb-5 flex flex-wrap items-center justify-center gap-4 p-4">
        <select
          value={baseId ?? ""}
          onChange={(e) => select("base", Number(e.target.value))}
          className="h-10 rounded-md border border-input bg-background px-3 font-mono"
        >
          {versions.map((v) => (
            <option key={v.id} value={v.id}>
              V{v.version_number} · {v.content_hash.slice(0, 8)}
            </option>
          ))}
        </select>
        <ArrowRight className="size-5 text-muted-foreground" />
        <select
          value={targetId ?? ""}
          onChange={(e) => select("target", Number(e.target.value))}
          className="h-10 rounded-md border border-input bg-background px-3 font-mono"
        >
          {versions.map((v) => (
            <option key={v.id} value={v.id}>
              V{v.version_number} · {v.content_hash.slice(0, 8)}
            </option>
          ))}
        </select>
      </Card>
      {baseId === targetId ? (
        <EmptyState
          icon={<GitCompare />}
          title="Same version selected"
          body="Pick two different versions."
        />
      ) : isLoading || !c ? (
        error ? (
          <EmptyState icon={<GitCompare />} title="Comparison failed" body={error.message} />
        ) : (
          <Loading />
        )
      ) : (
        <div className="space-y-5">
          <Headline c={c} />

          <Section title="Experiment results">
            <SimpleTable
              headers={[
                "Metric",
                `V${c.base.version.version_number}`,
                `V${c.target.version.version_number}`,
                "Change",
              ]}
              empty="No metrics recorded — run both versions."
            >
              {c.metrics.map((m) => (
                <tr key={m.key}>
                  <td className={`${td} font-medium`}>{m.key}</td>
                  <td className={`${td} font-mono`}>{formatMetric(m.base)}</td>
                  <td className={`${td} font-mono`}>{formatMetric(m.target)}</td>
                  <td className={td}>
                    <MetricDelta name={m.key} delta={m.delta} />
                  </td>
                </tr>
              ))}
            </SimpleTable>
            <div className="mt-4 grid gap-4 md:grid-cols-2">
              {sides.map((side) => {
                const ex = side.execution;
                const model = ex?.run?.models?.[0];
                return (
                  <div
                    key={side.version.id}
                    className="rounded-md border border-border p-3 text-sm"
                  >
                    <div className="mb-2 flex items-center justify-between">
                      <Link
                        to="/projects/$projectId/versions/$versionId"
                        params={{ projectId, versionId: String(side.version.id) }}
                        className="font-semibold text-primary"
                      >
                        V{side.version.version_number}
                      </Link>
                      {ex ? (
                        <Link
                          to="/projects/$projectId/executions/$executionId"
                          params={{ projectId, executionId: String(ex.id) }}
                          className="inline-flex items-center gap-2 text-xs text-primary"
                        >
                          execution #{ex.id} <ExecStatus status={ex.status} />
                        </Link>
                      ) : (
                        <ExecStatus status={null} />
                      )}
                    </div>
                    <dl className="grid grid-cols-2 gap-1 text-xs">
                      <dt className="text-muted-foreground">Duration</dt>
                      <dd className="font-mono">{formatSeconds(ex?.duration_seconds)}</dd>
                      <dt className="text-muted-foreground">Executions</dt>
                      <dd className="font-mono">
                        {side.execution_history.length} (
                        {side.execution_history.filter((h) => h.status === "completed").length} ok)
                      </dd>
                      <dt className="text-muted-foreground">Python</dt>
                      <dd className="font-mono">{ex?.environment?.python_version ?? "-"}</dd>
                      <dt className="text-muted-foreground">Image</dt>
                      <dd className="truncate font-mono" title={ex?.image_tag ?? ""}>
                        {ex?.image_tag?.split(":")[1] ?? "-"}
                      </dd>
                      <dt className="text-muted-foreground">Model</dt>
                      <dd className="font-mono">
                        {model ? `${model.type ?? model.name} (v${model.version_number})` : "-"}
                      </dd>
                      <dt className="text-muted-foreground">Model hash</dt>
                      <dd className="font-mono">{model?.artifact_hash?.slice(0, 12) ?? "-"}</dd>
                      <dt className="text-muted-foreground">Dataset</dt>
                      <dd className="font-mono">
                        {ex?.run?.dataset_version
                          ? `v${ex.run.dataset_version.version_number} · ${ex.run.dataset_version.rows?.toLocaleString() ?? "?"} rows`
                          : "-"}
                      </dd>
                    </dl>
                  </div>
                );
              })}
            </div>
          </Section>

          <div className="grid gap-5 xl:grid-cols-2">
            <Section title="Parameters">
              <SimpleTable
                headers={[
                  "Parameter",
                  `V${c.base.version.version_number}`,
                  `V${c.target.version.version_number}`,
                ]}
                empty="No parameters recorded."
              >
                {c.params.map((p) => (
                  <tr key={p.key} className={p.changed ? "bg-warning/5" : ""}>
                    <td className={`${td} font-medium`}>
                      {p.key}
                      {p.changed && (
                        <span className="ml-2">
                          <Badge tone="warning">changed</Badge>
                        </span>
                      )}
                    </td>
                    <td className={`${td} font-mono text-xs`}>{formatValue(p.base)}</td>
                    <td className={`${td} font-mono text-xs`}>{formatValue(p.target)}</td>
                  </tr>
                ))}
              </SimpleTable>
            </Section>
            <Section title="Model configuration">
              {(() => {
                const a = c.base.execution?.run?.models?.[0]?.config ?? {},
                  b = c.target.execution?.run?.models?.[0]?.config ?? {};
                const keys = [...new Set([...Object.keys(a), ...Object.keys(b)])].sort();
                return (
                  <SimpleTable
                    headers={[
                      "Key",
                      `V${c.base.version.version_number}`,
                      `V${c.target.version.version_number}`,
                    ]}
                    empty="No model information recorded."
                  >
                    {keys.map((k) => {
                      const changed = JSON.stringify(a[k]) !== JSON.stringify(b[k]);
                      return (
                        <tr key={k} className={changed ? "bg-warning/5" : ""}>
                          <td className={`${td} font-medium`}>{k}</td>
                          <td className={`${td} max-w-64 break-all font-mono text-xs`}>
                            {formatValue(a[k])}
                          </td>
                          <td className={`${td} max-w-64 break-all font-mono text-xs`}>
                            {formatValue(b[k])}
                          </td>
                        </tr>
                      );
                    })}
                  </SimpleTable>
                );
              })()}
            </Section>
          </div>

          <Section
            title={
              <span className="inline-flex items-center gap-3">
                Source changes{" "}
                <ChangeCounts
                  added={c.files.added.length}
                  modified={c.files.modified.length}
                  deleted={c.files.deleted.length}
                />
                <span className="text-xs font-normal text-muted-foreground">
                  {c.files.unchanged} unchanged
                </span>
              </span>
            }
          >
            <div className="space-y-2">
              {c.files.added.map((f) => (
                <div
                  key={f.path}
                  className="flex items-center justify-between rounded-md border border-success/30 bg-success/5 px-3 py-2 font-mono text-sm"
                >
                  <span className="text-success">+ {f.path}</span>
                  <span className="text-xs text-muted-foreground">{formatBytes(f.size)}</span>
                </div>
              ))}
              {c.files.deleted.map((f) => (
                <div
                  key={f.path}
                  className="flex items-center justify-between rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2 font-mono text-sm"
                >
                  <span className="text-destructive">− {f.path}</span>
                  <span className="text-xs text-muted-foreground">{formatBytes(f.size)}</span>
                </div>
              ))}
              {c.files.modified.map((f) => (
                <Collapsible
                  key={f.path}
                  defaultOpen={f.path.endsWith(".py")}
                  title={
                    <span className="flex justify-between font-mono">
                      <span className="text-primary">~ {f.path}</span>
                      <span className="text-xs text-muted-foreground">
                        {formatBytes(f.old_size)} → {formatBytes(f.new_size)}
                      </span>
                    </span>
                  }
                >
                  {f.diff ? (
                    <DiffView diff={f.diff} />
                  ) : (
                    <p className="text-sm text-muted-foreground">
                      Binary or large file — content hash changed.
                    </p>
                  )}
                </Collapsible>
              ))}
              {c.files.added.length + c.files.deleted.length + c.files.modified.length === 0 && (
                <p className="text-sm text-muted-foreground">No source changes.</p>
              )}
            </div>
          </Section>

          <div className="grid gap-5 xl:grid-cols-2">
            <Section title="Dependencies">
              <SimpleTable
                headers={[
                  "Package",
                  "Change",
                  `V${c.base.version.version_number}`,
                  `V${c.target.version.version_number}`,
                ]}
                empty={`No dependency changes (${c.dependencies.unchanged} unchanged).`}
              >
                {[
                  ...c.dependencies.added.map((d) => (
                    <tr key={d.name}>
                      <td className={`${td} font-mono`}>{d.name}</td>
                      <td className={td}>
                        <Badge tone="success">added</Badge>
                      </td>
                      <td className={td}>—</td>
                      <td className={`${td} font-mono`}>{d.spec}</td>
                    </tr>
                  )),
                  ...c.dependencies.removed.map((d) => (
                    <tr key={d.name}>
                      <td className={`${td} font-mono`}>{d.name}</td>
                      <td className={td}>
                        <Badge tone="warning">removed</Badge>
                      </td>
                      <td className={`${td} font-mono`}>{d.spec}</td>
                      <td className={td}>—</td>
                    </tr>
                  )),
                  ...c.dependencies.changed.map((d) => (
                    <tr key={d.name}>
                      <td className={`${td} font-mono`}>{d.name}</td>
                      <td className={td}>
                        <Badge tone="info">version</Badge>
                      </td>
                      <td className={`${td} font-mono`}>{d.from}</td>
                      <td className={`${td} font-mono`}>{d.to}</td>
                    </tr>
                  )),
                ]}
              </SimpleTable>
              {c.config.length > 0 && (
                <div className="mt-4">
                  <p className="mb-2 text-sm font-medium">Execution config</p>
                  {c.config.map((x) => (
                    <p key={x.key} className="font-mono text-xs">
                      {x.key}: {formatValue(x.from)} → {formatValue(x.to)}
                    </p>
                  ))}
                </div>
              )}
            </Section>
            <Section title="Datasets">
              <SimpleTable
                headers={[
                  "File",
                  "Status",
                  `V${c.base.version.version_number}`,
                  `V${c.target.version.version_number}`,
                ]}
                empty="No data files in either version."
              >
                {c.datasets.map((d) => (
                  <tr key={d.path}>
                    <td className={`${td} font-mono text-xs`}>{d.path}</td>
                    <td className={td}>
                      <Badge
                        tone={
                          d.status === "unchanged"
                            ? "neutral"
                            : d.status === "added"
                              ? "success"
                              : d.status === "deleted"
                                ? "warning"
                                : "info"
                        }
                      >
                        {d.status}
                      </Badge>
                    </td>
                    <td className={`${td} font-mono text-xs`}>
                      {d.base_hash
                        ? `${d.base_hash.slice(0, 10)} · ${formatBytes(d.base_size)}`
                        : "—"}
                    </td>
                    <td className={`${td} font-mono text-xs`}>
                      {d.target_hash
                        ? `${d.target_hash.slice(0, 10)} · ${formatBytes(d.target_size)}`
                        : "—"}
                    </td>
                  </tr>
                ))}
              </SimpleTable>
              {sides.some((s) => s.execution?.run?.dataset_version) && (
                <div className="mt-3 grid grid-cols-2 gap-3 text-xs">
                  {sides.map((s) => {
                    const dv = s.execution?.run?.dataset_version;
                    return (
                      <div key={s.version.id} className="rounded-md bg-muted/50 p-2">
                        <p className="font-semibold">V{s.version.version_number} trained on</p>
                        {dv ? (
                          <Link
                            to="/datasets/$datasetId"
                            params={{ datasetId: String(dv.dataset_id) }}
                            className="font-mono text-primary"
                          >
                            dataset v{dv.version_number} · {dv.rows?.toLocaleString()} rows ×{" "}
                            {dv.columns} cols
                          </Link>
                        ) : (
                          <p className="text-muted-foreground">-</p>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </Section>
          </div>
        </div>
      )}
    </>
  );
}
